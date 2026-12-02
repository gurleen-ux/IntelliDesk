import React, { useEffect, useState, useCallback } from 'react';
import { AlertTriangle, CheckCircle2, Eye, RefreshCw, Loader2, Inbox } from 'lucide-react';
import api from '../services/api';

const STATUS_STYLE = {
  OPEN: 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30',
  ACKNOWLEDGED: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30',
  RESOLVED: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30',
};

export default function EscalationsPage() {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/escalations', { params: { status: status || undefined, priority: priority || undefined } });
      setRows(res.data);
      setError(null);
    } catch (e) {
      setError(e.response?.data?.detail || e.message);
    } finally {
      setLoading(false);
    }
  }, [status, priority]);

  useEffect(() => { load(); }, [load]);

  const setRowStatus = async (id, next) => {
    setBusyId(id);
    try {
      await api.patch(`/escalations/${id}`, { status: next });
      setNotice(`Escalation #${id} marked ${next.toLowerCase()}.`);
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || e.message);
    } finally {
      setBusyId(null);
    }
  };

  const sel = 'bg-theme-input border border-theme-border rounded-xl text-sm px-3 py-2 text-theme-primary focus:outline-none';

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <select aria-label="Status filter" value={status} onChange={(e) => setStatus(e.target.value)} className={sel}>
          <option value="">All statuses</option><option>OPEN</option><option>ACKNOWLEDGED</option><option>RESOLVED</option>
        </select>
        <select aria-label="Priority filter" value={priority} onChange={(e) => setPriority(e.target.value)} className={sel}>
          <option value="">All priorities</option><option>CRITICAL</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option>
        </select>
        <button onClick={load} className="p-2.5 rounded-xl bg-theme-card border border-theme-border hover:bg-theme-hover" title="Refresh">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {notice && <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-300 text-sm">{notice}</div>}
      {error && <div role="alert" className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm">{error}</div>}

      {loading && rows.length === 0 ? (
        <div className="flex items-center gap-2 text-theme-secondary"><Loader2 className="w-4 h-4 animate-spin" /> Loading escalations…</div>
      ) : rows.length === 0 ? (
        <div className="rounded-2xl bg-theme-card border border-theme-border p-10 text-center text-theme-secondary">
          <Inbox className="w-8 h-8 mx-auto mb-2 opacity-60" /> No escalations match these filters.
        </div>
      ) : (
        <div className="space-y-3">
          {rows.map((r) => (
            <div key={r.id} className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-500" />
                  <span className="font-semibold">#{r.id} · {r.reason}</span>
                  <span className={`text-[11px] px-2 py-0.5 rounded-md border font-bold ${STATUS_STYLE[r.status] || ''}`}>{r.status}</span>
                  <span className="text-[11px] px-2 py-0.5 rounded-md bg-theme-hover font-mono">{r.priority}</span>
                </div>
                <div className="flex gap-2">
                  {r.status === 'OPEN' && (
                    <button disabled={busyId === r.id} onClick={() => setRowStatus(r.id, 'ACKNOWLEDGED')}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300 hover:bg-amber-500/25 disabled:opacity-50">
                      <Eye className="w-3.5 h-3.5" /> Acknowledge
                    </button>
                  )}
                  {r.status !== 'RESOLVED' && (
                    <button disabled={busyId === r.id} onClick={() => setRowStatus(r.id, 'RESOLVED')}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Resolve
                    </button>
                  )}
                </div>
              </div>
              <p className="mt-3 text-sm text-theme-secondary whitespace-pre-wrap">{r.summary}</p>
              <dl className="mt-3 grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                <div><dt className="text-theme-secondary">Trigger condition</dt><dd className="font-mono font-semibold">{r.trigger_condition}</dd></div>
                <div><dt className="text-theme-secondary">Destination</dt><dd className="font-semibold">{r.destination || '—'}</dd></div>
                <div><dt className="text-theme-secondary">Conversation / Ticket</dt><dd className="font-mono">{r.conversation_id ?? '—'} / {r.ticket_id ?? '—'}</dd></div>
                <div><dt className="text-theme-secondary">Raised</dt><dd className="font-mono">{r.created_at ? new Date(r.created_at).toUTCString().replace('GMT', 'UTC') : '—'}</dd></div>
              </dl>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
