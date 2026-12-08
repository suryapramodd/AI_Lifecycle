"""Self-learning recommender: learns from the experiments stored in Oracle."""
import itertools
import json

import numpy as np
from sklearn.ensemble import RandomForestRegressor

import db
from ml_engine import ALGORITHMS

PARAM_KEYS = ["n_estimators", "max_depth", "min_samples_split", "C", "n_neighbors", "learning_rate"]
MIN_FOR_MODEL = 6  # below this many experiments the recommender explores heuristically


def canon(params):
    p = json.loads(params) if isinstance(params, str) else (params or {})
    return json.dumps({k: (float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                       for k, v in sorted(p.items())})


def vec(algorithm, params):
    p = json.loads(params) if isinstance(params, str) else params
    onehot = [1.0 if algorithm == a else 0.0 for a in ALGORITHMS]
    nums = [30.0 if (k == "max_depth" and p.get(k, 0) is None) else float(p.get(k) or 0) for k in PARAM_KEYS]
    return onehot + nums


def candidates():
    for algo, spec in ALGORITHMS.items():
        keys = list(spec["grid"])
        for combo in itertools.product(*(spec["grid"][k] for k in keys)):
            yield algo, dict(zip(keys, combo))


def generate(project_id, k=3):
    exps = db.query("SELECT algorithm, hyperparams, f1_score FROM experiments "
                    "WHERE project_id=:p AND f1_score IS NOT NULL", {"p": project_id})
    if not exps:
        raise ValueError("Run at least one experiment first - the recommender learns from past results.")
    tried = {(e["algorithm"], canon(e["hyperparams"])) for e in exps}
    todo = [(a, p) for a, p in candidates() if (a, canon(p)) not in tried]
    best = max(exps, key=lambda e: e["f1_score"])
    picks = []

    if not todo:
        return []
    if len(exps) >= MIN_FOR_MODEL:
        reg = RandomForestRegressor(n_estimators=200, random_state=0)
        reg.fit([vec(e["algorithm"], e["hyperparams"]) for e in exps], [e["f1_score"] for e in exps])
        preds = reg.predict([vec(a, p) for a, p in todo])
        per_algo = {}
        for i in np.argsort(-preds):
            a, p = todo[i]
            if per_algo.get(a, 0) >= 2:
                continue
            per_algo[a] = per_algo.get(a, 0) + 1
            picks.append((a, p, float(preds[i]),
                          f"Surrogate model trained on {len(exps)} past experiments predicts F1 ~ {preds[i]:.3f} "
                          f"(best so far {best['f1_score']:.3f} with {best['algorithm']})."))
            if len(picks) == k:
                break
    else:
        seen_algos = {e["algorithm"] for e in exps}
        for a, spec in ALGORITHMS.items():            # 1) explore algorithms never tried
            if a not in seen_algos and len(picks) < k:
                picks.append((a, dict(spec["defaults"]), None,
                              f"{a} has no experiments yet - exploring it with default settings."))
        bp = json.loads(best["hyperparams"])           # 2) tweak the best configuration
        for a, p in todo:
            if len(picks) >= k:
                break
            if a == best["algorithm"] and sum(p[x] != bp.get(x) for x in p) == 1:
                picks.append((a, p, None, f"Neighbour of the best configuration so far ({a}, F1 {best['f1_score']:.3f})."))

    with db.transaction() as cur:
        cur.execute("UPDATE recommendations SET status='DISMISSED' WHERE project_id=:p AND status='NEW'", {"p": project_id})
        for a, p, f1, reason in picks:
            cur.execute("INSERT INTO recommendations(project_id, algorithm, hyperparams, predicted_f1, reason) "
                        "VALUES (:p,:a,:h,:f,:r)",
                        {"p": project_id, "a": a, "h": json.dumps(p),
                         "f": None if f1 is None else round(min(max(f1, 0), 1), 5), "r": reason[:400]})
    return db.query("SELECT rec_id, algorithm, hyperparams, predicted_f1, reason, status FROM recommendations "
                    "WHERE project_id=:p AND status='NEW' ORDER BY rec_id", {"p": project_id})
