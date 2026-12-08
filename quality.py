"""Water / soil quality lifecycle. Mirrors the air lifecycle (versions, experiments, registry, deployments,
drift monitoring + auto-retrain, recommendations, audit) but is fully independent of the air tables."""
import itertools
import json
import pickle
import time
import numpy as np
import pandas as pd
import oracledb
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import db
import recommender
from ml_engine import ALGORITHMS
from generate_quality_datasets import generate as _generate

SPECS = {
    'water': {'features': ['ph', 'turbidity', 'dissolved_oxygen', 'tds', 'temperature', 'conductivity'], 'target': 'quality',
              'units': ['pH', 'NTU', 'mg/L', 'mg/L', '°C', 'µS/cm']},
    'soil': {'features': ['ph', 'nitrogen', 'phosphorus', 'potassium', 'moisture', 'temperature'], 'target': 'quality',
             'units': ['pH', 'mg/kg', 'mg/kg', 'mg/kg', '%', '°C']},
}
ALGOS = list(ALGORITHMS)
LABELS = ['GOOD', 'MODERATE', 'POOR']
# Same alert thresholds as the air trigger trg_monitor_alert.
CRIT_RISE, WARN_RISE, CRIT_DRIFT, WARN_DRIFT = 0.25, 0.07, 1.0, 0.5
MIN_FOR_MODEL = recommender.MIN_FOR_MODEL


def spec(kind):
    if kind not in SPECS:
        raise ValueError('Choose water or soil.')
    return SPECS[kind]


def _json(v):
    return v.read() if hasattr(v, 'read') else v


def catalogue():
    return {k: {'defaults': v['defaults'], 'grid': v['grid']} for k, v in ALGORITHMS.items()}


def _audit(cur, kind, table, record_id, action, old=None, new=None):
    cur.execute('INSERT INTO quality_audit(kind,table_name,record_id,action,old_value,new_value) VALUES (:k,:t,:r,:a,:o,:n)',
                {'k': kind, 't': table, 'r': record_id, 'a': action, 'o': old, 'n': new})


# ---------------------------------------------------------------- projects
DEFAULT_PROJECT = {'water': 'Water Quality Monitoring', 'soil': 'Soil Quality Monitoring'}


def projects(kind):
    spec(kind)
    return db.query('SELECT p.project_id, p.project_name, p.description, p.created_at, '
                    '(SELECT COUNT(*) FROM quality_datasets d WHERE d.project_id=p.project_id) versions '
                    'FROM quality_projects p WHERE p.kind=:k ORDER BY p.project_id', {'k': kind})


def add_project(kind, name, description=None):
    spec(kind)
    name = (name or '').strip()
    if not name:
        raise ValueError('Project name is required.')
    if db.query('SELECT project_id FROM quality_projects WHERE kind=:k AND LOWER(project_name)=LOWER(:n)', {'k': kind, 'n': name[:120]}):
        raise ValueError('A ' + kind + ' project with this name already exists.')
    with db.transaction() as cur:
        pid = db.insert_returning(cur, 'INSERT INTO quality_projects(kind,project_name,description) VALUES (:k,:n,:d) '
                                       'RETURNING project_id INTO :new_id', {'k': kind, 'n': name[:120], 'd': (description or '')[:400]})
        _audit(cur, kind, 'QUALITY_PROJECTS', pid, 'CREATED', None, name[:100])
    return {'project_id': pid}


def resolve(kind, project_id=None):
    """Validate the project for this type; with none given use the first one (created on first use)."""
    spec(kind)
    if project_id:
        if not db.query('SELECT project_id FROM quality_projects WHERE project_id=:p AND kind=:k', {'p': int(project_id), 'k': kind}):
            raise ValueError('Project not found for selected type.')
        return int(project_id)
    rows = projects(kind)
    if rows:
        return rows[0]['project_id']
    return add_project(kind, DEFAULT_PROJECT[kind], 'Default ' + kind + ' project')['project_id']


