const $ = s => document.querySelector(s);
let PID = null, ALGOS = {}, charts = {}, ACTIVE = null;

const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = v => v == null ? '-' : typeof v === 'number' ? (Number.isInteger(v) ? v : +v.toFixed(4)) : esc(v);

async function api(url, opt = {}) {
  if (opt.body && !(opt.body instanceof FormData)) { opt.headers = {'Content-Type': 'application/json'}; opt.body = JSON.stringify(opt.body); }
  const r = await fetch(url, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
let tt;
function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.className = 'toast show' + (bad ? ' bad' : '');
  clearTimeout(tt); tt = setTimeout(() => t.className = 'toast', 5000);
}
async function act(fn, ok) {
  try { const r = await fn(); if (ok) toast(typeof ok === 'function' ? ok(r) : ok); await refresh(); return r; }
  catch (e) { toast(e.message, true); }
}
function table(rows, cols, actions) {
  if (!rows.length) return '<p class="empty">Nothing here yet.</p>';
  const head = cols.map(c => `<th>${c[1]}</th>`).join('') + (actions ? '<th></th>' : '');
  const body = rows.map(r => '<tr>' + cols.map(c => {
    const v = r[c[0]];
    if (['status', 'alert_level'].includes(c[0]) && v) return `<td><span class="badge s-${esc(v)}">${esc(v)}</span></td>`;
    return `<td class="${c[0] === 'reason' || c[0] === 'message' || c[0] === 'hyperparams' ? 'wrap' : ''}">${fmt(v)}</td>`;
  }).join('') + (actions ? `<td>${actions(r)}</td>` : '') + '</tr>').join('');
  return `<div class="tablewrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}
function chart(id, cfg) {
  if (charts[id]) charts[id].destroy();
  const css = getComputedStyle(document.body);
  Chart.defaults.color = css.getPropertyValue('--mute');
  Chart.defaults.borderColor = css.getPropertyValue('--line');
  charts[id] = new Chart($('#' + id), cfg);
}
const COL = {accent: '#1f7a6d', info: '#3a6ea5', warn: '#b7791f', crit: '#b3322a', mute: '#8a9a96'};

// ---------- navigation ----------
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button, .view').forEach(e => e.classList.remove('on'));
  b.classList.add('on'); $('#v-' + b.dataset.view).classList.add('on'); refresh();
});
const view = () => document.querySelector('nav button.on').dataset.view;

// Unified Air / Water / Soil selection. Air uses its original endpoints; Water/Soil use /api/quality/<kind>/...
let ENV_KIND = 'air';
function switchEnvironment(kind) {
  ENV_KIND = kind;
  const q = kind !== 'air', K = kind[0].toUpperCase() + kind.slice(1);
  document.body.classList.toggle('env-q', q);
  $('#air-project-control').hidden = q;
  $('#q-project-control').hidden = !q;
  $('#q-kind').value = q ? kind : 'water';
  $('#air-quality-workspace').hidden = q;
  $('#water-soil-workspace').hidden = !q;
  $('#dashboard-title').textContent = K + ' Quality Dashboard';
  $('#quality-title').textContent = q ? K + ' Quality — Training & Prediction' : 'Air Quality — Training & Prediction';
  document.querySelectorAll('.kn').forEach(e => e.textContent = K);
  ['#kpis', '#t-browse'].forEach(sel => $(sel).innerHTML = '');
  refresh();
}
// ---------- health / projects ----------
async function health() {
  const h = await api('/api/health'), c = $('#dbchip');
  if (h.connected) { c.className = 'dbchip up'; c.innerHTML = `Oracle connected<br>${esc(h.oracle_version)} - schema ${esc(h.user)}<br>${esc(h.service)}`; }
  else { c.className = 'dbchip down'; c.innerHTML = 'Oracle not reachable<br>' + esc(h.error || ''); }
  return h.connected;
}
async function loadProjects() {
  const ps = await api('/api/projects'), sel = $('#project');
  sel.innerHTML = ps.map(p => `<option value="${p.project_id}">${esc(p.project_name)}</option>`).join('');
  if (PID && ps.some(p => p.project_id == PID)) sel.value = PID; else PID = ps.length ? ps[0].project_id : null;
  if (PID) sel.value = PID;
  $('#empty').hidden = ps.length > 0;
  return ps.length > 0;
}
$('#project').onchange = e => { PID = +e.target.value; refresh(); };
const seed = () => act(() => api('/api/seed', {method: 'POST', body: {rows: 3000}}), 'Sample project loaded into Oracle');

// ---------- per-view loaders ----------
async function refresh() {
  if (!(await health())) return;
  const q = ENV_KIND !== 'air';
  document.body.classList.toggle('env-q', q);
  if (q) $('#empty').hidden = true;
  else if (!(await loadProjects())) return;
  const loaders = q
    ? {dashboard: () => qualityDashboard(ENV_KIND), quality: qRefresh, data: qvData, models: qvModels, recs: qvRecs, monitor: qvMonitor, history: qvHistory, tables: qvTables}
    : {dashboard: vDashboard, quality: airWorkspaceRefresh, data: vData, models: vModels, recs: vRecs, monitor: vMonitor, history: vHistory, tables: vTables};
  try { if (q) await qLoadProjects(); await loaders[view()](); }
  catch (e) {
    const m = String(e.message || e);
    toast(q && /ORA-00942|ORA-00904/.test(m) ? 'Water/Soil tables are out of date. Run: python migrate_quality.py, then restart the app.' : m, true);
  }
}
async function vDashboard() {
  $('#dashboard-description').textContent = 'AIR quality: model training, deployment, and predictions use the original air-quality workflow in Oracle. Open Quality workspace to train or predict.';
  const [s, reg, exps, mon] = await Promise.all([api('/api/summary?project_id=' + PID), api('/api/registry?project_id=' + PID),
    api('/api/experiments?project_id=' + PID), api('/api/monitoring?project_id=' + PID)]);
  const k = s.counts;
  const kp = (n, l) => `<div class="kpi"><b>${n}</b><span>${l}</span></div>`;
  $('#kpis').innerHTML = kp(k.datasets, 'datasets') + kp(k.versions, 'dataset versions') + kp(k.experiments, 'experiments') + kp(k.models, 'model versions')
    + kp(s.active ? esc(s.active.algorithm) + ' v' + s.active.version_no : 'none', 'deployed model')
    + kp(s.last_alert ? `<span class="badge s-${s.last_alert.alert_level}">${s.last_alert.alert_level}</span>` : '-', 'latest alert') + kp(k.open_recs, 'open recommendations');
  const latest = {};
  reg.forEach(r => { if (!latest[r.algorithm] || r.mv_id > latest[r.algorithm].mv_id) latest[r.algorithm] = r; });
  const L = Object.values(latest);
  chart('c-f1', {type: 'bar', data: {labels: L.map(r => r.algorithm + ' v' + r.version_no), datasets: [{label: 'F1', data: L.map(r => r.f1_score), backgroundColor: COL.accent}]},
    options: {scales: {y: {min: 0, max: 1}}, plugins: {legend: {display: false}}}});
  chart('c-hist', {type: 'line', data: {labels: exps.map(e => '#' + e.experiment_id), datasets: [{label: 'F1', data: exps.map(e => e.f1_score), borderColor: COL.info, tension: .25},
    {label: 'Accuracy', data: exps.map(e => e.accuracy), borderColor: COL.mute, borderDash: [4, 4], tension: .25}]}, options: {scales: {y: {min: 0, max: 1}}}});
  chart('c-err', {type: 'line', data: {labels: mon.map(m => '#' + m.log_id), datasets: [{label: 'Error rate', data: mon.map(m => m.error_rate), borderColor: COL.crit,
    pointBackgroundColor: mon.map(m => ({OK: COL.accent, WARNING: COL.warn, CRITICAL: COL.crit}[m.alert_level]))},
    {label: 'Baseline', data: mon.map(m => m.baseline_error), borderColor: COL.mute, borderDash: [5, 5], pointRadius: 0}]}, options: {scales: {y: {min: 0}}}});
  chart('c-status', {type: 'doughnut', data: {labels: s.status.map(x => x.status), datasets: [{data: s.status.map(x => x.n), backgroundColor: [COL.accent, COL.info, COL.mute, COL.crit]}]}});
}
async function vData() {
  const [ds, vs] = await Promise.all([api('/api/datasets?project_id=' + PID), api('/api/versions?project_id=' + PID)]);
  $('#v-dataset').innerHTML = ds.map(d => `<option value="${d.dataset_id}">${esc(d.dataset_name)}</option>`).join('');
  $('#t-datasets').innerHTML = table(ds, [['dataset_id', 'ID'], ['dataset_name', 'Name'], ['source', 'Source'], ['target_column', 'Target'], ['created_at', 'Created']]);
  $('#t-versions').innerHTML = table(vs, [['version_id', 'Version ID'], ['dataset_name', 'Dataset'], ['version_no', 'Version'], ['row_count', 'Rows'], ['notes', 'Notes'], ['created_at', 'Created']]);
}
async function vModels() {
  if (!Object.keys(ALGOS).length) {
    ALGOS = await api('/api/algorithms');
    $('#t-algo').innerHTML = Object.keys(ALGOS).map(a => `<option>${a}</option>`).join('');
    $('#t-algo').onchange = fillParams; fillParams();
  }
  const [vs, reg] = await Promise.all([api('/api/versions?project_id=' + PID), api('/api/registry?project_id=' + PID)]);
  $('#t-version').innerHTML = vs.map(v => `<option value="${v.version_id}">Version ${v.version_id} - ${esc(v.dataset_name)} v${v.version_no} (${v.row_count} rows)</option>`).join('');
  $('#t-registry').innerHTML = table(reg, [['mv_id', 'ID'], ['algorithm', 'Algorithm'], ['version_no', 'Ver'], ['status', 'Status'], ['accuracy', 'Accuracy'], ['precision_score', 'Precision'],
    ['recall_score', 'Recall'], ['f1_score', 'F1'], ['training_time_sec', 'Train s'], ['trigger_source', 'Origin'], ['hyperparams', 'Settings']],
    r => (r.status === 'TRAINED' || r.status === 'ARCHIVED' ? `<button class="sm" onclick="deploy(${r.mv_id})">Deploy</button> ` : '')
       + (r.status === 'TRAINED' ? `<button class="sm" onclick="archive(${r.mv_id})">Archive</button> ` : '')
       + (r.status !== 'RETIRED' ? `<button class="sm" onclick="retire(${r.mv_id})">Retire</button>` : ''));
}
const fillParams = () => $('#t-params').value = JSON.stringify(ALGOS[$('#t-algo').value].defaults);
async function vRecs() {
  const r = await api('/api/recommendations?project_id=' + PID);
  const [vs, rank] = await Promise.all([api('/api/versions?project_id=' + PID), api('/api/version-ranking?project_id=' + PID)]);
  window.LASTV = rank.length ? rank[0].dataset_version_id : (vs.length ? vs[0].version_id : null);
  $('#t-vrank').innerHTML = table(rank, [['dataset_version_id', 'Version ID'], ['dataset_name', 'Dataset'], ['version_no', 'Ver'], ['row_count', 'Rows'], ['runs', 'Experiments'], ['avg_f1', 'Avg F1'], ['best_f1', 'Best F1'], ['avg_accuracy', 'Avg accuracy'], ['recommended', 'Recommended'], ['notes', 'Notes']]);
  $('#t-recs').innerHTML = table(r, [['rec_id', 'ID'], ['algorithm', 'Algorithm'], ['hyperparams', 'Settings'], ['predicted_f1', 'Predicted F1'], ['reason', 'Why'], ['status', 'Status']],
    x => x.status === 'NEW' ? `<button class="sm primary" onclick="applyRec(${x.rec_id})">Train this</button> <button class="sm" onclick="dismissRec(${x.rec_id})">Dismiss</button>` : '');
}
async function vMonitor() {
  const [s, mon] = await Promise.all([api('/api/summary?project_id=' + PID), api('/api/monitoring?project_id=' + PID)]);
  ACTIVE = s.active;
  $('#active-box').innerHTML = s.active
    ? `<h2>Deployed model</h2><p><b>${esc(s.active.algorithm)} v${s.active.version_no}</b> - deployment ${s.active.deployment_id}, baseline error ${(s.active.baseline_error * 100).toFixed(1)}%, live since ${esc(s.active.deployed_at)}</p>`
    : '<h2>No model deployed</h2><p class="hint">Train a model, then deploy it from the Train &amp; compare page. Monitoring starts once a model is live.</p>';
  $('#t-mon').innerHTML = table(mon.slice().reverse(), [['log_id', 'ID'], ['checked_at', 'Checked'], ['dataset_version_id', 'Batch version'], ['batch_size', 'Rows'], ['error_rate', 'Error'], ['drift_score', 'Drift'], ['drifted_feature', 'Top shift'], ['alert_level', 'Alert'], ['message', 'Detail']]);
}
async function vHistory() {
  const [d, e, a] = await Promise.all([api('/api/deployments?project_id=' + PID), api('/api/experiments?project_id=' + PID), api('/api/audit')]);
  $('#t-dep').innerHTML = table(d, [['deployment_id', 'ID'], ['algorithm', 'Algorithm'], ['version_no', 'Ver'], ['status', 'Status'], ['baseline_error', 'Baseline error'], ['deployed_at', 'Deployed'], ['retired_at', 'Retired']]);
  $('#t-exp').innerHTML = table(e.slice().reverse(), [['experiment_id', 'ID'], ['algorithm', 'Algorithm'], ['dataset_version_id', 'Data ver'], ['accuracy', 'Accuracy'], ['f1_score', 'F1'], ['training_time_sec', 'Train s'], ['trigger_source', 'Origin'], ['run_at', 'Run at']]);
  $('#t-audit').innerHTML = table(a, [['audit_id', 'ID'], ['table_name', 'Table'], ['record_id', 'Record'], ['action', 'Action'], ['old_value', 'From'], ['new_value', 'To'], ['changed_at', 'When']]);
}
async function vTables() {
  const t = await api('/api/tables');
  $('#t-tables').innerHTML = t.map(x => `<button onclick="browse('${x.name}',this)">${x.name} (${x.rows})</button>`).join('');
}
async function browse(name, btn) {
  document.querySelectorAll('#t-tables button').forEach(b => b.classList.remove('on')); btn.classList.add('on');
  const r = await api('/api/tables/' + name);
  $('#tbl-title').textContent = name + ' - latest 100 rows';
  $('#t-browse').innerHTML = table(r.rows, r.columns.map(c => [c, c]));
}

// ---------- actions ----------
const addProject = e => { e.preventDefault(); act(async () => { const r = await api('/api/projects', {method: 'POST', body: {project_name: $('#p-name').value, description: $('#p-desc').value}}); PID = r.project_id; e.target.reset(); }, 'Project created'); };
const addDataset = e => { e.preventDefault(); act(() => api('/api/datasets', {method: 'POST', body: {project_id: PID, dataset_name: $('#d-name').value, source: $('#d-src').value}}).then(() => e.target.reset()), 'Dataset added'); };
const addVersion = e => {
  e.preventDefault(); const f = new FormData();
  f.append('dataset_id', $('#v-dataset').value); f.append('rows', $('#v-rows').value); f.append('drift', $('#v-drift').value);
  if ($('#v-file').files[0]) f.append('file', $('#v-file').files[0]);
  act(() => api('/api/versions', {method: 'POST', body: f}), r => `Version saved with ${r.rows} rows`);
};
const train = e => { e.preventDefault(); let p; try { p = JSON.parse($('#t-params').value || '{}'); } catch { return toast('Settings must be valid JSON', true); }
  act(() => api('/api/train', {method: 'POST', body: {project_id: PID, dataset_version_id: +$('#t-version').value, algorithm: $('#t-algo').value, params: p}}), r => `${r.algorithm} v${r.version_no}: F1 ${r.f1_score}`); };
const trainAll = () => act(() => api('/api/train-all', {method: 'POST', body: {project_id: PID, dataset_version_id: +$('#t-version').value}}), r => `Trained ${r.length} baseline models`);
const deploy = id => act(() => api('/api/deploy', {method: 'POST', body: {mv_id: id}}), 'Model deployed; previous one archived');
const archive = id => act(() => api(`/api/models/${id}/archive`, {method: 'POST'}), 'Model archived');
const retire = id => confirm('Retire this model version? It cannot be deployed again.') && act(() => api(`/api/models/${id}/retire`, {method: 'POST'}), 'Model retired');
const genRecs = () => act(() => api('/api/recommendations/generate', {method: 'POST', body: {project_id: PID}}), r => r.length ? `${r.length} recommendations ready` : 'Every configuration has been tried');
const applyRec = id => act(() => api(`/api/recommendations/${id}/apply`, {method: 'POST', body: {dataset_version_id: window.LASTV}}), r => `Trained ${r.algorithm}: F1 ${r.f1_score}`);
const dismissRec = id => act(() => api(`/api/recommendations/${id}/dismiss`, {method: 'POST'}), 'Dismissed');
async function simulate(drift) {
  if (!ACTIVE) return toast('Deploy a model first', true);
  toast('Checking new batch...');
  const r = await act(() => api('/api/monitor/simulate', {method: 'POST', body: {deployment_id: ACTIVE.deployment_id, drift, rows: 1500, auto_retrain: $('#m-auto').checked}}));
  if (!r) return;
  const l = r.log, t = r.retrained;
  $('#m-result').innerHTML = `<div class="result"><span class="badge s-${l.alert_level}">${l.alert_level}</span> ${esc(l.message)}`
    + (t ? `<br>Retrained ${esc(t.algorithm)} on merged data (version ${t.merged_version_id}): F1 ${t.f1_score}. New model v${t.version_no} is now deployed and the old one is archived.` : '') + '</div>';
}
async function predictNow(e) {
  e.preventDefault();
  try {
    const r = await api('/api/predict', {method: 'POST', body: {project_id: PID, features: {pm10: $('#f-pm10').value, temperature: $('#f-temp').value, humidity: $('#f-hum').value, wind_speed: $('#f-wind').value, hour: $('#f-hour').value, month: $('#f-month').value}}});
    $('#pred-out').innerHTML = `Predicted pollution level: <b>${esc(r.prediction)}</b> (` + Object.entries(r.probabilities).map(([k, v]) => `${k} ${(v * 100).toFixed(0)}%`).join(', ') + ')';
  } catch (err) { toast(err.message, true); }
}
refresh();

// Air workspace uses the original air endpoints and Oracle tables; water/soil are untouched.
function airNavigate(target) {
  document.querySelector(`nav button[data-view="${target}"]`).click();
}
async function airWorkspaceRefresh() {
  const status = document.getElementById('air-workspace-status');
  try {
    const [versions, registry, summary] = await Promise.all([
      api('/api/versions?project_id=' + PID),
      api('/api/registry?project_id=' + PID),
      api('/api/summary?project_id=' + PID)
    ]);
    status.textContent = `${versions.length} dataset versions, ${registry.length} model versions. ` +
      (summary.active ? `Deployed: ${summary.active.algorithm} v${summary.active.version_no}.` : 'No deployed air model. Train and deploy one before predicting.');
  } catch(e) { status.textContent = 'Air workspace: ' + e.message; }
}
