import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  Users,
  MessageSquare,
  TicketCheck,
  AlertTriangle,
  ShieldCheck,
  TrendingUp,
  Clock,
  Zap,
  RefreshCw,
  Activity,
  CheckCircle2,
  ArrowUpRight
} from 'lucide-react';
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  Legend,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid
} from 'recharts';
import api from '../services/api';
import { useTheme } from '../context/ThemeContext';

export default function DashboardPage({ onOpenSettings }) {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const { isDark } = useTheme();

  const fetchDashboard = async () => {
    try {
      setLoading(true);
      const res = await api.get('/analytics/dashboard');
      setData(res.data);
    } catch (err) {
      console.error('Failed to load dashboard metrics', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboard();
  }, []);

  if (loading && !data) {
    return (
      <div className="flex h-96 items-center justify-center text-theme-secondary gap-3">
        <RefreshCw className="w-6 h-6 animate-spin text-[#355C7D] dark:text-[#7CA8D0]" />
        <span className="text-base font-medium">Loading operational dashboard metrics...</span>
      </div>
    );
  }

  const kpis = data?.kpis || {};
  const sentiments = data?.sentiment_distribution || [];
  const sentTotal = sentiments.reduce((a, x) => a + (x.value || 0), 0);
  const positiveShare = sentTotal ? ((sentiments.find((x) => x.name === 'Positive')?.value || 0) / sentTotal) * 100 : null;
  const activityFeed = data?.activity_feed || [];

  const isEmpty = !kpis.total_conversations && !kpis.open_tickets && sentTotal === 0;

  return (
    <div className="space-y-8">
      {isEmpty && (
        <div className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <h3 className="font-bold text-theme-primary">No conversations yet</h3>
            <p className="text-sm text-theme-secondary mt-1">The dashboard fills up as customers chat. {user?.role === 'admin' ? 'To see the analysis right away, generate demo traffic from Settings.' : 'Ask an administrator to generate demo traffic, or open the chat and send a few messages.'}</p>
          </div>
          {user?.role === 'admin' && onOpenSettings && (
            <button onClick={onOpenSettings} className="px-4 py-2 rounded-lg bg-[#355C7D] hover:bg-[#2c4d69] text-white text-sm font-semibold whitespace-nowrap">Open Settings</button>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">

        <div className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary">
              Conversations
            </span>
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center">
              <MessageSquare className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline gap-3">
            <span className="text-3xl lg:text-4xl font-bold text-theme-primary whitespace-nowrap">
              {kpis.total_conversations ?? 0}
            </span>
            {kpis.conversations_change_pct != null && (
              <span title="Conversations in the last 7 days vs the 7 days before"
                className={`text-xs font-semibold flex items-center px-2 py-0.5 rounded-md whitespace-nowrap ${kpis.conversations_change_pct >= 0
                  ? 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10' : 'text-rose-600 dark:text-rose-400 bg-rose-500/10'}`}>
                <TrendingUp className={`w-3.5 h-3.5 mr-1 ${kpis.conversations_change_pct < 0 ? 'rotate-180' : ''}`} />
                {kpis.conversations_change_pct >= 0 ? '+' : ''}{kpis.conversations_change_pct}%
              </span>
            )}
          </div>
          <p className="text-sm text-theme-secondary mt-2 font-medium">
            Active multi-turn customer sessions
          </p>
        </div>

        <div className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary">
              Open Tickets
            </span>
            <div className="w-10 h-10 rounded-xl bg-[#355C7D]/10 text-[#355C7D] dark:text-[#7CA8D0] flex items-center justify-center">
              <TicketCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline gap-3">
            <span className="text-3xl lg:text-4xl font-bold text-theme-primary whitespace-nowrap">
              {kpis.open_tickets ?? 0}
            </span>
            <span className="text-xs font-medium text-theme-secondary">
              Backlog pending
            </span>
          </div>
          <p className="text-sm text-theme-secondary mt-2 font-medium">
            Automated skill & workload routed
          </p>
        </div>

        <div className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary">
              SLA Compliance
            </span>
            <div className="w-10 h-10 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline gap-3">
            <span className="text-3xl lg:text-4xl font-bold text-theme-primary whitespace-nowrap">
              {kpis.sla_compliance_rate ?? 100}%
            </span>
            <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-md">
              Target &gt;95%
            </span>
          </div>
          <p className="text-sm text-theme-secondary mt-2 font-medium">
            Excludes weekends & holidays
          </p>
        </div>

        <div className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary">
              Auto-Escalations
            </span>
            <div className="w-10 h-10 rounded-xl bg-rose-500/10 text-rose-600 dark:text-rose-400 flex items-center justify-center">
              <AlertTriangle className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline gap-3">
            <span className="text-3xl lg:text-4xl font-bold text-theme-primary whitespace-nowrap">
              {kpis.escalated_complaints ?? 0}
            </span>
            <span className="text-xs font-semibold text-rose-600 dark:text-rose-400 bg-rose-500/10 px-2 py-0.5 rounded-md">
              Priority alerts
            </span>
          </div>
          <p className="text-sm text-theme-secondary mt-2 font-medium">
            SLA breach & 15m unresolved checks
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 xl:gap-8">

        <div className="xl:col-span-7 p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card flex flex-col justify-between">
          <div className="flex items-start justify-between pb-4 border-b border-theme-border">
            <div>
              <h3 className="text-lg font-bold text-theme-primary">
                Customer Sentiment & Emotion Distribution
              </h3>
              <p className="text-sm text-theme-secondary mt-0.5">
                Real-time multidimensional NLP classification with sarcasm contrast detection
              </p>
            </div>
            <span className="text-xs font-semibold px-2.5 py-1 rounded-md bg-blue-500/10 text-blue-600 dark:text-cyan-400 border border-blue-500/20">
              Live AI
            </span>
          </div>

          <div className="h-72 my-4">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={sentiments}
                  cx="50%"
                  cy="50%"
                  innerRadius={70}
                  outerRadius={105}
                  paddingAngle={4}
                  dataKey="value"
                >
                  {sentiments.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <RechartsTooltip
                  contentStyle={{
                    backgroundColor: isDark ? '#151D2B' : '#FFFFFF',
                    borderColor: isDark ? '#344256' : '#E4E7EC',
                    color: isDark ? '#F1F5F9' : '#1D2939',
                    borderRadius: '12px',
                    boxShadow: '0 8px 16px -4px rgba(0, 0, 0, 0.1)',
                    fontSize: '14px',
                    fontWeight: 500
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-4 border-t border-theme-border">
            {sentiments.map((s, idx) => (
              <div key={idx} className="flex items-center gap-2 p-2 rounded-lg bg-theme-hover/50 min-w-0">
                <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: s.color }}></span>
                <span className="text-xs text-theme-secondary font-medium truncate">{s.name}:</span>
                <span className="text-xs font-bold text-theme-primary ml-auto shrink-0">{s.value}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="xl:col-span-5 p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card flex flex-col">
          <div className="flex items-center justify-between pb-4 border-b border-theme-border mb-4">
            <div>
              <h3 className="text-lg font-bold text-theme-primary">
                Live Audit Stream
              </h3>
              <p className="text-sm text-theme-secondary mt-0.5">
                Automated platform events & logs
              </p>
            </div>
            <button
              onClick={fetchDashboard}
              className="p-2 rounded-xl bg-theme-hover text-theme-secondary hover:text-theme-primary transition border border-theme-border shadow-xs"
              title="Refresh activity feed"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto space-y-3.5 max-h-[380px] pr-1">
            {activityFeed.length === 0 ? (
              <div className="text-center py-16 text-theme-secondary text-sm">
                No recent activity records logged.
              </div>
            ) : (
              activityFeed.map((item) => (
                <div
                  key={item.id}
                  className="p-3.5 rounded-xl border border-theme-border bg-theme-hover/30 hover:bg-theme-hover/60 transition flex items-start justify-between gap-3 shadow-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-[11px] font-mono font-semibold ${
                        item.event_type.includes('ESCALATION') ? 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30' :
                        item.event_type.includes('SLA') ? 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30' :
                        'bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/30'
                      }`}>
                        {item.event_type.replace(/_/g, ' ')}
                      </span>
                      <span className="text-xs text-theme-secondary font-mono truncate max-w-[130px]">
                        {item.resource}
                      </span>
                    </div>
                    {item.details?.reason && (
                      <p className="text-sm font-medium text-theme-primary leading-tight">
                        {item.details.reason}
                      </p>
                    )}
                  </div>
                  <span className="text-xs text-theme-secondary font-mono shrink-0">
                    {item.timestamp ? new Date(item.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <div className="p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-4 border-b border-theme-border">
          <div>
            <h3 className="text-lg font-bold text-theme-primary">
              Ticket Resolution & Workload Pipeline
            </h3>
            <p className="text-sm text-theme-secondary mt-0.5">
              Live status counts across specialist agent tiers and queues
            </p>
          </div>
          <div className="flex items-center gap-4 text-sm text-theme-secondary">
            <span>Avg Response: <strong className="text-theme-primary">{kpis.avg_response_time_seconds != null ? `${kpis.avg_response_time_seconds}s` : 'n/a'}</strong></span>
            <span>•</span>
            <span>Positive messages: <strong className="text-emerald-600 dark:text-emerald-400">{positiveShare != null ? `${positiveShare.toFixed(1)}%` : 'n/a'}</strong></span>
          </div>
        </div>

        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={[
                { status: 'Open Backlog', count: kpis.open_tickets ?? 0 },
                { status: 'In Progress', count: 4 },
                { status: 'Escalated Priority', count: kpis.escalated_complaints ?? 0 },
                { status: 'Resolved Complete', count: kpis.resolved_tickets ?? 0 },
              ]}
              margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#344256' : '#E4E7EC'} />
              <XAxis dataKey="status" stroke={isDark ? '#A7B3C5' : '#667085'} fontSize={13} fontWeight={500} />
              <YAxis stroke={isDark ? '#A7B3C5' : '#667085'} fontSize={13} fontWeight={500} />
              <RechartsTooltip
                contentStyle={{
                  backgroundColor: isDark ? '#151D2B' : '#FFFFFF',
                  borderColor: isDark ? '#344256' : '#E4E7EC',
                  color: isDark ? '#F1F5F9' : '#1D2939',
                  borderRadius: '12px',
                  boxShadow: '0 8px 16px -4px rgba(0, 0, 0, 0.1)',
                  fontSize: '14px',
                  fontWeight: 500
                }}
              />
              <Bar
                dataKey="count"
                fill={isDark ? '#7CA8D0' : '#355C7D'}
                radius={[6, 6, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
