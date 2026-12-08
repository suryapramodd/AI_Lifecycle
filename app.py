"""Flask API + dashboard for the AI Model Lifecycle framework (Oracle is the only database)."""
import json

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

import data_io
import db
import ml_engine
import monitor
import recommender
import services
import quality

app = Flask(__name__)
TABLES = ["ai_projects", "datasets", "dataset_versions", "env_measurements", "ml_models", "experiments",
          "model_versions", "deployments", "monitoring_logs", "recommendations", "audit_log", "v_model_registry", "quality_projects", "quality_datasets", "quality_samples", "quality_models", "quality_checks",
          "quality_deployments", "quality_recommendations", "quality_audit"]


def body():
    return request.get_json(silent=True) or {}


def pid():
    v = request.args.get("project_id") or body().get("project_id")
    if not v:
        raise ValueError("project_id is required")
    return int(v)


@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    return jsonify(error=str(e)), (400 if isinstance(e, (ValueError, KeyError)) else 500)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        return jsonify(db.server_info())
    except Exception as e:
        return jsonify(connected=False, error=str(e))


@app.get("/api/algorithms")
def algorithms():
    return jsonify(ml_engine.catalogue())


# ---------- projects, datasets, versions ----------
@app.post("/api/seed")
def seed():
    return jsonify(services.seed_default(int(body().get("rows", 3000))))


@app.get("/api/projects")
def projects():
    return jsonify(db.query("SELECT * FROM ai_projects ORDER BY project_id"))


@app.post("/api/projects")
def add_project():
    b = body()
    new = db.insert("INSERT INTO ai_projects(project_name, description) VALUES (:n,:d) RETURNING project_id INTO :new_id",
                    {"n": b["project_name"].strip(), "d": b.get("description")})
    return jsonify(project_id=new)


@app.get("/api/datasets")
def datasets():
    return jsonify(db.query("SELECT * FROM datasets WHERE project_id=:p ORDER BY dataset_id", {"p": pid()}))


@app.post("/api/datasets")
def add_dataset():
    b = body()
    new = db.insert("INSERT INTO datasets(project_id, dataset_name, source, description) VALUES (:p,:n,:s,:d) "
                    "RETURNING dataset_id INTO :new_id",
                    {"p": b["project_id"], "n": b["dataset_name"].strip(), "s": b.get("source"), "d": b.get("description")})
    return jsonify(dataset_id=new)


@app.get("/api/versions")
def versions():
    return jsonify(db.query(
        "SELECT v.version_id, v.dataset_id, d.dataset_name, v.version_no, v.row_count, v.notes, v.created_at "
        "FROM dataset_versions v JOIN datasets d ON d.dataset_id=v.dataset_id WHERE d.project_id=:p "
        "ORDER BY v.version_id DESC", {"p": pid()}))


@app.post("/api/versions")
def add_version():
    f = request.form
    dataset_id = int(f["dataset_id"])
    if "file" in request.files and request.files["file"].filename:
        rows = data_io.parse_csv(request.files["file"])
        notes = f.get("notes") or f"CSV upload: {request.files['file'].filename}"
    else:
        n, drift = int(f.get("rows", 2000)), f.get("drift", "none")
        rows = data_io.generate(n, drift=drift)
        notes = f.get("notes") or f"Synthetic data ({n} rows, drift={drift})"
    return jsonify(version_id=services.create_version(dataset_id, rows, notes), rows=len(rows))


# ---------- training, registry, lifecycle ----------
@app.post("/api/train")
def train():
    b = body()
    return jsonify(ml_engine.train_and_register(int(b["project_id"]), int(b["dataset_version_id"]),
                                                b["algorithm"], b.get("params"), "MANUAL"))


@app.post("/api/train-all")
def train_all():
    b = body()
    return jsonify(services.train_baselines(int(b["project_id"]), int(b["dataset_version_id"])))


@app.get("/api/experiments")
def experiments():
    return jsonify(db.query("SELECT experiment_id, dataset_version_id, algorithm, hyperparams, accuracy, precision_score, "
                            "recall_score, f1_score, training_time_sec, trigger_source, run_at FROM experiments "
                            "WHERE project_id=:p ORDER BY experiment_id", {"p": pid()}))


