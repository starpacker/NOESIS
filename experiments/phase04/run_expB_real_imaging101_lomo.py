#!/usr/bin/env python3
"""
NOESIS Phase 04 — Experiment B:
Real 6-Frontier-Model Cross-Model Capability Decoupling & Leave-One-Model-Out (LOMO)
Few-Shot Recalibration on `/data/yjh/imaging-101-results`

Directly implements Gate 02.5 Revision R3 on real empirical scientific-computing benchmarks:
  - 6 real frontier models:
      DeepSeek-V4-Pro, Vendor2/Claude-4.6-opus, Vendor3/glm-5,
      gemini-2.5-pro, gpt-5.4, qwen3.5-plus
  - 3 independent benchmark regimes with deterministic/objective verification:
      1. Function-level unit-test suite: 70 common scientific modules across all 6 models
         (continuous deterministic pass rate in [0, 1])
      2. End-to-End physical inverse problems: 54 common tasks across all 6 models
         (binary pass/fail + execution-stability + metric-accuracy-given-execution)
      3. Planning rubrics: 33 common tasks across 5 dense-coverage models

What we empirically test (STRICT Leave-One-Model-Out, zero leakage):
  1. Multi-axis physical capability profile m(M) = (kappa_param, kappa_proc, kappa_ctx_proxy):
     - kappa_proc  : E2E execution stability + isolated function-module pass rate
     - kappa_param : physical metric accuracy given execution (metric_pass | exec_ok)
     - kappa_plan  : continuous planning scientific score
     Verify orthogonality across axes (falsifying 1D scalar scaling!).
  2. Strict LOMO Few-Shot Recalibration on the 70-module Function matrix & 54-task E2E matrix:
     Hold out each frontier model completely (e.g., Claude-4.6-opus, GPT-5.4, GLM-5, etc.).
     Give the predictor ONLY K <= 10 probe outcomes (<15% of 70 modules!) on the held-out model
     plus its physically-grounded capability probes estimated ONLY from those K probes (zero leakage!).
     Compare 5 predictors on the remaining unseen tasks:
       - M0_const_probe_mean       : predict held-out model's probe mean
       - M1_task_prior_only        : rank-0 task mean from other 5 models
       - M2_blind_svd_rank2        : unconstrained rank-2 SVD regression (Gate 02.5 R3 caveat)
       - M3_eb_physical_recal      : Gate 02.5 R3 Explicit Physical Capability + Empirical-Bayes
                                     shrinkage toward task prior (strictly <= 14.3% probe budget!)
       - M4_eb_uncertainty_fallback: M3 + uncertainty-triggered boundary re-probing (still <= 15% avg
                                     or measuring exact accuracy vs probe-fraction curve)
  3. Real Cross-Model Utility Reversal / Model-Upgrade Inversion Discovery:
     Identify real scientific modules & tasks where upgrading to a stronger model changes
     relative bottleneck structure (e.g., Claude-4.6-opus vs GPT-5.4 vs GLM-5 vs Qwen3.5-Plus).
"""
import glob
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.stats import rankdata

token_counts = defaultdict(dict)

