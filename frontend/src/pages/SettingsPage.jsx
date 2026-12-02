import React, { useEffect, useState, useCallback } from 'react';
import { Save, Loader2, RotateCcw, Trash2, Plus, CalendarDays, ScrollText } from 'lucide-react';
import api from '../services/api';

const inputCls = 'w-full px-3 py-2 rounded-lg bg-theme-input border border-theme-border text-sm text-theme-primary focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]';
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const SECTIONS = [
  { key: 'sla_hours_config', title: 'SLA targets (business hours per priority)', hint: 'Saving recalculates the deadline of every open ticket.',
    fields: ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((p) => ({ name: p, label: p, type: 'number', step: 0.5 })) },
  { key: 'sla_config', title: 'SLA warning', fields: [{ name: 'warning_ratio', label: 'Warn when this share of the SLA is used (0-1)', type: 'number', step: 0.05 }] },
  { key: 'business_hours_config', title: 'Business hours & working days', hint: 'Days that are not ticked count as weekends.',
    fields: [{ name: 'start', label: 'Start (HH:MM, UTC)', type: 'text' }, { name: 'end', label: 'End (HH:MM, UTC)', type: 'text' }, { name: 'days', label: 'Working days', type: 'days' }] },
  { key: 'escalation_config', title: 'Escalation rules', fields: [
    { name: 'repeated_negative_count', label: 'Consecutive negative messages that trigger escalation', type: 'number', step: 1 },
    { name: 'unresolved_negative_minutes', label: 'Minutes a negative conversation may stay unresolved', type: 'number', step: 1 }] },
  { key: 'session_config', title: 'Sessions', fields: [
    { name: 'inactivity_minutes', label: 'Expire session after (minutes idle)', type: 'number', step: 1 },
    { name: 'restore_window_hours', label: 'Restore summary if customer returns within (hours)', type: 'number', step: 1 },
    { name: 'context_messages', label: 'Messages of context kept (min. 10)', type: 'number', step: 1 }] },
  { key: 'language_config', title: 'Languages', fields: [
    { name: 'primary', label: 'Primary language code', type: 'text' },
    { name: 'additional', label: 'Additional languages (comma separated, at least 3)', type: 'list' },
    { name: 'low_confidence_threshold', label: 'Ask for clarification below this confidence', type: 'number', step: 0.05 }] },
  { key: 'maintenance_window_config', title: 'Maintenance window (approved KB updates go live only here)', fields: [
    { name: 'start', label: 'Start (HH:MM, UTC)', type: 'text' }, { name: 'end', label: 'End (HH:MM, UTC)', type: 'text' }] },
  { key: 'kb_config', title: 'Knowledge-base pipeline', fields: [
    { name: 'update_time', label: 'Daily scheduled update time (HH:MM, UTC)', type: 'text' },
    { name: 'retry_minutes', label: 'Retry delays in minutes (comma separated)', type: 'list-number' },
    { name: 'health_check_minutes', label: 'Auto-rollback window after activation (minutes)', type: 'number', step: 1 },
    { name: 'min_quality', label: 'Minimum quality score (0-1)', type: 'number', step: 0.05 },
    { name: 'max_quality_drop', label: 'Maximum allowed quality drop vs active version', type: 'number', step: 0.05 },
    { name: 'near_duplicate_similarity', label: 'Near-duplicate similarity threshold', type: 'number', step: 0.01 },
    { name: 'simulate_outage', label: 'Simulate a knowledge-base service outage (testing)', type: 'bool' }] },
  { key: 'ocr_config', title: 'Files & OCR', fields: [
    { name: 'background_threshold_seconds', label: 'Move to background queue after (seconds)', type: 'number', step: 1 },
    { name: 'max_upload_mb', label: 'Maximum upload size (MB)', type: 'number', step: 1 },
    { name: 'retention_days', label: 'Delete uploaded files after (days)', type: 'number', step: 1 },
    { name: 'max_retries', label: 'Retries for failed processing', type: 'number', step: 1 },
    { name: 'min_sharpness', label: 'Blur threshold (higher = stricter)', type: 'number', step: 5 }] },
];