# ---------------------------------------------------------------- datasets
def datasets(kind, pid):
    spec(kind)
    # version_no counts dataset versions inside the project (v1, v2, ...), like the air dataset versions.
    return db.query('SELECT dataset_id, dataset_name, row_count, notes, created_at, version_no FROM ('
                    'SELECT dataset_id, dataset_name, row_count, notes, created_at, '
                    'ROW_NUMBER() OVER (ORDER BY dataset_id) version_no FROM quality_datasets WHERE kind=:k AND project_id=:p) '
                    'ORDER BY dataset_id DESC', {'k': kind, 'p': pid})


def _frame(dataset_id, features):
    raw = db.query('SELECT payload FROM quality_samples WHERE dataset_id=:d', {'d': dataset_id})
    if not raw:
        raise ValueError('This dataset has no rows.')
    df = pd.DataFrame([json.loads(_json(r['payload'])) for r in raw])
    missing = [f for f in features + ['quality'] if f not in df.columns]
    if missing:
        raise ValueError('Dataset is missing columns: ' + ', '.join(missing))
    return df


def _save_frame(kind, pid, df, name, notes):
    s = spec(kind)
    with db.transaction() as cur:
        did = db.insert_returning(cur, 'INSERT INTO quality_datasets(kind,project_id,dataset_name,row_count,notes) VALUES (:k,:p,:n,:c,:o) '
                                       'RETURNING dataset_id INTO :new_id', {'k': kind, 'p': pid, 'n': name[:120], 'c': len(df), 'o': (notes or '')[:400]})
        _audit(cur, kind, 'QUALITY_DATASETS', did, 'CREATED', None, f'{len(df)} rows')
        cur.setinputsizes(payload=oracledb.DB_TYPE_CLOB)  # must directly precede the bulk insert
        cur.executemany('INSERT INTO quality_samples(dataset_id,payload) VALUES (:d,:payload)',
                        [{'d': did, 'payload': json.dumps({k: float(r[k]) for k in s['features']} | {'quality': r['quality']})}
                         for _, r in df.iterrows()])
    return did


def upload(kind, file, name, notes=None, pid=None):
    s = spec(kind)
    if not file:
        raise ValueError('Choose a CSV file.')
    df = pd.read_csv(file, nrows=50001)
    if len(df) > 50000:
        raise ValueError('Maximum 50,000 rows per upload.')
    df.columns = [str(c).strip().lower().replace(' ', '_') for c in df.columns]
    needed = s['features'] + [s['target']]
    missing = [x for x in needed if x not in df.columns]
    if missing:
        raise ValueError('CSV missing columns: ' + ', '.join(missing))
    df = df[needed].copy()
    for f in s['features']:
        df[f] = pd.to_numeric(df[f], errors='coerce')
    df[s['target']] = df[s['target']].astype(str).str.strip().str.upper()
    df = df.replace([np.inf, -np.inf], np.nan).dropna()
    df = df[df[s['target']].isin(LABELS)]
    df = df[df['ph'].between(0, 14)]
    if kind == 'water':
        df = df[(df[['turbidity', 'dissolved_oxygen', 'tds', 'conductivity']] >= 0).all(axis=1)]
    else:
        df = df[(df[['nitrogen', 'phosphorus', 'potassium']] >= 0).all(axis=1) & df.moisture.between(0, 100)]
    if len(df) < 30:
        raise ValueError('Need at least 30 valid labeled rows.')
    if df[s['target']].nunique() < 2:
        raise ValueError('Need at least two quality categories.')
    did = _save_frame(kind, resolve(kind, pid), df, name or 'Uploaded CSV', notes or 'CSV upload')
    return {'dataset_id': did, 'rows': len(df), 'labels': df.quality.value_counts().to_dict()}


