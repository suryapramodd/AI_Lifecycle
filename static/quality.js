/* Water / soil quality module. Every sidebar page (Dashboard, Quality workspace, Projects & data,
   Train & compare, Recommendations, Monitoring, History & audit, Database) has a Water/Soil version here.
   app.js decides which loader runs (see refresh()). */
const QSPEC = {
 water: {features:['ph','turbidity','dissolved_oxygen','tds','temperature','conductivity'], units:['pH','NTU','mg/L','mg/L','°C','µS/cm'],
         defaults:{ph:7.1,turbidity:1,dissolved_oxygen:7.8,tds:180,temperature:24,conductivity:320}},
 soil:  {features:['ph','nitrogen','phosphorus','potassium','moisture','temperature'], units:['pH','mg/kg','mg/kg','mg/kg','%','°C'],
         defaults:{ph:6.8,nitrogen:65,phosphorus:35,potassium:170,moisture:35,temperature:25}}
};
const qEl=id=>document.getElementById(id);
const qKind=()=>qEl('q-kind').value;
const qCap=k=>k[0].toUpperCase()+k.slice(1);
const qEscape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const qApi=async (path,opts={})=>{
 const options={...opts};
 if(options.body && !(options.body instanceof FormData)){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(options.body);}
 const r=await fetch(path,options); const data=await r.json().catch(()=>({}));
 if(!r.ok) throw Error(data.error||`HTTP ${r.status}`); return data;
};
/* ---- projects: every Water/Soil call carries the selected project (remembered per type) ---- */
const QPIDS={};
const qUrl=(p)=>{const k=qKind(), id=QPIDS[k]; return `/api/quality/${k}/${p}`+(id?`?project_id=${id}`:'');};
async function qLoadProjects(){
 const kind=qKind(), ps=await qApi(`/api/quality/${kind}/projects`); if(qStale(kind)) return;
 if(!ps.some(p=>p.project_id==QPIDS[kind])) QPIDS[kind]=ps.length?ps[0].project_id:null;
 const sel=qEl('q-project'); sel.innerHTML=ps.map(p=>`<option value="${p.project_id}">${qEscape(p.project_name)}</option>`).join(''); sel.value=QPIDS[kind];
 QPROJECTS=ps;
}
let QPROJECTS=[];
const qSelectProject=v=>{QPIDS[qKind()]=Number(v); refresh();};
const qAddProject=e=>{e.preventDefault(); const f=e.target.elements, kind=qKind();
 act(async()=>{const r=await qApi(`/api/quality/${kind}/projects`,{method:'POST',body:{project_name:f.project_name.value,description:f.description.value}});
  QPIDS[kind]=r.project_id; e.target.reset(); return r;},'Project created');};
let QALGOS=null, QBEST=null;

/* ---- feature inputs: values are remembered per kind, so refreshes never wipe what the user typed ---- */
const QVAL={};
document.addEventListener('input',e=>{const f=e.target.dataset&&e.target.dataset.qf; if(f) QVAL[qKind()+'.'+f]=e.target.value;});
function qFeatureInputs(prefix){
 const k=qKind(), s=QSPEC[k];
 return s.features.map((f,i)=>{const v=QVAL[k+'.'+f]??s.defaults[f];
  return `<label>${f.replace(/_/g,' ')} (${s.units[i]})<input id="${prefix}-${f}" data-qf="${f}" type="number" step="any" required value="${v}"></label>`;}).join('');
}
function qReadFeatures(prefix){const o={};for(const f of QSPEC[qKind()].features)o[f]=Number(qEl(`${prefix}-${f}`).value);return o;}
function qFillSelect(el,html){const keep=el.value; el.innerHTML=html; if(keep&&[...el.options].some(o=>o.value===keep)) el.value=keep;}
const qDatasetOptions=ds=>ds.map(d=>`<option value="${d.dataset_id}">v${d.version_no} · ${qEscape(d.dataset_name)} (#${d.dataset_id}, ${d.row_count} rows)</option>`).join('');
const qStale=k=>k!==qKind();
async function qLoadAlgos(){
 if(!QALGOS){QALGOS=await qApi('/api/quality/algorithms'); qEl('qm-algo').innerHTML=Object.keys(QALGOS).map(a=>`<option>${a}</option>`).join(''); qFillParams();}
}
const qFillParams=()=>{if(QALGOS) qEl('qm-params').value=JSON.stringify(QALGOS[qEl('qm-algo').value].defaults);};

