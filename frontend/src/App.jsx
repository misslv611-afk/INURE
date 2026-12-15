import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, ArrowUpRight, Microscope, LayoutDashboard, Upload, History,
  Settings, ShieldCheck, CircleHelp, FileImage, AlertCircle, LoaderCircle,
  Trash2, Printer, RefreshCw, Search, CheckCircle2, ExternalLink
} from 'lucide-react';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const nav = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'analysis', label: 'New analysis', icon: Upload },
  { id: 'history', label: 'Analysis history', icon: History },
  { id: 'models', label: 'Model information', icon: Settings },
  { id: 'about', label: 'About INURE', icon: CircleHelp },
];
const pageTitles = { overview: 'Overview', analysis: 'New analysis', history: 'Analysis history', models: 'Model information', about: 'About INURE', result: 'Analysis results' };

export default function App() {
  const [page, setPage] = useState('overview');
  const [health, setHealth] = useState(null);
  const [models, setModels] = useState(null);
  const [task, setTask] = useState('cnmc_all');
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [query, setQuery] = useState('');
  const [reviewStatus, setReviewStatus] = useState('all');
  const [reviewLabel, setReviewLabel] = useState('');
  const [reviewNotes, setReviewNotes] = useState('');
  const [reviewer, setReviewer] = useState('');
  const [reviewBusy, setReviewBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const reload = useCallback(async () => {
    try {
      const [h, m, a] = await Promise.all([
        fetch(`${API}/api/health`), fetch(`${API}/api/models`), fetch(`${API}/api/analyses`)
      ]);
      if (!h.ok || !m.ok || !a.ok) throw new Error('API returned an error');
      const [healthData, modelData, analysisData] = await Promise.all([h.json(), m.json(), a.json()]);
      setHealth(healthData); setModels(modelData.models); setHistory(analysisData.items || []);
    } catch {
      setHealth({ status: 'offline' }); setModels(null);
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const filteredHistory = useMemo(() => history.filter(item => {
    const matchesText = `${item.filename} ${item.id}`.toLowerCase().includes(query.toLowerCase());
    const matchesReview = reviewStatus === 'all' || item.review?.status === reviewStatus;
    return matchesText && matchesReview;
  }), [history, query, reviewStatus]);

  function selectFile(nextFile) {
    if (preview) URL.revokeObjectURL(preview);
    setError(''); setNotice(''); setResult(null); setFile(nextFile || null);
    setPreview(nextFile ? URL.createObjectURL(nextFile) : '');
  }

  async function analyse(event) {
    event.preventDefault();
    if (!file) return;
    if (file.size > 12 * 1024 * 1024) { setError('Choose an image smaller than 12 MB.'); return; }
    setBusy(true); setError('');
    try {
      const body = new FormData(); body.append('file', file); body.append('task', task);
      const response = await fetch(`${API}/api/analyze`, { method: 'POST', body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Analysis failed.');
      setResult(data); setPage('result'); await reload();
    } catch (err) { setError(err.message || 'Could not reach the analysis API.'); }
    finally { setBusy(false); }
  }

  async function openRecord(id) {
    setError('');
    try {
      const response = await fetch(`${API}/api/analyses/${encodeURIComponent(id)}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not load this record.');
      setResult(data); setReviewLabel(data.review?.label || ''); setReviewNotes(data.review?.notes || '');
      setReviewer(data.review?.reviewed_by || ''); setPage('result');
    } catch (err) { setError(err.message); }
  }

  async function saveReview() {
    if (!result) return;
    setReviewBusy(true); setError(''); setNotice('');
    try {
      const response = await fetch(`${API}/api/analyses/${encodeURIComponent(result.id)}/review`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: 'reviewed', label: reviewLabel, notes: reviewNotes, reviewed_by: reviewer })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not save review.');
      setResult(data); setNotice('Professional review notes saved.'); await reload();
    } catch (err) { setError(err.message); }
    finally { setReviewBusy(false); }
  }

  async function removeRecord(id) {
    if (!window.confirm(`Delete analysis ${id} and its stored image? This cannot be undone.`)) return;
    try {
      const response = await fetch(`${API}/api/analyses/${encodeURIComponent(id)}`, { method: 'DELETE' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Delete failed.');
      setResult(null); setNotice('Analysis record deleted.'); setPage('history'); await reload();
    } catch (err) { setError(err.message); }
  }

  const completed = history.filter(item => item.status === 'completed').length;
  const reviewed = history.filter(item => item.review?.status === 'reviewed').length;

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><div className="brandmark"><Microscope /></div><div><b>INURE</b><small>LABORATORY INTELLIGENCE</small></div></div>
      <div className="side-label">WORKSPACE</div>
      <nav>{nav.map(item => <button key={item.id} className={`nav ${page === item.id ? 'active' : ''}`} onClick={() => { setPage(item.id); setError(''); setNotice(''); }}><item.icon size={17}/>{item.label}</button>)}</nav>
      <div className="side-bottom"><i className={health?.status === 'ok' ? 'online' : 'offline'}/>{health?.status === 'ok' ? 'Analysis service connected' : 'Service unavailable'}<small>RESEARCH MVP · 1.0</small></div>
    </aside>
    <main>
      <header className="topbar"><span>Workspace　/　{pageTitles[page] || 'Workspace'}</span><div className="role">LOCAL LAB WORKSPACE <b>IN</b></div></header>
      <div className="content">
        {error && <div className="error global-error"><AlertCircle size={15}/>{error}<button className="link" onClick={() => setError('')}>Dismiss</button></div>}
        {notice && <div className="success-note"><CheckCircle2 size={15}/>{notice}<button className="link" onClick={() => setNotice('')}>Dismiss</button></div>}

        {page === 'overview' && <>
          <div className="eyebrow">YOUR WORKSPACE · RESEARCH MODE</div>
          <div className="welcome"><div><h1>Good to see you.</h1><p>Your image review workspace is ready.</p></div><button className="primary" onClick={() => setPage('analysis')}>＋ Start new analysis</button></div>
          <div className="metrics">
            <Metric label="MODEL-PROCESSED RECORDS" value={completed} note="Inference completed by an installed model"/>
            <Metric label="IMAGES IN WORKSPACE" value={history.length} note="Saved local analysis records"/>
            <Metric label="HUMAN REVIEWS SAVED" value={reviewed} note="Review notes recorded in this workspace"/>
          </div>
          <div className="columns">
            <div className="panel"><div className="panelhead"><div><h2>Recent analyses</h2><p>Your latest image-processing activity</p></div><button className="link" onClick={() => setPage('history')}>View all</button></div>
              {history.length ? history.slice(0, 5).map(item => <HistoryRow key={item.id} item={item} onClick={() => openRecord(item.id)}/>) : <Empty title="Your workspace is clear" copy="Upload a microscopy image to begin your first analysis."/>}
            </div>
            <div className="panel dark"><h2>System status</h2><p>Live local service and model availability</p><Status label="API SERVICE" value={health?.status === 'ok' ? 'Connected' : 'Unavailable'}/><Status label="C-NMC MODEL" value={models?.cnmc_all?.installed ? 'Checkpoint installed' : 'Not installed'}/><Status label="BLOODMNIST MODEL" value={models?.wbc?.installed ? 'Checkpoint installed' : 'Not installed'}/><button className="dark-link" onClick={reload}><RefreshCw size={13}/> Refresh status</button></div>
          </div><Safety/>
        </>}

        {page === 'analysis' && <>
          <div className="eyebrow">IMAGE INTAKE</div><h1>Start a new analysis</h1><p className="subtitle">Upload an individual-cell microscopy image and select its matching research task.</p>
          <form className="analysis-grid" onSubmit={analyse}>
            <div className="panel upload-panel"><label className="dropzone" htmlFor="file">{preview ? <img src={preview} alt="Selected microscopy image preview"/> : <><div className="upload-icon"><Upload size={30}/></div><h3>Choose a microscopy image</h3><p>Browse a JPG or PNG file from your device</p><span className="primary">Browse files</span><small>JPG · JPEG · PNG · MAXIMUM 12 MB</small></>}</label>
              <input id="file" type="file" accept="image/png,image/jpeg,.jpg,.jpeg,.png" onChange={event => selectFile(event.target.files?.[0])}/>
              {file && <div className="file-row"><FileImage size={17}/><span>{file.name} · {(file.size / 1024 / 1024).toFixed(2)} MB</span><button type="button" className="link" onClick={() => selectFile(null)}>Remove</button></div>}
              <div className="privacy"><ShieldCheck size={15}/>Image is stored in this local project workspace. Do not upload identifiable patient data.</div>
            </div>
            <div className="panel task-panel"><h2>Choose analysis task</h2><p>Only choose a task that matches the image type and dataset scope.</p>
              <label className={`task ${task === 'cnmc_all' ? 'selected' : ''}`}><input type="radio" checked={task === 'cnmc_all'} onChange={() => setTask('cnmc_all')}/><span><b>01 · ALL-related cell classification</b><small>C-NMC: leukemic B-lymphoblast vs normal B-lymphoid precursor</small></span></label>
              <label className={`task ${task === 'wbc' ? 'selected' : ''}`}><input type="radio" checked={task === 'wbc'} onChange={() => setTask('wbc')}/><span><b>02 · General blood-cell classification</b><small>BloodMNIST: eight separate cell categories</small></span></label>
              <div className="warning"><AlertCircle size={16}/>A compatible trained checkpoint is required. If it is missing, INURE saves the image and quality checks but does not invent a prediction. Whole-smear detection is not included.</div>
              <button className="primary full" disabled={!file || busy}>{busy ? <><LoaderCircle className="spin"/> Processing image…</> : 'Run analysis'}</button>
            </div>
          </form><div className="guidance"><b>Before you analyse</b><p>Use an individual-cell crop from a compatible imaging workflow. Brightness and blur checks are simple technical heuristics, not clinical image-quality validation.</p></div>
        </>}

        {page === 'history' && <>
          <div className="eyebrow">WORKSPACE RECORDS</div><h1>Analysis history</h1><p className="subtitle">Search, open, review or remove locally stored records.</p>
          <div className="history-tools"><div className="searchbox"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search filename or analysis ID"/></div><select value={reviewStatus} onChange={e => setReviewStatus(e.target.value)}><option value="all">All review states</option><option value="pending">Pending review</option><option value="reviewed">Reviewed</option><option value="flagged">Flagged</option></select><button className="secondary" onClick={reload}><RefreshCw size={14}/> Refresh</button></div>
          <div className="panel history-panel">{filteredHistory.length ? filteredHistory.map(item => <HistoryRow key={item.id} item={item} onClick={() => openRecord(item.id)} onDelete={() => removeRecord(item.id)}/>) : <Empty title="No matching analyses" copy="Try another search or upload a microscopy image."/>}</div>
        </>}

        {page === 'models' && <>
          <div className="eyebrow">SYSTEM · MODEL REGISTRY</div><h1>Model information</h1><p className="subtitle">Model status is read from the backend. A checkpoint is not proof of clinical performance.</p>
          <div className="info-grid">
            <ModelCard model={models?.cnmc_all} fallbackTitle="C-NMC ALL-related cell classifier" link="https://www.cancerimagingarchive.net/collection/c-nmc-2019/" linkText="C-NMC 2019 dataset information"/>
            <ModelCard model={models?.wbc} fallbackTitle="BloodMNIST general cell classifier" link="https://medmnist.com/" linkText="MedMNIST dataset information"/>
          </div>
          <div className="panel info-wide"><h2>Platform capabilities</h2><Status label="API service" value={health?.status === 'ok' ? 'Connected' : 'Unavailable'}/><Status label="Image input" value="JPG / PNG · maximum 12 MB"/><Status label="Image quality checks" value="Brightness, dimensions and blur heuristic"/><Status label="Analysis history" value="SQLite local database"/><Status label="Human review notes" value="Available · local workspace only"/><Status label="Whole-smear detection / segmentation" value="Not implemented"/><Status label="Clinical validation" value="Not performed"/></div>
          <div className="warning"><AlertCircle size={16}/>The C-NMC and BloodMNIST tasks are separate. Do not mix their labels or treat either model as a whole-slide detector.</div><Safety/>
        </>}

        {page === 'about' && <>
          <div className="eyebrow">ABOUT THE PLATFORM</div><h1>See cells more clearly.</h1><p className="subtitle">INURE is an AI-assisted digital blood-smear image review research prototype.</p>
          <div className="about-hero"><div><span className="about-kicker">IMAGE REVIEW · RESEARCH SUPPORT</span><h2>A structured workspace for microscopy image intake, technical checks and human review.</h2><p>INURE brings image upload, basic quality heuristics, optional model-assisted classification and local review history into one interface. Predictions are available only when a compatible trained checkpoint has been installed.</p></div><div className="about-symbol"><Microscope size={72}/></div></div>
          <div className="info-grid about-grid"><InfoStep n="01" title="Upload" text="Submit an individual-cell microscopy image in JPG or PNG format."/><InfoStep n="02" title="Assess" text="Run basic dimensions, brightness and focus heuristics."/><InfoStep n="03" title="Classify" text="Use a compatible task-specific model when one has been trained and installed."/><InfoStep n="04" title="Review" text="Save human review labels, reviewer details and notes for each record."/><InfoStep n="05" title="Track" text="Reopen, search, print and manage saved analysis records."/></div>
          <div className="panel info-wide"><h2>Intended use and limitations</h2><p>INURE is intended for research, education and software prototyping. It is not a medical device and does not independently diagnose leukemia or any other disease. It must not replace a qualified pathologist, laboratory protocol or confirmatory testing.</p><p>The C-NMC task is limited to two classes of individual-cell images. BloodMNIST is a separate eight-class dataset task. Neither classifier detects or counts cells in a whole-smear image. Whole-smear analysis requires a separately trained detector and segmentation workflow.</p></div><Safety/>
        </>}

        {page === 'result' && result && <>
          <div className="eyebrow">ANALYSIS REFERENCE · {result.id}</div><div className="result-title"><div><h1>Analysis results</h1><p className="subtitle">Review the model output, image checks and human review record.</p></div><div className="result-actions"><button className="secondary" onClick={() => window.print()}><Printer size={14}/> Print report</button><button className="danger-button" onClick={() => removeRecord(result.id)}><Trash2 size={14}/> Delete</button></div></div>
          <div className="result-grid"><div className="panel image-panel"><h2>Uploaded microscopy image</h2><img src={`${API}${result.image_url}`} alt="Uploaded microscopy cell"/><small>{result.filename} · {result.image_width} × {result.image_height}px · {new Date(result.created_at).toLocaleString()}</small></div>
            <div className="panel prediction"><h2>Model output</h2><span className={`tag ${result.prediction?.available ? 'good' : 'warn'}`}>{result.prediction?.available ? 'MODEL OUTPUT AVAILABLE' : 'MODEL UNAVAILABLE'}</span>{result.prediction?.available ? <><h3>{result.prediction.label}</h3><b className="confidence">{(result.prediction.confidence * 100).toFixed(1)}% model score</b><p>{result.prediction.interpretation_note || 'This score is not a clinical probability.'}</p><div className="probabilities">{Object.entries(result.prediction.class_probabilities || {}).map(([name, value]) => <div key={name}><span>{name}</span><b>{(value * 100).toFixed(1)}%</b><div className="prob-track"><i style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }}/></div></div>)}</div></> : <><h3>Inference not performed</h3><p>{result.prediction?.reason || 'No compatible trained model is available.'}</p></>}<hr/><h2>Image quality checks</h2>{Object.entries(result.quality || {}).map(([key, value]) => key !== 'note' && <Status key={key} label={key.replaceAll('_', ' ')} value={typeof value === 'boolean' ? (value ? 'Pass · heuristic' : 'Review') : String(value)}/>)}</div></div>
          <div className="panel review-panel"><div><h2>Professional review</h2><p>Record a human review separately from the model output. This is a local prototype workflow, not a verified clinical sign-off.</p></div><div className="review-grid"><label>Reviewer name<input value={reviewer} onChange={e => setReviewer(e.target.value)} placeholder="Enter reviewer name"/></label><label>Review label<select value={reviewLabel} onChange={e => setReviewLabel(e.target.value)}><option value="">Select a review label</option><option value="agree">Agrees with model output</option><option value="disagree">Disagrees with model output</option><option value="inconclusive">Inconclusive / needs further review</option><option value="not_applicable">Not applicable</option></select></label><label className="notes-field">Review notes<textarea value={reviewNotes} onChange={e => setReviewNotes(e.target.value)} rows="3" placeholder="Add observations or follow-up notes…"/></label></div><div className="review-footer"><span className="tag">Current status: {result.review?.status || 'pending'}</span><button className="primary" onClick={saveReview} disabled={reviewBusy}>{reviewBusy ? 'Saving…' : 'Save human review'}</button></div>{result.review?.reviewed_at && <small className="muted-text">Last saved: {new Date(result.review.reviewed_at).toLocaleString()}</small>}</div>
          <Safety/><button className="secondary" onClick={() => setPage('history')}>Back to history</button>
        </>}
      </div>
      <footer>INURE is a research prototype. AI output is not a diagnosis. Final interpretation remains with qualified professionals.</footer>
    </main>
  </div>;
}

function Metric({ label, value, note }) { return <div className="panel metric"><small>{label}</small><strong>{value}</strong><span>{note}</span></div>; }
function Status({ label, value }) { return <div className="status"><span>{label}</span><b>{value}</b></div>; }
function Empty({ title, copy }) { return <div className="empty"><Activity/><b>{title}</b><p>{copy}</p></div>; }
function HistoryRow({ item, onClick, onDelete }) { return <div className="history-row-wrap"><button className="history-row" onClick={onClick}><span className="file-icon"><FileImage size={18}/></span><span className="history-info"><b>{item.filename}</b><small>{item.task_label} · {new Date(item.created_at).toLocaleString()}</small></span><span className={`tag ${item.status === 'completed' ? 'good' : 'warn'}`}>{item.status.replaceAll('_', ' ')}</span><span className="tag">{item.review?.status || 'pending'}</span><ArrowUpRight size={17}/></button>{onDelete && <button className="icon-button" title="Delete record" onClick={onDelete}><Trash2 size={15}/></button>}</div>; }
function ModelCard({ model, fallbackTitle, link, linkText }) { return <div className="panel info-card"><div className="info-card-head"><span className="info-icon"><Microscope/></span><span className={`tag ${model?.installed ? 'good' : 'warn'}`}>{model?.installed ? 'Checkpoint installed' : 'Not installed'}</span></div><h2>{model?.name || fallbackTitle}</h2><p className="info-lead">{model?.dataset || 'Dataset status unavailable'} · {model?.task || 'Task information unavailable'}</p><Status label="Architecture" value={model?.architecture || 'ResNet-18 baseline'}/><Status label="Checkpoint" value={model?.installed ? `${model.filename} · ${(model.size_bytes / 1024 / 1024).toFixed(1)} MB` : 'Not found in backend/models'}/><Status label="Metrics file" value={model?.metrics_available ? 'Available' : 'Not available'}/>{model?.classes?.length > 0 && <p className="info-note">Classes: {model.classes.join(' · ')}</p>}<p className="info-note">{model?.scope || 'A compatible trained checkpoint is required.'}</p>{model?.metrics && <div className="metric-summary"><b>Saved evaluation report</b><pre>{JSON.stringify(model.metrics.validation_metrics || model.metrics.test_metrics || model.metrics, null, 2)}</pre></div>}<a href={link} target="_blank" rel="noreferrer">{linkText} <ExternalLink size={12}/></a></div>; }
function InfoStep({ n, title, text }) { return <div className="panel info-card"><h2>{n} · {title}</h2><p>{text}</p></div>; }
function Safety() { return <div className="safety"><ShieldCheck size={20}/><div><b>Research prototype · not for diagnosis</b><p>INURE supports image review and workflow prototyping. AI outputs require independent validation and qualified professional interpretation.</p></div></div>; }