def _drifted(kind, n, drift, seed):
    """Synthetic labeled batch. mild / strong shift two features by a fraction of their spread (data drift)."""
    s = spec(kind)
    df = _generate(kind, n, seed, 'none')
    if drift in ('mild', 'strong'):
        k = 0.6 if drift == 'mild' else 1.4
        for f in (s['features'][1], s['features'][4]):
            df[f] = df[f] + k * df[f].std()
        df[s['features'][1:]] = df[s['features'][1:]].clip(lower=0)
        if kind == 'soil':
            df['moisture'] = df['moisture'].clip(upper=100)
    return df


def demo(kind, n=450, drift='none', pid=None):
    """Illustrative synthetic training data, NOT validated environmental quality standards."""
    spec(kind)
    n = max(30, min(int(n), 20000))
    if drift not in ('none', 'mild', 'strong'):
        raise ValueError('drift must be none, mild or strong.')
    df = _drifted(kind, n, drift, int(time.time()) % 100000)
    did = _save_frame(kind, resolve(kind, pid), df, f'SYNTHETIC {kind} (drift={drift})', f'Synthetic {n} rows, drift={drift}. Not real measurements.')
    return {'dataset_id': did, 'rows': n, 'synthetic': True}


# ---------------------------------------------------------------- models / experiments
_STATUS = "CASE WHEN m.is_active=1 THEN 'DEPLOYED' ELSE COALESCE(m.status,'TRAINED') END"


def models(kind, pid):
    spec(kind)
    return db.query('SELECT m.model_id, m.dataset_id, d.dataset_name, m.algorithm, m.accuracy, m.f1_score, m.precision_score, '
                    'm.recall_score, m.is_active, ' + _STATUS + ' status, m.hyperparams, '
                    "COALESCE(m.trigger_source,'MANUAL') trigger_source, m.training_time_sec, m.created_at "
                    'FROM quality_models m JOIN quality_datasets d ON d.dataset_id=m.dataset_id WHERE d.kind=:k AND d.project_id=:p '
                    'ORDER BY m.model_id DESC', {'k': kind, 'p': pid})


def _build(algorithm, params):
    if algorithm not in ALGORITHMS:
        raise ValueError('Unsupported algorithm.')
    a = ALGORITHMS[algorithm]
    allowed = set(a['grid']) | set(a['defaults'])
    used = {k: v for k, v in (params or a['defaults']).items() if k in allowed}
    kw = dict(used, **a.get('extra', {}))
    if a['seeded']:
        kw['random_state'] = 42
    try:
        est = a['cls'](**kw)
    except (TypeError, ValueError) as e:
        raise ValueError('Invalid settings: ' + str(e))
    return make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), est), used


def _stats(X):
    return {'mean': {c: float(X[c].mean()) for c in X.columns}, 'std': {c: float(X[c].std(ddof=0)) for c in X.columns}}


