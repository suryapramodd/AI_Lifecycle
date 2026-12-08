"""Model training, evaluation, registration (all artefacts live in Oracle) and prediction."""
import json
import pickle
import time

import numpy as np
import oracledb
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

import db

FEATURES = ["pm10", "temperature", "humidity", "wind_speed", "hour", "month"]
TARGET = "pollution_level"

ALGORITHMS = {
    "RandomForest": dict(cls=RandomForestClassifier, seeded=True,
                         defaults={"n_estimators": 100, "max_depth": 10},
                         grid={"n_estimators": [50, 100, 200], "max_depth": [5, 10, None]}),
    "DecisionTree": dict(cls=DecisionTreeClassifier, seeded=True,
                         defaults={"max_depth": 5, "min_samples_split": 2},
                         grid={"max_depth": [3, 5, 10, None], "min_samples_split": [2, 5, 10]}),
    "LogisticRegression": dict(cls=LogisticRegression, seeded=False, extra={"max_iter": 1000},
                               defaults={"C": 1.0}, grid={"C": [0.1, 1.0, 10.0]}),
    "KNN": dict(cls=KNeighborsClassifier, seeded=False,
                defaults={"n_neighbors": 5}, grid={"n_neighbors": [3, 5, 9, 15]}),
    "GradientBoosting": dict(cls=GradientBoostingClassifier, seeded=True,
                             defaults={"n_estimators": 100, "learning_rate": 0.1},
                             grid={"n_estimators": [50, 100, 150], "learning_rate": [0.05, 0.1, 0.2]}),
}


def catalogue():
    return {k: {"defaults": v["defaults"], "grid": v["grid"]} for k, v in ALGORITHMS.items()}


def build(algorithm, params):
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm '{algorithm}'")
    spec = ALGORITHMS[algorithm]
    allowed = set(spec["grid"]) | set(spec["defaults"])
    kw = {k: v for k, v in (params or spec["defaults"]).items() if k in allowed}
    kw.update(spec.get("extra", {}))
    if spec["seeded"]:
        kw["random_state"] = 42
    return Pipeline([("scale", StandardScaler()), ("model", spec["cls"](**kw))]), kw


def load_frame(version_id):
    rows = db.query("SELECT recorded_at, pm10, temperature, humidity, wind_speed, pollution_level "
                    "FROM env_measurements WHERE version_id = :v", {"v": version_id})
    if not rows:
        raise ValueError("This dataset version has no rows.")
    df = pd.DataFrame(rows)
    ts = pd.to_datetime(df["recorded_at"])
    df["hour"], df["month"] = ts.dt.hour, ts.dt.month
    df = df.rename(columns={"pollution_level": TARGET}).dropna(subset=FEATURES + [TARGET])
    return df


def train_and_register(project_id, dataset_version_id, algorithm, params=None, source="MANUAL"):
    pipe, kw = build(algorithm, params)
    df = load_frame(dataset_version_id)
    if len(df) < 100 or df[TARGET].nunique() < 2:
        raise ValueError("Need at least 100 rows and 2 pollution classes to train.")
    X, y = df[FEATURES], df[TARGET]
    strat = y if y.value_counts().min() >= 2 else None
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42, stratify=strat)
    t0 = time.perf_counter()
    pipe.fit(Xtr, ytr)
    train_time = time.perf_counter() - t0
    pred = pipe.predict(Xte)
    m = dict(accuracy=accuracy_score(yte, pred),
             precision_score=precision_score(yte, pred, average="weighted", zero_division=0),
             recall_score=recall_score(yte, pred, average="weighted", zero_division=0),
             f1_score=f1_score(yte, pred, average="weighted", zero_division=0))
    stats = {"mean": Xtr.mean().to_dict(), "std": Xtr.std().replace(0, 1e-9).to_dict(),
             "classes": list(pipe.classes_), "features": FEATURES}
    blob = pickle.dumps(pipe)

    with db.transaction() as cur:
        cur.execute("SELECT model_id FROM ml_models WHERE project_id=:p AND algorithm=:a",
                    {"p": project_id, "a": algorithm})
        row = cur.fetchone()
        model_id = row[0] if row else db.insert_returning(
            cur, "INSERT INTO ml_models(project_id, algorithm, model_name) VALUES (:p,:a,:n) "
                 "RETURNING model_id INTO :new_id",
            {"p": project_id, "a": algorithm, "n": f"{algorithm} air-quality classifier"})
        exp_id = db.insert_returning(
            cur, "INSERT INTO experiments(project_id, dataset_version_id, algorithm, hyperparams, accuracy, "
                 "precision_score, recall_score, f1_score, training_time_sec, train_rows, test_rows, trigger_source) "
                 "VALUES (:p,:v,:a,:h,:acc,:pr,:rc,:f1,:t,:ntr,:nte,:src) RETURNING experiment_id INTO :new_id",
            {"p": project_id, "v": dataset_version_id, "a": algorithm, "h": json.dumps(kw),
             "acc": round(m["accuracy"], 5), "pr": round(m["precision_score"], 5),
             "rc": round(m["recall_score"], 5), "f1": round(m["f1_score"], 5),
             "t": round(train_time, 4), "ntr": len(Xtr), "nte": len(Xte), "src": source})
        cur.execute("SELECT NVL(MAX(version_no),0)+1 FROM model_versions WHERE model_id=:m", {"m": model_id})
        vno = int(cur.fetchone()[0])
        cur.setinputsizes(blob=oracledb.DB_TYPE_BLOB)
        mv_id = db.insert_returning(
            cur, "INSERT INTO model_versions(model_id, experiment_id, version_no, model_blob, feature_stats) "
                 "VALUES (:m,:e,:v,:blob,:st) RETURNING mv_id INTO :new_id",
            {"m": model_id, "e": exp_id, "v": vno, "blob": blob, "st": json.dumps(stats)})
    return {"experiment_id": exp_id, "mv_id": mv_id, "algorithm": algorithm, "version_no": vno,
            "params": kw, "training_time_sec": round(train_time, 4), **{k: round(v, 4) for k, v in m.items()}}


def load_model(mv_id):
    rows = db.query("SELECT model_blob, feature_stats FROM model_versions WHERE mv_id=:i", {"i": mv_id})
    if not rows:
        raise ValueError("Model version not found")
    return pickle.loads(rows[0]["model_blob"]), json.loads(rows[0]["feature_stats"])


def predict(mv_id, f):
    pipe, stats = load_model(mv_id)
    X = pd.DataFrame([{k: float(f[k]) for k in FEATURES}])
    label = pipe.predict(X)[0]
    proba = dict(zip(pipe.classes_, np.round(pipe.predict_proba(X)[0], 4).tolist()))
    return {"prediction": label, "probabilities": proba}