/* ---- actions (act() from app.js shows a toast and refreshes the page that is open) ---- */
const qUpload=e=>{e.preventDefault();const f=e.target.elements,file=f.file.files[0];if(!file)return toast('Choose a CSV file',true);
 const d=new FormData();d.append('file',file);d.append('name',f.name.value||file.name);
 act(async()=>{const r=await qApi(qUrl('upload'),{method:'POST',body:d});e.target.reset();return r;},r=>`Saved ${r.rows} labeled rows as dataset #${r.dataset_id}`);};
const qDemo=e=>{const f=e&&e.target&&e.target.elements; if(e&&e.preventDefault)e.preventDefault();
 const body=f?{rows:Number(f.rows.value||450),drift:f.drift.value}:{rows:450,drift:'none'};
 act(()=>qApi(qUrl('demo'),{method:'POST',body}),r=>`Created synthetic dataset #${r.dataset_id} (${r.rows} rows)`);};
const qTrain=(e,sel)=>{e.preventDefault();let params=null;
 if(sel==='qm'){try{params=JSON.parse(qEl('qm-params').value||'null');}catch{return toast('Settings must be valid JSON',true);}}
 const algo=qEl(sel+'-algo').value;toast(`Training ${algo}…`);
 act(()=>qApi(qUrl('train'),{method:'POST',body:{dataset_id:Number(qEl(sel+'-dataset').value),algorithm:algo,params}}),r=>`Trained model #${r.model_id}: F1 ${(r.f1_score*100).toFixed(1)}%`);};
const qTrainAll=sel=>{toast('Training 5 models…');
 act(()=>qApi(qUrl('train-all'),{method:'POST',body:{dataset_id:Number(qEl(sel+'-dataset').value)}}),r=>`Trained ${r.length} baseline models`);};
const qDeploy=id=>act(()=>qApi(qUrl('deploy'),{method:'POST',body:{model_id:id}}),'Model deployed; previous one archived');
const qArchive=id=>act(()=>qApi(qUrl(`models/${id}/archive`),{method:'POST'}),'Model archived');
const qRetire=id=>confirm('Retire this model? It cannot be deployed again.')&&act(()=>qApi(qUrl(`models/${id}/retire`),{method:'POST'}),'Model retired');
const qGenRecs=()=>act(()=>qApi(qUrl('recommendations/generate'),{method:'POST'}),r=>r.length?`${r.length} recommendations ready`:'Every configuration has been tried');
const qApplyRec=id=>{toast('Training recommendation…');act(()=>qApi(qUrl(`recommendations/${id}/apply`),{method:'POST',body:{dataset_id:QBEST}}),r=>`Trained ${r.algorithm}: F1 ${(r.f1_score*100).toFixed(1)}%`);};
const qDismissRec=id=>act(()=>qApi(qUrl(`recommendations/${id}/dismiss`),{method:'POST'}),'Dismissed');
async function qPredict(e,prefix,out){e.preventDefault();
 try{const r=await qApi(qUrl('predict'),{method:'POST',body:{features:qReadFeatures(prefix)}});
  qEl(out).innerHTML=`Predicted <b>${qEscape(r.prediction)}</b> (model #${r.model_id}, ${qEscape(r.algorithm||'')}): `+Object.entries(r.probabilities).map(([k,v])=>`${k} ${(v*100).toFixed(1)}%`).join(', ');
 }catch(err){toast(err.message,true);}}