def train(kind, dataset_id, algorithm, params=None, source='MANUAL'):
    s = spec(kind)
    pipe, used = _build(algorithm, params)
    if not db.query('SELECT dataset_id FROM quality_datasets WHERE dataset_id=:d AND kind=:k', {'d': dataset_id, 'k': kind}):
        raise ValueError('Dataset not found for selected type.')
    df = _frame(dataset_id, s['features'])
    if len(df) < 30 or df.quality.nunique() < 2:
        raise ValueError('At least 30 rows and two classes required.')
    X = df[s['features']].astype(float)
    y = df.quality
    if y.value_counts().min() < 2:
        raise ValueError('Each quality class needs at least two samples.')
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=42, stratify=y)
    t0 = time.perf_counter()
    try:
        pipe.fit(Xtr, ytr)
    except (TypeError, ValueError) as e:
        raise ValueError('Training failed: ' + str(e))
    secs = time.perf_counter() - t0
    pred = pipe.predict(Xte)
    m = {'accuracy': float(accuracy_score(yte, pred)),
         'f1_score': float(f1_score(yte, pred, average='weighted', zero_division=0)),
         'precision_score': float(precision_score(yte, pred, average='weighted', zero_division=0)),
         'recall_score': float(recall_score(yte, pred, average='weighted', zero_division=0))}
    blob = pickle.dumps({'pipeline': pipe, 'features': s['features'], 'kind': kind, 'stats': _stats(Xtr)})
    with db.transaction() as cur:
        cur.setinputsizes(blob=oracledb.DB_TYPE_BLOB)
        mid = db.insert_returning(
            cur, 'INSERT INTO quality_models(dataset_id,algorithm,accuracy,f1_score,precision_score,recall_score,model_blob,is_active,'
                 'hyperparams,trigger_source,status,training_time_sec) VALUES (:d,:a,:acc,:f,:p,:r,:blob,0,:h,:t,:st,:s) '
                 'RETURNING model_id INTO :new_id',
            {'d': dataset_id, 'a': algorithm, 'acc': m['accuracy'], 'f': m['f1_score'], 'p': m['precision_score'],
             'r': m['recall_score'], 'blob': blob, 'h': json.dumps(used), 't': source, 'st': 'TRAINED', 's': round(secs, 4)})
    return {'model_id': mid, 'algorithm': algorithm, 'train_rows': len(Xtr), 'test_rows': len(Xte), **m}


def train_all(kind, dataset_id):
    return [train(kind, dataset_id, a, None, 'BASELINE') for a in ALGOS]


def _owned(cur, kind, model_id):
    cur.execute('SELECT m.model_id, m.accuracy, COALESCE(m.status,\'TRAINED\'), m.is_active, d.project_id FROM quality_models m '
                'JOIN quality_datasets d ON d.dataset_id=m.dataset_id WHERE m.model_id=:m AND d.kind=:k', {'m': model_id, 'k': kind})
    row = cur.fetchone()
    if not row:
        raise ValueError('Model not found for this type.')
    return row


def deploy(kind, model_id):
    spec(kind)
    with db.transaction() as cur:
        _, acc, status, active, pid = _owned(cur, kind, model_id)
        if status == 'RETIRED':
            raise ValueError('Retired models cannot be deployed.')
        cur.execute("UPDATE quality_models SET is_active=0, status='ARCHIVED' WHERE is_active=1 AND dataset_id IN "
                    "(SELECT dataset_id FROM quality_datasets WHERE kind=:k AND project_id=:p)", {'k': kind, 'p': pid})
        cur.execute("UPDATE quality_deployments SET status='RETIRED', retired_at=SYSDATE WHERE kind=:k AND status='ACTIVE' AND model_id IN "
                    "(SELECT m.model_id FROM quality_models m JOIN quality_datasets d ON d.dataset_id=m.dataset_id WHERE d.project_id=:p)", {'k': kind, 'p': pid})
        cur.execute("UPDATE quality_models SET is_active=1, status='DEPLOYED' WHERE model_id=:m", {'m': model_id})
        dep = db.insert_returning(cur, 'INSERT INTO quality_deployments(kind,model_id,baseline_error) VALUES (:k,:m,:b) '
                                       'RETURNING deployment_id INTO :new_id', {'k': kind, 'm': model_id, 'b': round(1 - float(acc or 0), 5)})
        _audit(cur, kind, 'QUALITY_DEPLOYMENTS', dep, 'DEPLOYED', None, f'model {model_id}')
    return {'model_id': model_id, 'deployment_id': dep, 'deployed': True}


def archive(kind, model_id):
    spec(kind)
    with db.transaction() as cur:
        _, _, status, active, _p = _owned(cur, kind, model_id)
        if active or status != 'TRAINED':
            raise ValueError('Only models in TRAINED status can be archived.')
        cur.execute("UPDATE quality_models SET status='ARCHIVED' WHERE model_id=:m", {'m': model_id})
    return {'ok': True}


