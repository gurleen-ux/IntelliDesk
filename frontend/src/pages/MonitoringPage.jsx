import React, { useState, useEffect } from 'react';
import {
  Sliders,
  Clock,
  FastForward,
  RotateCcw,
  Activity,
  ShieldCheck,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  RefreshCw,
  Zap,
  Play,
  Cpu,
  Sparkles,
  BarChart3
} from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell
} from 'recharts';
import api from '../services/api';
import { useTheme } from '../context/ThemeContext';

export default function MonitoringPage() {
  const [monitoringData, setMonitoringData] = useState(null);
  const [clockData, setClockData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [advancingTime, setAdvancingTime] = useState(false);
  const [actionMessage, setActionMessage] = useState(null);

  const [triggeringSla, setTriggeringSla] = useState(false);
  const [triggeringConv, setTriggeringConv] = useState(false);
  const [triggeringKb, setTriggeringKb] = useState(false);

  const { isDark } = useTheme();

  const fetchStatus = async () => {
    try {
      setLoading(true);
      const [mRes, cRes] = await Promise.all([
        api.get('/analytics/monitoring'),
        api.get('/system/clock'),
      ]);
      setMonitoringData(mRes.data);
      setClockData(cRes.data);
    } catch (err) {
      console.error('Failed to load system monitoring data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 15000);
    return () => clearInterval(interval);
  }, []);

  const handleAdvanceTime = async (minutes, hours = 0, days = 0, label = '') => {
    try {
      setAdvancingTime(true);
      const res = await api.post('/system/clock/advance', {
        minutes,
        hours,
        days,
      });
      setActionMessage(`Clock advanced by ${label}. New Time: ${new Date(res.data.simulated_time).toUTCString()}`);
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 5000);
    } catch (err) {
      console.error('Failed to advance clock', err);
    } finally {
      setAdvancingTime(false);
    }
  };

  const handleSetExactTime = async (isoString, label = '') => {
    try {
      setAdvancingTime(true);
      const res = await api.post('/system/clock/set', {
        simulated_time: isoString,
      });
      setActionMessage(`System clock set to ${label || isoString}`);
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 5000);
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to set clock');
    } finally {
      setAdvancingTime(false);
    }
  };

  const handleResetClock = async () => {
    try {
      setAdvancingTime(true);
      const res = await api.post('/system/clock/reset');
      setActionMessage('System clock reset to real-time');
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 5000);
    } catch (err) {
      console.error('Failed to reset clock', err);
    } finally {
      setAdvancingTime(false);
    }
  };

  const handleTriggerSla = async () => {
    try {
      setTriggeringSla(true);
      const res = await api.post('/tickets/check-sla');
      setActionMessage(`SLA check complete: ${res.data.warnings_sent} warnings, ${res.data.breaches_escalated} breaches.`);
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 6000);
    } catch (err) {
      console.error('SLA trigger error', err);
    } finally {
      setTriggeringSla(false);
    }
  };

  const handleTriggerConvEscalation = async () => {
    try {
      setTriggeringConv(true);
      const res = await api.post('/chat/check-unresolved');
      setActionMessage(`Escalation scan: ${res.data.escalations_triggered} negative conversations auto-escalated.`);
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 6000);
    } catch (err) {
      console.error('Conv escalation error', err);
    } finally {
      setTriggeringConv(false);
    }
  };

  const handleTriggerKbCheck = async () => {
    try {
      setTriggeringKb(true);
      const res = await api.post('/kb/run-health-check?simulated_failure=false');
      setActionMessage(`KB health check complete: ${res.data.rollbacks_triggered} rollbacks executed.`);
      await fetchStatus();
      setTimeout(() => setActionMessage(null), 6000);
    } catch (err) {
      console.error('KB check error', err);
    } finally {
      setTriggeringKb(false);
    }
  };

  return (
    <div className="space-y-8">

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-theme-border">
        <div>
          <h2 className="text-2xl font-bold text-theme-primary flex items-center gap-2.5">
            <Sliders className="w-6 h-6 text-[#355C7D] dark:text-[#7CA8D0]" />
            System Performance & Time-Travel Simulation
          </h2>
          <p className="text-sm text-theme-secondary mt-1 font-medium">
            Deterministic time travel testing for 15-min escalations, SLA deadlines, and maintenance windows
          </p>
        </div>

        <button
          onClick={fetchStatus}
          title="Refresh metrics"
          className="px-4 py-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-theme-primary text-sm font-semibold flex items-center gap-2 transition border border-theme-border shadow-xs self-start sm:self-auto"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {actionMessage && (
        <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-500/30 text-blue-900 dark:text-cyan-200 text-sm flex items-center gap-2.5 shadow-xs">
          <CheckCircle2 className="w-5 h-5 text-blue-600 dark:text-cyan-400 shrink-0" />
          <span className="font-medium">{actionMessage}</span>
        </div>
      )}

      <div className="p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-5 border-b border-theme-border">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-[#355C7D] dark:text-[#7CA8D0] flex items-center gap-1.5">
              <Zap className="w-4 h-4" />
              Active System Clock Provider
            </span>
            <div className="text-3xl lg:text-4xl font-mono font-bold text-theme-primary mt-1.5 tracking-tight">
              {clockData ? new Date(clockData.current_time).toUTCString().replace('GMT', 'UTC') : 'Loading clock...'}
            </div>
            <p className="text-xs text-theme-secondary mt-1 font-mono">
              ISO Timestamp: {clockData?.current_time}
            </p>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap">
            <span
              className={`px-3 py-1.5 rounded-xl text-xs font-bold font-mono border ${
                clockData?.is_simulated
                  ? 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30'
                  : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
              }`}
            >
              {clockData?.is_simulated ? 'SIMULATED CLOCK' : 'REAL-TIME CLOCK'}
            </span>

            <span
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold border ${
                clockData?.is_business_hours
                  ? 'bg-blue-500/15 text-blue-700 dark:text-cyan-400 border-blue-500/30'
                  : 'bg-purple-500/15 text-purple-700 dark:text-purple-400 border-purple-500/30'
              }`}
            >
              {clockData?.is_business_hours ? 'Business Hours (09-18 UTC)' : 'After-Hours Queue'}
            </span>

            <span
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold border ${
                clockData?.is_maintenance_window
                  ? 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-400 border-indigo-500/30'
                  : 'bg-theme-hover text-theme-secondary border-theme-border'
              }`}
            >
              {clockData?.is_maintenance_window ? 'KB Window (02-04 UTC)' : 'Standard Window'}
            </span>
          </div>
        </div>

        <div className="space-y-3.5">
          <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">
            One-Click Test Presets
          </span>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <button
              onClick={() => handleAdvanceTime(15, 0, 0, '+15 minutes')}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-[#355C7D] dark:hover:border-[#7CA8D0] hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-[#355C7D] dark:text-[#7CA8D0] group-hover:underline">
                  +15 Minutes
                </span>
                <FastForward className="w-4 h-4 text-[#355C7D] dark:text-[#7CA8D0]" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Trigger Task 1 negative conversation auto-escalation check
              </p>
            </button>

            <button
              onClick={() => handleAdvanceTime(30, 3, 0, '+3.5 hours')}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-amber-500 hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-amber-600 dark:text-amber-400 group-hover:underline">
                  +3.5 Hours
                </span>
                <Clock className="w-4 h-4 text-amber-500" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Advance time to trigger Task 2 75% SLA warning flags
              </p>
            </button>

            <button
              onClick={() => handleAdvanceTime(0, 5, 0, '+5 hours')}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-rose-500 hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-rose-600 dark:text-rose-400 group-hover:underline">
                  +5 Hours
                </span>
                <AlertTriangle className="w-4 h-4 text-rose-500" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Advance time to trigger Task 2 SLA breach auto-escalations
              </p>
            </button>

            <button
              onClick={() => {
                const sat = new Date();
                sat.setDate(sat.getDate() + ((6 - sat.getDay() + 7) % 7 || 7));
                sat.setUTCHours(14, 0, 0, 0);
                handleSetExactTime(sat.toISOString(), 'Saturday Weekend (14:00 UTC)');
              }}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-purple-500 hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-purple-600 dark:text-purple-400 group-hover:underline">
                  Jump to Weekend (Saturday)
                </span>
                <Calendar className="w-4 h-4 text-purple-500" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Test weekend business-calendar SLA pausing and after-hours queues
              </p>
            </button>

            <button
              onClick={() => {
                const maint = new Date();
                maint.setUTCHours(3, 0, 0, 0);
                handleSetExactTime(maint.toISOString(), '03:00 UTC (Maintenance Window)');
              }}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-indigo-500 hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-indigo-600 dark:text-indigo-400 group-hover:underline">
                  Jump to 03:00 UTC
                </span>
                <Sparkles className="w-4 h-4 text-indigo-500" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Enter Task 3 maintenance window for zero-downtime KB activation
              </p>
            </button>

            <button
              onClick={handleResetClock}
              disabled={advancingTime}
              className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border hover:border-emerald-500 hover:bg-theme-hover text-left transition space-y-1.5 group shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-emerald-600 dark:text-emerald-400 group-hover:underline">
                  Reset System Clock
                </span>
                <RotateCcw className="w-4 h-4 text-emerald-500" />
              </div>
              <p className="text-xs text-theme-secondary font-medium">
                Restore live real-time datetime provider
              </p>
            </button>
          </div>
        </div>

        <div className="pt-4 border-t border-theme-border space-y-3">
          <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">
            Scan & Enforce Engines
          </span>
          <div className="flex items-center gap-3 flex-wrap">
            <button
              onClick={handleTriggerSla}
              disabled={triggeringSla}
              className="px-5 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white text-sm font-semibold flex items-center gap-2 transition shadow-xs"
            >
              <Play className={`w-4 h-4 ${triggeringSla ? 'animate-spin' : ''}`} />
              {triggeringSla ? 'Scanning SLA...' : 'Execute SLA Compliance Scan'}
            </button>

            <button
              onClick={handleTriggerConvEscalation}
              disabled={triggeringConv}
              className="px-5 py-2.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-primary text-sm font-semibold border border-theme-border flex items-center gap-2 transition shadow-xs"
            >
              <Play className={`w-4 h-4 ${triggeringConv ? 'animate-spin' : ''}`} />
              {triggeringConv ? 'Scanning...' : 'Scan 15m Negative Conversations'}
            </button>

            <button
              onClick={handleTriggerKbCheck}
              disabled={triggeringKb}
              className="px-5 py-2.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-primary text-sm font-semibold border border-theme-border flex items-center gap-2 transition shadow-xs"
            >
              <Play className={`w-4 h-4 ${triggeringKb ? 'animate-spin' : ''}`} />
              {triggeringKb ? 'Testing...' : 'Execute 5m KB Rollback Health Check'}
            </button>
          </div>
        </div>
      </div>

      {monitoringData && (
        <div className="space-y-8">

          <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
            <div className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card">
              <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">System Status</span>
              <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-2 flex items-center gap-2">
                <CheckCircle2 className="w-5 h-5" /> Healthy
              </div>
              <p className="text-xs text-theme-secondary mt-1 font-medium">All 6 modules active</p>
            </div>

            <div className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card">
              <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">KB Documents</span>
              <div className="text-2xl font-bold text-theme-primary mt-2">
                {monitoringData.system_health?.active_knowledge_docs || 0} Active
              </div>
              <p className="text-xs text-theme-secondary mt-1 font-medium">
                {monitoringData.system_health?.quarantined_docs || 0} Quarantined
              </p>
            </div>

            <div className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card">
              <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">Total Escalations</span>
              <div className="text-2xl font-bold text-amber-600 dark:text-amber-400 mt-2">
                {monitoringData.system_health?.total_escalations || 0}
              </div>
              <p className="text-xs text-theme-secondary mt-1 font-medium">SLA & negative triggers</p>
            </div>

            <div className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card">
              <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary block">Error Rate</span>
              <div className="text-2xl font-bold text-blue-600 dark:text-cyan-400 mt-2">
                {((monitoringData.system_health?.error_rate_percentage || 0) * 100).toFixed(2)}%
              </div>
              <p className="text-xs text-theme-secondary mt-1 font-medium">99.96% SLA availability</p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">

            <div className="p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card space-y-4">
              <h3 className="text-base font-bold text-theme-primary flex items-center gap-2">
                <Activity className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                Response Latency (ms) & Model Confidence (%)
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={monitoringData.latency_trends || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#344256' : '#E4E7EC'} />
                    <XAxis dataKey="time" stroke={isDark ? '#A7B3C5' : '#667085'} textAnchor="end" fontSize={12} fontWeight={500} />
                    <YAxis stroke={isDark ? '#A7B3C5' : '#667085'} fontSize={12} fontWeight={500} />
                    <RechartsTooltip
                      contentStyle={{
                        backgroundColor: isDark ? '#151D2B' : '#FFFFFF',
                        borderColor: isDark ? '#344256' : '#E4E7EC',
                        color: isDark ? '#F1F5F9' : '#1D2939',
                        borderRadius: '12px',
                        boxShadow: '0 8px 16px -4px rgba(0, 0, 0, 0.1)',
                        fontSize: '13px'
                      }}
                    />
                    <Line type="monotone" dataKey="latency" stroke={isDark ? '#7CA8D0' : '#355C7D'} strokeWidth={2.5} name="Latency (ms)" />
                    <Line type="monotone" dataKey="confidence" stroke="#10b981" strokeWidth={2.5} name="Confidence (%)" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="p-7 rounded-2xl bg-theme-card border border-theme-border shadow-card space-y-4">
              <h3 className="text-base font-bold text-theme-primary flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-purple-600 dark:text-purple-400" />
                Auto-Escalations by Trigger Reason
              </h3>
              <div className="h-64">
                {monitoringData.escalations_by_reason?.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monitoringData.escalations_by_reason}>
                      <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#344256' : '#E4E7EC'} />
                      <XAxis dataKey="reason" stroke={isDark ? '#A7B3C5' : '#667085'} fontSize={11} interval={0} angle={-15} textAnchor="end" fontWeight={500} />
                      <YAxis stroke={isDark ? '#A7B3C5' : '#667085'} fontSize={12} fontWeight={500} />
                      <RechartsTooltip
                        contentStyle={{
                          backgroundColor: isDark ? '#151D2B' : '#FFFFFF',
                          borderColor: isDark ? '#344256' : '#E4E7EC',
                          color: isDark ? '#F1F5F9' : '#1D2939',
                          borderRadius: '12px',
                          boxShadow: '0 8px 16px -4px rgba(0, 0, 0, 0.1)',
                          fontSize: '13px'
                        }}
                      />
                      <Bar dataKey="count" fill={isDark ? '#7CA8D0' : '#355C7D'} radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-theme-secondary text-sm font-medium">
                    No escalations logged in current reporting period
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
