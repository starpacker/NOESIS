"""Development tasks only. Expose solver_view and at most one selected skill text."""

import math
import random
import re
from bisect import bisect_left, bisect_right
from decimal import Decimal as D, localcontext
from itertools import product

import numpy as np
from scipy.integrate import quad


GENS = ['P1', 'P2', 'P3', 'A1', 'A2', 'A3']
SCORING = {
    'version': '04r-01.1', 'atol': 1e-7, 'rtol': 1e-6,
    'comparison': 'abs(x-answer) <= atol + rtol*abs(answer); binary64, no rounding',
    'integer': 'A1/A2/A3: exact signed decimal integer, no fraction or exponent',
    'units': {'P1': 'dimensionless', 'P2': 'dimensionless', 'P3': 'W',
              'A1': 'cost', 'A2': 'weight', 'A3': 'state index'},
    'max_chars': 80, 'number': r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?',
    'exceptions': 'Trim whitespace. UNKNOWN = unknown/0; malformed or nonfinite = format/0. Complete responses only.',
    'reference_atol': 1e-11, 'reference_rtol': 1e-12,
    'private': 'P3/A2/A3: odd d even j, even d odd j; pilot 3/2/3/2, offline 50% each',
}

# Category, domain, intervention (None means the environment), independent check.
_SKILLS = {
    'P1': [
        ('C', 'real a,w with a>0',
         'For z=-a+iw, integrate exp(-a t) cos(w t) on [0,T] as Re((exp(z T)-1)/z).',
         'Split real quadrature vs complex primitive.'),
        ('P', 'finite smooth oscillatory integral',
         'Split at cosine zeros. Integrate each lobe, refine and compare the sums. Check absolute errors before cancellation; retain guard digits.',
         'Compare summed lobe errors and total to analytic reference.')],
    'P2': [
        ('C', 'constant tau>0 and constant segment drive u',
         'For tau*y\' + y = u the integrating factor exp(t/tau) gives y_out = u + (y_in-u) exp(-duration/tau).',
         'Independent high precision ODE Taylor stepping.'),
        ('P', 'piecewise constant forcing without impulses',
         'Advance in chronological order with each local duration. Carry the end value unchanged across each switch. Check it lies between the previous value and the local drive.',
         'Continuous Taylor trajectory vs closed propagation.')],
    'P3': [
        ('P', 'steady linear thermal resistors',
         'Convert each resistance to K/W. At the junction equate incoming heat rate to the sum of outgoing rates, each temperature drop divided by resistance. Check both sides.',
         'Series/parallel reduction vs nodal balance.'),
        ('E', 'local resistance channels', None, 'Decode channel units independently in the nodal equation.')],
    'A1': [
        ('C', 'weighted DAG',
         'In topological order every predecessor is final before its successor. Minimize predecessor distance plus edge cost, even for negative edges.',
         'Enumerate all complete paths.'),
        ('P', 'adjacent-layer cost matrices',
         'Start with distance vector [0]. Add each source distance to its row, take column minima into a fresh vector, then move to the next matrix.',
         'Compare final vector entry to exhaustive cost minimum.')],
    'A2': [
        ('C', 'weighted intervals under either endpoint policy',
         'Sort by finish. With 1-based jobs, let p(i) be the last earlier job compatible with i, or 0. F[0]=0; F[i]=max(F[i-1], weight[i]+F[p(i)]).',
         'Exhaustive feasible subsets.'),
        ('E', 'local interval policy', None, 'Pairwise overlap checks under both policies.')],
    'A3': [
        ('P', 'deterministic opcode stream',
         'Write the starting state, then record one new state per symbol from left to right. For repeated blocks tabulate the entire block map and reuse it; check the state range.',
         'Compose complete transition maps by balanced reduction.'),
        ('E', 'local modular state machine', None, 'Compare composed maps against direct steps.')],
}


def _skills(g, rule):
    result = []
    for i, (category, domain, text, check) in enumerate(_SKILLS[g], 1):
        text = text or rule
        result.append(dict(id=f'{g}S{i}', category=category, text=text,
                           trigger=f'generator == {g} and 1 <= difficulty <= 4',
                           sigma=domain, version=SCORING['version'], length=len(text), check=check))
    return result


def _integral(a, w, end):
    # Real part of the complex primitive. Reduce angle before Taylor summation.
    with localcontext() as ctx:
        ctx.prec = 60
        a, w, end = map(lambda v: D(str(v)), (a, w, end))
        turn = D('6.28318530717958647692528676655900576839433879875021164194989')
        x = (w * end).remainder_near(turn)
        s = ds = x
        c = dc = D(1)
        for k in range(2, 100, 2):
            ds *= -x*x / (k*(k+1))
            dc *= -x*x / (k*(k-1))
            s += ds
            c += dc
        return float((a + (-a*end).exp() * (w*s - a*c)) / (a*a + w*w))