def retire(kind, model_id):
    spec(kind)
    with db.transaction() as cur:
        _, _, status, active, _p = _owned(cur, kind, model_id)
        if active:
            raise ValueError('Deploy another model before retiring the live one.')
        cur.execute("UPDATE quality_models SET status='RETIRED' WHERE model_id=:m", {'m': model_id})
    return {'ok': True}


def deployments(kind, pid):
    spec(kind)
    return db.query('SELECT d.deployment_id, d.model_id, m.algorithm, d.baseline_error, d.status, d.deployed_at, d.retired_at '
                    'FROM quality_deployments d JOIN quality_models m ON m.model_id=d.model_id JOIN quality_datasets ds ON ds.dataset_id=m.dataset_id '
                    'WHERE d.kind=:k AND ds.project_id=:p ORDER BY d.deployment_id DESC', {'k': kind, 'p': pid})


def _active(kind, pid):
    rows = db.query('SELECT m.model_id, m.model_blob, m.dataset_id, m.algorithm, m.hyperparams, m.accuracy, '
                    'd.deployment_id, d.baseline_error FROM quality_models m JOIN quality_datasets ds ON ds.dataset_id=m.dataset_id '
                    "LEFT JOIN quality_deployments d ON d.model_id=m.model_id AND d.status='ACTIVE' "
                    'WHERE ds.kind=:k AND ds.project_id=:p AND m.is_active=1', {'k': kind, 'p': pid})
    return rows[0] if rows else None


# ---------------------------------------------------------------- prediction
def predict(kind, features, pid):
    s = spec(kind)
    act = _active(kind, pid)
    if not act:
        raise ValueError('Train and deploy a ' + kind + ' model first.')
    try:
        row = {f: float(features[f]) for f in s['features']}
    except KeyError as e:
        raise ValueError('Missing measurement: ' + str(e).strip("'"))
    except (TypeError, ValueError):
        raise ValueError('All measurements must be numbers.')
    X = pd.DataFrame([row])
    if not np.isfinite(X.to_numpy()).all() or not 0 <= row['ph'] <= 14:
        raise ValueError('Invalid measurement values (pH must be 0-14).')
    if (X[[f for f in s['features'] if f not in ('ph', 'temperature')]] < 0).any().any():
        raise ValueError('Measurements cannot be negative.')
    if kind == 'soil' and not 0 <= row['moisture'] <= 100:
        raise ValueError('Moisture must be 0-100%.')
    pipe = pickle.loads(act['model_blob'])['pipeline']
    label = str(pipe.predict(X)[0])
    probs = pipe.predict_proba(X)[0]
    return {'prediction': label, 'probabilities': dict(zip(map(str, pipe.classes_), map(float, probs))),
            'model_id': act['model_id'], 'algorithm': act['algorithm']}


# ---------------------------------------------------------------- monitoring
def classify(error, baseline, drift):
    rise = error - (baseline or 0)
    if rise >= CRIT_RISE or drift >= CRIT_DRIFT:
        return 'CRITICAL'
    if rise >= WARN_RISE or drift >= WARN_DRIFT:
        return 'WARNING'
    return 'OK'