@app.get("/api/registry")
def registry():
    return jsonify(db.query("SELECT mv_id, algorithm, version_no, status, dataset_version_id, accuracy, precision_score, "
                            "recall_score, f1_score, training_time_sec, trigger_source, hyperparams, created_at "
                            "FROM v_model_registry WHERE project_id=:p ORDER BY f1_score DESC, mv_id DESC", {"p": pid()}))


@app.post("/api/deploy")
def deploy():
    return jsonify(deployment_id=services.deploy(int(body()["mv_id"])))


@app.post("/api/models/<int:mv_id>/archive")
def archive(mv_id):
    services.archive(mv_id)
    return jsonify(ok=True)


@app.post("/api/models/<int:mv_id>/retire")
def retire(mv_id):
    services.retire(mv_id)
    return jsonify(ok=True)


@app.get("/api/deployments")
def deployments():
    return jsonify(db.query(
        "SELECT d.deployment_id, d.mv_id, m.algorithm, mv.version_no, d.baseline_error, d.status, d.deployed_at, d.retired_at "
        "FROM deployments d JOIN model_versions mv ON mv.mv_id=d.mv_id JOIN ml_models m ON m.model_id=mv.model_id "
        "WHERE d.project_id=:p ORDER BY d.deployment_id DESC", {"p": pid()}))


# ---------- recommendations (self-learning) ----------
@app.post("/api/recommendations/generate")
def rec_generate():
    return jsonify(recommender.generate(pid()))


@app.get("/api/recommendations")
def recs():
    return jsonify(db.query("SELECT rec_id, algorithm, hyperparams, predicted_f1, reason, status, created_at "
                            "FROM recommendations WHERE project_id=:p ORDER BY rec_id DESC", {"p": pid()}))


@app.post("/api/recommendations/<int:rec_id>/apply")
def rec_apply(rec_id):
    r = db.query("SELECT project_id, algorithm, hyperparams FROM recommendations WHERE rec_id=:r AND status='NEW'", {"r": rec_id})
    if not r:
        raise ValueError("Recommendation not found or already handled.")
    res = ml_engine.train_and_register(r[0]["project_id"], int(body()["dataset_version_id"]), r[0]["algorithm"],
                                       json.loads(r[0]["hyperparams"]), "RECOMMENDATION")
    db.execute("UPDATE recommendations SET status='APPLIED' WHERE rec_id=:r", {"r": rec_id})
    return jsonify(res)


@app.post("/api/recommendations/<int:rec_id>/dismiss")
def rec_dismiss(rec_id):
    db.execute("UPDATE recommendations SET status='DISMISSED' WHERE rec_id=:r AND status='NEW'", {"r": rec_id})
    return jsonify(ok=True)


@app.get("/api/version-ranking")
def version_ranking():
    """Which dataset version has produced the best models so far (learned from experiments in Oracle)."""
    rows = db.query(
        "SELECT e.dataset_version_id, d.dataset_name, dv.version_no, dv.row_count, dv.notes, COUNT(*) runs, "
        "ROUND(AVG(e.f1_score),4) avg_f1, ROUND(MAX(e.f1_score),4) best_f1, ROUND(AVG(e.accuracy),4) avg_accuracy "
        "FROM experiments e JOIN dataset_versions dv ON dv.version_id=e.dataset_version_id "
        "JOIN datasets d ON d.dataset_id=dv.dataset_id WHERE e.project_id=:p "
        "GROUP BY e.dataset_version_id, d.dataset_name, dv.version_no, dv.row_count, dv.notes "
        "ORDER BY AVG(e.f1_score) DESC, MAX(e.f1_score) DESC", {"p": pid()})
    for i, r in enumerate(rows):
        r["recommended"] = "YES" if i == 0 else ""
    return jsonify(rows)


# ---------- monitoring ----------
@app.post("/api/monitor/simulate")
def mon_simulate():
    b = body()
    return jsonify(monitor.simulate(int(b["deployment_id"]), b.get("drift", "none"), int(b.get("rows", 1500)),
                                    bool(b.get("auto_retrain", True))))


@app.post("/api/monitor/check")
def mon_check():
    b = body()
    return jsonify(monitor.run_check(int(b["deployment_id"]), int(b["dataset_version_id"]), bool(b.get("auto_retrain", True))))


