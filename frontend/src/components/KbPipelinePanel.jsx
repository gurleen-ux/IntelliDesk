import React, { useEffect, useState, useCallback, useRef } from 'react';
import { UploadCloud, Play, FolderSearch, RefreshCw, Loader2, FileWarning } from 'lucide-react';
import api from '../services/api';

const STATUS_STYLE = {
  ACTIVATED: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
  APPROVED_SCHEDULED: 'bg-blue-500/15 text-blue-600 dark:text-blue-400',
  RETRY_WAIT: 'bg-amber-500/15 text-amber-600 dark:text-amber-400',
  FAILED: 'bg-rose-500/15 text-rose-600 dark:text-rose-400',
  QUARANTINED: 'bg-rose-500/15 text-rose-600 dark:text-rose-400',
  REJECTED_QUALITY: 'bg-orange-500/15 text-orange-600 dark:text-orange-400',
  REJECTED_DUPLICATE: 'bg-slate-500/15 text-slate-600 dark:text-slate-300',
  ROLLED_BACK: 'bg-orange-500/15 text-orange-600 dark:text-orange-400',
};
const inputCls = 'w-full px-3 py-2 rounded-lg bg-theme-input border border-theme-border text-sm text-theme-primary focus:outline-none';

export default function KbPipelinePanel({ canManage, onChanged }) {
  const [status, setStatus] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [form, setForm] = useState({ title: '', category: 'policy', access_level: 'public', region: 'GLOBAL', product: 'All', effective_date: '', expiry_date: '', force_activation: false });
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const [s, j] = await Promise.all([api.get('/kb/pipeline/status'), api.get('/kb/jobs', { params: { limit: 15 } })]);
      setStatus(s.data); setJobs(j.data);
    } catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const run = async (fn, okText) => {
    setBusy(true); setMsg(null);
    try { const res = await fn(); setMsg({ ok: true, text: okText(res.data) }); await load(); onChanged?.(); }
    catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
    finally { setBusy(false); }
  };

  const upload = (e) => {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) { setMsg({ ok: false, text: 'Choose a PDF, DOCX or TXT file first.' }); return; }
    const fd = new FormData();
    fd.append('file', file);
    Object.entries(form).forEach(([k, v]) => { if (v !== '' && v !== null) fd.append(k, v); });
    run(() => api.post('/kb/documents/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } }),
      (j) => `${j.filename}: ${j.status}${j.last_error ? ` — ${j.last_error}` : ''}`);
    if (fileRef.current) fileRef.current.value = '';
  };

  if (loading) return <div className="flex items-center gap-2 text-theme-secondary"><Loader2 className="w-4 h-4 animate-spin" /> Loading pipeline…</div>;

  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-bold text-theme-primary flex items-center gap-2"><UploadCloud className="w-4 h-4" /> Update pipeline</h3>
        {status && (
          <div className="flex flex-wrap gap-2 text-[11px] font-mono">
            <span className={`px-2 py-0.5 rounded-md font-bold ${status.in_maintenance_window ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' : 'bg-theme-hover text-theme-secondary'}`}>
              {status.in_maintenance_window ? 'IN MAINTENANCE WINDOW' : `Window ${status.maintenance_window.start}–${status.maintenance_window.end} UTC`}
            </span>
            <span className="px-2 py-0.5 rounded-md bg-theme-hover">Pending activation: {status.pending_activation}</span>
            <span className="px-2 py-0.5 rounded-md bg-theme-hover">Daily scan {status.update_time} UTC</span>
            {status.simulate_outage && <span className="px-2 py-0.5 rounded-md bg-rose-500/15 text-rose-600 dark:text-rose-400 font-bold">OUTAGE SIMULATED</span>}
          </div>
        )}
      </div>

      {msg && <div role="status" className={`p-3 rounded-xl text-sm border ${msg.ok ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300' : 'bg-rose-500/10 border-rose-500/30 text-rose-700 dark:text-rose-300'}`}>{msg.text}</div>}

      {canManage ? (
        <>
          <form onSubmit={upload} className="grid md:grid-cols-4 gap-3 items-end">
            <label className="text-xs font-medium text-theme-secondary md:col-span-2">File (PDF, DOCX, TXT, MD)
              <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.md" className={`${inputCls} mt-1.5`} /></label>
            <label className="text-xs font-medium text-theme-secondary">Title (optional)
              <input className={`${inputCls} mt-1.5`} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Defaults to file name" /></label>
            <label className="text-xs font-medium text-theme-secondary">Category
              <select className={`${inputCls} mt-1.5`} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                <option value="policy">Policy</option><option value="faq">FAQ</option><option value="product_guide">Product guide</option><option value="troubleshooting">Troubleshooting</option></select></label>
            <label className="text-xs font-medium text-theme-secondary">Access level
              <select className={`${inputCls} mt-1.5`} value={form.access_level} onChange={(e) => setForm({ ...form, access_level: e.target.value })}>
                <option>public</option><option>customer</option><option>agent</option><option>internal</option></select></label>
            <label className="text-xs font-medium text-theme-secondary">Region
              <input className={`${inputCls} mt-1.5`} value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value.toUpperCase() })} /></label>
            <label className="text-xs font-medium text-theme-secondary">Product
              <input className={`${inputCls} mt-1.5`} value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })} /></label>
            <label className="text-xs font-medium text-theme-secondary">Effective date
              <input type="date" className={`${inputCls} mt-1.5`} value={form.effective_date} onChange={(e) => setForm({ ...form, effective_date: e.target.value })} /></label>
            <label className="text-xs font-medium text-theme-secondary">Expiry date
              <input type="date" className={`${inputCls} mt-1.5`} value={form.expiry_date} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} /></label>
            <label className="text-xs font-medium text-theme-secondary flex items-center gap-2 md:col-span-2">
              <input type="checkbox" checked={form.force_activation} onChange={(e) => setForm({ ...form, force_activation: e.target.checked })} />
              Activate immediately (skip the maintenance window)</label>
            <button disabled={busy} className="md:col-span-1 flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-[#355C7D] hover:bg-[#2c4d69] text-white text-sm font-semibold disabled:opacity-60">
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <UploadCloud className="w-4 h-4" />} Upload &amp; validate</button>
          </form>
          <div className="flex flex-wrap gap-3">
            <button disabled={busy} onClick={() => run(() => api.post('/kb/pipeline/run'), (r) => `Cycle done: ${r.activated} activated, ${r.retried} retried, ${r.rolled_back} rolled back${r.scan ? `, scan processed ${r.scan.new_or_modified} new/modified file(s)` : ''}.`)}
              className="flex items-center gap-2 px-3 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold disabled:opacity-60"><Play className="w-4 h-4" /> Run pipeline cycle now</button>
            <button disabled={busy} onClick={() => run(() => api.post('/kb/pipeline/scan'), (r) => `Scanned ${r.scanned} file(s): ${r.new_or_modified} new/modified, ${r.skipped_unchanged} unchanged.`)}
              className="flex items-center gap-2 px-3 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold disabled:opacity-60"><FolderSearch className="w-4 h-4" /> Scan inbox folder</button>
          </div>
        </>
      ) : <p className="text-sm text-theme-secondary">Only administrators can upload documents or run the pipeline.</p>}

      <div>
        <div className="flex items-center justify-between mb-2">
          <h4 className="text-sm font-bold">Recent update jobs</h4>
          <button onClick={load} className="p-1.5 rounded hover:bg-theme-hover" title="Refresh"><RefreshCw className="w-3.5 h-3.5" /></button>
        </div>
        {jobs.length === 0 ? <p className="text-sm text-theme-secondary">No update jobs yet.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-xs">
            <thead><tr className="text-left text-theme-secondary"><th className="py-1.5 pr-3">File</th><th className="pr-3">Status</th><th className="pr-3">Attempts</th><th className="pr-3">Next retry</th><th>Detail</th></tr></thead>
            <tbody className="divide-y divide-theme-border">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="py-1.5 pr-3 font-medium">{j.filename}</td>
                  <td className="pr-3"><span className={`px-2 py-0.5 rounded-md font-bold ${STATUS_STYLE[j.status] || 'bg-theme-hover'}`}>{j.status}</span></td>
                  <td className="pr-3 font-mono">{j.attempts}</td>
                  <td className="pr-3 font-mono">{j.next_retry_at ? j.next_retry_at.replace('T', ' ').slice(0, 16) : '—'}</td>
                  <td className="text-theme-secondary max-w-md truncate" title={j.last_error || ''}>{j.last_error ? <span className="inline-flex items-center gap-1"><FileWarning className="w-3 h-3" />{j.last_error}</span> : '—'}</td>
                </tr>))}
            </tbody></table></div>
        )}
      </div>
    </section>
  );
}