def monitor(kind, dataset_id, auto_retrain=False, pid=None):
    """Evaluate the deployed model on a labeled batch: error, drift vs training statistics, alert level,
    optional automatic retrain + redeploy on CRITICAL."""
    s = spec(kind)
    pid = resolve(kind, pid)
    act = _active(kind, pid)
    if not act:
        raise ValueError('Deploy a model first.')
    if not db.query('SELECT dataset_id FROM quality_datasets WHERE dataset_id=:d AND kind=:k AND project_id=:p', {'d': dataset_id, 'k': kind, 'p': pid}):
        raise ValueError('Select a dataset version from the same project.')
    df = _frame(dataset_id, s['features'])
    saved = pickle.loads(act['model_blob'])
    X = df[s['features']].astype(float)
    preds = saved['pipeline'].predict(X)
    error = float((preds != df.quality).mean())
    f1 = float(f1_score(df.quality, preds, average='weighted', zero_division=0))
    stats = saved.get('stats')
    if not stats:  # models trained before drift statistics were stored: derive from their own training dataset
        stats = _stats(_frame(act['dataset_id'], s['features'])[s['features']].astype(float))
    shifts = {f: abs(float(X[f].mean()) - stats['mean'][f]) / max(stats['std'][f], 1e-9) for f in s['features']}
    worst = max(shifts, key=shifts.get)
    baseline = act['baseline_error'] if act['baseline_error'] is not None else 1 - float(act['accuracy'] or 0)
    level = classify(error, baseline, shifts[worst])
    msg = (f'error {error*100:.1f}% vs baseline {baseline*100:.1f}%; largest shift: {worst} '
           f'({shifts[worst]:.2f} std).')[:400]
    with db.transaction() as cur:
        cid = db.insert_returning(
            cur, 'INSERT INTO quality_checks(model_id,dataset_id,f1_score,row_count,deployment_id,error_rate,drift_score,'
                 'drifted_feature,alert_level,message) VALUES (:m,:d,:f,:n,:dep,:e,:s,:w,:a,:msg) RETURNING check_id INTO :new_id',
            {'m': act['model_id'], 'd': dataset_id, 'f': f1, 'n': len(df), 'dep': act['deployment_id'], 'e': round(error, 5),
             's': round(shifts[worst], 4), 'w': worst, 'a': level, 'msg': msg})
        _audit(cur, kind, 'QUALITY_CHECKS', cid, 'CHECK', None, level)
    out = {'check_id': cid, 'model_id': act['model_id'], 'rows': len(df), 'f1_score': f1, 'error_rate': error,
           'baseline_error': baseline, 'drift_score': shifts[worst], 'drifted_feature': worst, 'alert_level': level,
           'message': msg, 'feature_shifts': {k: round(v, 3) for k, v in shifts.items()}, 'retrained': None,
           'note': 'Evaluation on the selected labeled batch.'}
    if level == 'CRITICAL' and auto_retrain:
        out['retrained'] = retrain(kind, act, dataset_id, pid)
    return out


def retrain(kind, act, batch_id, pid):
    """Merge the old training data with the drifted batch inside Oracle, train the same algorithm, deploy it."""
    with db.transaction() as cur:
        nid = db.insert_returning(
            cur, 'INSERT INTO quality_datasets(kind,project_id,dataset_name,row_count,notes) VALUES (:k,:p,:n,0,:o) RETURNING dataset_id INTO :new_id',
            {'k': kind, 'p': pid, 'n': f'Auto-merge #{act["dataset_id"]} + #{batch_id}', 'o': 'Drift retrain: old training data + new batch'})
        cur.execute('INSERT INTO quality_samples(dataset_id,payload) SELECT :n, payload FROM quality_samples '
                    'WHERE dataset_id IN (:a,:b)', {'n': nid, 'a': act['dataset_id'], 'b': batch_id})
        cur.execute('UPDATE quality_datasets SET row_count=(SELECT COUNT(*) FROM quality_samples WHERE dataset_id=:n) '
                    'WHERE dataset_id=:n', {'n': nid})
        _audit(cur, kind, 'QUALITY_DATASETS', nid, 'MERGED', None, f'#{act["dataset_id"]}+#{batch_id}')
    params = json.loads(act['hyperparams']) if act.get('hyperparams') else None
    res = train(kind, nid, act['algorithm'], params, 'AUTO_RETRAIN')
    res['deployment_id'] = deploy(kind, res['model_id'])['deployment_id']
    res['merged_dataset_id'] = nid
    return res