function qShowCheck(r){
 const t=r.retrained;
 qEl('qmon-result').innerHTML=`<div class="result"><span class="badge s-${r.alert_level}">${r.alert_level}</span> ${qEscape(r.message)} (${r.rows} rows, F1 ${(r.f1_score*100).toFixed(1)}%)`+
  (t?`<br>Retrained ${qEscape(t.algorithm)} on merged data (dataset #${t.merged_dataset_id}): F1 ${(t.f1_score*100).toFixed(1)}%. New model #${t.model_id} is now deployed and the old one is archived.`:'')+'</div>';
}
async function qSimulate(drift){
 if(!qEl('qmon-active').dataset.has) return toast('Deploy a model first',true);
 toast('Checking new batch…');
 const r=await act(()=>qApi(qUrl('monitor/simulate'),{method:'POST',body:{drift,rows:600,auto_retrain:qEl('qmon-auto').checked}}));
 if(r) qShowCheck(r);
}
async function qEvaluate(){
 const id=Number(qEl('qmon-dataset').value); if(!id) return toast('Select a labeled dataset first',true);
 const r=await act(()=>qApi(qUrl('monitor'),{method:'POST',body:{dataset_id:id,auto_retrain:qEl('qmon-auto').checked}}));
 if(r) qShowCheck(r);
}

/* ---- Quality workspace page (all-in-one shortcut) ---- */
async function qRefresh(){
 const kind=qKind(), s=QSPEC[kind];
 qEl('q-fields').textContent='Required CSV columns: '+s.features.join(', ')+', quality (GOOD / MODERATE / POOR)';
 qEl('q-inputs').innerHTML=qFeatureInputs('qf');
 await qLoadAlgos();
 const [ds,ms]=await Promise.all([qApi(qUrl('datasets')),qApi(qUrl('models'))]);
 if(qStale(kind)) return;
 qFillSelect(qEl('q-dataset'),qDatasetOptions(ds));
 qEl('q-models').innerHTML=qModelsTable(ms);
}
const qModelsTable=ms=>table(ms,[['model_id','Model'],['dataset_name','Dataset'],['algorithm','Algorithm'],['status','Status'],['accuracy','Accuracy'],['f1_score','F1']],
 r=>(r.status==='TRAINED'||r.status==='ARCHIVED'?`<button class="sm" onclick="qDeploy(${r.model_id})">Deploy</button>`:''));