@app.get("/api/monitoring")
def monitoring():
    return jsonify(db.query(
        "SELECT l.log_id, l.deployment_id, l.dataset_version_id, l.checked_at, l.batch_size, l.error_rate, l.drift_score, "
        "l.drifted_feature, l.alert_level, l.message, d.baseline_error FROM monitoring_logs l "
        "JOIN deployments d ON d.deployment_id=l.deployment_id WHERE d.project_id=:p ORDER BY l.log_id", {"p": pid()}))


@app.post("/api/predict")
def predict():
    b = body()
    d = db.query("SELECT mv_id FROM deployments WHERE project_id=:p AND status='ACTIVE'", {"p": b["project_id"]})
    if not d:
        raise ValueError("No model is deployed for this project yet.")
    out = ml_engine.predict(d[0]["mv_id"], b["features"])
    out["mv_id"] = d[0]["mv_id"]
    return jsonify(out)


# ---------- dashboard + database browser ----------
@app.get("/api/summary")
def summary():
    p = pid()
    q = lambda sql: db.query(sql, {"p": p})[0]
    counts = q("SELECT (SELECT COUNT(*) FROM datasets WHERE project_id=:p) datasets, "
               "(SELECT COUNT(*) FROM dataset_versions v JOIN datasets d ON d.dataset_id=v.dataset_id WHERE d.project_id=:p) versions, "
               "(SELECT COUNT(*) FROM experiments WHERE project_id=:p) experiments, "
               "(SELECT COUNT(*) FROM v_model_registry WHERE project_id=:p) models, "
               "(SELECT COUNT(*) FROM recommendations WHERE project_id=:p AND status='NEW') open_recs FROM dual")
    status = db.query("SELECT status, COUNT(*) n FROM v_model_registry WHERE project_id=:p GROUP BY status", {"p": p})
    active = db.query("SELECT d.deployment_id, m.algorithm, mv.version_no, d.baseline_error, d.deployed_at "
                      "FROM deployments d JOIN model_versions mv ON mv.mv_id=d.mv_id JOIN ml_models m ON m.model_id=mv.model_id "
                      "WHERE d.project_id=:p AND d.status='ACTIVE'", {"p": p})
    alert = db.query("SELECT * FROM (SELECT l.alert_level, l.message, l.checked_at FROM monitoring_logs l "
                     "JOIN deployments d ON d.deployment_id=l.deployment_id WHERE d.project_id=:p ORDER BY l.log_id DESC) "
                     "WHERE ROWNUM=1", {"p": p})
    return jsonify(counts=counts, status=status, active=active[0] if active else None, last_alert=alert[0] if alert else None)


@app.get("/api/tables")
def tables():
    out = []
    for t in TABLES:
        try:
            n = db.query(f"SELECT COUNT(*) n FROM {t}")[0]["n"]
        except Exception:  # table not created yet (e.g. water/soil migration not run)
            n = "missing"
        out.append({"name": t, "rows": n, "kind": "VIEW" if t.startswith("v_") else "TABLE"})
    return jsonify(out)


@app.get("/api/tables/<name>")
def table_rows(name):
    if name not in TABLES:
        raise ValueError("Unknown table")
    cols = [c["column_name"] for c in db.query(
        "SELECT column_name FROM user_tab_columns WHERE table_name=:t AND data_type <> 'BLOB' ORDER BY column_id",
        {"t": name.upper()})]
    rows = db.query(f"SELECT * FROM (SELECT {', '.join(cols)} FROM {name} ORDER BY 1 DESC) WHERE ROWNUM <= 100")
    return jsonify(columns=[c.lower() for c in cols], rows=rows)


@app.get("/api/audit")
def audit():
    return jsonify(db.query("SELECT * FROM (SELECT audit_id, table_name, record_id, action, old_value, new_value, changed_at "
                            "FROM audit_log ORDER BY audit_id DESC) WHERE ROWNUM <= 50"))


# ---------- water and soil quality lifecycles (same pages/features as air, separate Oracle tables) ----------
def qpid(kind):
    """Project for a water/soil request: ?project_id=, JSON body or form field; defaults to the type's first project."""
    v = request.args.get("project_id") or request.form.get("project_id") or body().get("project_id")
    return quality.resolve(kind, int(v) if v else None)