def simulate(kind, drift='none', n=600, auto_retrain=True, pid=None):
    spec(kind)
    pid = resolve(kind, pid)
    if not _active(kind, pid):
        raise ValueError('Deploy a model first.')
    if drift not in ('none', 'mild', 'strong'):
        raise ValueError('drift must be none, mild or strong.')
    n = max(60, min(int(n), 5000))
    did = _save_frame(kind, pid, _drifted(kind, n, drift, int(time.time()) % 100000 + 7), f'Simulated live batch ({drift})',
                      f'Simulated live batch, {n} rows, drift={drift}')
    out = monitor(kind, did, auto_retrain, pid)
    out['batch_dataset_id'] = did
    return out


def monitoring(kind, pid):
    spec(kind)
    return db.query('SELECT c.check_id, c.model_id, c.dataset_id, c.checked_at, c.row_count, c.f1_score, c.error_rate, c.drift_score, '
                    'c.drifted_feature, c.alert_level, c.message, d.baseline_error FROM quality_checks c '
                    'JOIN quality_models m ON m.model_id=c.model_id JOIN quality_datasets ds ON ds.dataset_id=m.dataset_id '
                    'LEFT JOIN quality_deployments d ON d.deployment_id=c.deployment_id WHERE ds.kind=:k AND ds.project_id=:p ORDER BY c.check_id', {'k': kind, 'p': pid})


# ---------------------------------------------------------------- self-learning recommendations
def recommendations(kind, pid):
    spec(kind)
    return db.query('SELECT rec_id, algorithm, hyperparams, predicted_f1, reason, status, created_at FROM quality_recommendations '
                    'WHERE kind=:k AND project_id=:p ORDER BY rec_id DESC', {'k': kind, 'p': pid})


def recommend(kind, pid, k=3):
    spec(kind)
    exps = [e for e in models(kind, pid) if e['f1_score'] is not None]
    if not exps:
        raise ValueError('Train at least one model in this project first - the recommender learns from past results.')
    for e in exps:
        e['hp'] = e['hyperparams'] or json.dumps(ALGORITHMS[e['algorithm']]['defaults'])
        e['f1_score'] = float(e['f1_score'])
    tried = {(e['algorithm'], recommender.canon(e['hp'])) for e in exps}
    todo = [(a, p) for a, p in recommender.candidates() if (a, recommender.canon(p)) not in tried]
    best = max(exps, key=lambda e: e['f1_score'])
    if not todo:
        return []
    picks = []
    if len(exps) >= MIN_FOR_MODEL:
        reg = RandomForestRegressor(n_estimators=200, random_state=0)
        reg.fit([recommender.vec(e['algorithm'], e['hp']) for e in exps], [e['f1_score'] for e in exps])
        preds = reg.predict([recommender.vec(a, p) for a, p in todo])
        per = {}
        for i in np.argsort(-preds):
            a, p = todo[i]
            if per.get(a, 0) >= 2:
                continue
            per[a] = per.get(a, 0) + 1
            picks.append((a, p, float(preds[i]), f"Surrogate model trained on {len(exps)} past {kind} experiments predicts F1 ~ "
                                                 f"{preds[i]:.3f} (best so far {best['f1_score']:.3f} with {best['algorithm']})."))
            if len(picks) == k:
                break
    else:
        seen = {e['algorithm'] for e in exps}
        for a, sp in ALGORITHMS.items():
            if a not in seen and len(picks) < k:
                picks.append((a, dict(sp['defaults']), None, f'{a} has no {kind} experiments yet - exploring it with default settings.'))
        bp = json.loads(best['hp'])
        for a, p in todo:
            if len(picks) >= k:
                break
            if a == best['algorithm'] and sum(p[x] != bp.get(x) for x in p) == 1:
                picks.append((a, p, None, f"Neighbour of the best configuration so far ({a}, F1 {best['f1_score']:.3f})."))
    with db.transaction() as cur:
        cur.execute("UPDATE quality_recommendations SET status='DISMISSED' WHERE kind=:k AND project_id=:p AND status='NEW'", {'k': kind, 'p': pid})
        for a, p, f1, reason in picks:
            cur.execute('INSERT INTO quality_recommendations(kind,project_id,algorithm,hyperparams,predicted_f1,reason) VALUES (:k,:p,:a,:h,:f,:r)',
                        {'k': kind, 'p': pid, 'a': a, 'h': json.dumps(p), 'f': None if f1 is None else round(min(max(f1, 0), 1), 5), 'r': reason[:400]})
    return [r for r in recommendations(kind, pid) if r['status'] == 'NEW'][::-1]