/* ---- Projects & data ---- */
async function qvData(){
 const kind=qKind(), s=QSPEC[kind];
 qEl('qd-fields').textContent='Required CSV columns: '+s.features.join(', ')+', quality (GOOD / MODERATE / POOR). Each upload or generated batch is saved as a new dataset version.';
 const ds=await qApi(qUrl('datasets')); if(qStale(kind)) return;
 qEl('qd-projects').innerHTML=table(QPROJECTS,[['project_id','ID'],['project_name','Project'],['description','Description'],['versions','Dataset versions'],['created_at','Created']]);
 qEl('qd-datasets').innerHTML=table(ds,[['version_no','Version'],['dataset_id','ID'],['dataset_name','Name'],['row_count','Rows'],['notes','Notes'],['created_at','Created']]);
}
/* ---- Train & compare ---- */
async function qvModels(){
 const kind=qKind(); await qLoadAlgos();
 const [ds,ms]=await Promise.all([qApi(qUrl('datasets')),qApi(qUrl('models'))]); if(qStale(kind)) return;
 qFillSelect(qEl('qm-dataset'),qDatasetOptions(ds));
 const sorted=[...ms].sort((a,b)=>b.f1_score-a.f1_score||b.model_id-a.model_id);
 qEl('qm-registry').innerHTML=table(sorted,[['model_id','ID'],['algorithm','Algorithm'],['dataset_id','Dataset'],['status','Status'],['accuracy','Accuracy'],['precision_score','Precision'],['recall_score','Recall'],['f1_score','F1'],['training_time_sec','Train s'],['trigger_source','Origin'],['hyperparams','Settings']],
  r=>(r.status==='TRAINED'||r.status==='ARCHIVED'?`<button class="sm" onclick="qDeploy(${r.model_id})">Deploy</button> `:'')
    +(r.status==='TRAINED'?`<button class="sm" onclick="qArchive(${r.model_id})">Archive</button> `:'')
    +(r.status!=='RETIRED'&&r.status!=='DEPLOYED'?`<button class="sm" onclick="qRetire(${r.model_id})">Retire</button>`:''));
}
/* ---- Recommendations ---- */
async function qvRecs(){
 const kind=qKind();
 const [recs,rank,ds]=await Promise.all([qApi(qUrl('recommendations')),qApi(qUrl('version-ranking')),qApi(qUrl('datasets'))]); if(qStale(kind)) return;
 QBEST=rank.length?rank[0].dataset_id:(ds.length?ds[0].dataset_id:null);
 qEl('qr-vrank').innerHTML=table(rank,[['dataset_id','Dataset ID'],['dataset_name','Dataset'],['row_count','Rows'],['runs','Experiments'],['avg_f1','Avg F1'],['best_f1','Best F1'],['avg_accuracy','Avg accuracy'],['recommended','Recommended'],['notes','Notes']]);
 qEl('qr-recs').innerHTML=table(recs,[['rec_id','ID'],['algorithm','Algorithm'],['hyperparams','Settings'],['predicted_f1','Predicted F1'],['reason','Why'],['status','Status']],
  x=>x.status==='NEW'?`<button class="sm primary" onclick="qApplyRec(${x.rec_id})">Train this</button> <button class="sm" onclick="qDismissRec(${x.rec_id})">Dismiss</button>`:'');
}
/* ---- Monitoring ---- */
async function qvMonitor(){
 const kind=qKind(); qEl('qmon-inputs').innerHTML=qFeatureInputs('qmf');
 const [sm,mon,ds]=await Promise.all([qApi(qUrl('summary')),qApi(qUrl('monitoring')),qApi(qUrl('datasets'))]); if(qStale(kind)) return;
 const a=sm.active, box=qEl('qmon-active'); box.dataset.has=a?'1':'';
 box.innerHTML=a?`<h2>Deployed ${kind} model</h2><p><b>${qEscape(a.algorithm)} #${a.model_id}</b> - held-out accuracy ${(a.accuracy*100).toFixed(1)}%, baseline error ${((1-a.accuracy)*100).toFixed(1)}%</p>`
  :`<h2>No ${kind} model deployed</h2><p class="hint">Train a model, then deploy it from the Train &amp; compare page. Monitoring starts once a model is live.</p>`;
 qFillSelect(qEl('qmon-dataset'),qDatasetOptions(ds));
 qEl('qmon-log').innerHTML=table(mon.slice().reverse(),[['check_id','ID'],['checked_at','Checked'],['dataset_id','Batch dataset'],['row_count','Rows'],['error_rate','Error'],['f1_score','F1'],['drift_score','Drift'],['drifted_feature','Top shift'],['alert_level','Alert'],['message','Detail']]);
}
/* ---- History & audit ---- */
async function qvHistory(){
 const kind=qKind();
 const [d,m,a]=await Promise.all([qApi(qUrl('deployments')),qApi(qUrl('models')),qApi(qUrl('audit'))]); if(qStale(kind)) return;
 qEl('qh-dep').innerHTML=table(d,[['deployment_id','ID'],['model_id','Model'],['algorithm','Algorithm'],['status','Status'],['baseline_error','Baseline error'],['deployed_at','Deployed'],['retired_at','Retired']]);
 qEl('qh-exp').innerHTML=table(m,[['model_id','ID'],['algorithm','Algorithm'],['dataset_id','Dataset'],['accuracy','Accuracy'],['f1_score','F1'],['training_time_sec','Train s'],['trigger_source','Origin'],['created_at','Run at']]);
 qEl('qh-audit').innerHTML=table(a,[['audit_id','ID'],['table_name','Table'],['record_id','Record'],['action','Action'],['old_value','From'],['new_value','To'],['changed_at','When']]);
}
/* ---- Database: only the water/soil tables ---- */
async function qvTables(){
 const t=(await qApi('/api/tables')).filter(x=>x.name.startsWith('quality_'));
 $('#t-tables').innerHTML=t.map(x=>`<button onclick="browse('${x.name}',this)">${x.name} (${x.rows})</button>`).join('');
}