@app.get('/api/quality/<kind>/projects')
def quality_projects(kind):
    quality.resolve(kind)  # makes sure the type has at least one project
    return jsonify(quality.projects(kind))

@app.post('/api/quality/<kind>/projects')
def quality_add_project(kind):
    b = body()
    return jsonify(quality.add_project(kind, b.get('project_name'), b.get('description')))

@app.get('/api/quality/specs')
def quality_specs():
    return jsonify(quality.SPECS)

@app.get('/api/quality/algorithms')
def quality_algorithms():
    return jsonify(quality.catalogue())

@app.get('/api/quality/<kind>/datasets')
def quality_datasets(kind):
    return jsonify(quality.datasets(kind, qpid(kind)))

@app.get('/api/quality/<kind>/models')
def quality_models(kind):
    return jsonify(quality.models(kind, qpid(kind)))

@app.get('/api/quality/<kind>/summary')
def quality_summary(kind):
    return jsonify(quality.summary(kind, qpid(kind)))

@app.post('/api/quality/<kind>/upload')
def quality_upload(kind):
    f = request.files.get('file')
    return jsonify(quality.upload(kind, f, request.form.get('name') or (f.filename if f else 'CSV'), request.form.get('notes'), qpid(kind)))

@app.post('/api/quality/<kind>/demo')
def quality_demo(kind):
    b = body()
    return jsonify(quality.demo(kind, int(b.get('rows', 450)), b.get('drift', 'none'), qpid(kind)))

@app.post('/api/quality/<kind>/train')
def quality_train(kind):
    b = body()
    return jsonify(quality.train(kind, int(b['dataset_id']), b['algorithm'], b.get('params'), 'MANUAL'))

@app.post('/api/quality/<kind>/train-all')
def quality_train_all(kind):
    return jsonify(quality.train_all(kind, int(body()['dataset_id'])))

@app.post('/api/quality/<kind>/deploy')
def quality_deploy(kind):
    return jsonify(quality.deploy(kind, int(body()['model_id'])))

@app.post('/api/quality/<kind>/models/<int:model_id>/archive')
def quality_archive(kind, model_id):
    return jsonify(quality.archive(kind, model_id))

@app.post('/api/quality/<kind>/models/<int:model_id>/retire')
def quality_retire(kind, model_id):
    return jsonify(quality.retire(kind, model_id))

@app.get('/api/quality/<kind>/deployments')
def quality_deployments(kind):
    return jsonify(quality.deployments(kind, qpid(kind)))

@app.post('/api/quality/<kind>/predict')
def quality_predict(kind):
    return jsonify(quality.predict(kind, body().get('features') or {}, qpid(kind)))

@app.post('/api/quality/<kind>/monitor')
def quality_monitor(kind):
    b = body()
    return jsonify(quality.monitor(kind, int(b['dataset_id']), bool(b.get('auto_retrain', False)), qpid(kind)))

@app.post('/api/quality/<kind>/monitor/simulate')
def quality_simulate(kind):
    b = body()
    return jsonify(quality.simulate(kind, b.get('drift', 'none'), int(b.get('rows', 600)), bool(b.get('auto_retrain', True)), qpid(kind)))

@app.get('/api/quality/<kind>/monitoring')
def quality_monitoring(kind):
    return jsonify(quality.monitoring(kind, qpid(kind)))

@app.get('/api/quality/<kind>/recommendations')
def quality_recs(kind):
    return jsonify(quality.recommendations(kind, qpid(kind)))

@app.post('/api/quality/<kind>/recommendations/generate')
def quality_recs_generate(kind):
    return jsonify(quality.recommend(kind, qpid(kind)))

@app.post('/api/quality/<kind>/recommendations/<int:rec_id>/apply')
def quality_rec_apply(kind, rec_id):
    return jsonify(quality.apply_rec(kind, rec_id, int(body()['dataset_id'])))

@app.post('/api/quality/<kind>/recommendations/<int:rec_id>/dismiss')
def quality_rec_dismiss(kind, rec_id):
    return jsonify(quality.dismiss_rec(kind, rec_id))

@app.get('/api/quality/<kind>/version-ranking')
def quality_version_ranking(kind):
    return jsonify(quality.version_ranking(kind, qpid(kind)))

@app.get('/api/quality/<kind>/audit')
def quality_audit(kind):
    return jsonify(quality.audit(kind))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
