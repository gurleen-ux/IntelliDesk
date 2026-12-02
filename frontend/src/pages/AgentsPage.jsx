import React, { useState, useEffect } from 'react';
import {
  Users,
  UserCheck,
  UserX,
  PhoneCall,
  ShieldCheck,
  Tag,
  Briefcase,
  Mail,
  Phone,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Building2,
  Activity,
  Layers,
  Sparkles
} from 'lucide-react';
import api from '../services/api';
import { useTheme } from '../context/ThemeContext';

export default function AgentsPage() {
  const [agents, setAgents] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [togglingAgentId, setTogglingAgentId] = useState(null);
  const { isDark } = useTheme();

  const fetchData = async () => {
    try {
      setLoading(true);
      const [aRes, cRes] = await Promise.all([
        api.get('/directory/agents'),
        api.get('/directory/customers'),
      ]);
      setAgents(aRes.data);
      setCustomers(cRes.data);
    } catch (err) {
      console.error('Failed to load agents/customers', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleToggleAvailability = async (agent) => {
    try {
      setTogglingAgentId(agent.id);
      await api.patch(`/directory/agents/${agent.id}/availability`, {
        is_available: !agent.is_available,
      });
      await fetchData();
    } catch (err) {
      console.error('Failed to toggle availability', err);
    } finally {
      setTogglingAgentId(null);
    }
  };

  const getTierBadge = (tier) => {
    switch (tier) {
      case 'VIP':
        return 'bg-purple-500/15 text-purple-700 dark:text-purple-400 border border-purple-500/30 font-bold';
      case 'Enterprise':
        return 'bg-blue-500/15 text-blue-700 dark:text-cyan-400 border border-blue-500/30 font-bold';
      case 'Standard':
      default:
        return 'bg-theme-hover text-theme-secondary border border-theme-border font-medium';
    }
  };

  return (
    <div className="space-y-8">

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-theme-border">
        <div>
          <h2 className="text-2xl font-bold text-theme-primary flex items-center gap-2.5">
            <Users className="w-6 h-6 text-[#355C7D] dark:text-[#7CA8D0]" />
            Support Agents & Customer Directory
          </h2>
          <p className="text-sm text-theme-secondary mt-1 font-medium">
            Real-time workload capacity, skill-based automated ticket routing, and customer tier management
          </p>
        </div>

        <button
          onClick={fetchData}
          title="Refresh directory"
          className="px-4 py-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-theme-primary text-sm font-semibold flex items-center gap-2 transition border border-theme-border shadow-xs self-start sm:self-auto"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh Directory
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-20 text-theme-secondary gap-3">
          <RefreshCw className="w-6 h-6 animate-spin text-[#355C7D] dark:text-[#7CA8D0]" />
          <span className="text-sm font-medium">Loading agents and customer records...</span>
        </div>
      ) : (
        <div className="space-y-10">

          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-theme-primary flex items-center gap-2.5">
                <Briefcase className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                Specialist Support Agents ({agents.length})
              </h3>
              <span className="text-sm text-theme-secondary font-medium">
                Active Workload: <strong className="text-theme-primary">{agents.reduce((acc, a) => acc + a.current_workload, 0)}</strong> / {agents.reduce((acc, a) => acc + a.max_capacity, 0)} slots occupied
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {agents.map((agent) => {
                const isOverloaded = agent.current_workload >= agent.max_capacity;
                const utilization = agent.utilization_rate || 0;
                return (
                  <div
                    key={agent.id}
                    className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition flex flex-col justify-between space-y-5"
                  >
                    <div>

                      <div className="flex items-start justify-between">
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <h4 className="font-bold text-base text-theme-primary">{agent.name}</h4>
                            {agent.is_on_call && (
                              <span className="text-xs px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/30 font-bold flex items-center gap-1">
                                <PhoneCall className="w-3 h-3" /> On-Call
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-theme-secondary mt-1">{agent.email}</p>
                        </div>

                        <span
                          className={`text-xs px-2.5 py-1 rounded-full font-bold border ${
                            agent.is_available
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
                              : 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border-rose-500/30'
                          }`}
                        >
                          {agent.is_available ? 'Available' : 'Offline'}
                        </span>
                      </div>

                      <div className="mt-4">
                        <span className="text-xs text-theme-secondary font-semibold uppercase tracking-wider block mb-2">
                          Skill Categories & Domains
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {agent.skills?.map((sk, idx) => (
                            <span
                              key={idx}
                              className="text-xs px-2.5 py-1 rounded-lg bg-theme-hover border border-theme-border text-theme-primary font-medium"
                            >
                              {sk}
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className="pt-4 border-t border-theme-border space-y-3.5">
                      <div>
                        <div className="flex items-center justify-between text-xs mb-1.5 font-medium">
                          <span className="text-theme-secondary">Current Workload</span>
                          <span className={`font-mono font-bold ${isOverloaded ? 'text-rose-600 dark:text-rose-400' : 'text-theme-primary'}`}>
                            {agent.current_workload} / {agent.max_capacity} ({utilization}%)
                          </span>
                        </div>
                        <div className="w-full h-2 bg-theme-hover rounded-full overflow-hidden border border-theme-border">
                          <div
                            className={`h-full transition-all duration-300 ${
                              isOverloaded
                                ? 'bg-rose-500'
                                : utilization > 70
                                ? 'bg-amber-500'
                                : 'bg-[#355C7D] dark:bg-[#7CA8D0]'
                            }`}
                            style={{ width: `${Math.min(utilization, 100)}%` }}
                          />
                        </div>
                      </div>

                      <button
                        onClick={() => handleToggleAvailability(agent)}
                        disabled={togglingAgentId === agent.id}
                        className={`w-full py-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-2 transition border ${
                          agent.is_available
                            ? 'bg-theme-card hover:bg-rose-500/10 text-rose-700 dark:text-rose-300 border-rose-500/30'
                            : 'bg-theme-card hover:bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                        }`}
                      >
                        {togglingAgentId === agent.id ? (
                          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                        ) : agent.is_available ? (
                          <>
                            <UserX className="w-3.5 h-3.5 text-rose-500" />
                            Set Status Offline
                          </>
                        ) : (
                          <>
                            <UserCheck className="w-3.5 h-3.5 text-emerald-500" />
                            Set Status Available
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-theme-primary flex items-center gap-2.5">
                <Building2 className="w-5 h-5 text-purple-600 dark:text-purple-400" />
                Customer Directory ({customers.length})
              </h3>
              <span className="text-xs text-theme-secondary font-medium">
                VIP Account tickets receive expedited 2-hour priority SLA resolution
              </span>
            </div>

            <div className="rounded-2xl bg-theme-card border border-theme-border overflow-hidden shadow-card">
              <table className="w-full text-left text-sm">
                <thead className="bg-theme-hover/60 text-theme-secondary uppercase tracking-wider text-xs font-bold border-b border-theme-border">
                  <tr>
                    <th className="py-4 px-5">Customer Name</th>
                    <th className="py-4 px-5">Contact Info</th>
                    <th className="py-4 px-5">Account Tier</th>
                    <th className="py-4 px-5">Status</th>
                    <th className="py-4 px-5 text-right">Total Tickets</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-theme-border">
                  {customers.map((c) => (
                    <tr key={c.id} className="hover:bg-theme-hover/50 transition">
                      <td className="py-4 px-5">
                        <div className="font-bold text-theme-primary text-[15px]">{c.name}</div>
                        <div className="text-xs text-theme-secondary font-mono mt-0.5">ID #{c.id}</div>
                      </td>
                      <td className="py-4 px-5 space-y-1">
                        <div className="text-theme-primary flex items-center gap-2 text-sm font-medium">
                          <Mail className="w-3.5 h-3.5 text-theme-secondary" />
                          <span>{c.email}</span>
                        </div>
                        {c.phone && (
                          <div className="text-theme-secondary text-xs flex items-center gap-2 font-mono">
                            <Phone className="w-3.5 h-3.5 text-theme-secondary" />
                            <span>{c.phone}</span>
                          </div>
                        )}
                      </td>
                      <td className="py-4 px-5">
                        <span className={`px-3 py-1 rounded-full text-xs ${getTierBadge(c.account_tier)}`}>
                          {c.account_tier}
                        </span>
                      </td>
                      <td className="py-4 px-5">
                        <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30 text-xs font-semibold">
                          {c.status}
                        </span>
                      </td>
                      <td className="py-4 px-5 text-right font-mono font-bold text-theme-primary text-base">
                        {c.total_tickets}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