const toDraft = (fields, value) => Object.fromEntries(fields.map((f) => [f.name,
  f.type === 'list' || f.type === 'list-number' ? (value?.[f.name] || []).join(', ') : value?.[f.name]]));

function Section({ spec, value, onSaved }) {
  const [draft, setDraft] = useState(() => toDraft(spec.fields, value));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  useEffect(() => setDraft(toDraft(spec.fields, value)), [value, spec]);

  const save = async () => {
    setBusy(true); setMsg(null);
    try {
      const body = {};
      spec.fields.forEach((f) => {
        const v = draft[f.name];
        if (f.type === 'number') body[f.name] = Number(v);
        else if (f.type === 'list') body[f.name] = String(v).split(',').map((x) => x.trim()).filter(Boolean);
        else if (f.type === 'list-number') body[f.name] = String(v).split(',').map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x) && String(x) !== '');
        else body[f.name] = v;
      });
      const res = await api.put(`/system/config/${spec.key}`, body);
      const n = res.data.tickets_recalculated;
      setMsg({ ok: true, text: n ? `Saved. ${n} open ticket deadline(s) recalculated.` : 'Saved.' });
      onSaved();
    } catch (e) {
      setMsg({ ok: false, text: e.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-4">
      <div>
        <h3 className="font-bold text-theme-primary">{spec.title}</h3>
        {spec.hint && <p className="text-xs text-theme-secondary mt-0.5">{spec.hint}</p>}
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        {spec.fields.map((f) => (
          <label key={f.name} className="text-xs font-medium text-theme-secondary block">
            {f.label}
            {f.type === 'bool' ? (
              <input type="checkbox" className="ml-3 align-middle" checked={!!draft[f.name]} onChange={(e) => setDraft({ ...draft, [f.name]: e.target.checked })} />
            ) : f.type === 'days' ? (
              <div className="mt-1.5 flex flex-wrap gap-2">
                {DAYS.map((d, i) => {
                  const on = (draft.days || []).includes(i);
                  return (
                    <button type="button" key={d} onClick={() => setDraft({ ...draft, days: on ? draft.days.filter((x) => x !== i) : [...(draft.days || []), i].sort() })}
                      className={`px-2.5 py-1 rounded-md border text-xs font-semibold ${on ? 'bg-[#355C7D] text-white border-[#355C7D]' : 'bg-theme-input border-theme-border text-theme-secondary'}`}>{d}</button>
                  );
                })}
              </div>
            ) : (
              <input className={`${inputCls} mt-1.5`} type={f.type === 'number' ? 'number' : 'text'} step={f.step}
                value={draft[f.name] ?? ''} onChange={(e) => setDraft({ ...draft, [f.name]: e.target.value })} />
            )}
          </label>
        ))}
      </div>
      <div className="flex items-center gap-3">
        <button onClick={save} disabled={busy} className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#355C7D] hover:bg-[#2c4d69] text-white text-sm font-semibold disabled:opacity-60">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />} Save
        </button>
        {msg && <span role="status" className={`text-xs font-medium ${msg.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>{msg.text}</span>}
      </div>
    </section>
  );
}

function Holidays() {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState('');
  const [date, setDate] = useState('');
  const [msg, setMsg] = useState(null);
  const load = useCallback(async () => { try { setRows((await api.get('/system/holidays')).data); } catch (e) { setMsg({ ok: false, text: e.message }); } }, []);
  useEffect(() => { load(); }, [load]);
  const add = async (e) => {
    e.preventDefault();
    try {
      const res = await api.post('/system/holidays', { name, date });
      setMsg({ ok: true, text: `Holiday added. ${res.data.tickets_recalculated} ticket deadline(s) recalculated.` });
      setName(''); setDate(''); load();
    } catch (err) { setMsg({ ok: false, text: err.response?.data?.detail || err.message }); }
  };
  const del = async (id) => {
    try { const res = await api.delete(`/system/holidays/${id}`); setMsg({ ok: true, text: `Holiday removed. ${res.data.tickets_recalculated} ticket deadline(s) recalculated.` }); load(); }
    catch (err) { setMsg({ ok: false, text: err.response?.data?.detail || err.message }); }
  };
  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-4">
      <h3 className="font-bold flex items-center gap-2"><CalendarDays className="w-4 h-4" /> Holidays (excluded from SLA time)</h3>
      <form onSubmit={add} className="flex flex-wrap gap-3 items-end">
        <label className="text-xs font-medium text-theme-secondary">Name<input required className={`${inputCls} mt-1.5`} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label className="text-xs font-medium text-theme-secondary">Date<input required type="date" className={`${inputCls} mt-1.5`} value={date} onChange={(e) => setDate(e.target.value)} /></label>
        <button className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#355C7D] text-white text-sm font-semibold"><Plus className="w-4 h-4" /> Add</button>
      </form>
      {msg && <p role="status" className={`text-xs font-medium ${msg.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>{msg.text}</p>}
      {rows.length === 0 ? <p className="text-sm text-theme-secondary">No holidays configured.</p> : (
        <ul className="divide-y divide-theme-border text-sm">
          {rows.map((h) => (
            <li key={h.id} className="flex items-center justify-between py-2">
              <span><span className="font-mono mr-3">{h.date}</span>{h.name}</span>
              <button aria-label={`Delete ${h.name}`} onClick={() => del(h.id)} className="p-1.5 rounded hover:bg-rose-500/10 text-rose-500"><Trash2 className="w-4 h-4" /></button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function AiConnection() {
  const [info, setInfo] = useState(null);
  const [form, setForm] = useState({ provider: 'gemini', api_key: '', model: '', base_url: '' });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const load = useCallback(async () => {
    try {
      const res = await api.get('/system/ai-connection');
      setInfo(res.data);
      if (res.data.provider) setForm((f) => ({ ...f, provider: res.data.provider, model: res.data.model || '', base_url: res.data.base_url || '', api_key: '' }));
    } catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const act = async (fn, okText) => {
    setBusy(true); setMsg(null);
    try { const res = await fn(); setMsg({ ok: res.data?.ok !== false, text: okText(res.data) }); await load(); }
    catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
    finally { setBusy(false); }
  };
  const save = () => act(() => api.put('/system/ai-connection', { provider: form.provider, api_key: form.api_key || undefined, model: form.model, base_url: form.base_url }), () => 'Saved. Press "Test connection" to check it.');
  const test = () => act(() => api.post('/system/ai-connection/test', {}, { timeout: 60000 }), (d) => (d.ok ? `Working: ${d.provider} ${d.model || ''} answered in ${d.seconds}s.` : `Not working: ${d.detail}`));
  const remove = () => act(() => api.delete('/system/ai-connection'), () => 'Saved connection removed.');
  const compat = form.provider === 'compatible';
  const hints = { gemini: 'Free key: aistudio.google.com/apikey', anthropic: 'Key from console.anthropic.com', openai: 'Key from platform.openai.com', compatible: 'Groq: https://api.groq.com/openai/v1  |  Ollama on this computer: http://localhost:11434/v1 (no key needed)' };

  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-4">
      <div>
        <h3 className="font-bold">AI model connection</h3>
        <p className="text-xs text-theme-secondary mt-0.5">The chatbot answers through this model. {info ? (info.source === 'none' ? 'Nothing is connected yet.' : `Currently using ${info.provider}${info.model ? ` (${info.model})` : ''} from ${info.source === 'settings' ? 'these settings' : 'the .env file'}${info.key_hint ? `, key ${info.key_hint}` : ''}.`) : ''}</p>
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        <label className="text-xs font-medium text-theme-secondary block">Provider
          <select className={`${inputCls} mt-1.5`} value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })}>
            <option value="gemini">Google Gemini</option><option value="anthropic">Anthropic (Claude)</option><option value="openai">OpenAI</option><option value="compatible">Groq / Ollama / other (OpenAI-compatible)</option>
          </select></label>
        <label className="text-xs font-medium text-theme-secondary block">API key {compat && '(optional for local servers)'}
          <input type="password" autoComplete="off" className={`${inputCls} mt-1.5`} value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })}
            placeholder={info?.key_hint ? `saved (${info.key_hint}), leave empty to keep` : 'paste your key'} /></label>
        <label className="text-xs font-medium text-theme-secondary block">Model {compat ? '(required)' : '(optional)'}
          <input className={`${inputCls} mt-1.5`} value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder={compat ? 'e.g. llama-3.3-70b-versatile' : 'leave empty for the default'} /></label>
        {compat && <label className="text-xs font-medium text-theme-secondary block">Server URL (required)
          <input className={`${inputCls} mt-1.5`} value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://api.groq.com/openai/v1" /></label>}
      </div>
      <p className="text-xs text-theme-secondary">{hints[form.provider]}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={save} disabled={busy} className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#355C7D] hover:bg-[#2c4d69] text-white text-sm font-semibold disabled:opacity-60">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />} Save</button>
        <button onClick={test} disabled={busy} className="px-4 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold disabled:opacity-60">Test connection</button>
        {info?.source === 'settings' && <button onClick={remove} disabled={busy} className="px-4 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold disabled:opacity-60">Remove</button>}
      </div>
      {msg && <p role="status" className={`text-sm font-medium break-words ${msg.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>{msg.text}</p>}
    </section>
  );
}

function DemoData() {
  const [stats, setStats] = useState(null);
  const [form, setForm] = useState({ conversations: 40, days: 7, seed: 7 });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const load = useCallback(async () => { try { setStats((await api.get('/system/demo-data')).data); } catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); } }, []);
  useEffect(() => { load(); }, [load]);

  const generate = async () => {
    setBusy(true); setMsg(null);
    try {
      const res = await api.post('/system/demo-data', { conversations: Number(form.conversations), days: Number(form.days), seed: Number(form.seed) }, { timeout: 120000 });
      setStats(res.data);
      setMsg({ ok: true, text: `Done: ${res.data.messages} messages, ${res.data.tickets} tickets, ${res.data.escalations} escalations. Open Dashboard or Monitoring to see the analysis.` });
    } catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
    finally { setBusy(false); }
  };
  const remove = async () => {
    if (!window.confirm('Delete all demo customers, conversations, tickets and escalations?')) return;
    setBusy(true); setMsg(null);
    try { await api.delete('/system/demo-data'); await load(); setMsg({ ok: true, text: 'Demo data removed.' }); }
    catch (e) { setMsg({ ok: false, text: e.response?.data?.detail || e.message }); }
    finally { setBusy(false); }
  };
  const num = (k, label, min, max) => (
    <label className="text-xs font-medium text-theme-secondary block">{label}
      <input type="number" min={min} max={max} className={`${inputCls} mt-1.5`} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label>
  );
  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-4">
      <div>
        <h3 className="font-bold">Demo traffic</h3>
        <p className="text-xs text-theme-secondary mt-0.5">Sends synthetic customer messages (English, Spanish, French, Hinglish, German; calm and angry; sarcastic; high-risk) through the real pipeline, spread over past days, so dashboards and monitoring show real analysis. No AI replies are faked, and everything can be removed again.</p>
      </div>
      <div className="grid sm:grid-cols-3 gap-4">
        {num('conversations', 'Conversations (1-300)', 1, 300)}
        {num('days', 'Spread over days (1-60)', 1, 60)}
        {num('seed', 'Random seed (same seed = same data)', 1, 9999)}
      </div>
      {stats && <p className="text-xs font-mono text-theme-secondary">Currently stored: {stats.demo_customers} customers, {stats.conversations} conversations, {stats.messages} messages, {stats.tickets} tickets, {stats.escalations} escalations</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={generate} disabled={busy} className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#355C7D] hover:bg-[#2c4d69] text-white text-sm font-semibold disabled:opacity-60">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />} Generate demo traffic</button>
        <button onClick={remove} disabled={busy} className="flex items-center gap-2 px-4 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold disabled:opacity-60"><Trash2 className="w-4 h-4" /> Remove demo data</button>
        {msg && <span role="status" className={`text-xs font-medium ${msg.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>{msg.text}</span>}
      </div>
    </section>
  );
}

function AuditLog() {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState(null);
  const load = useCallback(async () => { try { setRows((await api.get('/system/audit-logs', { params: { limit: 50 } })).data); setErr(null); } catch (e) { setErr(e.response?.data?.detail || e.message); } }, []);
  useEffect(() => { load(); }, [load]);
  return (
    <section className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="font-bold flex items-center gap-2"><ScrollText className="w-4 h-4" /> Audit log (latest 50)</h3>
        <button onClick={load} className="text-xs font-semibold text-[#355C7D] dark:text-[#7CA8D0] hover:underline">Refresh</button>
      </div>
      {err && <p role="alert" className="text-sm text-rose-500">{err}</p>}
      {rows === null && !err ? <Loader2 className="w-4 h-4 animate-spin" /> : rows?.length === 0 ? <p className="text-sm text-theme-secondary">No audit events yet.</p> : (
        <div className="overflow-x-auto"><table className="w-full text-xs">
          <thead><tr className="text-left text-theme-secondary"><th className="py-1.5 pr-3">Time (UTC)</th><th className="pr-3">Event</th><th className="pr-3">Actor</th><th>Resource</th></tr></thead>
          <tbody className="divide-y divide-theme-border">
            {rows?.map((r) => (
              <tr key={r.id}><td className="py-1.5 pr-3 font-mono whitespace-nowrap">{r.created_at?.replace('T', ' ').slice(0, 19)}</td>
                <td className="pr-3 font-semibold">{r.event_type}</td><td className="pr-3">{r.actor_id}</td><td className="font-mono">{r.resource_type}{r.resource_id ? ` #${r.resource_id}` : ''}</td></tr>
            ))}
          </tbody></table></div>
      )}
    </section>
  );
}

export default function SettingsPage() {
  const [config, setConfig] = useState(null);
  const [error, setError] = useState(null);
  const [resetMsg, setResetMsg] = useState(null);

  const load = useCallback(async () => {
    try { setConfig((await api.get('/system/config')).data); setError(null); }
    catch (e) { setError(e.response?.data?.detail || e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const reset = async () => {
    if (!window.confirm('Reset ALL runtime settings to their defaults?')) return;
    try { await api.post('/system/config/reset'); setResetMsg('All settings reset to defaults.'); load(); }
    catch (e) { setResetMsg(e.response?.data?.detail || e.message); }
  };

  if (error) return <div role="alert" className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm">{error}</div>;
  if (!config) return <div className="flex items-center gap-2 text-theme-secondary"><Loader2 className="w-4 h-4 animate-spin" /> Loading settings…</div>;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-theme-secondary">Changes apply immediately, with no restart. Every change is written to the audit log.</p>
        <button onClick={reset} className="flex items-center gap-2 px-3 py-2 rounded-lg border border-theme-border hover:bg-theme-hover text-sm font-semibold"><RotateCcw className="w-4 h-4" /> Reset to defaults</button>
      </div>
      {resetMsg && <p role="status" className="text-sm text-emerald-600 dark:text-emerald-400">{resetMsg}</p>}
      <AiConnection />
      {SECTIONS.map((s) => <Section key={s.key} spec={s} value={config[s.key]} onSaved={load} />)}
      <Holidays />
      <DemoData />
      <AuditLog />
    </div>
  );
}
