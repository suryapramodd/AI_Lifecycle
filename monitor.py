"""Monitoring: prediction error + data drift on new batches, and automatic retraining."""
import json
from datetime import datetime

import oracledb

import data_io
import db
import ml_engine
import services


def run_check(deployment_id, version_id, auto_retrain=True):
    dep = db.query("SELECT d.deployment_id, d.mv_id, d.project_id, d.status, e.dataset_version_id, e.algorithm, e.hyperparams "
                   "FROM deployments d JOIN model_versions mv ON mv.mv_id=d.mv_id "
                   "JOIN experiments e ON e.experiment_id=mv.experiment_id WHERE d.deployment_id=:d",
                   {"d": deployment_id})
    if not dep or dep[0]["status"] != "ACTIVE":
        raise ValueError("Deployment not found or no longer active.")
    dep = dep[0]
    pipe, stats = ml_engine.load_model(dep["mv_id"])
    df = ml_engine.load_frame(version_id)
    error = float((pipe.predict(df[ml_engine.FEATURES]) != df[ml_engine.TARGET]).mean())
    shifts = {f: abs(df[f].mean() - stats["mean"][f]) / max(stats["std"][f], 1e-9) for f in ml_engine.FEATURES}
    worst = max(shifts, key=shifts.get)
    log_id = db.insert(
        "INSERT INTO monitoring_logs(deployment_id, dataset_version_id, batch_size, error_rate, drift_score, drifted_feature) "
        "VALUES (:d,:v,:n,:e,:s,:f) RETURNING log_id INTO :new_id",
        {"d": deployment_id, "v": version_id, "n": len(df), "e": round(error, 5),
         "s": round(float(shifts[worst]), 4), "f": worst})
    log = db.query("SELECT * FROM monitoring_logs WHERE log_id=:l", {"l": log_id})[0]
    result = {"log": log, "feature_shifts": {k: round(float(v), 3) for k, v in shifts.items()}, "retrained": None}
    if log["alert_level"] == "CRITICAL" and auto_retrain:
        result["retrained"] = retrain(dep, version_id)
    return result


def retrain(dep, new_version_id):
    """Merge original + drifted data inside Oracle, train a challenger, deploy it (old one is archived)."""
    ds = db.query("SELECT dataset_id FROM dataset_versions WHERE version_id=:v", {"v": new_version_id})[0]["dataset_id"]
    with db.transaction() as cur:
        out = cur.var(oracledb.NUMBER)
        cur.callproc("sp_create_dataset_version",
                     [ds, f"Auto-merge of versions {dep['dataset_version_id']} + {new_version_id} (drift retrain)", out])
        merged = int(out.getvalue())
        cur.execute("INSERT INTO env_measurements(version_id, recorded_at, pm25, pm10, temperature, humidity, wind_speed) "
                    "SELECT :n, recorded_at, pm25, pm10, temperature, humidity, wind_speed FROM env_measurements "
                    "WHERE version_id IN (:a, :b)", {"n": merged, "a": dep["dataset_version_id"], "b": new_version_id})
        cur.callproc("sp_refresh_row_count", [merged])
    res = ml_engine.train_and_register(dep["project_id"], merged, dep["algorithm"],
                                       json.loads(dep["hyperparams"]), "AUTO_RETRAIN")
    res["deployment_id"] = services.deploy(res["mv_id"])
    res["merged_version_id"] = merged
    return res


def simulate(deployment_id, drift="none", n=1500, auto_retrain=True):
    ds = db.query("SELECT dv.dataset_id FROM deployments d JOIN model_versions mv ON mv.mv_id=d.mv_id "
                  "JOIN experiments e ON e.experiment_id=mv.experiment_id "
                  "JOIN dataset_versions dv ON dv.version_id=e.dataset_version_id WHERE d.deployment_id=:d",
                  {"d": deployment_id})
    if not ds:
        raise ValueError("Deployment not found")
    rows = data_io.generate(n, start=datetime(2025, 1, 1), drift=drift)
    vid = services.create_version(ds[0]["dataset_id"], rows, f"Simulated live batch ({n} rows, drift={drift})")
    out = run_check(deployment_id, vid, auto_retrain)
    out["batch_version_id"] = vid
    return out