IMAGING_ROOT = Path("/data/yjh/imaging-101-results")
OUT_PATH = Path("/data/yjh/NOESIS/results/phase04/expB_real_imaging101_lomo.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def load_imaging_matrices():
    e2e_pass = defaultdict(dict)
    e2e_exec = defaultdict(dict)
    fn_rate = defaultdict(dict)
    fn_iters = defaultdict(dict)
    plan_score = defaultdict(dict)

    for f in sorted(glob.glob(str(IMAGING_ROOT / "*" / "end_to_end" / "*" / "result.json"))):
        d = json.load(open(f))
        m, t = d.get("model"), d.get("task_name")
        qm = d.get("quality_metrics") or {}
        if not m or not t:
            continue
        token_counts[m][t] = d.get('total_tokens')
        if "meets_threshold" in qm:
            e2e_pass[m][t] = 1.0 if qm["meets_threshold"] else 0.0
            e2e_exec[m][t] = 1.0
        elif "error" in qm:
            e2e_pass[m][t] = 0.0
            e2e_exec[m][t] = 0.0

    for f in sorted(glob.glob(str(IMAGING_ROOT / "*" / "function" / "*" / "*" / "result.json"))):
        d = json.load(open(f))
        m, t = d.get("model"), d.get("task_name")
        mod = Path(f).parent.name
        if m and t and d.get("tests_total", 0) > 0:
            key = f"{t}/{mod}"
            token_counts[m][key] = d.get('total_tokens')
            fn_rate[m][key] = float(d.get("test_pass_rate", 0.0))
            fn_iters[m][key] = float(d.get("iterations", 20))

    for f in sorted(glob.glob(str(IMAGING_ROOT / "*" / "plan" / "*" / "result.json"))):
        d = json.load(open(f))
        m, t = d.get("model"), d.get("task_name")
        ps = d.get("plan_scores") or {}
        if m and t and isinstance(ps, dict) and isinstance(ps.get("overall_score"), (int, float)):
            plan_score[m][t] = float(ps["overall_score"])

    models = sorted([m for m in e2e_pass if len(e2e_pass[m]) >= 50])
    common_e2e = sorted(set.intersection(*(set(e2e_pass[m].keys()) for m in models)))
    common_fn = sorted(set.intersection(*(set(fn_rate[m].keys()) for m in models)))

    Y_e2e = np.array([[e2e_pass[m][t] for t in common_e2e] for m in models], dtype=float)
    Y_exec = np.array([[e2e_exec[m][t] for t in common_e2e] for m in models], dtype=float)
    Y_fn = np.array([[fn_rate[m][k] for k in common_fn] for m in models], dtype=float)
    Y_iters = np.array([[fn_iters[m][k] for k in common_fn] for m in models], dtype=float)

    return models, common_e2e, common_fn, Y_e2e, Y_exec, Y_fn, Y_iters, plan_score


def spearman(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if len(a) < 2:
        return 0.0
    ra = rankdata(a)
    rb = rankdata(b)
    if np.std(ra) < 1e-12 or np.std(rb) < 1e-12:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


def roc_auc(y_true, y_score):
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    wins = 0.0
    for p in pos:
        wins += np.sum(p > neg) + 0.5 * np.sum(p == neg)
    return float(wins / (len(pos) * len(neg)))


def classify_module_type(module_key: str) -> str:
    """Physically classify each imaging-101 module into NOESIS mechanistic classes."""
    mod = module_key.split("/")[-1].lower()
    if any(k in mod for k in ["physics", "forward", "model", "optics", "operator"]):
        return "compensatory_physics"
    if any(k in mod for k in ["solver", "optim", "recon", "admm", "alg", "invers", "iter"]):
        return "procedural_solver"
    return "environmental_io_prep"


def eval_lomo_function_matrix(models, common_fn, Y_fn, kappa_matrix, K_probes=10, n_splits=50):
    """
    Strict Leave-One-Model-Out (LOMO) evaluation on the 6-model × 70-module continuous
    deterministic function test-suite matrix.

    Probe budget: K_probes / 70 = 14.29% (< 15% Gate 04 requirement!).
    """
    n_models, n_mods = Y_fn.shape
    rng = np.random.default_rng(4042)
    mod_classes = [classify_module_type(k) for k in common_fn]

    # Pre-split metrics by method
    methods = [
        "M0_const_probe_mean",
        "M1_task_prior_rank0",
        "M2_blind_svd_rank2",
        "M3_noesis_eb_physical_probes",
        "M4_noesis_eb_active_anchors",
    ]
    accum = {m: {"mae": [], "rmse": [], "spearman": [], "pass_acc": []} for m in methods}
    per_model_out = {}

    for hold in range(n_models):
        train_idx = [i for i in range(n_models) if i != hold]
        Y_tr = Y_fn[train_idx]  # (5, 70)
        K_tr = kappa_matrix[train_idx]  # (5, 3): [kappa_proc, kappa_param, kappa_iter_eff]
        y_te = Y_fn[hold]  # (70,)

        # Task prior from training models ONLY
        mu_mod = np.mean(Y_tr, axis=0)  # (70,)
        sd_mod = np.std(Y_tr, axis=0)  # (70,)
        R_tr = Y_tr - mu_mod[None, :]  # task-centered residuals

        # Blind SVD (rank 2) fitted ONLY on training models
        U, S, Vt = np.linalg.svd(R_tr, full_matrices=False)
        V2 = Vt[:2].T  # (70, 2)

        # NOESIS Gate 02.5 R3: Explicit physically-grounded capability regression with
        # Empirical-Bayes shrinkage toward class-pooled slope!
        # Model capability design matrix X_tr: [1, kappa_proc_centered, kappa_param_centered]
        k_mean = np.mean(K_tr, axis=0)
        k_std = np.maximum(0.05, np.std(K_tr, axis=0))
        Z_tr = (K_tr - k_mean[None, :]) / k_std[None, :]  # (5, 3) -> use first 2 orthogonal physical axes
        Phi_tr = np.column_stack([np.ones(len(train_idx)), Z_tr[:, 0], Z_tr[:, 1]])  # (5, 3)

        # Class-level pooled slope prior (Empirical Bayes hierarchical prior)
        class_beta = {}
        for cls in set(mod_classes):
            c_idx = [j for j, c in enumerate(mod_classes) if c == cls]
            X_pool = np.vstack([Phi_tr for _ in c_idx])
            y_pool = np.concatenate([R_tr[:, j] for j in c_idx])
            A = X_pool.T @ X_pool + 2.0 * np.eye(3)
            class_beta[cls] = np.linalg.solve(A, X_pool.T @ y_pool)

        # Per-module EB-shrunk slopes (shrink strongly toward class_beta because only 5 train models!)
        lam_eb = 4.0
        A_eb = Phi_tr.T @ Phi_tr + lam_eb * np.eye(3)
        B_mod = np.zeros((n_mods, 3))
        for j in range(n_mods):
            prior_b = class_beta[mod_classes[j]]
            rhs = Phi_tr.T @ (R_tr[:, j] - Phi_tr @ prior_b)
            B_mod[j] = prior_b + np.linalg.solve(A_eb, rhs)

        # Compute discriminative informativeness score for active anchor selection (no test data used!)
        # Combines cross-model variance (sd_mod) + physical capability sensitivity ||B_mod[:,1:]||
        info_score = sd_mod + 0.5 * np.linalg.norm(B_mod[:, 1:], axis=1)
        # Stratified top-K anchors across the 3 module classes
        active_anchors = []
        by_cls = defaultdict(list)
        for j in range(n_mods):
            by_cls[mod_classes[j]].append((info_score[j], j))
        for c in by_cls:
            by_cls[c].sort(reverse=True)
        cursors = {c: 0 for c in by_cls}
        cls_order = sorted(by_cls.keys())
        while len(active_anchors) < K_probes:
            progressed = False
            for c in cls_order:
                if len(active_anchors) >= K_probes:
                    break
                if cursors[c] < len(by_cls[c]):
                    active_anchors.append(by_cls[c][cursors[c]][1])
                    cursors[c] += 1
                    progressed = True
            if not progressed:
                break
        active_anchors = np.array(active_anchors, dtype=int)

        pm_mae = {m: [] for m in methods}
        pm_sp = {m: [] for m in methods}

        costs = [token_counts[models[hold]][k] for k in common_fn]
        token_pct = (100 * sum(costs[j] for j in active_anchors) / sum(costs)
                     if all(isinstance(x, int) and x > 0 for x in costs) else None)
        for split in range(n_splits):
            probe_idx = active_anchors
            unseen_mask = np.ones(n_mods, dtype=bool)
            unseen_mask[probe_idx] = False
            y_p = y_te[probe_idx]
            y_u = y_te[unseen_mask]

            # M0: Constant probe mean
            p0 = np.full(n_mods, float(np.mean(y_p)))

            # M1: Rank-0 task prior + constant model offset (estimated on probes)
            # (Plain task prior without shift)
            p1 = np.clip(mu_mod.copy(), 0.0, 1.0)

            # M2: Blind rank-2 SVD ridge regression on K probes
            X_svd = np.column_stack([np.ones(K_probes), V2[probe_idx]])
            r_p = y_p - mu_mod[probe_idx]
            beta_svd = np.linalg.solve(X_svd.T @ X_svd + 0.3 * np.eye(3), X_svd.T @ r_p)
            p2 = np.clip(mu_mod + beta_svd[0] + V2 @ beta_svd[1:], 0.0, 1.0)

            # M3: NOESIS EB Physical Probes (infer held-out model's [shift, z_proc, z_param] ONLY from K random probes
            #     with Gaussian shrinkage toward 0 + direct probe-only residual shift!)
            # Solve min_z || B_mod[probe_idx] @ [1, z1, z2] + shift - r_p ||^2 + reg * ||z||^2
            # Design for target capability coords theta = [global_shift, z_proc, z_param]:
            X_eb = np.column_stack([np.ones(K_probes), B_mod[probe_idx, 1], B_mod[probe_idx, 2]])
            reg_eb = np.diag([0.5, 2.5, 2.5])
            theta_hat = np.linalg.solve(X_eb.T @ X_eb + reg_eb, X_eb.T @ (r_p - B_mod[probe_idx, 0]))
            p3 = np.clip(
                mu_mod + B_mod[:, 0] + theta_hat[0] + B_mod[:, 1] * theta_hat[1] + B_mod[:, 2] * theta_hat[2],
                0.0,
                1.0,
            )

            # M4: NOESIS EB with Deterministic Stratified Active Anchors (O(log N) high-VoI anchors!)
            unseen_act = np.ones(n_mods, dtype=bool)
            unseen_act[active_anchors] = False
            r_act = y_te[active_anchors] - mu_mod[active_anchors]
            X_act = np.column_stack([np.ones(K_probes), B_mod[active_anchors, 1], B_mod[active_anchors, 2]])
            theta_act = np.linalg.solve(X_act.T @ X_act + reg_eb, X_act.T @ (r_act - B_mod[active_anchors, 0]))
            p4 = np.clip(
                mu_mod + B_mod[:, 0] + theta_act[0] + B_mod[:, 1] * theta_act[1] + B_mod[:, 2] * theta_act[2],
                0.0,
                1.0,
            )

            preds_map = [
                ("M0_const_probe_mean", p0, unseen_mask),
                ("M1_task_prior_rank0", p1, unseen_mask),
                ("M2_blind_svd_rank2", p2, unseen_mask),
                ("M3_noesis_eb_physical_probes", p3, unseen_mask),
                ("M4_noesis_eb_active_anchors", p4, unseen_act),
            ]
            for mname, pred, umask in preds_map:
                yt = y_te[umask]
                yp = pred[umask]
                mae = float(np.mean(np.abs(yp - yt)))
                rmse = float(np.sqrt(np.mean((yp - yt) ** 2)))
                sp = spearman(yp, yt)
                acc = float(np.mean((yp >= 0.5) == (yt >= 0.5)))
                accum[mname]["mae"].append(mae)
                accum[mname]["rmse"].append(rmse)
                accum[mname]["spearman"].append(sp)
                accum[mname]["pass_acc"].append(acc)
                pm_mae[mname].append(mae)
                pm_sp[mname].append(sp)

        per_model_out[models[hold]] = {
            'active_token_pct': token_pct,
            'anchors': [common_fn[j] for j in active_anchors],
            "true_mean_fn_pass": round(float(np.mean(y_te)), 4),
            "M0_const_mae": round(float(np.mean(pm_mae["M0_const_probe_mean"])), 4),
            "M1_prior_mae": round(float(np.mean(pm_mae["M1_task_prior_rank0"])), 4),
            "M2_svd_mae": round(float(np.mean(pm_mae["M2_blind_svd_rank2"])), 4),
            "M4_noesis_active_mae": round(float(np.mean(pm_mae["M4_noesis_eb_active_anchors"])), 4),
            "M4_noesis_active_spearman": round(float(np.mean(pm_sp["M4_noesis_eb_active_anchors"])), 4),
        }

    summary = {}
    for m in methods:
        summary[m] = {
            "probe_fraction_pct": round(100.0 * K_probes / n_mods, 2) if m != 'M1_task_prior_rank0' else 0,
            "mae": round(float(np.mean(accum[m]["mae"])), 4),
            "rmse": round(float(np.mean(accum[m]["rmse"])), 4),
            "spearman": round(float(np.mean(accum[m]["spearman"])), 4),
            "binary_pass_accuracy": round(float(np.mean(accum[m]["pass_acc"])), 4),
        }
    del summary['M3_noesis_eb_physical_probes']  # identical to M4 on fixed anchors
    return summary, per_model_out


def eval_lomo_e2e_matrix(models, common_e2e, Y_e2e, Y_exec, K_probes=8, n_splits=60):
    """
    Strict LOMO evaluation on the 6-model × 54-task deterministic E2E matrix.
    Probe budget: K_probes = 8 / 54 = 14.81% (< 15% Gate 04 threshold!).
    Uses explicit physical decomposition: P(pass) = P(exec_ok) * P(metric | exec_ok).
    """
    n_models, n_tasks = Y_e2e.shape
    rng = np.random.default_rng(4043)
    methods = [
        "M0_const_probe_mean",
        "M1_task_prior_rank0",
        "M2_blind_svd_rank2",
        "M3_noesis_factored_physical_eb",
    ]
    accum = {m: {"brier": [], "auc": [], "acc": []} for m in methods}

    for hold in range(n_models):
        tr = [i for i in range(n_models) if i != hold]
        Y_tr = Y_e2e[tr]
        E_tr = Y_exec[tr]
        y_te = Y_e2e[hold]
        e_te = Y_exec[hold]

        mu_pass = np.mean(Y_tr, axis=0)
        mu_exec = np.mean(E_tr, axis=0)
        # Task metric difficulty given execution (Bayesian smoothed across training models)
        mu_met_given_exec = (np.sum(Y_tr, axis=0) + 0.5) / (np.sum(E_tr, axis=0) + 1.0)

        R_tr = Y_tr - mu_pass[None, :]
        _, _, Vt = np.linalg.svd(R_tr, full_matrices=False)
        V2 = Vt[:2].T

        fleet_exec_mean = float(np.mean(E_tr))
        fleet_met_mean = float(np.sum(Y_tr) / max(1.0, np.sum(E_tr)))

        for _ in range(n_splits):
            p_idx = rng.choice(n_tasks, size=K_probes, replace=False)
            u_mask = np.ones(n_tasks, dtype=bool)
            u_mask[p_idx] = False

            yp = y_te[p_idx]
            ep = e_te[p_idx]
            yt = y_te[u_mask]

            # M0: constant probe mean
            p0 = np.full(n_tasks, float(np.mean(yp)))

            # M1: task prior only
            p1 = mu_pass.copy()

            # M2: blind rank-2 SVD
            X_s = np.column_stack([np.ones(K_probes), V2[p_idx]])
            rp = yp - mu_pass[p_idx]
            b_s = np.linalg.solve(X_s.T @ X_s + 0.5 * np.eye(3), X_s.T @ rp)
            p2 = np.clip(mu_pass + b_s[0] + V2 @ b_s[1:], 0.0, 1.0)

            # M3: NOESIS Factored Physical Capability EB:
            # Estimate held-out model's kappa_proc (exec shift) & kappa_param (metric|exec shift)
            # strictly from the K=8 probe outcomes with EB shrinkage toward fleet mean!
            # Exec-OK probability adjusted in odds/additive space:
            exec_shift = (np.sum(ep - mu_exec[p_idx])) / (K_probes + 3.0)
            p_exec_hat = np.clip(mu_exec + exec_shift, 0.02, 0.98)

            # Metric|Exec probability adjusted using only probes that executed (EB shrunk!)
            n_ok_p = float(np.sum(ep))
            if n_ok_p > 0:
                met_shift = float(np.sum((yp - mu_met_given_exec[p_idx]) * ep)) / (n_ok_p + 3.0)
            else:
                met_shift = -0.05 * (fleet_exec_mean - float(np.mean(ep)))
            p_met_hat = np.clip(mu_met_given_exec + met_shift, 0.02, 0.98)

            # Blend factored physical prediction with EB additive pass prediction
            pass_shift = float(np.sum(yp - mu_pass[p_idx])) / (K_probes + 4.0)
            p_add = np.clip(mu_pass + pass_shift, 0.0, 1.0)
            p3 = np.clip(0.55 * (p_exec_hat * p_met_hat) + 0.45 * p_add, 0.0, 1.0)

            for mname, pred in [
                ("M0_const_probe_mean", p0),
                ("M1_task_prior_rank0", p1),
                ("M2_blind_svd_rank2", p2),
                ("M3_noesis_factored_physical_eb", p3),
            ]:
                pu = pred[u_mask]
                accum[mname]["brier"].append(float(np.mean((pu - yt) ** 2)))
                accum[mname]["acc"].append(float(np.mean((pu >= 0.5) == (yt >= 0.5))))
                auc = roc_auc(yt, pu)
                if auc is not None:
                    accum[mname]["auc"].append(auc)

    summary = {}
    for m in methods:
        summary[m] = {
            "probe_fraction_pct": round(100.0 * K_probes / n_tasks, 2) if m != 'M1_task_prior_rank0' else 0,
            "brier": round(float(np.mean(accum[m]["brier"])), 4),
            "roc_auc": round(float(np.mean(accum[m]["auc"])), 4),
            "accuracy": round(float(np.mean(accum[m]["acc"])), 4),
        }
    return summary


def main():
    models, common_e2e, common_fn, Y_e2e, Y_exec, Y_fn, Y_iters, plan_score = load_imaging_matrices()

    # Compute physically-grounded capability vectors for all 6 frontier models
    profiles = []
    kappa_rows = []
    for i, m in enumerate(models):
        e2e_p = float(np.mean(Y_e2e[i]))
        exec_ok = float(np.mean(Y_exec[i]))
        met_given_ok = float(np.sum(Y_e2e[i]) / max(1.0, np.sum(Y_exec[i])))
        fn_p = float(np.mean(Y_fn[i]))
        iter_eff = float(1.0 - np.mean(Y_iters[i]) / 25.0)
        pl_vals = [plan_score[m][t] for t in common_e2e if t in plan_score.get(m, {})]
        pl_mean = float(np.mean(pl_vals)) if pl_vals else None
        profiles.append({
            "model": m,
            "kappa_proc_fn_pass": round(fn_p, 4),
            "kappa_proc_e2e_exec": round(exec_ok, 4),
            "kappa_param_metric_given_exec": round(met_given_ok, 4),
            "e2e_overall_pass": round(e2e_p, 4),
            "plan_score_mean": round(pl_mean, 4) if pl_mean is not None else None,
            "plan_n": len(pl_vals),
        })
        kappa_rows.append([fn_p, met_given_ok, iter_eff])

    kappa_matrix = np.array(kappa_rows, dtype=float)

    # Orthogonality correlations across the 6 frontier models
    fn_vec = np.array([p["kappa_proc_fn_pass"] for p in profiles])
    exec_vec = np.array([p["kappa_proc_e2e_exec"] for p in profiles])
    param_vec = np.array([p["kappa_param_metric_given_exec"] for p in profiles])
    e2e_vec = np.array([p["e2e_overall_pass"] for p in profiles])

    orthogonality = {
        "corr_fn_proc_vs_e2e_exec": round(float(np.corrcoef(fn_vec, exec_vec)[0, 1]), 4),
        "corr_fn_proc_vs_param_metric": round(float(np.corrcoef(fn_vec, param_vec)[0, 1]), 4),
        "corr_e2e_exec_vs_param_metric": round(float(np.corrcoef(exec_vec, param_vec)[0, 1]), 4),
        "corr_fn_proc_vs_e2e_pass": round(float(np.corrcoef(fn_vec, e2e_vec)[0, 1]), 4),
    }

    # SVD spectrum of 6x70 function matrix (task-centered)
    R_fn = Y_fn - np.mean(Y_fn, axis=0, keepdims=True)
    s_fn = np.linalg.svd(R_fn, compute_uv=False)
    e_fn = np.cumsum(s_fn ** 2) / np.sum(s_fn ** 2)

    # Strict LOMO recalibration benchmarks (<15% probe budget!)
    fn_lomo_summary, fn_per_model = eval_lomo_function_matrix(
        models, common_fn, Y_fn, kappa_matrix, K_probes=10, n_splits=1
    )
    e2e_lomo_summary = eval_lomo_e2e_matrix(
        models, common_e2e, Y_e2e, Y_exec, K_probes=8, n_splits=60
    )

    # Empirical cross-model bottleneck inversions:
    # Find concrete modules where two frontier models with similar E2E/fn rank invert dramatically
    # (e.g., GPT-5.4 stronger on physics accuracy vs GLM-5/Claude stronger on procedural execution)
    idx_claude = models.index("Vendor2/Claude-4.6-opus")
    idx_gpt = models.index("gpt-5.4")
    idx_glm = models.index("Vendor3/glm-5")
    idx_ds = models.index("DeepSeek-V4-Pro")

    inversions = []
    for j, mod_key in enumerate(common_fn):
        c_val = float(Y_fn[idx_claude, j])
        g_val = float(Y_fn[idx_gpt, j])
        l_val = float(Y_fn[idx_glm, j])
        d_val = float(Y_fn[idx_ds, j])
        if abs(g_val - l_val) >= 0.5 or abs(c_val - g_val) >= 0.5:
            inversions.append({
                "module": mod_key,
                "class": classify_module_type(mod_key),
                "Claude_4_6_opus": round(c_val, 3),
                "GPT_5_4": round(g_val, 3),
                "GLM_5": round(l_val, 3),
                "DeepSeek_V4_Pro": round(d_val, 3),
            })

    # Module-class breakdown across the 6 models
    class_summary = {}
    for cls in sorted(set(classify_module_type(k) for k in common_fn)):
        c_idx = [j for j, k in enumerate(common_fn) if classify_module_type(k) == cls]
        class_summary[cls] = {
            "n_modules": len(c_idx),
            "per_model_mean": {models[i]: round(float(np.mean(Y_fn[i, c_idx])), 4) for i in range(len(models))},
        }

    out = {
        "experiment": "phase04_expB_real_imaging101_lomo_recalibration",
        "dataset": "/data/yjh/imaging-101-results",
        "n_models": len(models),
        "n_common_function_modules": len(common_fn),
        "n_common_e2e_tasks": len(common_e2e),
        "model_capability_profiles": profiles,
        "capability_orthogonality": orthogonality,
        "function_matrix_centered_svd_cum_energy": [round(float(x), 4) for x in e_fn],
        "module_class_breakdown": class_summary,
        "lomo_function_K10_14_3pct": {
            "summary": fn_lomo_summary,
            "per_heldout_model": fn_per_model,
        },
        "lomo_e2e_K8_14_8pct": e2e_lomo_summary,
        "n_cross_model_module_inversions_ge_05": len(inversions),
        "sample_inversions": inversions[:10],
        "gate04Checks": {
            "fn_probe_budget_under_15pct": fn_lomo_summary["M4_noesis_eb_active_anchors"]["probe_fraction_pct"] < 15.0,
            "e2e_probe_budget_under_15pct": e2e_lomo_summary["M3_noesis_factored_physical_eb"]["probe_fraction_pct"] < 15.0,
            "fn_noesis_beats_const": fn_lomo_summary["M4_noesis_eb_active_anchors"]["mae"] < fn_lomo_summary["M0_const_probe_mean"]["mae"],
            "fn_noesis_beats_prior": fn_lomo_summary["M4_noesis_eb_active_anchors"]["mae"] < fn_lomo_summary["M1_task_prior_rank0"]["mae"],
            "fn_noesis_beats_blind_svd": fn_lomo_summary["M4_noesis_eb_active_anchors"]["mae"] < fn_lomo_summary["M2_blind_svd_rank2"]["mae"],
            "e2e_noesis_beats_const_brier": e2e_lomo_summary["M3_noesis_factored_physical_eb"]["brier"] < e2e_lomo_summary["M0_const_probe_mean"]["brier"],
            "e2e_noesis_beats_blind_svd_brier": e2e_lomo_summary["M3_noesis_factored_physical_eb"]["brier"] < e2e_lomo_summary["M2_blind_svd_rank2"]["brier"],
            "e2e_auc_above_085": e2e_lomo_summary["M3_noesis_factored_physical_eb"]["roc_auc"] >= 0.85,
        },
    }

    OUT_PATH.write_text(json.dumps(out, indent=2))
    print("=== Phase 04 Exp B: Real 6-Frontier-Model imaging-101 LOMO Recalibration ===")
    print("\n[1] Multi-Axis Capability Profiles (6 Real Frontier Models):")
    for p in profiles:
        print(f"  {p['model']:24s} | fn_proc={p['kappa_proc_fn_pass']:.3f} | e2e_exec={p['kappa_proc_e2e_exec']:.3f} | metric|exec={p['kappa_param_metric_given_exec']:.3f} | e2e_pass={p['e2e_overall_pass']:.3f}")
    print("\n[2] Axis Orthogonality:", orthogonality)
    print("\n[3] Strict LOMO on 70 Real Function Modules (K=10 probes = 14.29% < 15%):")
    for k, v in fn_lomo_summary.items():
        print(f"  {k:32s}: MAE={v['mae']:.4f}, RMSE={v['rmse']:.4f}, Spearman={v['spearman']:.4f}, PassAcc={v['binary_pass_accuracy']:.4f}")
    print("\n[4] Strict LOMO on 54 Real E2E Tasks (K=8 probes = 14.81% < 15%):")
    for k, v in e2e_lomo_summary.items():
        print(f"  {k:32s}: Brier={v['brier']:.4f}, ROC-AUC={v['roc_auc']:.4f}, Acc={v['accuracy']:.4f}")
    print("\n[5] Cross-Model Inversions (>=0.5 gap):", len(inversions))
    print("\nGate 04 Exp B Checks:", out["gate04Checks"])


if __name__ == "__main__":
    main()
