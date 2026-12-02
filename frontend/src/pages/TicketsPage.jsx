import React, { useState, useEffect } from 'react';
import {
  TicketCheck,
  Search,
  Filter,
  AlertTriangle,
  Clock,
  CheckCircle2,
  UserCheck,
  ShieldAlert,
  RefreshCw,
  ExternalLink,
  Plus,
  X,
  Calendar,
  Tag,
  ChevronRight,
  Layers,
  FileText,
  AlertOctagon,
  Copy,
  User,
  SlidersHorizontal
} from 'lucide-react';
import api from '../services/api';
import { useTheme } from '../context/ThemeContext';

export default function TicketsPage() {
  const [tickets, setTickets] = useState([]);
  const [agents, setAgents] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [ticketHistory, setTicketHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [viewMode, setViewMode] = useState('table');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [priorityFilter, setPriorityFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [slaChecking, setSlaChecking] = useState(false);
  const [slaResult, setSlaResult] = useState(null);

  const [newStatus, setNewStatus] = useState('');
  const [newAgentId, setNewAgentId] = useState('');
  const [updateNotes, setUpdateNotes] = useState('');
  const [updating, setUpdating] = useState(false);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newTicketForm, setNewTicketForm] = useState({
    title: '',
    category: 'Billing',
    description: '',
    severity: 'Medium',
    customer_impact: 'Individual',
    order_id: '',
    customer_id: 1,
    contact_phone: '',
    contact_email: '',
  });
  const [createError, setCreateError] = useState(null);
  const [creating, setCreating] = useState(false);

  const { isDark } = useTheme();

  const fetchTickets = async () => {
    try {
      setLoading(true);
      const [tRes, aRes, cRes] = await Promise.all([
        api.get('/tickets'),
        api.get('/directory/agents'),
        api.get('/directory/customers'),
      ]);
      setTickets(tRes.data);
      setAgents(aRes.data);
      setCustomers(cRes.data);
    } catch (err) {
      console.error('Failed to fetch ticket data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTickets();
  }, []);

  const openTicketDetails = async (ticket) => {
    setSelectedTicket(ticket);
    setNewStatus(ticket.status);
    setNewAgentId(ticket.assigned_agent_id || '');
    setUpdateNotes('');
    setLoadingHistory(true);
    try {
      const res = await api.get(`/tickets/${ticket.id}/history`);
      setTicketHistory(res.data);
    } catch (err) {
      console.error('Failed to load history', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleUpdateTicket = async (e) => {
    e?.preventDefault();
    if (!selectedTicket || updating) return;
    try {
      setUpdating(true);
      const payload = {
        status: newStatus !== selectedTicket.status ? newStatus : undefined,
        assigned_agent_id: newAgentId && parseInt(newAgentId) !== selectedTicket.assigned_agent_id
          ? parseInt(newAgentId)
          : undefined,
        notes: updateNotes || undefined,
      };
      const res = await api.patch(`/tickets/${selectedTicket.id}`, payload);
      setSelectedTicket(res.data);
      await fetchTickets();
      const hRes = await api.get(`/tickets/${selectedTicket.id}/history`);
      setTicketHistory(hRes.data);
      setUpdateNotes('');
    } catch (err) {
      console.error('Failed to update ticket', err);
    } finally {
      setUpdating(false);
    }
  };

  const handleCheckSla = async () => {
    try {
      setSlaChecking(true);
      const res = await api.post('/tickets/check-sla');
      setSlaResult(res.data);
      await fetchTickets();
      setTimeout(() => setSlaResult(null), 6000);
    } catch (err) {
      console.error('Failed SLA check', err);
    } finally {
      setSlaChecking(false);
    }
  };

  const handleCreateTicket = async (e) => {
    e?.preventDefault();
    try {
      setCreating(true);
      setCreateError(null);
      await api.post('/tickets/create', newTicketForm);
      setShowCreateModal(false);
      setNewTicketForm({
        title: '',
        category: 'Billing',
        description: '',
        severity: 'Medium',
        customer_impact: 'Individual',
        order_id: '',
        customer_id: 1,
        contact_phone: '',
        contact_email: '',
      });
      await fetchTickets();
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'object' && detail.message) {
        setCreateError(detail.message);
      } else {
        setCreateError(err.response?.data?.detail || err.message || 'Failed to create ticket');
      }
    } finally {
      setCreating(false);
    }
  };

  const filteredTickets = tickets.filter((t) => {
    if (statusFilter !== 'ALL' && t.status !== statusFilter) return false;
    if (priorityFilter !== 'ALL' && t.priority !== priorityFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchNum = t.ticket_number?.toLowerCase().includes(q);
      const matchTitle = t.title?.toLowerCase().includes(q);
      const matchCust = t.customer_name?.toLowerCase().includes(q);
      const matchDesc = t.description?.toLowerCase().includes(q);
      if (!matchNum && !matchTitle && !matchCust && !matchDesc) return false;
    }
    return true;
  });

  const getPriorityBadge = (p) => {
    switch (p) {
      case 'CRITICAL':
        return 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-500/30 font-bold';
      case 'HIGH':
        return 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/30 font-bold';
      case 'MEDIUM':
        return 'bg-blue-500/15 text-blue-700 dark:text-cyan-400 border border-blue-500/30 font-semibold';
      case 'LOW':
      default:
        return 'bg-slate-500/15 text-slate-700 dark:text-slate-400 border border-slate-500/30 font-medium';
    }
  };

  const getStatusBadge = (s) => {
    switch (s) {
      case 'OPEN':
        return 'bg-blue-500/15 text-blue-700 dark:text-blue-400 border border-blue-500/30';
      case 'IN_PROGRESS':
        return 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/30';
      case 'ESCALATED':
        return 'bg-purple-500/15 text-purple-700 dark:text-purple-400 border border-purple-500/30';
      case 'RESOLVED':
        return 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30';
      case 'CLOSED':
        return 'bg-slate-500/15 text-slate-600 dark:text-slate-400 border border-slate-500/30';
      default:
        return 'bg-theme-hover text-theme-secondary';
    }
  };

  const kanbanColumns = ['OPEN', 'IN_PROGRESS', 'ESCALATED', 'RESOLVED'];

  return (
    <div className="space-y-6">

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-theme-border">
        <div>
          <h2 className="text-2xl font-bold text-theme-primary flex items-center gap-2.5">
            <TicketCheck className="w-6 h-6 text-[#355C7D] dark:text-[#7CA8D0]" />
            Support Ticket Hub & SLA Tracking
          </h2>
          <p className="text-sm text-theme-secondary mt-1 font-medium">
            Dynamic priority resolution, business calendar SLAs, and specialist agent routing
          </p>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={handleCheckSla}
            disabled={slaChecking}
            className="px-4 py-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-[#355C7D] dark:text-[#7CA8D0] text-sm font-semibold border border-theme-border flex items-center gap-2 transition shadow-xs"
            title="Scan tickets against system clock for 75% warning and SLA breach"
          >
            <Clock className={`w-4 h-4 ${slaChecking ? 'animate-spin' : ''}`} />
            {slaChecking ? 'Checking SLA...' : 'Run SLA Compliance Check'}
          </button>

          <button
            onClick={() => setShowCreateModal(true)}
            className="px-4 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white text-sm font-semibold flex items-center gap-2 transition shadow-md shadow-blue-500/10"
          >
            <Plus className="w-4 h-4" />
            New Support Ticket
          </button>

          <button
            onClick={fetchTickets}
            title="Refresh tickets"
            className="p-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-theme-secondary hover:text-theme-primary transition border border-theme-border shadow-xs"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {slaResult && (
        <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-500/30 text-blue-900 dark:text-cyan-200 text-sm flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="w-5 h-5 text-blue-600 dark:text-cyan-400 shrink-0" />
            <span>
              SLA Scan Complete: <strong>{slaResult.warnings_sent}</strong> tickets flagged for 75% SLA warning, <strong>{slaResult.breaches_escalated}</strong> tickets auto-escalated for breach.
            </span>
          </div>
          <span className="text-xs font-mono font-medium text-theme-secondary">
            {new Date(slaResult.checked_at).toLocaleTimeString()}
          </span>
        </div>
      )}

      <div className="p-4 rounded-2xl bg-theme-card border border-theme-border shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3 flex-1 flex-wrap sm:flex-nowrap">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-theme-secondary absolute left-3.5 top-3.5" />
            <input
              type="text"
              placeholder="Search by ticket #, customer, title or description..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-theme-input border border-theme-border text-sm text-theme-primary placeholder-theme-secondary/70 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0] shadow-xs"
            />
          </div>

          <div className="flex items-center gap-2.5 text-sm">
            <SlidersHorizontal className="w-4 h-4 text-theme-secondary shrink-0" />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-theme-input border border-theme-border rounded-xl px-3 py-2.5 text-theme-primary text-sm font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
            >
              <option value="ALL">All Statuses</option>
              <option value="OPEN">Open</option>
              <option value="IN_PROGRESS">In Progress</option>
              <option value="ESCALATED">Escalated</option>
              <option value="RESOLVED">Resolved</option>
            </select>

            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="bg-theme-input border border-theme-border rounded-xl px-3 py-2.5 text-theme-primary text-sm font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
            >
              <option value="ALL">All Priorities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </select>
          </div>
        </div>

        <div className="flex items-center bg-theme-hover rounded-xl p-1 border border-theme-border text-xs font-semibold shrink-0">
          <button
            onClick={() => setViewMode('table')}
            className={`px-4 py-2 rounded-lg font-medium transition ${
              viewMode === 'table'
                ? 'bg-[#355C7D] text-white dark:bg-[#7CA8D0] dark:text-[#111827] shadow-xs'
                : 'text-theme-secondary hover:text-theme-primary'
            }`}
          >
            Table View
          </button>
          <button
            onClick={() => setViewMode('kanban')}
            className={`px-4 py-2 rounded-lg font-medium transition ${
              viewMode === 'kanban'
                ? 'bg-[#355C7D] text-white dark:bg-[#7CA8D0] dark:text-[#111827] shadow-xs'
                : 'text-theme-secondary hover:text-theme-primary'
            }`}
          >
            Kanban Board
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-20 text-theme-secondary gap-3">
          <RefreshCw className="w-6 h-6 animate-spin text-[#355C7D] dark:text-[#7CA8D0]" />
          <span className="text-base font-medium">Loading ticket records...</span>
        </div>
      ) : filteredTickets.length === 0 ? (
        <div className="p-16 text-center rounded-2xl bg-theme-card border border-theme-border text-theme-secondary shadow-card">
          <TicketCheck className="w-12 h-12 mx-auto text-theme-secondary/40 mb-3" />
          <p className="text-base font-bold text-theme-primary">No support tickets found</p>
          <p className="text-sm text-theme-secondary mt-1">Try adjusting your filters or search query.</p>
        </div>
      ) : viewMode === 'table' ? (
        <div className="rounded-2xl bg-theme-card border border-theme-border overflow-hidden shadow-card">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-theme-hover/60 text-theme-secondary uppercase tracking-wider text-xs font-bold border-b border-theme-border">
                <tr>
                  <th className="py-3.5 px-3 xl:px-4">Ticket</th>
                  <th className="py-3.5 px-3 xl:px-4">Customer</th>
                  <th className="py-3.5 px-3 xl:px-4 hidden 2xl:table-cell">Category</th>
                  <th className="py-3.5 px-3 xl:px-4">Priority</th>
                  <th className="py-3.5 px-3 xl:px-4">Status</th>
                  <th className="py-3.5 px-3 xl:px-4">Assigned Agent</th>
                  <th className="py-3.5 px-3 xl:px-4">SLA Deadline</th>
                  <th className="py-3.5 px-3 xl:px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-theme-border">
                {filteredTickets.map((t) => (
                  <tr
                    key={t.id}
                    onClick={() => openTicketDetails(t)}
                    className="hover:bg-theme-hover/50 cursor-pointer transition"
                  >
                    <td className="py-3.5 px-3 xl:px-4">
                      <div className="font-mono text-[#355C7D] dark:text-[#7CA8D0] font-bold text-sm">{t.ticket_number}</div>
                      <div className="text-theme-primary font-semibold truncate max-w-[14rem] text-[15px] mt-0.5" title={t.title}>{t.title}</div>
                      {t.is_duplicate && (
                        <span className="inline-block mt-1 text-xs px-2 py-0.5 rounded-md bg-purple-500/15 text-purple-600 dark:text-purple-300 font-semibold border border-purple-500/30">
                          Duplicate Linked
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-3 xl:px-4">
                      <div className="text-theme-primary font-semibold">{t.customer_name || 'Anonymous'}</div>
                      <div className="text-theme-secondary text-xs truncate max-w-[11rem]" title={t.customer_email || ''}>{t.customer_email || '—'}</div>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4 hidden 2xl:table-cell">
                      <span className="px-3 py-1 rounded-full bg-theme-hover text-theme-primary border border-theme-border font-medium text-xs">
                        {t.category}
                      </span>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4">
                      <span className={`px-2.5 py-1 rounded-md text-xs ${getPriorityBadge(t.priority)}`}>
                        {t.priority}
                      </span>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4">
                      <span className={`px-3 py-1 rounded-full text-xs font-bold ${getStatusBadge(t.status)}`}>
                        {t.status}
                      </span>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4">
                      <div className="flex items-center gap-2 text-theme-primary font-medium">
                        <UserCheck className="w-4 h-4 text-theme-secondary shrink-0" />
                        <span className="truncate max-w-[8rem]" title={t.assigned_agent_name || ''}>{t.assigned_agent_name || 'Unassigned'}</span>
                      </div>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4">
                      <div className="space-y-1">
                        <div className="text-theme-secondary text-xs flex items-center gap-1.5 font-medium">
                          <Clock className="w-3.5 h-3.5 text-theme-secondary" />
                          <span>{t.sla_hours}h limit</span>
                        </div>
                        {t.sla_breached ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30 text-xs font-bold">
                            <AlertOctagon className="w-3.5 h-3.5" /> BREACHED
                          </span>
                        ) : t.sla_warning_sent ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 text-xs font-bold">
                            <AlertTriangle className="w-3.5 h-3.5" /> SLA WARNING
                          </span>
                        ) : (
                          <span className="text-xs text-emerald-600 dark:text-emerald-400 font-medium">On Track</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 px-3 xl:px-4 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          openTicketDetails(t);
                        }}
                        className="px-3.5 py-1.5 rounded-lg bg-theme-hover hover:bg-theme-border text-[#355C7D] dark:text-[#7CA8D0] text-xs font-bold border border-theme-border transition shadow-xs"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {kanbanColumns.map((col) => {
            const colTickets = filteredTickets.filter((t) => t.status === col);
            return (
              <div key={col} className="rounded-2xl bg-theme-card border border-theme-border shadow-card p-4 flex flex-col">
                <div className="flex items-center justify-between pb-3 border-b border-theme-border mb-4">
                  <span className="text-xs font-bold text-theme-primary tracking-wider uppercase">
                    {col.replace('_', ' ')}
                  </span>
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-theme-hover text-theme-secondary font-mono font-bold">
                    {colTickets.length}
                  </span>
                </div>

                <div className="space-y-3.5 flex-1 overflow-y-auto max-h-[620px] pr-1">
                  {colTickets.map((t) => (
                    <div
                      key={t.id}
                      onClick={() => openTicketDetails(t)}
                      className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-theme-secondary/40 cursor-pointer transition shadow-xs space-y-2.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-[#355C7D] dark:text-[#7CA8D0] text-xs font-bold">{t.ticket_number}</span>
                        <span className={`text-[11px] px-2 py-0.5 rounded-md ${getPriorityBadge(t.priority)}`}>
                          {t.priority}
                        </span>
                      </div>
                      <h4 className="text-sm font-semibold text-theme-primary line-clamp-2 leading-snug">{t.title}</h4>
                      <div className="flex items-center justify-between text-xs text-theme-secondary pt-2 border-t border-theme-border">
                        <span className="truncate max-w-[110px] font-medium">{t.customer_name || 'Guest'}</span>
                        <span className="font-medium">{t.assigned_agent_name || 'Unassigned'}</span>
                      </div>
                      {t.sla_breached && (
                        <div className="text-xs text-rose-600 dark:text-rose-400 font-bold bg-rose-500/10 px-2.5 py-1 rounded-md border border-rose-500/30 text-center">
                          SLA BREACHED
                        </div>
                      )}
                      {t.sla_warning_sent && !t.sla_breached && (
                        <div className="text-xs text-amber-600 dark:text-amber-400 font-bold bg-amber-500/10 px-2.5 py-1 rounded-md border border-amber-500/30 text-center">
                          75% SLA WARNING
                        </div>
                      )}
                    </div>
                  ))}
                  {colTickets.length === 0 && (
                    <div className="py-12 text-center text-theme-secondary text-sm">No tickets in this state</div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {selectedTicket && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-theme-card border border-theme-border rounded-2xl max-w-3xl w-full p-7 shadow-2xl relative my-8 max-h-[90vh] overflow-y-auto space-y-6">

            <div className="flex items-start justify-between pb-4 border-b border-theme-border">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <span className="font-mono text-[#355C7D] dark:text-[#7CA8D0] font-bold text-base">
                    {selectedTicket.ticket_number}
                  </span>
                  <span className={`px-2.5 py-0.5 rounded-md text-xs ${getPriorityBadge(selectedTicket.priority)}`}>
                    {selectedTicket.priority}
                  </span>
                  <span className={`px-3 py-0.5 rounded-full text-xs font-bold ${getStatusBadge(selectedTicket.status)}`}>
                    {selectedTicket.status}
                  </span>
                  {selectedTicket.is_duplicate && (
                    <span className="px-2.5 py-0.5 rounded-md text-xs bg-purple-500/15 text-purple-600 dark:text-purple-300 border border-purple-500/30 font-semibold">
                      Duplicate Linked
                    </span>
                  )}
                </div>
                <h3 className="text-xl font-bold text-theme-primary mt-2">{selectedTicket.title}</h3>
              </div>
              <button
                onClick={() => setSelectedTicket(null)}
                className="p-1.5 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-theme-primary transition"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-6">

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 p-4 rounded-xl bg-theme-hover/40 border border-theme-border text-sm">
                <div>
                  <span className="text-xs text-theme-secondary font-medium block">Customer</span>
                  <span className="text-theme-primary font-semibold">{selectedTicket.customer_name || 'Guest'}</span>
                </div>
                <div>
                  <span className="text-xs text-theme-secondary font-medium block">Category</span>
                  <span className="text-theme-primary font-semibold">{selectedTicket.category}</span>
                </div>
                <div>
                  <span className="text-xs text-theme-secondary font-medium block">Severity & Impact</span>
                  <span className="text-theme-primary font-semibold">{selectedTicket.severity} • {selectedTicket.customer_impact}</span>
                </div>
                <div>
                  <span className="text-xs text-theme-secondary font-medium block">SLA Target</span>
                  <span className="text-theme-primary font-semibold">{selectedTicket.sla_hours} Business Hours</span>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border flex items-center justify-between text-sm">
                <div className="flex items-center gap-2.5">
                  <Clock className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                  <div>
                    <span className="text-theme-secondary">Deadline: </span>
                    <span className="text-theme-primary font-mono font-semibold">
                      {selectedTicket.sla_deadline ? new Date(selectedTicket.sla_deadline).toUTCString() : 'N/A'}
                    </span>
                  </div>
                </div>
                <div>
                  {selectedTicket.sla_breached ? (
                    <span className="px-3 py-1 rounded-md bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30 font-bold text-xs">
                      SLA BREACHED
                    </span>
                  ) : selectedTicket.sla_warning_sent ? (
                    <span className="px-3 py-1 rounded-md bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 font-bold text-xs">
                      75% WARNING ACTIVE
                    </span>
                  ) : (
                    <span className="px-3 py-1 rounded-md bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 font-semibold text-xs">
                      Within Allowable SLA
                    </span>
                  )}
                </div>
              </div>

              <div>
                <h4 className="text-xs font-bold text-theme-secondary uppercase tracking-wider mb-2">
                  Customer Issue Description
                </h4>
                <div className="p-4 rounded-xl bg-theme-hover/30 border border-theme-border text-sm text-theme-primary leading-relaxed whitespace-pre-wrap">
                  {selectedTicket.description}
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-xs font-bold text-[#355C7D] dark:text-[#7CA8D0] uppercase tracking-wider flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4" />
                    Agent Handoff Summary (PII-Masked)
                  </h4>
                  <span className="text-xs text-theme-secondary font-mono">Confidentiality Scrubber</span>
                </div>
                <div className="p-4 rounded-xl bg-theme-hover/60 border border-blue-500/20 text-xs font-mono text-theme-primary leading-relaxed whitespace-pre-wrap shadow-xs">
                  {selectedTicket.handoff_summary_masked || 'No masked handoff summary generated.'}
                </div>
              </div>

              <div className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border">
                <h4 className="text-sm font-bold text-theme-primary uppercase tracking-wider mb-3">Extracted details</h4>
                <dl className="grid grid-cols-2 gap-3 text-xs">
                  <div><dt className="text-theme-secondary">Order ID</dt><dd className="font-mono font-semibold">{selectedTicket.order_id || 'Not provided'}</dd></div>
                  <div><dt className="text-theme-secondary">Product</dt><dd className="font-semibold">{selectedTicket.product || 'Not identified'}</dd></div>
                  <div><dt className="text-theme-secondary">Contact</dt><dd className="font-semibold">{selectedTicket.contact_email || selectedTicket.customer_email || 'Not provided'}{selectedTicket.contact_phone ? ` · ${selectedTicket.contact_phone}` : ''}</dd></div>
                  <div><dt className="text-theme-secondary">Sentiment</dt><dd className="font-semibold">{selectedTicket.sentiment || '—'}</dd></div>
                  <div className="col-span-2"><dt className="text-theme-secondary">Routing</dt><dd className="font-semibold">{selectedTicket.routing_note || '—'}</dd></div>
                  <div className="col-span-2"><dt className="text-theme-secondary">Evidence</dt>
                    <dd>{(selectedTicket.evidence || []).length === 0 ? 'No attachments' : selectedTicket.evidence.map((e) => (
                      <span key={e.upload_id} className="inline-block mr-2 px-2 py-0.5 rounded bg-theme-hover font-mono">{e.filename} · {e.status}</span>))}</dd></div>
                </dl>
              </div>

              <form onSubmit={handleUpdateTicket} className="p-5 rounded-xl bg-theme-hover/40 border border-theme-border space-y-4">
                <h4 className="text-sm font-bold text-theme-primary uppercase tracking-wider">
                  Update Status & Agent Assignment
                </h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                  <div>
                    <label className="block text-theme-secondary font-medium mb-1.5 text-xs">Status</label>
                    <select
                      value={newStatus}
                      onChange={(e) => setNewStatus(e.target.value)}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    >
                      <option value="OPEN">OPEN</option>
                      <option value="IN_PROGRESS">IN_PROGRESS</option>
                      <option value="ESCALATED">ESCALATED</option>
                      <option value="RESOLVED">RESOLVED</option>
                      <option value="CLOSED">CLOSED</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-theme-secondary font-medium mb-1.5 text-xs">Assigned Agent</label>
                    <select
                      value={newAgentId}
                      onChange={(e) => setNewAgentId(e.target.value)}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    >
                      <option value="">Unassigned</option>
                      {agents.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name} ({a.current_workload}/{a.max_capacity} active tickets)
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div>
                  <label className="block text-theme-secondary font-medium mb-1.5 text-xs">Internal Notes / Audit Reason</label>
                  <input
                    type="text"
                    placeholder="e.g. Verified transaction receipt, dispatched to customer."
                    value={updateNotes}
                    onChange={(e) => setUpdateNotes(e.target.value)}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-sm text-theme-primary placeholder-theme-secondary/70 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  />
                </div>
                <div className="flex justify-end pt-1">
                  <button
                    type="submit"
                    disabled={updating}
                    className="px-5 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white text-sm font-semibold flex items-center gap-2 transition shadow-xs"
                  >
                    {updating ? 'Saving Changes...' : 'Save & Record Audit'}
                  </button>
                </div>
              </form>

              <div>
                <h4 className="text-xs font-bold text-theme-secondary uppercase tracking-wider mb-3 flex items-center gap-2">
                  <Layers className="w-4 h-4" />
                  Historical Modifications & Audit Trail
                </h4>
                {loadingHistory ? (
                  <div className="text-center py-4 text-theme-secondary text-sm">Loading audit trail...</div>
                ) : ticketHistory.length === 0 ? (
                  <div className="text-theme-secondary text-sm p-4 rounded-xl bg-theme-hover/30 border border-theme-border">
                    No historical modifications logged yet.
                  </div>
                ) : (
                  <div className="space-y-2.5 max-h-52 overflow-y-auto pr-1">
                    {ticketHistory.map((h) => (
                      <div key={h.id} className="p-3 rounded-xl bg-theme-hover/40 border border-theme-border text-xs flex items-start justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-theme-primary capitalize text-sm">{h.action.replace('_', ' ')}</span>
                            {h.to_state && (
                              <span className="px-2 py-0.5 rounded-md bg-theme-card text-blue-600 dark:text-cyan-400 font-semibold border border-theme-border">
                                {h.from_state ? `${h.from_state} → ` : ''}{h.to_state}
                              </span>
                            )}
                          </div>
                          {h.notes && <p className="text-theme-secondary mt-1 text-xs">{h.notes}</p>}
                        </div>
                        <span className="text-xs text-theme-secondary font-mono shrink-0">
                          {new Date(h.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {showCreateModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-theme-card border border-theme-border rounded-2xl max-w-lg w-full p-7 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-theme-border">
              <h3 className="text-lg font-bold text-theme-primary flex items-center gap-2.5">
                <Plus className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                Create New Support Ticket
              </h3>
              <button
                onClick={() => setShowCreateModal(false)}
                className="p-1 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-theme-primary"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {createError && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm flex items-start gap-2.5">
                <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                <span>{createError}</span>
              </div>
            )}

            <form onSubmit={handleCreateTicket} className="space-y-4 text-sm">
              <div>
                <label className="block text-theme-primary font-semibold mb-1 text-xs">Customer</label>
                <select
                  value={newTicketForm.customer_id}
                  onChange={(e) => setNewTicketForm({ ...newTicketForm, customer_id: parseInt(e.target.value) })}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.account_tier} - {c.email})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-theme-primary font-semibold mb-1 text-xs">Category</label>
                <select
                  value={newTicketForm.category}
                  onChange={(e) => setNewTicketForm({ ...newTicketForm, category: e.target.value })}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                >
                  <option value="Billing">Billing & Refunds</option>
                  <option value="Technical">Technical & Server Error</option>
                  <option value="Account">Account Access & Security</option>
                  <option value="General">General Inquiry</option>
                </select>
              </div>

              <div>
                <label className="block text-theme-primary font-semibold mb-1 text-xs">Ticket Title</label>
                <input
                  type="text"
                  required
                  placeholder="Summary of customer issue..."
                  value={newTicketForm.title}
                  onChange={(e) => setNewTicketForm({ ...newTicketForm, title: e.target.value })}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary placeholder-theme-secondary/70 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                />
              </div>

              <div>
                <label className="block text-theme-primary font-semibold mb-1 text-xs">Detailed Description</label>
                <textarea
                  rows={3}
                  required
                  placeholder="Detailed customer claim for priority calculation and routing..."
                  value={newTicketForm.description}
                  onChange={(e) => setNewTicketForm({ ...newTicketForm, description: e.target.value })}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary placeholder-theme-secondary/70 resize-none focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Order ID (Required for Billing)</label>
                  <input
                    type="text"
                    placeholder="e.g. ORD-12345"
                    value={newTicketForm.order_id}
                    onChange={(e) => setNewTicketForm({ ...newTicketForm, order_id: e.target.value })}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-mono text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  />
                </div>
                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Severity</label>
                  <select
                    value={newTicketForm.severity}
                    onChange={(e) => setNewTicketForm({ ...newTicketForm, severity: e.target.value })}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  >
                    <option value="Low">Low</option>
                    <option value="Medium">Medium</option>
                    <option value="High">High</option>
                    <option value="Critical">Critical</option>
                  </select>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-theme-border">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-secondary font-medium transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-5 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white font-semibold transition shadow-xs"
                >
                  {creating ? 'Submitting...' : 'Submit Ticket'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
