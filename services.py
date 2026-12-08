"""Lifecycle operations: datasets, versions, deployment. Heavy lifting is delegated to PL/SQL."""
import oracledb

import data_io
import db
import ml_engine

INSERT_ROWS = ("INSERT INTO env_measurements(version_id, recorded_at, pm25, pm10, temperature, humidity, wind_speed) "
               "VALUES (:1,:2,:3,:4,:5,:6,:7)")
DEFAULT_PROJECT = "Environmental Monitoring - Air Quality Prediction"


def create_version(dataset_id, rows, notes):
    with db.transaction() as cur:
        out = cur.var(oracledb.NUMBER)
        cur.callproc("sp_create_dataset_version", [dataset_id, notes, out])
        vid = int(out.getvalue())
        cur.executemany(INSERT_ROWS, [(vid,) + tuple(r) for r in rows])
        cur.callproc("sp_refresh_row_count", [vid])
    return vid


def seed_default(n=3000):
    p = db.query("SELECT project_id FROM ai_projects WHERE project_name=:n", {"n": DEFAULT_PROJECT})
    pid = p[0]["project_id"] if p else db.insert(
        "INSERT INTO ai_projects(project_name, description, problem_type) VALUES (:n,:d,'CLASSIFICATION') "
        "RETURNING project_id INTO :new_id",
        {"n": DEFAULT_PROJECT, "d": "Predict pollution level (GOOD / MODERATE / POOR) from PM10, temperature, "
                                     "humidity, wind speed and time. Retrains when patterns drift."})
    d = db.query("SELECT dataset_id FROM datasets WHERE project_id=:p", {"p": pid})
    did = d[0]["dataset_id"] if d else db.insert(
        "INSERT INTO datasets(project_id, dataset_name, source, description) VALUES (:p,'Air quality readings',"
        "'Synthetic generator / CSV upload','PM2.5, PM10, temperature, humidity, wind speed, timestamp') "
        "RETURNING dataset_id INTO :new_id", {"p": pid})
    v = db.query("SELECT COUNT(*) c FROM dataset_versions WHERE dataset_id=:d", {"d": did})[0]["c"]
    vid = None if v else create_version(did, data_io.generate(n, seed=42), f"Initial synthetic load ({n} rows)")
    return {"project_id": pid, "dataset_id": did, "version_id": vid}


def deploy(mv_id):
    r = db.query("SELECT accuracy FROM v_model_registry WHERE mv_id=:m", {"m": mv_id})
    if not r:
        raise ValueError("Model version not found")
    with db.transaction() as cur:
        out = cur.var(oracledb.NUMBER)
        cur.callproc("sp_deploy_model", [mv_id, round(1 - r[0]["accuracy"], 5), out])
        return int(out.getvalue())


def archive(mv_id):
    n = db.execute("UPDATE model_versions SET status='ARCHIVED' WHERE mv_id=:m AND status='TRAINED'", {"m": mv_id})
    if not n:
        raise ValueError("Only models in TRAINED status can be archived.")


def retire(mv_id):
    with db.transaction() as cur:
        cur.callproc("sp_retire_model", [mv_id])


def train_baselines(project_id, version_id):
    return [ml_engine.train_and_register(project_id, version_id, a, None, "BASELINE") for a in ml_engine.ALGORITHMS]
