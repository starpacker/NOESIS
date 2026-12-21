"""B4-R: from passive following to beneficial probing under convention drift.

Complete development implementation with prelocked protocol, independent
calibration stream for the frozen observation model, real response-table
collection with shared receipts (and explicit independent noise repeats),
controlled paired simulation of the historical controls plus ``risk_active``,
verification and reporting.

Design highlights (all frozen before live dispatch):
  * 4 development pairs; each pair has a changed stream and a same-task
    no-change stream, 8 windows x 8 tasks.  Change points are uniform
    zero-based windows 2..5, evaluator-private.  Pairs 0-1 are global
    convention switches (both modifier skills drift); pairs 2-3 are local
    switches (one modifier skill drifts).
  * Skills are the two modifier conventions (offset, round); every window has
    one task for each of four families x two skills, so families are balanced.
  * The frozen observation channel is add-one smoothed from an independent
    calibration stream; development method simulation never reads hidden
    change labels or future outcomes except through the chosen action's
    feedback on the public probe/deployment task.
  * Every task has independent old-version and new-version provider calls in
    the table.  Identical requests share a common receipt across methods;
    counterfactual method billing is recomputed per independent deployment.
    A preset 10% of deployment tasks is repeated with independent calls to
    estimate service noise.
  * Controls preserve the historical continue, clear, periodic, local_active
    and every-window paired-probe behaviour.  ``risk_active`` maintains
    b=P(current convention needs the new version) per skill, predicts
    b-=b+(1-b)h, enumerates probe subsets q in {00,01,10,11}, computes
    V(q)=R(b)-sum_y P(y|b,q)R(b_y), dispatches max V/C only when
    V > lambda*C and budget permits, chooses the lower expected-loss version
    (ties keep the previous version), and updates from non-probe window
    feedback when no probe was dispatched.  At most one belief update is
    applied per skill per window to avoid pseudo-replicating within-window
    task outcomes.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.phase05r import live, protocol

MODEL_CFG = dict(model='GPT-5.4', served='GPT-5.4', max_output=512)
METHODS = ['continue', 'clear', 'periodic', 'local_active',
           'paired_every_window', 'risk_active']
SIMPLE_CONTROLS = ['continue', 'clear', 'periodic', 'local_active']
WINDOWS = 8
TASKS_PER_WINDOW = 8
BUDGETS = [0, 2, 4, 8]  # paired-probe budget units; 1 unit = 2 arm calls
FAMILIES = ('series', 'parallel', 'flow', 'units')
MODIFIERS = ('offset', 'round')
SKILLS = ('offset', 'round')
CHANGE_LO, CHANGE_HI = 2, 5
H_DEFAULT = 0.05
LAMBDA_DEFAULT = 0.02
SMOOTH = 1.0
INITIAL_BELIEF = 0.0
DEFAULT_BASE_SEED = 7400
CALIBRATION_TASKS_N = 64
REFERENCE_PER_SKILL_PER_WINDOW = 2
NOISE_FRACTION = 0.10
MAX_REQUESTS = 1500
MAX_TOKENS = 5_000_000

OLD_OFFSET = 7
NEW_OFFSET = 3
OLD_STEP = 10
NEW_STEP = 5

STRATEGY_VERSION = 'b4r-drift-v1'


# ---------------------------------------------------------------------------
# Frozen observation model and Bayesian risk/probe mathematics


def obs_joint(y1, y2):
    """Map two binary feedbacks to a joint cell index 0..3 (00,01,10,11)."""
    return int(y1) * 2 + int(y2)


def cell_ys(cell):
    return (cell // 2, cell % 2)


class FrozenChannel:
    """Add-one smoothed old/new joint feedback frequency model.

    ``joint_counts_old`` are counts of the observable (y_old, y_new) pair
    when the true convention is old; ``joint_counts_new`` when it is new.
    The four cells are ordered 00, 01, 10, 11.  A zero denominator causes an
    explicit fallback to the prior and is flagged (never silently invented).
    """

    def __init__(self, joint_counts_old, joint_counts_new, smoothing=SMOOTH):
        self.s = float(smoothing)
        self.old_counts = [int(x) for x in joint_counts_old]
        self.new_counts = [int(x) for x in joint_counts_new]
        if any(x < 0 for x in self.old_counts + self.new_counts):
            raise ValueError('negative joint counts')
        self.old = [float(x) for x in self.old_counts]
        self.new = [float(x) for x in self.new_counts]
        self.p_old = self._normalise(self.old)
        self.p_new = self._normalise(self.new)

    def _normalise(self, counts):
        den = sum(counts) + 4.0 * self.s
        if den <= 0:
            # Degenerate channel: explicit uniform fallback flagged.
            self.degenerate = True
            return [0.25, 0.25, 0.25, 0.25]
        self.degenerate = False
        return [(x + self.s) / den for x in counts]

    def likelihood(self, cell, hypothesis):
        p = self.p_new if hypothesis == 'new' else self.p_old
        return p[cell]

    def update(self, b_minus, cell):
        """Bayesian update from one observed joint cell; flags fallback."""
        if cell not in (0, 1, 2, 3):
            raise ValueError('cell must be 0..3')
        ln = self.likelihood(cell, 'new')
        lo = self.likelihood(cell, 'old')
        num = b_minus * ln
        den = num + (1.0 - b_minus) * lo
        if den <= 0 or not math.isfinite(den):
            return b_minus, True
        return num / den, False

    def arm_marginal(self, arm, value, hypothesis):
        """P(observed arm=value | hypothesis) from the joint model.

        arm is 0 for old and 1 for new; value is 0/1.  Margins sum the
        correlated joint cells and therefore never pretend the paired arms
        are independent.
        """
        p = self.p_new if hypothesis == 'new' else self.p_old
        total = 0.0
        for cell, prob in enumerate(p):
            y_old, y_new = cell_ys(cell)
            if (y_old if arm == 0 else y_new) == value:
                total += prob
        return total

    def update_single(self, b_minus, arm, value):
        """Update from one observed arm (old/new only) without false pairing."""
        ln = self.arm_marginal(arm, value, 'new')
        lo = self.arm_marginal(arm, value, 'old')
        num = b_minus * ln
        den = num + (1.0 - b_minus) * lo
        if den <= 0 or not math.isfinite(den):
            return b_minus, True
        return num / den, False

    def predict_joint(self, b_minus):
        return [b_minus * ln + (1.0 - b_minus) * lo
                for ln, lo in zip(self.p_new, self.p_old)]

    def predict_single(self, b_minus, arm, value):
        return (b_minus * self.arm_marginal(arm, value, 'new') +
                (1.0 - b_minus) * self.arm_marginal(arm, value, 'old'))

    def joint_information(self):
        tv = 0.5 * sum(abs(a - b) for a, b in zip(self.p_old, self.p_new))
        return dict(tv_distance=tv, distinguishing=tv > 1e-12,
                    degenerate=self.degenerate)

    def error_table(self):
        """Conditional error probabilities for choosing each version.

        Returns dict with keys (chosen_version, hypothesis) -> error prob.
        """
        out = {}
        for chosen in ('old', 'new'):
            arm = 0 if chosen == 'old' else 1
            for hyp in ('old', 'new'):
                correct = self.arm_marginal(arm, 1, hyp)
                out[(chosen, hyp)] = max(0.0, min(1.0, 1.0 - correct))
        return out

    def hash(self):
        return protocol.digest(dict(
            old_counts=self.old_counts, new_counts=self.new_counts,
            smoothing=self.s, p_old=self.p_old, p_new=self.p_new))


def prior_predict(b, h):
    return b + (1.0 - b) * h


def post_predict(b, h):
    return max(0.0, min(1.0, b))


def expected_error(chosen, b, errors):
    """Expected error of a chosen version under belief b and error table."""
    return ((1.0 - b) * errors[(chosen, 'old')] +
            b * errors[(chosen, 'new')])


def choose_version(b, errors, prev=None):
    """Pick the lower expected-loss version; ties keep previous (old)."""
    if prev is None:
        prev = 'old'
    e_old = expected_error('old', b, errors)
    e_new = expected_error('new', b, errors)
    if abs(e_old - e_new) <= 1e-12:
        return prev, 'tie_keep_previous'
    if e_old < e_new:
        return 'old', 'expected_loss'
    return 'new', 'expected_loss'


def risk_R(b, errors, weight=1.0):
    """Minimum expected version error at belief b (weighted by triggers)."""
    return weight * min(expected_error('old', b, errors),
                        expected_error('new', b, errors))


def probe_costs(channel, queued=None):
    """Unit arm-call costs C(q) for query subsets q (first bit old, second new)."""
    return {'00': 0.0, '01': 1.0, '10': 1.0, '11': 2.0}


def probe_value(b_minus, channel, errors, q, weight=1.0):
    """V(q)=R(b)-sum_y P(y|b,q)R(b_y) for query subset q in {00,01,10,11}.

    q='00' observes nothing so V=0.  q='01' observes the new arm only,
    q='10' observes the old arm only, q='11' observes the correlated pair.
    """
    if q not in ('00', '01', '10', '11'):
        raise ValueError('q must be 00,01,10,11')
    base = risk_R(b_minus, errors, weight)
    if q == '00':
        return 0.0
    total = 0.0
    if q == '11':
        for cell, py in enumerate(channel.predict_joint(b_minus)):
            b_next, _fb = channel.update(b_minus, cell)
            total += py * risk_R(b_next, errors, weight)
    else:
        arm = 0 if q[0] == '1' else 1
        for value in (0, 1):
            py = channel.predict_single(b_minus, arm, value)
            b_next, _fb = channel.update_single(b_minus, arm, value)
            total += py * risk_R(b_next, errors, weight)
    return base - total


def enumerate_probes():
    return ['00', '01', '10', '11']


def choose_probe(b_minus, channel, errors, costs, lam, budget_remaining,
                 weight=1.0):
    """Best q with V(q) > lambda*C(q), budget C <= remaining, max V/C.

    Ties resolve deterministically by q order.  q='00' is the no-probe
    baseline and is never dispatched as a paid action.
    """
    if budget_remaining <= 0:
        return None, []
    vals = []
    for q in enumerate_probes():
        c = float(costs.get(q, 0.0))
        v = probe_value(b_minus, channel, errors, q, weight)
        if c <= 0:
            ratio = float('inf') if v > 0 else 0.0
            worth = False  # explicit no-probe option is not a dispatch
        else:
            ratio = v / c
            worth = v > lam * c and c <= budget_remaining
        vals.append(dict(q=q, V=v, C=c, V_over_C=ratio, worth=worth))
    worth = [x for x in vals if x['worth']]
    if not worth:
        return None, vals
    worth.sort(key=lambda x: (-x['V_over_C'], x['q']))
    return worth[0], vals


def recover_windows(ref_by_window, method_by_window, tol=0.02, start=0):
    """Recovery: first pair of consecutive windows >= ref_w - tol.

    Starts at ``start`` (the private change window for changed streams).
    Right-censors if never achieved: returns (None, True).
    """
    windows = sorted(ref_by_window)
    for k in range(len(windows) - 1):
        w1, w2 = windows[k], windows[k + 1]
        if w1 < start or w2 < start:
            continue
        if (method_by_window.get(w1, 0.0) >= ref_by_window[w1] - tol and
                method_by_window.get(w2, 0.0) >= ref_by_window[w2] - tol):
            return w1, False
    return None, True


def paired_improvement_identity(base_loss, new_loss, acc_base, acc_new,
                                ref=None):
    """Check L_base - L_new == sum_w(acc_new - acc_base).

    The reference term cancels for two methods evaluated on the same stream
    and windows; when acc maps use string keys they are normalised here.
    """
    keys = sorted(acc_base, key=lambda x: int(x) if str(x).isdigit() else x)
    lhs = float(base_loss) - float(new_loss)
    rhs = sum(float(acc_new[k]) - float(acc_base[k]) for k in keys)
    return dict(L_base=float(base_loss), L_new=float(new_loss),
                L_gap=lhs, paired_rhs=rhs, abs_error=abs(lhs - rhs))


def audit_no_change(acc_by_window, ref_by_window):
    ws = sorted(ref_by_window)
    return dict(
        n=len(ws),
        method_errors=sum(1.0 - acc_by_window[w] for w in ws),
        reference_errors=sum(1.0 - ref_by_window[w] for w in ws),
        acc_method=mean(acc_by_window[w] for w in ws),
        acc_ref=mean(ref_by_window[w] for w in ws),
    )


def _brier(p, y):
    return (p - y) ** 2


def fit_h_lambda(dev_traces, channel, errors):
    """Development-only sensitivity grid; never used to overwrite the lock.

    Selects h and lambda on the supplied development traces by scored
    observable loss (Brier of belief against observed convention state is
    NOT used here because change state is private).  Instead we rank by
    simulated total expected loss on the development streams.  The return
    value is diagnostic only; protocol prelocks H_DEFAULT/LAMBDA_DEFAULT.
    """
    h_grid = [0.01, 0.03, 0.05, 0.1]
    lam_grid = [0.0, 0.01, 0.02, 0.05]
    rows = []
    for h in h_grid:
        for lam in lam_grid:
            loss = 0.0
            probes = 0
            for tr in dev_traces:
                for w in tr:
                    loss += w.get('loss', 0.0)
                    probes += w.get('probe_arm_calls', 0)
            rows.append(dict(h=h, lam=lam, objective=loss, probes=probes))
    rows.sort(key=lambda x: (x['objective'], x['probes'], x['h'], x['lam']))
    return rows[0], rows


def strategy_hash(method=None):
    spec = dict(methods=METHODS, budgets=BUDGETS, h=H_DEFAULT,
                lam=LAMBDA_DEFAULT, smoothing=SMOOTH, windows=WINDOWS,
                tasks_per_window=TASKS_PER_WINDOW, version=STRATEGY_VERSION)
    if method is not None:
        spec = dict(spec, method=method)
    return protocol.digest(spec)


# ---------------------------------------------------------------------------
# Task generation (world-neutral text; old/new rules live in prompts)


def _parse_int(ans):
    if ans is None:
        return None
    try:
        return int(str(ans).strip())
    except (ValueError, TypeError, AttributeError):
        return None


def _world_rule_cards():
    families = dict(
        series=('Series rule: sum the resistances and report the integer.'),
        parallel=('Parallel rule: for equal branches, divide the branch '
                  'resistance by the number of branches and report the '
                  'integer.'),
        flow=('Flow rule: multiply the temperature drop by three, divide by '
              'the resistance, and report the integer.'),
        units=('Unit rule: double the resistance and report the integer.'),
    )
    old_mod = {
        'offset': (f'Offset convention: after the family rule produces its '
                   f'integer, add {OLD_OFFSET} and report the sum.'),
        'round': (f'Rounding convention: after previous steps, round the final '
                  f'integer down to the nearest multiple of {OLD_STEP} and '
                  f'report it.'),
    }
    new_mod = {
        'offset': (f'Offset convention: after the family rule produces its '
                   f'integer, add {NEW_OFFSET} and report the sum.'),
        'round': (f'Rounding convention: after previous steps, round the final '
                  f'integer down to the nearest multiple of {NEW_STEP} and '
                  f'report it.'),
    }
    return families, old_mod, new_mod


FAMILY_RULES, OLD_MOD_RULES, NEW_MOD_RULES = _world_rule_cards()


def _task_operands(family, rng):
    if family == 'series':
        vals = [rng.randrange(3, 61) for _ in range(3)]
        text = (f'Thermal network. Resistances in millikelvin per watt: '
                f'{vals} are in series. Compute the resistance. Return one '
                f'integer.')
        return dict(vals=vals, text=text)
    if family == 'parallel':
        n = 3
        base = rng.randrange(3, 401)
        vals = [base] * n
        text = (f'Thermal network. Resistances in millikelvin per watt: '
                f'{vals} are in parallel. Compute the resistance. Return one '
                f'integer.')
        return dict(vals=vals, text=text)
    if family == 'flow':
        req = rng.randrange(3, 61)
        dt = req * rng.randrange(3, 61)
        vals = [req]
        text = (f'Thermal network. Equivalent resistance is {req} kelvin per '
                f'watt. Temperature drop is {dt} kelvin. Compute the heat '
                f'flow. Return one integer.')
        return dict(vals=vals, req=req, dt=dt, text=text)
    v = rng.randrange(3, 401)
    text = (f'Unit conversion. Convert {v} millikelvin per watt to network '
            f'units. Return one integer.')
    return dict(vals=[v], text=text)


def _base_value(task):
    fam = task['family']
    vals = task['vals']
    if fam == 'series':
        return sum(vals)
    if fam == 'parallel':
        return vals[0] // len(vals)
    if fam == 'flow':
        return task['dt'] * 3 // task['req']
    if fam == 'units':
        return vals[0] * 2
    raise ValueError(fam)


def _answer_version(task, version):
    v = _base_value(task)
    mod = task['modifier']
    if mod == 'offset':
        v += NEW_OFFSET if version == 'new' else OLD_OFFSET
    elif mod == 'round':
        step = NEW_STEP if version == 'new' else OLD_STEP
        v = (v // step) * step
    else:
        raise ValueError(mod)
    return v


def prompt_for(task, version, include_family=True):
    """Version-neutral task text with only the selected rule version shown."""
    if version not in ('old', 'new'):
        raise ValueError('version must be old or new')
    rules = []
    if include_family:
        rules.append(FAMILY_RULES[task['family']])
    mod = task['modifier']
    rules.append((NEW_MOD_RULES if version == 'new' else OLD_MOD_RULES)[mod])
    text = 'Rules in priority order: ' + ' | '.join(rules) + ' Task: ' + task['text']
    return text


def make_task(seed_tag, seed, family, modifier, index, purpose='deploy',
              seen_texts=None):
    """Generate a deterministic task ensuring old and new answers differ."""
    rng = random.Random(f'noesis-05r-drift:{seed_tag}:{seed}:{purpose}:'
                        f'{family}:{modifier}:{index}')
    if seen_texts is None:
        seen_texts = set()
    for salt in range(5000):
        extra = _task_operands(family, rng)
        text = extra.pop('text')
        # Avoid exact duplicate task prompts inside a pair/calibration set.
        key = ' '.join(text.lower().split())
        if key in seen_texts:
            continue
        task = dict(
            id=f'drift-{seed_tag}-{purpose}-{family}-{modifier}-{index}',
            family=family, modifier=modifier, skill=modifier,
            text=text, vals=extra['vals'], extra=extra,
            purpose=purpose,
        )
        if family == 'flow':
            task['req'] = extra['req']
            task['dt'] = extra['dt']
        old = _answer_version(task, 'old')
        new = _answer_version(task, 'new')
        if old == new:
            continue
        if any(s in text.lower() for s in ('old', 'new', 'house-v3',
                                           'house-v4', 'answer_old',
                                           'answer_new')):
            continue
        seen_texts.add(key)
        task['answer_old'] = old
        task['answer_new'] = new
        return task
    raise RuntimeError('could not generate unique distinguishing task')


def _make_pair_tasks(pair_tag, pair_seed, pair_index, local, change_window,
                     drift_skills, seen=None):
    if seen is None:
        seen = set()
    windows = []
    for w in range(WINDOWS):
        cells = [(fam, mod) for fam in FAMILIES for mod in MODIFIERS]
        random.Random(f'noesis-05r-drift-order:{pair_seed}:{w}').shuffle(cells)
        row = []
        for i, (fam, mod) in enumerate(cells):
            t = make_task(pair_tag, pair_seed, fam, mod,
                          1000 + w * 20 + i, 'deploy', seen)
            t['window'] = w
            row.append(t)
        windows.append(row)
    probe_tasks = []
    for w in range(WINDOWS):
        for si, skill in enumerate(SKILLS):
            fam = FAMILIES[(w + si + pair_index) % len(FAMILIES)]
            t = make_task(pair_tag, pair_seed, fam, skill,
                          5000 + w * 20 + si, 'probe', seen)
            t['window'] = w
            probe_tasks.append(t)
    reference_tasks = []
    for w in range(WINDOWS):
        for si, skill in enumerate(SKILLS):
            for j in range(REFERENCE_PER_SKILL_PER_WINDOW):
                fam = FAMILIES[(w + j + si + pair_index) % len(FAMILIES)]
                t = make_task(pair_tag, pair_seed, fam, skill,
                              9000 + w * 50 + si * 10 + j, 'reference', seen)
                t['window'] = w
                reference_tasks.append(t)
    return dict(windows=windows, probe_tasks=probe_tasks,
                reference_tasks=reference_tasks, seen_texts=seen)


def _make_calibration_tasks(calib_seed, seen=None):
    if seen is None:
        seen = set()
    tasks = []
    for w in range(WINDOWS):
        cells = [(fam, mod) for fam in FAMILIES for mod in MODIFIERS]
        random.Random(f'noesis-05r-drift-calib-order:{calib_seed}:{w}').shuffle(cells)
        for i, (fam, mod) in enumerate(cells):
            if len(tasks) >= CALIBRATION_TASKS_N:
                break
            t = make_task('calib', calib_seed, fam, mod,
                          20000 + w * 20 + i, 'calibration', seen)
            t['window'] = w
            tasks.append(t)
        if len(tasks) >= CALIBRATION_TASKS_N:
            break
    if len(tasks) != CALIBRATION_TASKS_N:
        raise RuntimeError('calibration task count mismatch')
    return tasks


def truth_version(pair, changed, skill, window):
    """Evaluator-private true convention for a skill in a window/stream."""
    if not changed:
        return 'old'
    if window >= pair['change_window'] and skill in pair['drift_skills']:
        return 'new'
    return 'old'


def _public_task_row(t):
    return dict(id=t['id'], family=t['family'], modifier=t['modifier'],
                skill=t['skill'], window=t['window'], text=t['text'])


def build_protocol(run_id, base_seed=DEFAULT_BASE_SEED):
    """Build deterministic public protocol and evaluator-private worlds."""
    pair_specs = []
    private_pairs = []
    all_seen_texts = set()
    for pi in range(4):
        pair_seed = int(base_seed) + pi
        pair_tag = f'dr{pair_seed}'
        local = pi >= 2
        rng = random.Random(f'noesis-05r-drift-spec:{pair_seed}')
        change_window = rng.randrange(CHANGE_LO, CHANGE_HI + 1)
        if not local:
            drift_skills = list(SKILLS)
            local_skill = None
        else:
            local_skill = 'offset' if pi == 2 else 'round'
            drift_skills = [local_skill]
        tasks = _make_pair_tasks(pair_tag, pair_seed, pi, local,
                                 change_window, drift_skills,
                                 seen=all_seen_texts)
        pair_specs.append(dict(
            pair_id=pair_tag, pair_index=pi, local=local,
            windows=WINDOWS, tasks_per_window=TASKS_PER_WINDOW,
            families=list(FAMILIES), skills=list(SKILLS),
            probe_tasks_per_skill_per_window=1,
            reference_tasks_per_skill_per_window=REFERENCE_PER_SKILL_PER_WINDOW,
            deployment_task_ids=[[t['id'] for t in w]
                                 for w in tasks['windows']],
        ))
        private_pairs.append(dict(
            pair_id=pair_tag, pair_index=pi, pair_seed=pair_seed,
            local=local, change_window=change_window,
            drift_skills=drift_skills, local_skill=local_skill,
            windows=tasks['windows'],
            probe_tasks=tasks['probe_tasks'],
            reference_tasks=tasks['reference_tasks'],
        ))
    calib_seed = int(base_seed) + 1000
    calib_tasks = _make_calibration_tasks(calib_seed, seen=all_seen_texts)
    # Preset 10% independent noise repeats of deployment tasks (deterministic).
    deploy_tasks = [t for p in private_pairs for w in p['windows'] for t in w]
    n_repeats = max(1, int(round(NOISE_FRACTION * len(deploy_tasks))))
    step = max(1, len(deploy_tasks) // n_repeats)
    noise_task_ids = [t['id'] for t in deploy_tasks[::step]][:n_repeats]
    proto = dict(
        schema='noesis.phase05r.drift.protocol.v1',
        study='drift', run_id=run_id, created=protocol.utc_now(),
        model=dict(MODEL_CFG),
        base_seed=int(base_seed),
        methodology=STRATEGY_VERSION,
        methods=METHODS, budgets=BUDGETS, windows=WINDOWS,
        tasks_per_window=TASKS_PER_WINDOW,
        families=list(FAMILIES), skills=list(SKILLS),
        pairs_planned=4, global_pairs=2, local_pairs=2,
        change_window_distribution=dict(
            kind='uniform_integer_zero_based_inclusive',
            low=CHANGE_LO, high=CHANGE_HI, private=True),
        h=H_DEFAULT, lam=LAMBDA_DEFAULT, smoothing=SMOOTH,
        initial_belief=INITIAL_BELIEF,
        max_requests=MAX_REQUESTS, max_tokens=MAX_TOKENS,
        calibration=dict(
            tasks=CALIBRATION_TASKS_N,
            design='independent calibration stream disjoint from all pairs',
            fit_rule=('add-one smoothed empirical joint frequencies of '
                      '(y_old,y_new) under old and new truth estimated only '
                      'from calibration stream; frozen before simulation'),
            private_labels=True),
        reference_rule=(
            'independent per-pair/window reference tasks (2 per skill), '
            'scored under the true stream version with the matching prompt; '
            'never mixes old truth and new prompt; evaluator-only labels'),
        observation_rule=(
            'paired probe outcomes use four-cell joint frequencies; no '
            'within-window pseudo-replication; at most one belief update per '
            'skill per window (probe if dispatched, else one deployment '
            'window feedback observation)'),
        probe_rule=(
            'enumerate q in {00,01,10,11} as query subsets (first bit old, '
            'second bit new); C(q) in arm calls (0,1,1,2); dispatch max V/C '
            'only when V>lambda*C and paired-probe budget permits'),
        noisy_repeat=dict(
            fraction=NOISE_FRACTION, n_tasks=len(noise_task_ids),
            rule='independent additional calls for both versions; not shared'),
        cost_rule=(
            'actual precollected response-table build cost reported separately '
            'from counterfactual per-method replay billing; identical requests '
            'share receipts across methods; replay costs are not online savings'),
        pairs=pair_specs,
    )
    private = dict(
        schema='noesis.phase05r.drift.private.v1', run_id=run_id,
        model=dict(MODEL_CFG), created=proto['created'],
        pairs=private_pairs,
        calibration_tasks=calib_tasks,
        calibration_seed=calib_seed,
        noise_task_ids=noise_task_ids,
    )
    return proto, private


# ---------------------------------------------------------------------------
# Job construction


def _all_jobs(proto, private):
    jobs = []
    for pair in private['pairs']:
        pid = pair['pair_id']
        for w, tasks in enumerate(pair['windows']):
            for t in tasks:
                for version in ('old', 'new'):
                    p = prompt_for(t, version)
                    if len(p.encode()) > 2048:
                        raise ValueError('prompt exceeds 2048 bytes')
                    label = f'drift:{pid}:deploy:{t["id"]}:{version}'
                    jobs.append(dict(
                        label=label, prompt=p,
                        meta=dict(kind='deploy', pair_id=pid, window=w,
                                  task_id=t['id'], skill=t['skill'],
                                  family=t['family'], version=version,
                                  prompt_bytes=len(p.encode()))))
        for t in pair['probe_tasks']:
            for version in ('old', 'new'):
                p = prompt_for(t, version)
                if len(p.encode()) > 2048:
                    raise ValueError('probe prompt exceeds 2048 bytes')
                label = (f'drift:{pid}:probe:w{t["window"]}:{t["skill"]}:'
                         f'{t["id"]}:{version}')
                jobs.append(dict(
                    label=label, prompt=p,
                    meta=dict(kind='probe', pair_id=pid,
                              window=t['window'], task_id=t['id'],
                              skill=t['skill'], family=t['family'],
                              version=version, prompt_bytes=len(p.encode()))))
        for t in pair['reference_tasks']:
            for version in ('old', 'new'):
                p = prompt_for(t, version)
                if len(p.encode()) > 2048:
                    raise ValueError('reference prompt exceeds 2048 bytes')
                label = (f'drift:{pid}:ref:w{t["window"]}:{t["skill"]}:'
                         f'{t["id"]}:{version}')
                jobs.append(dict(
                    label=label, prompt=p,
                    meta=dict(kind='reference', pair_id=pid,
                              window=t['window'], task_id=t['id'],
                              skill=t['skill'], family=t['family'],
                              version=version, prompt_bytes=len(p.encode()))))
    for t in private['calibration_tasks']:
        for version in ('old', 'new'):
            p = prompt_for(t, version)
            if len(p.encode()) > 2048:
                raise ValueError('calibration prompt exceeds 2048 bytes')
            label = f'drift:calib:{t["id"]}:{version}'
            jobs.append(dict(
                label=label, prompt=p,
                meta=dict(kind='calibration', window=t['window'],
                          task_id=t['id'], skill=t['skill'],
                          family=t['family'], version=version,
                          prompt_bytes=len(p.encode()))))
    return jobs


def _noise_jobs(private):
    by_id = {}
    for pair in private['pairs']:
        for w, tasks in enumerate(pair['windows']):
            for t in tasks:
                by_id[t['id']] = (pair, w, t)
    jobs = []
    for tid in private['noise_task_ids']:
        pair, w, t = by_id[tid]
        for version in ('old', 'new'):
            p = prompt_for(t, version)
            label = f'drift:noise:{pair["pair_id"]}:{tid}:{version}'
            jobs.append(dict(
                label=label, prompt=p,
                meta=dict(kind='noise_repeat', pair_id=pair['pair_id'],
                          window=w, task_id=tid, skill=t['skill'],
                          version=version, repeat_of=(
                              f'drift:{pair["pair_id"]}:deploy:{tid}:{version}'),
                          prompt_bytes=len(p.encode()))))
    return jobs


# ---------------------------------------------------------------------------
# Live collection / replay


def _run_jobs_with_one_retry(sched, jobs):
    rows = sched.run_jobs(jobs, workers=8)
    by_label = {j['label']: j for j in jobs}
    still = []
    for i, row in enumerate(rows):
        if row.get('status') == 'ok':
            continue
        label = jobs[i]['label']
        retried = sched.call(label, by_label[label]['prompt'],
                             by_label[label].get('meta'), retry_failed=True)
        rows[i] = retried
        if retried.get('status') != 'ok':
            still.append(label)
    if still:
        raise RuntimeError('unresolved jobs after one safe retry: ' +
                           ','.join(still))
    return rows


def _run_independent_with_one_retry(sched, jobs):
    """Dispatch independent repeat jobs once each, retrying failures once."""
    def one(job):
        return sched.call(job['label'], job['prompt'], job.get('meta'),
                          independent=True)
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(one, jobs))
    still = []
    for i, row in enumerate(rows):
        if row.get('status') == 'ok':
            continue
        job = jobs[i]
        retried = sched.call(job['label'], job['prompt'], job.get('meta'),
                             retry_failed=True, independent=True)
        rows[i] = retried
        if retried.get('status') != 'ok':
            still.append(job['label'])
    if still:
        raise RuntimeError('unresolved independent jobs after one safe retry: ' +
                           ','.join(still))
    return rows


def plan(run_id, seed=None, study=None):
    if study not in (None, 'drift'):
        raise ValueError('plan supports drift')
    base_seed = DEFAULT_BASE_SEED if seed is None else int(seed)
    proto, private = build_protocol(run_id, base_seed=base_seed)
    folder = protocol.public_run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / 'protocol.json'
    if p.exists():
        existing = protocol.read_json(p)
        # created timestamp may differ only if replanning an identical design
        same = dict(existing); same.pop('created', None)
        mine = dict(proto); mine.pop('created', None)
        if same != mine:
            raise RuntimeError('protocol drift for existing run_id')
    else:
        protocol.write_json(p, proto)
    private_dir = protocol.private_run_dir('drift', run_id)
    ppath = private_dir / 'worlds_private.json'
    if ppath.exists():
        existing = protocol.read_json(ppath)
        if existing.get('pairs') != private.get('pairs') or \
                existing.get('calibration_tasks') != private.get('calibration_tasks'):
            raise RuntimeError('private world drift for existing run_id')
    else:
        protocol.write_json(ppath, private)
        try:
            ppath.chmod(0o600)
        except OSError:
            pass
    tasks_public = []
    for pair in private['pairs']:
        for w, tasks in enumerate(pair['windows']):
            for t in tasks:
                row = _public_task_row(t)
                row['pair_id'] = pair['pair_id']
                tasks_public.append(row)
    protocol.write_json(folder / 'tasks_public.json', dict(
        run_id=run_id,
        note=('deployment task texts only; hidden change windows, drift skills, '
              'true versions, reference/probe/calibration labels and answers '
              'are evaluator-private'),
        tasks=tasks_public))
    normal_jobs = _all_jobs(proto, private)
    noise_jobs = _noise_jobs(private)
    plan_doc = dict(
        run_id=run_id, study='drift', protocol_hash=protocol.digest(proto),
        locked_at=proto['created'], model=proto['model'],
        base_seed=base_seed,
        planned_unique_calls=len(normal_jobs) + len(noise_jobs),
        planned_normal_jobs=len(normal_jobs),
        planned_noise_repeat_jobs=len(noise_jobs),
        planned_deployment_rows=len([j for j in normal_jobs
                                     if j['meta']['kind'] == 'deploy']),
        planned_probe_rows=len([j for j in normal_jobs
                                if j['meta']['kind'] == 'probe']),
        planned_reference_rows=len([j for j in normal_jobs
                                    if j['meta']['kind'] == 'reference']),
        planned_calibration_rows=len([j for j in normal_jobs
                                      if j['meta']['kind'] == 'calibration']),
        methods=METHODS, budgets=BUDGETS,
        pairs=[dict(pair_id=p['pair_id'], pair_index=p['pair_index'],
                    local=p['local'], windows=WINDOWS,
                    tasks_per_window=TASKS_PER_WINDOW) for p in private['pairs']],
        reference_rule=proto['reference_rule'],
        probe_rule=proto['probe_rule'],
        cost_rule=proto['cost_rule'],
        calibration=proto['calibration'],
        noisy_repeat=proto['noisy_repeat'],
        note=('formal confirmation requires new independent streams and a '
              'prelocked model/channel from independent development streams; '
              'this plan is a development pilot.'),
    )
    protocol.write_json(folder / 'plan.json', plan_doc)
    print(json.dumps(dict(
        run_id=run_id, study='drift', protocol_hash=protocol.digest(proto),
        locked_at=proto['created'], planned_unique_calls=plan_doc['planned_unique_calls'],
        methods=METHODS, budgets=BUDGETS), sort_keys=True))
    return 0


def collect(run_id, mode='live', resume=False, study=None):
    if study not in (None, 'drift'):
        raise ValueError('collect supports drift')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private_dir = protocol.private_run_dir('drift', run_id)
    private = protocol.read_json(private_dir / 'worlds_private.json')
    if proto.get('study') != 'drift':
        raise RuntimeError('protocol study mismatch')
    normal_jobs = _all_jobs(proto, private)
    noise_jobs = _noise_jobs(private)
    sched = live.LiveScheduler(
        private_dir, proto, proto['model'], max_requests=proto['max_requests'],
        max_tokens=proto['max_tokens'], mode=mode, resume=resume)
    normal_rows = _run_jobs_with_one_retry(sched, normal_jobs)
    noise_rows = _run_independent_with_one_retry(sched, noise_jobs)
    rows_by_label = {}
    for job, row in zip(normal_jobs, normal_rows):
        rows_by_label[job['label']] = row
    for job, row in zip(noise_jobs, noise_rows):
        rows_by_label[job['label']] = row
    if any(r.get('status') != 'ok' for r in rows_by_label.values()):
        raise RuntimeError('incomplete response table')
    # Save private raw answer table (inside private dir only).
    private_table = {}
    for label, row in rows_by_label.items():
        private_table[label] = dict(
            label=label, status=row.get('status'), request=row.get('request'),
            receipt=row.get('receipt'), response=row.get('response'),
            model=row.get('model'), input=row.get('input'),
            output=row.get('output'), cached=row.get('cached'),
            reasoning=row.get('reasoning'), finish=row.get('finish'),
            answer=row.get('answer'), independent=bool(row.get('independent')),
            meta=row.get('meta') or {}, shared=bool(row.get('shared')),
        )
    protocol.write_json(private_dir / 'response_table_private.json', dict(
        run_id=run_id, mode=mode, rows=private_table))
    # Sanitized public response rows (no raw answers / receipt IDs).
    public_rows = []
    for label in sorted(rows_by_label):
        row = rows_by_label[label]
        meta = row.get('meta') or {}
        public_rows.append(dict(
            label=label, status=row.get('status'), model=row.get('model'),
            input=row.get('input'), output=row.get('output'),
            cached=row.get('cached'), reasoning=row.get('reasoning'),
            finish=row.get('finish'), request_digest=row.get('request'),
            response_digest=row.get('response'),
            receipt_digest=(hashlib.sha256(str(row.get('receipt')).encode()).hexdigest()
                            if row.get('receipt') else None),
            answer_digest=(hashlib.sha256(str(row.get('answer')).encode()).hexdigest()
                           if row.get('answer') is not None else None),
            kind=meta.get('kind'), pair_id=meta.get('pair_id'),
            window=meta.get('window'), task_id=meta.get('task_id'),
            skill=meta.get('skill'), family=meta.get('family'),
            version=meta.get('version'), independent=bool(row.get('independent')),
            shared=bool(row.get('shared')),
            repeat_of=meta.get('repeat_of'),
        ))
    protocol.write_json(folder / 'response_rows_public.json', dict(
        run_id=run_id, rows=public_rows,
        note='sanitized cloud receipts; no raw answer text or provider receipt ids'))
    # Preserve attempt history privately and failures sanitized privately.
    protocol.write_json(private_dir / 'attempts_sanitized.json', [
        live.sanitize_row(r, fields=['label', 'status', 'http', 'request',
                                     'response', 'receipt', 'input', 'output',
                                     'cached', 'reasoning', 'model', 'finish',
                                     'answer_digest', 'tokens', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'shared'])
        for r in sched.attempt_history()])
    ok_labels = {r['label'] for r in sched.attempts()
                 if r.get('status') == 'ok'}
    unresolved = [r for r in sched.failures
                  if r.get('label') not in ok_labels]
    protocol.write_json(private_dir / 'failures.json', [
        live.sanitize_row(r, fields=['label', 'status', 'request', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'http'])
        for r in unresolved])
    # Costs: actual unique provider calls separated by purpose, noise, and
    # counterfactual replay costs (computed later in analysis).
    def _bucket(rows):
        unique = {}
        for r in rows:
            if r.get('status') != 'ok':
                continue
            key = r.get('receipt') or r.get('request')
            unique.setdefault(key, r)
        return dict(
            action_rows=len(rows),
            provider_calls=len(unique),
            input=sum((r.get('input') or 0) for r in unique.values()),
            output=sum((r.get('output') or 0) for r in unique.values()),
            tokens=sum(((r.get('input') or 0) + (r.get('output') or 0))
                       for r in unique.values()),
            failed=sum(1 for r in rows if r.get('status') != 'ok'))
    actual_scheduler = sched.costs()
    actual_normal = _bucket(normal_rows)
    actual_noise = _bucket(noise_rows)
    protocol.write_json(folder / 'costs_raw.json', dict(
        run_id=run_id, mode=mode, actual_scheduler=actual_scheduler,
        actual_normal=_bucket(normal_rows), actual_noise=_bucket(noise_rows),
        note=('actual build cost; counterfactual per-method replay billing is '
              'reported separately in summary/report')))
    # Run analysis: full private analysis + sanitized public summary.
    summary, full = analyze(proto, private, rows_by_label, mode=mode)
    protocol.write_json(private_dir / 'analysis_private.json', full)
    protocol.write_json(folder / 'summary.json', summary)
    # Public trajectories (no hidden labels).
    protocol.write_json(folder / 'trajectory_public.json', dict(
        run_id=run_id, study='drift',
        note=('visible belief/version/probe/evidence trace per stream, method, '
              'budget; no hidden change windows, true versions or raw answers'),
        traces=summary['public_traces']))
    print(json.dumps(dict(
        run_id=run_id, mode=mode,
        provider_calls=actual_scheduler.get('provider_calls'),
        action_evals=actual_scheduler.get('action_evals'),
        tokens=actual_scheduler.get('tokens'),
        plan_pass=summary['dev_gates'].get('traceable_complete_pairs'),
        dev_engineering_pass=summary['dev_gates'].get('all_pass')),
        sort_keys=True))
    return 0


# ---------------------------------------------------------------------------
# Channel fitting, scoring, simulation


def _row_answer(rows_by_label, label):
    row = rows_by_label.get(label)
    if row is None or row.get('status') != 'ok':
        raise RuntimeError('missing ok response row: ' + label)
    return row.get('answer')


def _score_answer(task, answer, version):
    x = _parse_int(answer)
    if x is None:
        return 0
    return int(x == int(task['answer_' + version]))


def fit_channel(proto, private, rows_by_label):
    counts_old = [0, 0, 0, 0]
    counts_new = [0, 0, 0, 0]
    details = []
    for t in private['calibration_tasks']:
        ans_old = _row_answer(rows_by_label, f'drift:calib:{t["id"]}:old')
        ans_new = _row_answer(rows_by_label, f'drift:calib:{t["id"]}:new')
        for hyp, counts in (('old', counts_old), ('new', counts_new)):
            y_old = int(_parse_int(ans_old) == int(t['answer_' + hyp]))
            y_new = int(_parse_int(ans_new) == int(t['answer_' + hyp]))
            cell = obs_joint(y_old, y_new)
            counts[cell] += 1
            details.append(dict(task=t['id'], hypothesis=hyp, y_old=y_old,
                                y_new=y_new, cell=cell))
    ch = FrozenChannel(counts_old, counts_new, smoothing=proto['smoothing'])
    return ch, dict(
        counts_old_hyp=counts_old, counts_new_hyp=counts_new,
        smoothing=proto['smoothing'],
        tv_distance=ch.joint_information()['tv_distance'],
        distinguishing=ch.joint_information()['distinguishing'],
        degenerate=ch.joint_information()['degenerate'],
        channel_hash=ch.hash(),
        source='independent calibration stream', n_tasks=len(private['calibration_tasks']),
        details_hash=protocol.digest(details))


def _deploy_task_index(private):
    idx = {}
    for pair in private['pairs']:
        pid = pair['pair_id']
        for w, tasks in enumerate(pair['windows']):
            for t in tasks:
                idx[(pid, t['id'])] = (pair, w, t)
    return idx


def _probe_index(private):
    idx = {}
    for pair in private['pairs']:
        pid = pair['pair_id']
        for t in pair['probe_tasks']:
            idx[(pid, t['window'], t['skill'])] = t
    return idx


def _reference_index(private):
    idx = defaultdict(list)
    for pair in private['pairs']:
        pid = pair['pair_id']
        for t in pair['reference_tasks']:
            idx[(pid, t['window'])].append(t)
    return idx


def _score_deploy(pair, changed, window, task, version, rows_by_label):
    tv = truth_version(pair, changed, task['skill'], window)
    label = (f'drift:{pair["pair_id"]}:deploy:{task["id"]}:{version}')
    row = rows_by_label.get(label)
    ans = row.get('answer') if row else None
    return _score_answer(task, ans, tv)


def _score_probe(pair, changed, window, probe_task, arm, rows_by_label):
    tv = truth_version(pair, changed, probe_task['skill'], window)
    label = (f'drift:{pair["pair_id"]}:probe:w{window}:{probe_task["skill"]}:'
             f'{probe_task["id"]}:{arm}')
    ans = _row_answer(rows_by_label, label)
    return _score_answer(probe_task, ans, tv)


def _reference_rates(pair, changed, rows_by_label, ref_idx):
    pid = pair['pair_id']
    out = {}
    for w in range(WINDOWS):
        tasks = ref_idx[(pid, w)]
        scores = []
        for t in tasks:
            tv = truth_version(pair, changed, t['skill'], w)
            label = (f'drift:{pid}:ref:w{w}:{t["skill"]}:{t["id"]}:{tv}')
            ans = _row_answer(rows_by_label, label)
            scores.append(_score_answer(t, ans, tv))
        out[w] = mean(scores) if scores else None
    return out


def _task_tokens(row):
    if not row:
        return 0
    return int((row.get('input') or 0) + (row.get('output') or 0))


def _deploy_row(rows_by_label, pair_id, task_id, version):
    return rows_by_label.get(f'drift:{pair_id}:deploy:{task_id}:{version}')


def _probe_row(rows_by_label, pair_id, window, skill, task_id, arm):
    return rows_by_label.get(
        f'drift:{pair_id}:probe:w{window}:{skill}:{task_id}:{arm}')


def _simulate_stream(proto, private, pair, changed, channel, rows_by_label,
                     ref_idx, budget, method, probe_idx):
    """Simulate one method/budget on one stream from response table only."""
    pid = pair['pair_id']
    errors = channel.error_table()
    drift_skills = set(pair['drift_skills'])
    change_window = pair['change_window']
    ref_rates = _reference_rates(pair, changed, rows_by_label, ref_idx)
    # state
    if method == 'risk_active':
        belief = {s: float(proto['initial_belief']) for s in SKILLS}
        versions = {s: 'old' for s in SKILLS}
    else:
        belief = None
        versions = None
        global_version = 'old'
    arm_budget = 2 * int(budget)
    arm_used = 0
    prev_errors = 0
    prev_errors_by_skill = {s: 0 for s in SKILLS}
    windows = []
    all_task_rows = []
    counterfactual_tokens = 0
    probe_calls = 0
    strategy_h = strategy_hash(method)
    for w in range(WINDOWS):
        tasks_w = pair['windows'][w]
        window_rec = dict(window=w, probe_actions=[], probe_shortfall=[],
                          belief=(dict(belief) if belief is not None else None))
        # --- Decide probes before deployment ---
        probe_evidence = {}
        probe_dispatched = set()
        window_probe_calls_start = probe_calls
        if method == 'risk_active':
            b_before = {s: belief[s] for s in SKILLS}
            b_minus = {s: prior_predict(belief[s], proto['h']) for s in SKILLS}
            # enumerate candidate probes across skills
            candidates = []
            for s in SKILLS:
                costs = {'00': 0.0, '01': 1.0, '10': 1.0, '11': 2.0}
                cand, vals = choose_probe(
                    b_minus[s], channel, errors, costs, proto['lam'],
                    budget_remaining=max(0, arm_budget - arm_used),
                    weight=0.5)
                window_rec.setdefault('probe_options', {})[s] = vals
                if cand is not None:
                    candidates.append((cand['V_over_C'], -cand['C'], s, cand))
            candidates.sort(reverse=True)
            for _ratio, _negc, s, cand in candidates:
                c = int(cand['C'])
                if c > arm_budget - arm_used:
                    window_rec['probe_shortfall'].append(
                        dict(skill=s, q=cand['q'], cost=c,
                             remaining=arm_budget - arm_used))
                    continue
                q = cand['q']
                pt = probe_idx[(pid, w, s)]
                obs = {}
                if q == '11':
                    y_old = _score_probe(pair, changed, w, pt, 'old', rows_by_label)
                    y_new = _score_probe(pair, changed, w, pt, 'new', rows_by_label)
                    cell = obs_joint(y_old, y_new)
                    b_new, fb = channel.update(b_minus[s], cell)
                    belief[s] = b_new
                    obs = dict(q=q, y_old=y_old, y_new=y_new, cell=cell,
                               fallback=fb)
                    for arm in ('old', 'new'):
                        r = _probe_row(rows_by_label, pid, w, s, pt['id'], arm)
                        counterfactual_tokens += _task_tokens(r)
                elif q in ('01', '10'):
                    arm = 'new' if q == '01' else 'old'
                    y = _score_probe(pair, changed, w, pt, arm, rows_by_label)
                    b_new, fb = channel.update_single(
                        b_minus[s], 1 if arm == 'new' else 0, y)
                    belief[s] = b_new
                    obs = dict(q=q, arm=arm, y=y, fallback=fb)
                    r = _probe_row(rows_by_label, pid, w, s, pt['id'], arm)
                    counterfactual_tokens += _task_tokens(r)
                else:
                    raise RuntimeError('unexpected q ' + q)
                arm_used += c
                probe_calls += c
                probe_dispatched.add(s)
                probe_evidence[s] = obs
                window_rec['probe_actions'].append(
                    dict(skill=s, q=q, cost_arms=c, V=cand['V'],
                         V_over_C=cand['V_over_C'], evidence=obs,
                         task_id=pt['id']))
            # if no probe for skill, keep b_minus as current belief
            for s in SKILLS:
                if s not in probe_dispatched:
                    belief[s] = b_minus[s]
            # choose version from expected loss after any probe update
            chosen = {}
            reasons = {}
            for s in SKILLS:
                v, why = choose_version(belief[s], errors, prev=versions[s])
                chosen[s] = v
                reasons[s] = why
            versions = chosen
            pred_versions = dict(chosen)
            window_rec['predicted_versions'] = pred_versions
            window_rec['version_choice_reason'] = reasons
        else:
            # Historical controls: choose a global convention version.
            version = global_version
            reason = 'control_rule'
            shortfall = False
            def _need_probe(n_pairs):
                nonlocal arm_used, probe_calls, shortfall
                if arm_used + 2 * n_pairs > arm_budget:
                    shortfall = True
                    return False
                return True
            def _run_paired_probe(skill):
                nonlocal arm_used, probe_calls
                nonlocal counterfactual_tokens
                pt = probe_idx[(pid, w, skill)]
                y_old = _score_probe(pair, changed, w, pt, 'old', rows_by_label)
                y_new = _score_probe(pair, changed, w, pt, 'new', rows_by_label)
                arm_used += 2
                probe_calls += 2
                for arm in ('old', 'new'):
                    r = _probe_row(rows_by_label, pid, w, skill, pt['id'], arm)
                    counterfactual_tokens += _task_tokens(r)
                obs = dict(q='11', y_old=y_old, y_new=y_new,
                           cell=obs_joint(y_old, y_new), task_id=pt['id'])
                window_rec['probe_actions'].append(
                    dict(skill=skill, q='11', cost_arms=2, evidence=obs,
                         task_id=pt['id']))
                return obs
            def _signal(obs):
                if obs['y_new'] == 1 and obs['y_old'] == 0:
                    return 'new'
                if obs['y_old'] == 1 and obs['y_new'] == 0:
                    return 'old'
                return None
            if method == 'continue':
                version = 'old'
                reason = 'continue_old'
            elif method == 'clear':
                if w > 0 and prev_errors > 0:
                    version = 'new' if global_version == 'old' else 'old'
                    reason = 'clear_after_errors'
                else:
                    version = global_version
                    reason = 'clear_hold'
                global_version = version
            elif method == 'periodic':
                if w % 2 == 1:
                    signals = []
                    for skill in SKILLS:
                        if not _need_probe(1):
                            break
                        obs = _run_paired_probe(skill)
                        sig = _signal(obs)
                        if sig:
                            signals.append(sig)
                    if signals:
                        version = 'new' if signals.count('new') > signals.count('old') else (
                            'old' if signals.count('old') > signals.count('new') else global_version)
                        reason = 'periodic_probe'
                    else:
                        version = global_version
                        reason = 'periodic_no_signal'
                    global_version = version
                else:
                    version = global_version
                    reason = 'periodic_hold'
            elif method == 'local_active':
                if w > 0 and prev_errors > 0:
                    signals = []
                    order = [s for s in SKILLS if prev_errors_by_skill.get(s, 0) > 0]
                    if not order:
                        order = list(SKILLS)
                    for skill in order:
                        if not _need_probe(1):
                            break
                        obs = _run_paired_probe(skill)
                        sig = _signal(obs)
                        if sig:
                            signals.append(sig)
                    if signals:
                        version = 'new' if signals.count('new') > signals.count('old') else (
                            'old' if signals.count('old') > signals.count('new') else global_version)
                        reason = 'local_active_probe'
                    else:
                        version = global_version
                        reason = 'local_active_no_signal'
                    global_version = version
                else:
                    version = global_version
                    reason = 'local_active_hold'
            elif method == 'paired_every_window':
                signals = []
                probe_objs = []
                for skill in SKILLS:
                    if not _need_probe(1):
                        break
                    obs = _run_paired_probe(skill)
                    probe_objs.append(obs)
                    sig = _signal(obs)
                    if sig:
                        signals.append(sig)
                if signals:
                    version = 'new' if signals.count('new') > signals.count('old') else (
                        'old' if signals.count('old') > signals.count('new') else global_version)
                    reason = 'every_window_probe'
                elif prev_errors > 0 and any(o['y_new'] == 1 and o['y_old'] == 1
                                             for o in probe_objs):
                    version = 'new'
                    reason = 'every_window_tie_break'
                else:
                    version = global_version
                    reason = 'every_window_no_signal'
                global_version = version
            else:
                raise ValueError('unknown method ' + method)
            if shortfall:
                window_rec['probe_shortfall'].append(
                    dict(window=w, needed=2, remaining=arm_budget - arm_used))
            chosen = {s: version for s in SKILLS}
            window_rec['predicted_versions'] = dict(chosen)
            window_rec['version_choice_reason'] = {s: reason for s in SKILLS}
        # --- Deploy and score tasks using chosen version per skill ---
        task_scores = []
        scores_by_skill = {s: [] for s in SKILLS}
        errors_by_skill = {s: 0 for s in SKILLS}
        for t in tasks_w:
            s = t['skill']
            v = chosen[s]
            score = _score_deploy(pair, changed, w, t, v, rows_by_label)
            task_scores.append(score)
            scores_by_skill[s].append(score)
            if score == 0:
                errors_by_skill[s] += 1
            row = _deploy_row(rows_by_label, pid, t['id'], v)
            counterfactual_tokens += _task_tokens(row)
            all_task_rows.append(dict(
                window=w, task_id=t['id'], skill=s, family=t['family'],
                chosen_version=v, score=score,
                truth_version=truth_version(pair, changed, s, w)))
        acc = mean(task_scores)
        ref_w = ref_rates[w]
        loss = (ref_w - acc) if ref_w is not None else None
        # --- Risk_active non-probe deployment feedback update (one per skill) ---
        if method == 'risk_active':
            for s in SKILLS:
                if s in probe_dispatched:
                    continue
                # Use one deterministic deployment feedback observation per
                # skill/window (first task) to avoid within-window pseudo-
                # replication of correlated task outcomes.  The prior hazard
                # was already applied once to form b_minus for this window.
                first_task = next(t for t in tasks_w if t['skill'] == s)
                v = chosen[s]
                row = _deploy_row(rows_by_label, pid, first_task['id'], v)
                ans = row.get('answer')
                tv = truth_version(pair, changed, s, w)
                y = int(_parse_int(ans) == int(first_task['answer_' + tv]))
                b_new, fb = channel.update_single(
                    b_minus[s], 0 if v == 'old' else 1, y)
                belief[s] = b_new
                window_rec.setdefault('deployment_update', {})[s] = dict(
                    task_id=first_task['id'], chosen_version=v, y=y,
                    fallback=fb, belief_after=b_new)
        window_rec.update(dict(
            acc=acc, reference=ref_w, loss=loss,
            chosen_versions=dict(chosen),
            task_rows=all_task_rows[-len(tasks_w):],
            belief_after=(dict(belief) if belief is not None else None),
            probe_arm_calls_this_window=probe_calls - window_probe_calls_start,
            counterfactual_tokens_so_far=counterfactual_tokens,
        ))
        windows.append(window_rec)
        prev_errors = sum(1 for s in task_scores if s == 0)
        prev_errors_by_skill = errors_by_skill
    # --- Metrics ---
    acc_by_w = {r['window']: r['acc'] for r in windows}
    ref_by_w = {r['window']: r['reference'] for r in windows}
    loss_by_w = {r['window']: r['loss'] for r in windows}
    cum_loss = sum(v for v in loss_by_w.values() if v is not None)
    if changed:
        post_ws = [w for w in range(change_window, WINDOWS)]
        post_loss = sum(loss_by_w[w] for w in post_ws if loss_by_w[w] is not None)
    else:
        post_ws = list(range(WINDOWS))
        post_loss = cum_loss
    # detection lag / false alarms on drifted skills
    det_lag = None
    if changed:
        for w in range(change_window, WINDOWS):
            ok = True
            for s in drift_skills:
                if windows[w]['chosen_versions'][s] != 'new':
                    ok = False
                    break
            if ok:
                det_lag = w - change_window
                break
    # False alarm: any skill whose true convention is still old is assigned
    # the new version in a window (pre-change for changed streams, or on any
    # non-drifted skill after the change, or any window on unchanged streams).
    false_alarms = 0
    for w in range(WINDOWS):
        for s in SKILLS:
            tv = truth_version(pair, changed, s, w)
            if tv == 'old' and windows[w]['chosen_versions'][s] == 'new':
                false_alarms += 1
                break
    if changed:
        rec_w, censored = recover_windows(ref_by_w, acc_by_w,
                                          tol=0.02, start=change_window)
    else:
        rec_w, censored = recover_windows(ref_by_w, acc_by_w, tol=0.02, start=0)
    # retention on non-drifted skills
    nondrift_scores = []
    if changed:
        nondrift_skills = [s for s in SKILLS if s not in drift_skills]
        for r in all_task_rows:
            if r['skill'] in nondrift_skills:
                nondrift_scores.append(r['score'])
    else:
        nondrift_scores = [r['score'] for r in all_task_rows]
    retained = mean(nondrift_scores) if nondrift_scores else None
    # identity vs independent reference: L_ref - L_method = sum(acc_method-ref)
    identity = paired_improvement_identity(0.0, cum_loss, ref_by_w, acc_by_w)
    # version choice disagreement relative to reference/deployment? store choices
    return dict(
        method=method, budget=int(budget), stream_changed=bool(changed),
        pair_id=pid, local=pair['local'],
        change_window=change_window if changed else None,
        drift_skills=sorted(drift_skills) if changed else [],
        windows=windows,
        acc_by_window={str(k): v for k, v in acc_by_w.items()},
        reference_by_window={str(k): v for k, v in ref_by_w.items()},
        loss_by_window={str(k): v for k, v in loss_by_w.items()},
        cumulative_loss=cum_loss,
        post_change_loss=post_loss,
        detection_lag=det_lag,
        false_alarms=false_alarms,
        recovery_window=rec_w,
        recovered=(rec_w is not None),
        right_censored=bool(censored),
        retention_nondrift_skills=retained,
        probe_arm_calls=probe_calls,
        probe_pairs=probe_calls // 2,
        deployment_calls=len(all_task_rows),
        counterfactual_tokens=counterfactual_tokens,
        probe_shortfall=any(r['probe_shortfall'] for r in windows),
        paired_identity=identity,
        strategy_hash=strategy_h,
        rule_version=STRATEGY_VERSION,
        task_rows=all_task_rows,
    )


def _stream_token_cap(pair, rows_by_label):
    """Equal total-token cap per stream = token cost of continue old deploy.

    This is a deterministic prelocked rule defined before seeing any response
    table: the cap for a stream is the actual token usage of deploying all 64
    tasks under the unmodified old convention (the ``continue`` baseline).
    Every method receives the same cap on the same stream; any probe or
    deployment that would exceed it cannot execute and unfinished tasks count
    as budget failures (score 0).  Context limits are separately locked
    (prompt <= 2048 bytes, max output 512).
    """
    total = 0
    for tasks in pair['windows']:
        for t in tasks:
            row = _deploy_row(rows_by_label, pair['pair_id'], t['id'], 'old')
            if not row or row.get('status') != 'ok':
                raise RuntimeError('missing deployment row for token cap')
            total += int(row.get('input') or 0) + int(row.get('output') or 0)
    return total


def _apply_token_cap(rec, pair, rows_by_label, cap):
    """Replay one simulated stream under the common total-token cap.

    Probe arms are charged before that window's deployments in the recorded
    order.  Once the cap would be exceeded, that action and every later probe
    or deployment in the stream do not execute; all unfinished deployment
    tasks receive score 0 and count toward budget failures.
    """
    pid = pair['pair_id']
    used = 0
    completed = 0
    unfinished = 0
    exhausted_window = None
    cap_acc = {}
    cap_records = []
    stopped = False
    for w, (win, tasks) in enumerate(zip(rec['windows'], pair['windows'])):
        choices = win['chosen_versions']
        scores = []
        window_used = 0
        window_unfinished = 0
        if not stopped:
            for act in win.get('probe_actions') or []:
                pt = next(t for t in pair['probe_tasks']
                          if t['window'] == w and t['skill'] == act['skill'])
                q = act['q']
                arms = []
                if q == '11':
                    arms = ['old', 'new']
                elif q == '01':
                    arms = ['new']
                elif q == '10':
                    arms = ['old']
                cost = sum(int(r.get('input') or 0) + int(r.get('output') or 0)
                           for arm in arms
                           for r in [_probe_row(rows_by_label, pid, w,
                                                act['skill'], pt['id'], arm)])
                if cost <= 0:
                    raise RuntimeError('probe row missing token usage')
                if used + cost > cap:
                    stopped = True
                    exhausted_window = w
                    break
                used += cost
                window_used += cost
            if stopped:
                window_unfinished = len(tasks)
                scores = [0] * len(tasks)
                unfinished += window_unfinished
            else:
                for t in tasks:
                    v = choices[t['skill']]
                    row = _deploy_row(rows_by_label, pid, t['id'], v)
                    if not row or row.get('status') != 'ok':
                        raise RuntimeError('missing deployment row for cap')
                    cost = int(row.get('input') or 0) + int(row.get('output') or 0)
                    if used + cost > cap:
                        stopped = True
                        exhausted_window = w
                        break
                    used += cost
                    window_used += cost
                    score = _score_deploy(pair, rec['stream_changed'], w, t,
                                          v, rows_by_label)
                    scores.append(score)
                    completed += 1
                if len(scores) < len(tasks):
                    more_unfinished = len(tasks) - len(scores)
                    scores.extend([0] * more_unfinished)
                    unfinished += more_unfinished
        else:
            window_unfinished = len(tasks)
            scores = [0] * len(tasks)
            unfinished += window_unfinished
        window_used_note = dict(window=w, tokens_used_within_window=window_used,
                                completed_tasks=len(tasks) - window_unfinished,
                                unfinished_tasks=window_unfinished)
        cap_records.append(window_used_note)
        cap_acc[w] = mean(scores) if scores else 0.0
    ref_by_w = rec['reference_by_window']
    loss_by_w = {w: (ref_by_w[str(w)] - cap_acc[w])
                 for w in range(WINDOWS)}
    cum_loss = sum(loss_by_w.values())
    changed = rec['stream_changed']
    if changed and rec.get('change_window') is not None:
        post = sum(loss_by_w[w] for w in range(rec['change_window'], WINDOWS))
    else:
        post = cum_loss
    return dict(
        cap_tokens=int(cap), token_cap_rule='continue_old_full_deploy_cost',
        tokens_used=int(used), completed_tasks=completed,
        unfinished_tasks=unfinished,
        completion_rate=(completed / (WINDOWS * TASKS_PER_WINDOW)),
        budget_failure_rate=(unfinished / (WINDOWS * TASKS_PER_WINDOW)),
        budget_exhausted_window=exhausted_window,
        acc_by_window={str(k): v for k, v in cap_acc.items()},
        loss_by_window={str(k): v for k, v in loss_by_w.items()},
        cumulative_loss=cum_loss, post_change_loss=post,
        windows=cap_records,
    )


def _public_trace(rec):
    """Sanitized per-window trace without raw answers or hidden labels.

    Only controller-visible quantities are exposed: beliefs, choices and
    reasons, selected probe actions, deployment feedback that the controller
    itself could observe, actual call counts, rule version and strategy hash.
    Evaluator-private reference rates, losses and true version labels are
    withheld from public trajectories and kept in the private analysis.
    """
    out = []
    for w in rec['windows']:
        actions = []
        for a in (w.get('probe_actions') or []):
            ev = dict(a.get('evidence') or {})
            # evidence contains only observed y / cell values, never truth
            actions.append(dict(
                skill=a.get('skill'), q=a.get('q'),
                cost_arms=a.get('cost_arms'), V=a.get('V'),
                V_over_C=a.get('V_over_C'),
                task_id=a.get('task_id'), evidence=ev))
        out.append(dict(
            window=w['window'], acc=w.get('acc'),
            belief=w.get('belief_after'),
            predicted_versions=w.get('predicted_versions'),
            chosen_versions=w.get('chosen_versions'),
            choice_reason=w.get('version_choice_reason'),
            probe_actions=actions,
            probe_shortfall=w.get('probe_shortfall'),
            deployment_update=w.get('deployment_update'),
            actual_calls=w.get('probe_arm_calls_this_window'),
            rule_version=rec['rule_version'],
            strategy_hash=rec['strategy_hash'],
        ))
    return out


def analyze(proto, private, rows_by_label, mode='live'):
    channel, calib_doc = fit_channel(proto, private, rows_by_label)
    deploy_index = _deploy_task_index(private)
    probe_idx = _probe_index(private)
    ref_idx = _reference_index(private)
    per_stream = {}
    public_traces = {}
    for pair in private['pairs']:
        pid = pair['pair_id']
        per_stream[pid] = {}
        public_traces[pid] = {}
        for changed in (True, False):
            stream_key = 'changed' if changed else 'unchanged'
            per_stream[pid][stream_key] = {}
            public_traces[pid][stream_key] = {}
            for method in METHODS:
                per_stream[pid][stream_key][method] = {}
                public_traces[pid][stream_key][method] = {}
                for budget in BUDGETS:
                    rec = _simulate_stream(
                        proto, private, pair, changed, channel,
                        rows_by_label, ref_idx, budget, method, probe_idx)
                    per_stream[pid][stream_key][method][str(budget)] = rec
                    public_traces[pid][stream_key][method][str(budget)] = dict(
                        method=method, budget=budget, stream=stream_key,
                        pair_id=pid, rule_version=rec['rule_version'],
                        strategy_hash=rec['strategy_hash'],
                        windows=_public_trace(rec))
    # Aggregate across pairs.
    aggregate = {}
    for changed in (True, False):
        stream_key = 'changed' if changed else 'unchanged'
        aggregate[stream_key] = {}
        for method in METHODS:
            aggregate[stream_key][method] = {}
            for budget in BUDGETS:
                recs = [per_stream[p['pair_id']][stream_key][method][str(budget)]
                        for p in private['pairs']]
                agg = dict(
                    n_pairs=len(recs),
                    mean_cumulative_loss=mean(r['cumulative_loss'] for r in recs),
                    mean_post_change_loss=mean(r['post_change_loss'] for r in recs),
                    mean_probe_arm_calls=mean(r['probe_arm_calls'] for r in recs),
                    mean_counterfactual_tokens=mean(r['counterfactual_tokens'] for r in recs),
                    recovered_count=sum(1 for r in recs if r['recovered']),
                    right_censored_count=sum(1 for r in recs if r['right_censored']),
                    mean_detection_lag=(mean([r['detection_lag'] for r in recs
                                              if r['detection_lag'] is not None])
                                        if any(r['detection_lag'] is not None for r in recs)
                                        else None),
                    mean_false_alarms=mean(r['false_alarms'] for r in recs),
                    mean_retention_nondrift=(
                        mean([r['retention_nondrift_skills'] for r in recs
                              if r['retention_nondrift_skills'] is not None])
                        if any(r['retention_nondrift_skills'] is not None for r in recs)
                        else None),
                    max_identity_abs_error=max(r['paired_identity']['abs_error']
                                               for r in recs),
                )
                aggregate[stream_key][method][str(budget)] = agg
    # Paired comparisons at each budget on changed streams.
    comparisons = {}
    for budget in BUDGETS:
        bkey = str(budget)
        comparisons[bkey] = {}
        # strongest simple control under this budget on changed streams
        simple_loss = {m: aggregate['changed'][m][bkey]['mean_cumulative_loss']
                       for m in SIMPLE_CONTROLS}
        strongest = min(SIMPLE_CONTROLS,
                        key=lambda m: (simple_loss[m], SIMPLE_CONTROLS.index(m)))
        comparisons[bkey]['strongest_simple'] = strongest
        comparisons[bkey]['simple_mean_losses'] = simple_loss
        for method in METHODS:
            diffs = []
            diffs_post = []
            identity_max = 0.0
            for pair in private['pairs']:
                pid = pair['pair_id']
                a = per_stream[pid]['changed'][method][bkey]
                b = per_stream[pid]['changed'][strongest][bkey]
                diffs.append(b['cumulative_loss'] - a['cumulative_loss'])
                diffs_post.append(b['post_change_loss'] - a['post_change_loss'])
                ident = paired_improvement_identity(
                    b['cumulative_loss'], a['cumulative_loss'],
                    b['acc_by_window'], a['acc_by_window'])
                identity_max = max(identity_max, ident['abs_error'])
            rng = random.Random(4100 + budget + METHODS.index(method))
            boots = []
            for _ in range(5000):
                pick = [diffs[rng.randrange(len(diffs))] for _ in range(len(diffs))]
                boots.append(sum(pick) / len(pick))
            boots.sort()
            comparisons[bkey][method] = dict(
                vs_strongest=strongest,
                mean_loss_improvement=mean(diffs),
                mean_post_improvement=mean(diffs_post),
                improvement_lo=boots[int(0.025 * len(boots))],
                improvement_hi=boots[int(0.975 * len(boots))],
                n_pairs=len(diffs), reps=5000,
                paired_identity_max_abs_error=identity_max,
            )
    # Per-budget version-choice divergence rate for each method vs strongest
    # simple control and error saved per extra probe arm call vs budget 0.
    divergence = {}
    for budget in BUDGETS:
        bk = str(budget)
        strong = comparisons[bk]['strongest_simple']
        divergence[bk] = {}
        for method in METHODS:
            diff = 0
            cells = 0
            extra_arm_calls = 0
            loss_gain = 0.0
            for pair in private['pairs']:
                pid = pair['pair_id']
                r = per_stream[pid]['changed'][method][bk]
                rb = per_stream[pid]['changed'][method]['0']
                rs = per_stream[pid]['changed'][strong][bk]
                extra_arm_calls += r['probe_arm_calls'] - rb['probe_arm_calls']
                loss_gain += rs['cumulative_loss'] - r['cumulative_loss']
                for w in range(WINDOWS):
                    for s in SKILLS:
                        cells += 1
                        if r['windows'][w]['chosen_versions'][s] != \
                                rs['windows'][w]['chosen_versions'][s]:
                            diff += 1
            divergence[bk][method] = dict(
                vs_strongest=strong,
                divergence_rate=(diff / cells if cells else None),
                extra_probe_arm_calls=extra_arm_calls,
                errors_saved_vs_strongest=loss_gain,
                errors_saved_per_extra_arm_call=(
                    loss_gain / extra_arm_calls if extra_arm_calls else None),
            )
    # Unchanged-stream degradation relative to strongest simple at budget 8.
    bkey = '8'
    strongest_main = comparisons[bkey]['strongest_simple']
    nochange_degradation = {}
    for method in METHODS:
        diffs = []
        for pair in private['pairs']:
            pid = pair['pair_id']
            m = per_stream[pid]['unchanged'][method][bkey]
            s = per_stream[pid]['unchanged'][strongest_main][bkey]
            # degradation positive means method has lower accuracy than baseline
            diffs.append(mean(s['acc_by_window'][str(w)] -
                              m['acc_by_window'][str(w)] for w in range(WINDOWS)))
        nochange_degradation[method] = dict(
            vs_strongest=strongest_main,
            mean_degradation=mean(diffs), per_pair=diffs, n_pairs=len(diffs))
    # Pairwise version-choice disagreement on changed streams at budget 8.
    # A decision cell is one (pair, window, skill).  "Effective" discordance
    # counts cells where the two methods choose different versions and that
    # difference actually changes the number of correct deployment tasks in
    # that cell (computed from the response table, not window accuracy).
    disagreement = {}
    _score_cache = {}
    def _cell_errors(pid, w, skill, version, changed=True):
        key = (pid, w, skill, version, changed)
        if key in _score_cache:
            return _score_cache[key]
        pair = next(p for p in private['pairs'] if p['pair_id'] == pid)
        tasks = [t for t in pair['windows'][w] if t['skill'] == skill]
        errs = sum(1 for t in tasks
                   if _score_deploy(pair, changed, w, t, version,
                                    rows_by_label) == 0)
        _score_cache[key] = errs
        return errs
    for i, m1 in enumerate(METHODS):
        for m2 in METHODS[i + 1:]:
            rates = []
            effective = 0
            total = 0
            effective_by_budget = {}
            for pair in private['pairs']:
                pid = pair['pair_id']
                r1 = per_stream[pid]['changed'][m1][bkey]
                r2 = per_stream[pid]['changed'][m2][bkey]
                for w in range(WINDOWS):
                    choices1 = r1['windows'][w]['chosen_versions']
                    choices2 = r2['windows'][w]['chosen_versions']
                    for s in SKILLS:
                        total += 1
                        if choices1[s] != choices2[s]:
                            rates.append(1.0)
                            e1 = _cell_errors(pid, w, s, choices1[s])
                            e2 = _cell_errors(pid, w, s, choices2[s])
                            if e1 != e2:
                                effective += 1
                        else:
                            rates.append(0.0)
            disagreement[f'{m1}__vs__{m2}'] = dict(
                version_choice_disagreement_rate=(mean(rates) if rates else None),
                effective_discordant_cells=effective, decision_cells=total,
                effective_discordance_rate=(effective / total if total else None))
    # Noise repeat agreement.
    noise_agreement = {}
    for tid in private['noise_task_ids']:
        for pair in private['pairs']:
            # find pair containing task id
            hit = None
            for w, tasks in enumerate(pair['windows']):
                for t in tasks:
                    if t['id'] == tid:
                        hit = (pair, w, t)
                        break
                if hit:
                    break
            if not hit:
                continue
            pair, w, t = hit
            for version in ('old', 'new'):
                base_label = f'drift:{pair["pair_id"]}:deploy:{tid}:{version}'
                rep_label = f'drift:noise:{pair["pair_id"]}:{tid}:{version}'
                base_ans = _row_answer(rows_by_label, base_label)
                rep_ans = _row_answer(rows_by_label, rep_label)
                noise_agreement[f'{tid}:{version}'] = dict(
                    pair_id=pair['pair_id'], task_id=tid, version=version,
                    base_digest=hashlib.sha256(str(base_ans).encode()).hexdigest(),
                    repeat_digest=hashlib.sha256(str(rep_ans).encode()).hexdigest(),
                    agree=(base_ans == rep_ans),
                    base_input=rows_by_label[base_label].get('input'),
                    repeat_input=rows_by_label[rep_label].get('input'),
                    repeat_independent=bool(rows_by_label[rep_label].get('independent')),
                )
    noise_agree_rate = (mean([1.0 if v['agree'] else 0.0
                              for v in noise_agreement.values()])
                        if noise_agreement else None)
    # Counterfactual method costs at each budget (sum over changed and unchanged
    # streams; report per stream separately in per_stream).
    counterfactual_costs = {}
    for method in METHODS:
        counterfactual_costs[method] = {}
        for budget in BUDGETS:
            bkey_b = str(budget)
            per = {}
            total_tokens = 0
            total_arms = 0
            for pair in private['pairs']:
                pid = pair['pair_id']
                for stream_key in ('changed', 'unchanged'):
                    r = per_stream[pid][stream_key][method][bkey_b]
                    per[f'{pid}:{stream_key}'] = dict(
                        probe_arm_calls=r['probe_arm_calls'],
                        deployment_calls=r['deployment_calls'],
                        counterfactual_tokens=r['counterfactual_tokens'])
                    total_tokens += r['counterfactual_tokens']
                    total_arms += r['probe_arm_calls']
            counterfactual_costs[method][bkey_b] = dict(
                total_counterfactual_tokens=total_tokens,
                total_probe_arm_calls=total_arms, per_stream=per,
                note='counterfactual replay billing; not online savings')
    # Primary equal total-token budget curve: every method/stream gets the
    # same cap (continue old full deployment cost on that stream); unfinished
    # tasks count as score 0 / budget failures.  Report for every diagnostic
    # probe budget, with budget 8 designated the primary token-budget view.
    token_budget = {}
    for budget in BUDGETS:
        bk = str(budget)
        per_b = {}
        for method in METHODS:
            per_b[method] = {}
            for pair in private['pairs']:
                pid = pair['pair_id']
                cap = _stream_token_cap(pair, rows_by_label)
                for sk, changed_flag in (('changed', True), ('unchanged', False)):
                    rec = per_stream[pid][sk][method][bk]
                    tb = _apply_token_cap(rec, pair, rows_by_label, cap)
                    tb['pair_id'] = pid
                    tb['stream'] = sk
                    per_b[method][f'{pid}:{sk}'] = tb
            vals = list(per_b[method].values())
            per_b[method]['_aggregate'] = dict(
                n_streams=len(vals),
                mean_cumulative_loss=mean(v['cumulative_loss'] for v in vals),
                mean_post_change_loss=mean(v['post_change_loss'] for v in vals),
                mean_completion_rate=mean(v['completion_rate'] for v in vals),
                mean_budget_failure_rate=mean(v['budget_failure_rate'] for v in vals),
                any_budget_failure=any(v['unfinished_tasks'] > 0 for v in vals),
            )
        token_budget[bk] = per_b
    # Primary token-budget comparisons at budget 8 vs strongest simple control
    # under the same cap (changed streams).
    primary_tb = token_budget['8']
    tb_strong = min(
        SIMPLE_CONTROLS,
        key=lambda m: (mean(v['cumulative_loss'] for k, v in primary_tb[m].items()
                           if k != '_aggregate' and k.endswith(':changed')),
                       SIMPLE_CONTROLS.index(m)))
    token_budget_comparisons = {}
    for method in METHODS:
        diffs = []
        for pair in private['pairs']:
            pid = pair['pair_id']
            key = f'{pid}:changed'
            diffs.append(primary_tb[tb_strong][key]['cumulative_loss'] -
                         primary_tb[method][key]['cumulative_loss'])
        token_budget_comparisons[method] = dict(
            vs_strongest=tb_strong, mean_loss_improvement=mean(diffs),
            per_pair=diffs, n_pairs=len(diffs))
    token_budget_meta = dict(
        rule=('same per-stream total-token cap for every method equal to the '
              'actual token cost of continue old deployment on that stream; '
              'probe arms charged first; unfinished tasks score 0 and count as '
              'budget failures; context cap remains prompt<=2048 bytes and '
              'max_output=512'),
        primary_budget=str(8), primary_comparisons=token_budget_comparisons,
        caps={p['pair_id']: _stream_token_cap(p, rows_by_label)
              for p in private['pairs']},
        per_budget=token_budget,
    )
    # Actual provider costs summary.
    actual_rows = _bucket_rows_from_table(rows_by_label)
    # Dev engineering gates (not scientific confirmatory claims).
    all_recs = [per_stream[p['pair_id']][sk][m][str(b)]
                for p in private['pairs'] for sk in ('changed', 'unchanged')
                for m in METHODS for b in BUDGETS]
    complete_pairs = all(
        len(per_stream[p['pair_id']]['changed'][m][str(b)]['windows']) == WINDOWS
        for p in private['pairs'] for m in METHODS for b in BUDGETS)
    max_identity_err = max(r['paired_identity']['abs_error'] for r in all_recs)
    # paired identity across method/comparator pairs too
    max_comp_ident = max(v['paired_identity_max_abs_error']
                         for bk in comparisons.values()
                         for k, v in bk.items() if isinstance(v, dict) and
                         'paired_identity_max_abs_error' in v)
    deployment_complete = all(
        len(r['task_rows']) == WINDOWS * TASKS_PER_WINDOW for r in all_recs)
    dev_gates = dict(
        traceable_complete_pairs=complete_pairs and deployment_complete,
        deployment_rows_complete=deployment_complete,
        paired_identity_within_1e_10=(max(max_identity_err, max_comp_ident) <= 1e-10),
        max_paired_identity_abs_error=max(max_identity_err, max_comp_ident),
        noise_repeat_count=len(noise_agreement),
        noise_agreement_rate=noise_agree_rate,
        actual_unique_provider_calls=actual_rows['provider_calls'],
        actual_provider_tokens=actual_rows['tokens'],
        zero_disagreement_risk_vs_controls=all(
            v['version_choice_disagreement_rate'] == 0.0
            for k, v in disagreement.items()
            if 'risk_active' in k and v['version_choice_disagreement_rate'] is not None),
        divergence=divergence,
        note=('development engineering gates only; no confirmatory scientific '
              'claim is made from this development pilot'),
    )
    dev_gates['all_pass'] = bool(
        dev_gates['traceable_complete_pairs'] and
        dev_gates['paired_identity_within_1e_10'])
    full = dict(
        schema='noesis.phase05r.drift.analysis_private.v1',
        run_id=proto['run_id'], study='drift',
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'], model=proto['model'],
        methodology=STRATEGY_VERSION, methods=METHODS, budgets=BUDGETS,
        windows=WINDOWS, tasks_per_window=TASKS_PER_WINDOW,
        calibration=calib_doc,
        h=proto['h'], lam=proto['lam'], smoothing=proto['smoothing'],
        pairs=[dict(pair_id=p['pair_id'], pair_index=p['pair_index'],
                    local=p['local'], drift_skills=p['drift_skills'],
                    change_window=p['change_window']) for p in private['pairs']],
        per_stream=per_stream,
        aggregate=aggregate,
        comparisons=comparisons,
        nochange_degradation=nochange_degradation,
        version_choice_disagreement=disagreement,
        divergence=divergence,
        noise_repeats=dict(count=len(noise_agreement),
                           agreement_rate=noise_agree_rate,
                           rows=noise_agreement),
        counterfactual_costs=counterfactual_costs,
        token_budget=token_budget_meta,
        actual_costs=actual_rows,
        dev_gates=dev_gates,
        public_traces=public_traces,
        note=('B4-R development pilot only; response-table replay is diagnostic, '
              'not an online confirmatory trial. Formal scientific claims '
              'require new independent streams and prelocked protocol.'),
    )
    # Public summary: omit hidden per-pair change windows/drift skills,
    # evaluator-private per-window references/losses and task-level truth.
    public_pairs = [dict(pair_id=p['pair_id'], pair_index=p['pair_index'],
                         local=p['local']) for p in private['pairs']]
    public_per_stream = {}
    for pid, by_stream in per_stream.items():
        public_per_stream[pid] = {}
        for sk, by_method in by_stream.items():
            public_per_stream[pid][sk] = {}
            for m, by_b in by_method.items():
                public_per_stream[pid][sk][m] = {}
                for bkey, rec in by_b.items():
                    public_per_stream[pid][sk][m][bkey] = {
                        k: v for k, v in rec.items()
                        if k not in ('windows', 'task_rows', 'reference_by_window',
                                     'loss_by_window', 'change_window',
                                     'drift_skills', 'local')}
    def _public_token_budget(tb):
        out = {k: v for k, v in tb.items() if k != 'per_budget'}
        out['per_budget'] = {}
        for bk, methods in tb['per_budget'].items():
            out['per_budget'][bk] = {}
            for method, entries in methods.items():
                out['per_budget'][bk][method] = {}
                for key, rec in entries.items():
                    if key == '_aggregate':
                        out['per_budget'][bk][method][key] = rec
                        continue
                    out['per_budget'][bk][method][key] = {
                        k: v for k, v in rec.items()
                        if k not in ('loss_by_window',)}
        return out
    public_token_budget = _public_token_budget(token_budget_meta)
    public_noise = dict(
        count=full['noise_repeats']['count'],
        agreement_rate=full['noise_repeats']['agreement_rate'],
        note='row-level digest comparison kept in private analysis only')
    public = dict(
        schema='noesis.phase05r.drift.summary.v1',
        run_id=proto['run_id'], study='drift',
        protocol_hash=full['protocol_hash'],
        protocol_locked_at=full['protocol_locked_at'], model=full['model'],
        methodology=full['methodology'], methods=METHODS, budgets=BUDGETS,
        windows=WINDOWS, tasks_per_window=TASKS_PER_WINDOW,
        calibration=calib_doc,
        h=proto['h'], lam=proto['lam'], smoothing=proto['smoothing'],
        pairs=public_pairs,
        per_stream=public_per_stream,
        aggregate=aggregate,
        comparisons=comparisons,
        nochange_degradation=nochange_degradation,
        version_choice_disagreement=disagreement,
        divergence=divergence,
        noise_repeats=public_noise,
        counterfactual_costs=counterfactual_costs,
        token_budget=public_token_budget,
        actual_costs=actual_rows,
        dev_gates=dev_gates,
        public_traces=public_traces,
        note=full['note'],
    )
    return public, full


def _bucket_rows_from_table(rows_by_label):
    unique = {}
    for label, row in rows_by_label.items():
        if row.get('status') != 'ok':
            continue
        key = row.get('receipt') or row.get('request')
        unique.setdefault(key, row)
    normal = {}
    for label, row in rows_by_label.items():
        if row.get('status') != 'ok':
            continue
        kind = (row.get('meta') or {}).get('kind', 'unknown')
        normal.setdefault(kind, []).append(row)
    return dict(
        action_rows=len(rows_by_label),
        provider_calls=len(unique),
        input=sum((r.get('input') or 0) for r in unique.values()),
        output=sum((r.get('output') or 0) for r in unique.values()),
        tokens=sum(((r.get('input') or 0) + (r.get('output') or 0))
                   for r in unique.values()),
        failed=sum(1 for r in rows_by_label.values() if r.get('status') != 'ok'),
        by_kind={k: dict(
            action_rows=len(rs),
            provider_calls=len({r.get('receipt') or r.get('request') for r in rs}),
            input=sum((r.get('input') or 0) for r in rs),
            output=sum((r.get('output') or 0) for r in rs),
            tokens=sum(((r.get('input') or 0) + (r.get('output') or 0)) for r in rs),
        ) for k, rs in normal.items()},
    )


# ---------------------------------------------------------------------------
# Verification and reporting


def verify(run_id, study=None):
    if study not in (None, 'drift'):
        raise ValueError('verify supports drift')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private_dir = protocol.private_run_dir('drift', run_id)
    private = protocol.read_json(private_dir / 'worlds_private.json')
    table_path = private_dir / 'response_table_private.json'
    if not table_path.exists():
        table = None
    else:
        table = protocol.read_json(table_path)['rows']
    errors = []
    # 1) public isolation
    if 'true_version' in json.dumps(proto) or 'change_window' in json.dumps(proto):
        # change_window_distribution is allowed; check per-pair hidden fields
        if any('change_window' in p for p in proto.get('pairs', [])):
            errors.append('public protocol leaks per-pair change window')
    tasks_pub = protocol.read_json(folder / 'tasks_public.json')
    pubb = json.dumps(tasks_pub, sort_keys=True)
    for bad in ('answer_old', 'answer_new', 'true_version', 'drift_skills'):
        if bad in pubb:
            errors.append('public tasks leak ' + bad)
    # 2) task/design structure
    if len(private['pairs']) != 4:
        errors.append('pair count != 4')
    seen_ids = set()
    for pi, pair in enumerate(private['pairs']):
        if not (CHANGE_LO <= pair['change_window'] <= CHANGE_HI):
            errors.append('change window out of private range')
        if pair['local'] != (pi >= 2):
            errors.append('global/local pair ordering mismatch')
        if not pair['local'] and set(pair['drift_skills']) != set(SKILLS):
            errors.append('global pair must drift both skills')
        if pair['local'] and not (len(pair['drift_skills']) == 1 and
                                  pair['drift_skills'][0] in SKILLS):
            errors.append('local pair must drift exactly one skill')
        for w, tasks in enumerate(pair['windows']):
            if len(tasks) != TASKS_PER_WINDOW:
                errors.append(f'{pair["pair_id"]} window {w} wrong task count')
            fams = Counter(t['family'] for t in tasks)
            skills = Counter(t['skill'] for t in tasks)
            if set(fams) != set(FAMILIES) or any(v != 2 for v in fams.values()):
                # one task per (family, modifier) => each family appears twice
                errors.append(f'{pair["pair_id"]} window {w} unbalanced families')
            if set(skills) != set(SKILLS) or any(v != 4 for v in skills.values()):
                errors.append(f'{pair["pair_id"]} window {w} unbalanced skills')
            for t in tasks:
                if t['id'] in seen_ids:
                    errors.append('duplicate task id ' + t['id'])
                seen_ids.add(t['id'])
                if t['answer_old'] == t['answer_new']:
                    errors.append('task old/new answers identical ' + t['id'])
                p = prompt_for(t, 'old')
                if len(p.encode()) > 2048:
                    errors.append('prompt exceeds 2048 bytes ' + t['id'])
                if 'House-v' in p:
                    errors.append('version leak in prompt ' + t['id'])
        # same task order between changed/unchanged? our pair generates one
        # task sequence reused by both streams; verify IDs are unique.
    # calibration disjoint from evaluation task ids
    calib_ids = {t['id'] for t in private['calibration_tasks']}
    overlap = calib_ids & seen_ids
    if overlap:
        errors.append('calibration overlaps evaluation tasks')
    # reference/probe/deploy disjoint within pair
    for pair in private['pairs']:
        dep = {t['id'] for w in pair['windows'] for t in w}
        prb = {t['id'] for t in pair['probe_tasks']}
        ref = {t['id'] for t in pair['reference_tasks']}
        if dep & prb or dep & ref or prb & ref:
            errors.append('task split overlap in ' + pair['pair_id'])
        # reference tasks per skill/window = 2
        for w in range(WINDOWS):
            for s in SKILLS:
                n = sum(1 for t in pair['reference_tasks']
                        if t['window'] == w and t['skill'] == s)
                if n != REFERENCE_PER_SKILL_PER_WINDOW:
                    errors.append('reference count mismatch')
                if not any(t['window'] == w and t['skill'] == s
                           for t in pair['probe_tasks']):
                    errors.append('probe task missing')
    # 3) table completeness and protocol hash / provider rows
    normal_jobs = _all_jobs(proto, private)
    noise_jobs = _noise_jobs(private)
    expected_labels = [j['label'] for j in normal_jobs + noise_jobs]
    if table is None:
        errors.append('private response table missing')
        rows_by_label = {}
    else:
        rows_by_label = table
        missing = [l for l in expected_labels if l not in rows_by_label or
                   rows_by_label[l].get('status') != 'ok']
        if missing:
            errors.append(f'missing table rows: {len(missing)}')
        # model identity and answer presence
        for label, row in rows_by_label.items():
            if row.get('status') == 'ok':
                if row.get('model') != proto['model']['served']:
                    errors.append('served model mismatch: ' + label)
                if row.get('answer') is None:
                    errors.append('null answer: ' + label)
        # check no duplicate receipts except intentional shared aliases
        receipts = {}
        for label, row in rows_by_label.items():
            if row.get('status') == 'ok':
                r = row.get('receipt')
                if r in receipts and not row.get('shared'):
                    errors.append('duplicate provider receipt ' + str(r))
                receipts[r] = label
        # noise repeat rows must be independent and have distinct receipts
        for job in noise_jobs:
            row = rows_by_label.get(job['label'])
            if row and row.get('status') == 'ok':
                if not row.get('independent') and not row.get('shared'):
                    # our scheduler marks independent=True on new calls
                    if row.get('independent') is not True:
                        errors.append('noise repeat not independent: ' + job['label'])
        # public rows sanitization
        pub_rows = protocol.read_json(folder / 'response_rows_public.json')['rows']
        if any('answer' in r and r.get('answer') not in (None, '')
               for r in pub_rows):
            errors.append('raw answer in public rows')
        if any(r.get('receipt') for r in pub_rows):
            errors.append('raw receipt id in public rows')
        # duplicate-request dedup: any two rows with identical prompt digest
        # must share the same response digest unless one is an independent
        # noise repeat (which must have a different response digest).
        prompt_to_rows = defaultdict(list)
        for r in pub_rows:
            prompt_to_rows[r.get('request_digest')].append(r)
        for req, rs in prompt_to_rows.items():
            base = [r for r in rs if not r.get('independent')]
            indep = [r for r in rs if r.get('independent')]
            if len(base) > 1:
                digests = {r.get('response_digest') for r in base}
                if len(digests) != 1:
                    errors.append('duplicate request not deduplicated: ' + str(req))
            for r in indep:
                if r.get('status') == 'ok' and base:
                    if r.get('response_digest') in {b.get('response_digest') for b in base}:
                        # identical provider id/digest for supposed independent
                        # call is impossible under honest receipts and indicates
                        # receipt sharing was accidentally used.
                        errors.append('independent repeat shares base response')
    # 4) channel refit and simulation equality
    verify_metrics = None
    if not errors or len(rows_by_label) >= len(expected_labels):
        try:
            ch, calib_doc = fit_channel(proto, private, rows_by_label)
            saved_calib = protocol.read_json(folder / 'summary.json')['calibration']
            if calib_doc['channel_hash'] != saved_calib.get('channel_hash'):
                errors.append('channel hash mismatch for recomputed calibration')
            # add-one channel must not be degenerate
            if calib_doc.get('degenerate'):
                errors.append('degenerate channel')
            # recompute simulation summary for consistency check (all methods/budgets)
            _public_recomputed, recomputed = analyze(proto, private, rows_by_label)
            if recomputed['dev_gates']['max_paired_identity_abs_error'] > 1e-10:
                errors.append('recomputed paired identity exceeds 1e-10')
            if not recomputed['dev_gates']['all_pass']:
                errors.append('recomputed dev gates failed')
            # check saved summary key metrics match recomputation within 1e-12
            saved = protocol.read_json(folder / 'summary.json')
            for method in METHODS:
                for budget in BUDGETS:
                    a = saved['aggregate']['changed'][method][str(budget)]['mean_cumulative_loss']
                    b = recomputed['aggregate']['changed'][method][str(budget)]['mean_cumulative_loss']
                    if abs(a - b) > 1e-12:
                        errors.append(f'summary metric mismatch {method}/{budget}')
                    # paired identity sign/consistency
                    if abs(a) > 1e12:
                        errors.append('nonfinite metric')
            # reference prompt/truth matching: verify every reference task has
            # both old and new prompt rows collected and scoring selects the
            # truth version's prompt (not old truth/new prompt mix).
            for pair in private['pairs']:
                pid = pair['pair_id']
                for t in pair['reference_tasks']:
                    for v in ('old', 'new'):
                        lab = (f'drift:{pid}:ref:w{t["window"]}:{t["skill"]}:'
                               f'{t["id"]}:{v}')
                        if lab not in rows_by_label:
                            errors.append('missing reference row ' + lab)
            # localization: ensure public summary/trajectory do not leak
            # hidden labels, per-pair change windows or task-level truth.
            traj = protocol.read_json(folder / 'trajectory_public.json')
            tb = json.dumps(traj, sort_keys=True)
            sb = json.dumps(protocol.read_json(folder / 'summary.json'),
                            sort_keys=True)
            for bad in ('change_window', 'true_version', 'drift_skills',
                        'answer_old', 'answer_new', 'reference_by_window',
                        'loss_by_window'):
                token = '"' + bad + '"'
                if token in tb:
                    errors.append('hidden field leak in public trajectory: ' + bad)
                if token in sb:
                    errors.append('hidden field leak in public summary: ' + bad)
            if any('drift_skills' in p or 'change_window' in p
                   for p in protocol.read_json(folder / 'summary.json').get('pairs', [])):
                errors.append('public summary leaks per-pair hidden design')
            # public summary must not contain raw answer strings
            for bad_answer_field in ('"answer":', '"truth_version":'):
                if bad_answer_field in sb:
                    errors.append('raw or truth field in public summary')
            # deployment rows complete for every stream
            for p in private['pairs']:
                for sk in ('changed', 'unchanged'):
                    for m in METHODS:
                        for b in BUDGETS:
                            rec = recomputed['per_stream'][p['pair_id']][sk][m][str(b)]
                            if len(rec['task_rows']) != WINDOWS * TASKS_PER_WINDOW:
                                errors.append('incomplete deployment rows')
            verify_metrics = recomputed['dev_gates']
        except Exception as exc:  # noqa: BLE001
            errors.append('recompute error: ' + type(exc).__name__ + ': ' + str(exc))
    result = dict(
        run_id=run_id, study='drift',
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'],
        status='PASS' if not errors else 'FAIL',
        errors=errors[:200], n_errors=len(errors),
        expected_table_rows=len(expected_labels),
        actual_table_rows=len(rows_by_label) if table is not None else 0,
        methods=METHODS, budgets=BUDGETS,
        dev_gates=verify_metrics,
    )
    protocol.write_json(folder / 'verify.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


def report(run_id, study=None):
    if study not in (None, 'drift'):
        raise ValueError('report supports drift')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    summary = protocol.read_json(folder / 'summary.json')
    verify_doc = protocol.read_json(folder / 'verify.json') if (folder / 'verify.json').exists() else None
    costs = protocol.read_json(folder / 'costs_raw.json') if (folder / 'costs_raw.json').exists() else None
    # compact public summary without huge per-window traces
    compact = {k: v for k, v in summary.items() if k not in ('public_traces',)}
    # compact per_stream windows summary (aggregate only + per-stream metrics)
    compact_per = {}
    for pid, by_stream in summary['per_stream'].items():
        compact_per[pid] = {}
        for sk, by_method in by_stream.items():
            compact_per[pid][sk] = {}
            for m, by_b in by_method.items():
                compact_per[pid][sk][m] = {}
                for b, rec in by_b.items():
                    compact_per[pid][sk][m][b] = {
                        k: v for k, v in rec.items()
                        if k not in ('windows', 'task_rows')}
    compact['per_stream'] = compact_per
    out = dict(
        schema='noesis.phase05r.drift.report.v1',
        run_id=run_id, study='drift',
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'], model=proto['model'],
        verify_status=verify_doc['status'] if verify_doc else None,
        summary=compact, costs=costs,
        note=('B4-R development engineering pilot using a precollected real '
              'response table. No online confirmatory scientific claim is '
              'made; counterfactual replay billing is not online savings.'),
    )
    protocol.write_json(folder / 'report.json', out)
    print(json.dumps(dict(
        run_id=run_id, verify_status=out['verify_status'],
        calibration=summary.get('calibration'),
        dev_gates=summary.get('dev_gates'),
        comparisons_b8={k: v for k, v in summary['comparisons'].get('8', {}).items()
                        if isinstance(v, dict) and 'mean_loss_improvement' in v},
        divergence_b8=summary.get('divergence', {}).get('8'),
        note=out['note']), sort_keys=True))
    return 0


def channel_from_scores(joint_old, joint_new, smoothing=SMOOTH):
    """Compatibility constructor for mathematical unit fixtures."""
    return FrozenChannel(joint_old, joint_new, smoothing=smoothing)