/* ---- Dashboard ---- */
async function qualityDashboard(kind) {
 const kp=(n,l)=>`<div class="kpi"><b>${n}</b><span>${l}</span></div>`;
 const message=document.getElementById('dashboard-description');
 try {
  const [sm,models,mon]=await Promise.all([qApi(qUrl('summary')),qApi(qUrl('models')),qApi(qUrl('monitoring'))]);
  if(kind!==ENV_KIND) return;
  const k=sm.counts, active=sm.active;
  document.getElementById('kpis').innerHTML=kp(k.datasets,'dataset versions')+kp(k.samples,'samples')+kp(k.experiments,'experiments')+
   kp(active?qEscape(active.algorithm)+' #'+active.model_id:'none','deployed model')+
   kp(sm.last_alert?`<span class="badge s-${sm.last_alert.alert_level}">${sm.last_alert.alert_level}</span>`:'-','latest alert')+kp(k.open_recs,'open recommendations');
  const pn=(QPROJECTS.find(p=>p.project_id==QPIDS[kind])||{}).project_name;
  message.textContent=`${kind.toUpperCase()} quality${pn?' - project: '+pn:''}: datasets, experiments, deployments and monitoring from the ${kind} tables in Oracle.`+(models.length?'':' No models yet: open Projects & data to add a dataset, then Train & compare.');
  const latest={}; models.forEach(m=>{if(!latest[m.algorithm]||m.model_id>latest[m.algorithm].model_id) latest[m.algorithm]=m;});
  const L=Object.values(latest), asc=[...models].reverse();
  chart('c-f1',{type:'bar',data:{labels:L.map(m=>`${m.algorithm} #${m.model_id}`),datasets:[{label:'F1',data:L.map(m=>Number(m.f1_score)),backgroundColor:COL.accent}]},options:{scales:{y:{min:0,max:1}},plugins:{legend:{display:false}}}});
  chart('c-hist',{type:'line',data:{labels:asc.map(m=>'#'+m.model_id),datasets:[{label:'F1',data:asc.map(m=>Number(m.f1_score)),borderColor:COL.info,tension:.25},{label:'Accuracy',data:asc.map(m=>Number(m.accuracy)),borderColor:COL.mute,borderDash:[4,4],tension:.25}]},options:{scales:{y:{min:0,max:1}}}});
  const checks=mon.filter(c=>c.error_rate!=null);
  chart('c-err',{type:'line',data:{labels:checks.map(c=>'#'+c.check_id),datasets:[{label:'Error rate',data:checks.map(c=>Number(c.error_rate)),borderColor:COL.crit,pointBackgroundColor:checks.map(c=>({OK:COL.accent,WARNING:COL.warn,CRITICAL:COL.crit}[c.alert_level]))},{label:'Baseline',data:checks.map(c=>c.baseline_error==null?null:Number(c.baseline_error)),borderColor:COL.mute,borderDash:[5,5],pointRadius:0}]},options:{scales:{y:{min:0}}}});
  chart('c-status',{type:'doughnut',data:{labels:sm.status.map(x=>x.status),datasets:[{data:sm.status.map(x=>x.n),backgroundColor:[COL.accent,COL.info,COL.mute,COL.crit]}]},options:{plugins:{legend:{position:'bottom'}}}});
 } catch(e){ message.textContent='Unable to load quality graphs: '+e.message; }
}