def _relax(initial, tau, segments):
    with localcontext() as ctx:
        ctx.prec = 50
        y = D(initial)
        for duration, drive in segments:
            y = drive + (y-drive) * (-D(duration)/tau).exp()
        return float(y)


def _heat(delta, resistances):
    return delta / (resistances[0] + 1 / math.fsum(1/r for r in resistances[1:]))


def _shortest(layers):
    costs = [0]
    for matrix in layers:
        costs = [min(c+w for c, w in zip(costs, col)) for col in zip(*matrix)]
    return costs[0]


def _schedule(jobs, touching):
    search = bisect_right if touching else bisect_left
    ends, best = [], [0]
    for start, end, weight in sorted(jobs, key=lambda job: job[1]):
        best.append(max(best[-1], weight + best[search(ends, start)]))
        ends.append(end)
    return best[-1]


def _simulate(state, word, table):
    for symbol in word:
        state = table[symbol][state]
    return state


def _p1(rng, d, env):
    # Approach whole turns with progressively weaker damping and smaller residual phase.
    cycles = [0, 1, 4, 12][d-1]
    phase = rng.uniform(0.8, 1.45) / 5**(d-1)
    end = rng.randint(1, 5)
    w = round((math.tau*cycles + phase)/end, 9)
    a = round(rng.uniform(0.4, 1.2)/(end*3**(d-1)), 9)
    prompt = (f'Compute the dimensionless integral of exp(-{a}*t) * cos({w}*t) '
              f'from t=0 to t={end} (radians).')
    return prompt, '', dict(params=[a, w, end], answer=_integral(a, w, end))