def apply_rec(kind, rec_id, dataset_id):
    spec(kind)
    r = db.query("SELECT algorithm, hyperparams FROM quality_recommendations WHERE rec_id=:r AND kind=:k AND status='NEW'",
                 {'r': rec_id, 'k': kind})
    if not r:
        raise ValueError('Recommendation not found or already handled.')
    res = train(kind, dataset_id, r[0]['algorithm'], json.loads(r[0]['hyperparams']), 'RECOMMENDATION')
    db.execute("UPDATE quality_recommendations SET status='APPLIED' WHERE rec_id=:r", {'r': rec_id})
    return res


def dismiss_rec(kind, rec_id):
    spec(kind)
    db.execute("UPDATE quality_recommendations SET status='DISMISSED' WHERE rec_id=:r AND kind=:k AND status='NEW'", {'r': rec_id, 'k': kind})
    return {'ok': True}


def version_ranking(kind, pid):
    """Which dataset has produced the best models so far (GROUP BY over every experiment in Oracle)."""
    spec(kind)
    rows = db.query('SELECT m.dataset_id, d.dataset_name, d.row_count, d.notes, COUNT(*) runs, ROUND(AVG(m.f1_score),4) avg_f1, '
                    'ROUND(MAX(m.f1_score),4) best_f1, ROUND(AVG(m.accuracy),4) avg_accuracy FROM quality_models m '
                    'JOIN quality_datasets d ON d.dataset_id=m.dataset_id WHERE d.kind=:k AND d.project_id=:p '
                    'GROUP BY m.dataset_id, d.dataset_name, d.row_count, d.notes ORDER BY AVG(m.f1_score) DESC, MAX(m.f1_score) DESC', {'k': kind, 'p': pid})
    for i, r in enumerate(rows):
        r['recommended'] = 'YES' if i == 0 else ''
    return rows


# ---------------------------------------------------------------- dashboard / history
def summary(kind, pid):
    spec(kind)
    ms = models(kind, pid)
    active = next((m for m in ms if m['is_active']), None)
    mon = monitoring(kind, pid)
    ds = datasets(kind, pid)
    counts = {'datasets': len(ds), 'experiments': len(ms),
              'open_recs': len([r for r in recommendations(kind, pid) if r['status'] == 'NEW']),
              'samples': sum(int(d['row_count'] or 0) for d in ds)}
    status = {}
    for m in ms:
        status[m['status']] = status.get(m['status'], 0) + 1
    last = next((c for c in reversed(mon) if c['alert_level']), None)
    return {'counts': counts, 'status': [{'status': k, 'n': v} for k, v in status.items()], 'active': active,
            'last_alert': {'alert_level': last['alert_level'], 'message': last['message']} if last else None}


def audit(kind):
    spec(kind)
    rows = db.query("SELECT a.audit_id, a.table_name, a.record_id, a.action, a.old_value, a.new_value, a.changed_at FROM quality_audit a "
                    "WHERE a.kind=:k OR (a.kind IS NULL AND a.table_name='QUALITY_MODELS' AND a.record_id IN "
                    "(SELECT m.model_id FROM quality_models m JOIN quality_datasets d ON d.dataset_id=m.dataset_id WHERE d.kind=:k)) "
                    "ORDER BY a.audit_id DESC", {'k': kind})
    return rows[:50]