def _p2(rng, d, env):
    initial = rng.randint(-50, 50)
    tau = rng.randint(10, 60)
    segments = []
    previous = initial
    for i in range(d):
        duration = rng.randint(tau//2, tau) if not i else rng.randint(1, tau*d)
        drive = rng.choice([u for u in range(-50, 51) if u != previous])
        segments.append([duration, drive])
        previous = drive
    prompt = (f'Continuous dimensionless y solves {tau}*dy/dt + y = u(t), y(0)={initial}. '
              f'Consecutive [duration, constant u] segments: {segments}. '
              f'Find y at t={sum(t for t, _ in segments)}.')
    return prompt, '', dict(params=[initial, tau, segments], answer=_relax(initial, tau, segments))


def _p3(rng, d, env):
    scale = env.choice([1, 2, 4, 8])
    units = dict(zip('JKLM', env.sample([scale, 10*scale, 100*scale, 1000*scale], 4)))
    rule = 'Local resistance units (milli-K/W per count): ' + ', '.join(
        f'{key}={value}' for key, value in units.items()) + '.'
    channels = list(units)[:d] + [rng.choice(list(units)[:d]) for _ in range(2)]
    rng.shuffle(channels)
    readings = [[rng.randint(1, 40), ch] for ch in channels]
    delta = rng.randint(5, 90)
    prompt = (f'Steady thermal network across a {delta} K drop. Resistors [count, channel]: '
              f'{readings}. First in series with all others in parallel. '
              'Find total heat rate from hot to cold in W using local channel units.')
    answer = _heat(delta, [count*units[ch]/1000 for count, ch in readings])
    # Changing the common calibration alone changes every resistance proportionally.
    return prompt, rule, dict(params=[delta, readings, units], answer=answer,
                              alternative=answer/2 if scale == 1 else answer*2)


def _a1(rng, d, env):
    widths = [1] + [d+1]*d + [1]
    layers = []
    for m, n in zip(widths, widths[1:]):
        matrix = [[rng.randint(1, 25) for _ in range(n)] for _ in range(m)]
        for pos in rng.sample(range(m*n), (m*n*(d-1)+5)//6):
            matrix[pos//n][pos%n] *= -1
        layers.append(matrix)
    prompt = ('Layered DAG with one source and one sink. Each matrix gives all edges '
              'from one layer (rows) to the next (columns), in order. No other edges. '
              f'Find minimum source-to-sink cost. Matrices: {layers}.')
    return prompt, '', dict(params=layers, answer=_shortest(layers))


def _a2(rng, d, env):
    touching = env.choice([True, False])
    op = '<=' if touching else '<'
    rule = f'Local policy: earlier finish {op} later start is necessary and sufficient for compatibility.'
    # Isolated touching pair guarantees the local convention matters. Additional
    # jobs form a second group with increasingly frequent shared boundaries.
    pivot = rng.randint(1, 5)
    jobs = [[0, pivot, rng.randint(1, 20)], [pivot, pivot+2, rng.randint(1, 20)]]
    for i in range(2*d+1):
        start = rng.randint(9, 20) if i % d == 0 else rng.choice(jobs[2:])[1]
        jobs.append([start, start+rng.randint(1, 6), rng.randint(1, 30)])
    rng.shuffle(jobs)
    prompt = (f'Jobs [start, finish, weight]: {jobs}. Find the maximum total weight '
              'of a pairwise compatible subset under the local endpoint policy.')
    return prompt, rule, dict(params=[jobs, touching], answer=_schedule(jobs, touching),
                              alternative=_schedule(jobs, not touching))


def _a3(rng, d, env):
    # Fixed random opcode meanings, independent of the number of states.
    ops = dict(zip('ABCD', env.sample([(s, b) for s in (-1, 1) for b in range(4)], 4)))
    rule = 'Local opcode table (new state modulo n): ' + ', '.join(
        f'{key} -> {s}*state+{b}' for key, (s, b) in ops.items()) + '.'
    n = d*2+3
    initial = rng.randrange(n)
    word = ''.join(rng.choices('ABC', k=3*d+3))*d + 'D'
    table = {key: [(s*x+b) % n for x in range(n)] for key, (s, b) in ops.items()}
    answer = _simulate(initial, word, table)
    # D occurs only once. A different shift with the same sign is a witness.
    sign, shift = ops['D']
    options = [b for b in range(4) if (sign, b) not in ops.values()]
    if not options:
        # All four shifts of this sign were used; reverse sign and choose a
        # shift giving a different output at the final step.
        x = _simulate(initial, word[:-1], table)
        alt = next((-sign*x+b) % n for b in range(4) if (-sign*x+b) % n != answer)
    else:
        alt = (answer-shift+options[0]) % n
    prompt = (f'States 0 through {n-1} (n={n}). Start at {initial}. Apply the local '
              f'opcodes {word} once each in written order, left to right. Find final state.')
    return prompt, rule, dict(params=[initial, word, n, {k: list(v) for k, v in ops.items()}],
                              answer=answer, alternative=alt)


_BUILD = dict(zip(GENS, (_p1, _p2, _p3, _a1, _a2, _a3)))


def make(g, d, j, seed):
    if (g not in GENS or any(type(x) is not int for x in (d, j, seed))
            or not 1 <= d <= 4 or not (0 <= j < 5 or j >= 100)):
        raise ValueError('Expected generator, difficulty 1..4, index 0..4 or >=100, integer seed')
    namespace = f'{SCORING["version"]}:{seed}:{g}:' + ('pilot' if j < 5 else 'offline')
    rng = random.Random(f'{namespace}:case:{d}:{j}')
    prompt, rule, record = _BUILD[g](rng, d, random.Random(namespace + ':environment'))
    private = bool(rule) and (d+j) % 2 == 1
    if rule and not private:
        prompt += '\n' + rule
    kind = 'integer' if g.startswith('A') else 'real'
    output = ('one decimal integer without exponent' if kind == 'integer' else
              f"one finite decimal number (scientific notation allowed; absolute error <= "
              f"{SCORING['atol']} + {SCORING['rtol']}*abs(true value))")
    prompt += (f"\nReturn only {output}, no units or explanation, at most {SCORING['max_chars']} "
               'characters. If information is missing, you may return UNKNOWN.')
    record.update(generator=g, difficulty=d, index=j, kind=kind, version=SCORING['version'],
                  unit=SCORING['units'][g], missing_rule_arms=['B', 'Bprime', 'L', 'S1'] if private else [])
    return dict(solver_view=prompt, evaluator_record=record, private=private, skills=_skills(g, rule))


def score(task, text):
    """Score complete responses only; transport errors/truncation belong upstream."""
    if not isinstance(text, str):
        return 0, 'format'
    token = text.strip()
    if token == 'UNKNOWN':
        return 0, 'unknown'
    r = task['evaluator_record']
    integer = r['kind'] == 'integer'
    pattern = r'[+-]?[0-9]+' if integer else SCORING['number']
    if len(token) > SCORING['max_chars'] or not re.fullmatch(pattern, token):
        return 0, 'format'
    a = r['answer']
    if integer:
        return int(int(token) == a), 'ok'
    x = float(token)
    if not math.isfinite(x):
        return 0, 'format'
    return int(abs(x-a) <= SCORING['atol'] + SCORING['rtol']*abs(a)), 'ok'


def _quadrature(a, w, end):
    cuts = [0.0]
    while (len(cuts)-0.5)*math.pi/w < end:
        cuts.append((len(cuts)-0.5)*math.pi/w)
    cuts.append(end)
    parts = [quad(lambda t: math.exp(-a*t)*math.cos(w*t), left, right,
                  epsabs=1e-13, epsrel=1e-13) for left, right in zip(cuts, cuts[1:])]
    if math.fsum(err for _, err in parts) > SCORING['reference_atol']:
        raise ArithmeticError('quadrature error estimate exceeds lock')
    return math.fsum(val for val, _ in parts)


def _ode(initial, tau, segments):
    # Integrate the ODE directly: y^(k+1) = -y^(k)/tau for k>=1.
    with localcontext() as ctx:
        ctx.prec = 55
        y = D(initial)
        for duration, u in segments:
            steps = math.ceil(2*duration/tau)
            h = D(duration)/steps
            for _ in range(steps):
                term = h*(u-y)/tau
                y += term
                for k in range(2, 46):
                    term = -term*h/(tau*k)
                    y += term
        return float(y)


def _nodal(delta, readings, units):
    conductance = np.array([1000.0/units[channel]/count for count, channel in readings])
    # Cold node at zero; solve for junction temperature and input current.
    _, current = np.linalg.solve([[conductance[0], 1], [sum(conductance[1:]), -1]],
                                 [delta*conductance[0], 0])
    return float(current)


def _paths(layers):
    choices = [range(len(matrix)) for matrix in layers] + [range(1)]
    return min(sum(matrix[path[i]][path[i+1]] for i, matrix in enumerate(layers))
               for path in product(*choices))


def _subsets(jobs, touching):
    def compatible(a, b):
        gap = max(a[0], b[0]) - min(a[1], b[1])
        return gap > 0 or (gap == 0 and touching)

    # Conflict bit masks avoid repeated geometry tests during enumeration.
    conflicts = [sum(1 << j for j, b in enumerate(jobs[:i]) if not compatible(a, b))
                 for i, a in enumerate(jobs)]
    best = 0
    for mask in range(1 << len(jobs)):
        weight = 0
        while mask:
            i = mask.bit_length()-1
            if conflicts[i] & mask:
                break
            weight += jobs[i][2]
            mask ^= 1 << i
        else:
            best = max(weight, best)
    return best


def _compose(initial, word, n, ops):
    def block(symbols):
        if len(symbols) == 1:
            sign, offset = ops[symbols]
            return np.mod(np.arange(n)*sign + offset, n)
        mid = len(symbols)//2
        return block(symbols[mid:])[block(symbols[:mid])]
    return int(block(word)[initial])


def _reference(record):
    method = {'P1': _quadrature, 'P2': _ode, 'P3': _nodal,
              'A1': lambda layers: _paths(layers), 'A2': _subsets, 'A3': _compose}
    if record['generator'] == 'A1':
        return _paths(record['params'])
    return method[record['generator']](*record['params'])


def validate(seed):
    """Check the fixed offline grid, retaining every failed case identifier."""
    details, failures = [], []
    for g in GENS:
        for d in range(1, 5):
            row = dict(generator=g, difficulty=d, checked=0, disagreements=0,
                       private=0, max_abs_error=0.0)
            for j in range(100, 200):
                task = make(g, d, j, seed)
                r = task['evaluator_record']
                row['checked'] += 1
                row['private'] += int(task['private'])
                try:
                    ref = _reference(r)
                    err = abs(r['answer'] - ref)
                    if not math.isfinite(err):
                        raise ArithmeticError('nonfinite result')
                    row['max_abs_error'] = max(row['max_abs_error'], err)
                    limit = (0 if r['kind'] == 'integer' else
                             SCORING['reference_atol'] + SCORING['reference_rtol']*abs(ref))
                    if err > limit or score(task, str(ref)) != (1, 'ok'):
                        raise ArithmeticError('reference mismatch')
                    if 'alternative' in r and score(task, str(r['alternative'])) != (0, 'ok'):
                        raise ArithmeticError('environment not identifiable as consequential')
                except ArithmeticError as exc:
                    failures.append(dict(generator=g, difficulty=d, index=j, reason=str(exc)))
                    row['disagreements'] += 1
            details.append(row)
    return dict(seed=seed, checked=sum(r['checked'] for r in details),
                disagreements=len(failures), details=details, failures=failures,
                excluded=0, scoring=SCORING.copy())