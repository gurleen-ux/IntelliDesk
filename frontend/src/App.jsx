import React, { useState, useEffect } from 'react';
import {
  Menu,
  Bot,
  LayoutDashboard,
  MessageSquare,
  TicketCheck,
  BookOpen,
  Users,
  Sliders,
  Activity,
  CheckCircle2,
  AlertCircle,
  Clock,
  RefreshCw,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  User,
  ShieldAlert,
  LogOut,
  Settings as SettingsIcon
} from 'lucide-react';
import api from './services/api';
import { useTheme } from './context/ThemeContext';
import { useAuth } from './context/AuthContext';
import LoginPage from './pages/LoginPage';
import EscalationsPage from './pages/EscalationsPage';
import SettingsPage from './pages/SettingsPage';

import DashboardPage from './pages/DashboardPage';
import ChatPage from './pages/ChatPage';
import TicketsPage from './pages/TicketsPage';
import KnowledgeBasePage from './pages/KnowledgeBasePage';
import AgentsPage from './pages/AgentsPage';
import MonitoringPage from './pages/MonitoringPage';

export default function App() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const role = user?.role;
  const [activeTab, setActiveTab] = useState(role === 'customer' ? 'chat' : 'dashboard');
  const [healthData, setHealthData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const { theme, isDark, toggleTheme } = useTheme();

  const fetchHealth = async () => {
    try {
      setLoading(true);
      const res = await api.get('/health');
      setHealthData(res.data);
      setError(null);
    } catch (err) {
      setError(err.message || 'Failed to connect to IntelliDesk backend');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!user) return;
    fetchHealth();
    const interval = setInterval(fetchHealth, 30000);
    return () => clearInterval(interval);
  }, [user]);

  useEffect(() => { if (role === 'customer') setActiveTab('chat'); }, [role]);

  const navGroups = [
    {
      group: 'Core Operations',
      items: [
        { id: 'dashboard', label: 'Executive Dashboard', icon: LayoutDashboard, badge: null, desc: 'Operational overview & KPIs' },
        { id: 'tickets', label: 'Support Ticket Hub', icon: TicketCheck, badge: 'SLA', desc: 'SLA countdowns & routing' },
        { id: 'escalations', label: 'Escalations', icon: ShieldAlert, badge: null, desc: 'High-risk, repeated-negative & SLA escalations' },
      ],
    },
    {
      group: 'AI & Knowledge',
      items: [
        { id: 'chat', label: 'AI Support Chat', icon: MessageSquare, badge: 'Live AI', desc: 'Multilingual chat & OCR' },
        { id: 'kb', label: 'Knowledge Base & RAG', icon: BookOpen, badge: 'Pipeline', desc: 'Temporal policies & rollback' },
      ],
    },
    {
      group: 'System & Directory',
      items: [
        { id: 'agents', label: 'Agents & Customers', icon: Users, badge: null, desc: 'Workload & customer tiers' },
        { id: 'monitoring', label: 'System & Clock Sim', icon: Sliders, badge: 'Sim', desc: 'Deterministic time-travel' },
        { id: 'settings', label: 'Settings', icon: SettingsIcon, badge: null, desc: 'Runtime configuration, holidays & audit log' },
      ],
    },
  ];

  const ROLE_TABS = {
    customer: ['chat'],
    agent: ['dashboard', 'tickets', 'escalations', 'chat', 'kb', 'agents', 'monitoring'],
    admin: ['dashboard', 'tickets', 'escalations', 'chat', 'kb', 'agents', 'monitoring', 'settings'],
  };
  const allowed = ROLE_TABS[role] || [];
  const visibleGroups = navGroups.map((g) => ({ ...g, items: g.items.filter((i) => allowed.includes(i.id)) })).filter((g) => g.items.length);

  const allNavItems = visibleGroups.flatMap((g) => g.items);
  const currentNav = allNavItems.find((n) => n.id === activeTab) || allNavItems[0] || { label: '', desc: '' };

  if (!user) return <LoginPage />;

  return (
    <div className={`flex h-screen bg-theme-bg text-theme-primary overflow-hidden font-sans transition-colors duration-200`}>
      {mobileOpen && <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={() => setMobileOpen(false)} aria-hidden="true" />}
      <aside
        className={`${sidebarCollapsed ? 'lg:w-20' : 'lg:w-72'} w-72 max-w-[85vw] bg-theme-sidebar border-r border-theme-border flex flex-col shrink-0 transition-all duration-300 z-40 shadow-sm
          fixed inset-y-0 left-0 lg:static ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} lg:translate-x-0`}
      >

        <div className="h-20 flex items-center justify-between px-5 border-b border-theme-border">
          <div className="flex items-center gap-3.5 overflow-hidden">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#355C7D] to-[#7CA8D0] flex items-center justify-center shadow-md shrink-0 text-white">
              <Bot className="w-5 h-5 text-white" />
            </div>
            {!sidebarCollapsed && (
              <div className="leading-tight">
                <div className="flex items-center gap-2">
                  <h1 className="font-bold text-lg text-theme-primary tracking-tight">
                    IntelliDesk
                  </h1>
                  <span className="text-[11px] px-2 py-0.5 rounded-full font-semibold font-mono bg-blue-500/10 text-blue-600 dark:text-cyan-400 border border-blue-500/20">
                    v1.0
                  </span>
                </div>
                <p className="text-xs text-theme-secondary font-medium mt-0.5">Enterprise AI Support</p>
              </div>
            )}
          </div>

          <button
            onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
            className="hidden lg:block p-1.5 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-theme-primary transition"
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 px-3 py-6 space-y-6 overflow-y-auto">
          {visibleGroups.map((grp, gIdx) => (
            <div key={gIdx} className="space-y-1.5">
              {!sidebarCollapsed && (
                <div className="px-3 text-[11px] font-bold uppercase tracking-wider text-theme-secondary/80">
                  {grp.group}
                </div>
              )}
              {grp.items.map((item) => {
                const Icon = item.icon;
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => { setActiveTab(item.id); setMobileOpen(false); }}
                    title={sidebarCollapsed ? item.label : undefined}
                    className={`w-full flex items-center ${
                      sidebarCollapsed ? 'justify-center px-2 py-3' : 'justify-between px-3.5 py-3'
                    } rounded-xl text-[15px] font-medium transition-all ${
                      isActive
                        ? isDark
                          ? 'bg-[#26364A] text-[#7CA8D0] font-semibold shadow-sm border border-[#344256]'
                          : 'bg-[#F0F3F7] text-[#355C7D] font-semibold shadow-sm border border-[#E4E7EC]'
                        : 'text-theme-secondary hover:text-theme-primary hover:bg-theme-hover'
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1 text-left">
                      <Icon className={`w-5 h-5 shrink-0 ${
                        isActive
                          ? isDark ? 'text-[#7CA8D0]' : 'text-[#355C7D]'
                          : 'text-theme-secondary'
                      }`} />
                      {!sidebarCollapsed && <span className="leading-snug">{item.label}</span>}
                    </div>
                    {!sidebarCollapsed && item.badge && (
                      <span className={`shrink-0 whitespace-nowrap ml-2 text-[11px] px-2 py-0.5 rounded-md font-mono font-semibold ${
                        isActive
                          ? isDark ? 'bg-[#1B2636] text-[#7CA8D0]' : 'bg-white text-[#355C7D] shadow-xs'
                          : 'bg-theme-hover text-theme-secondary'
                      }`}>
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-theme-border bg-theme-sidebar/80">
          {!sidebarCollapsed ? (
            <div className="p-3.5 rounded-xl bg-theme-card border border-theme-border shadow-xs space-y-3">

              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-full bg-gradient-to-tr from-[#355C7D] to-indigo-600 flex items-center justify-center font-bold text-xs text-white shrink-0">
                  {(user.full_name || user.email).split(' ').map((n) => n[0]).join('').slice(0, 2).toUpperCase()}
                </div>
                <div className="overflow-hidden leading-tight flex-1 min-w-0">
                  <div className="font-semibold text-sm text-theme-primary truncate" title={user.full_name || user.email}>{user.full_name || user.email}</div>
                  <div className="text-xs text-theme-secondary truncate" title={user.email}><span className="capitalize">{user.role}</span> · {user.email}</div>
                </div>
                <button onClick={logout} title="Sign out" aria-label="Sign out" className="p-1.5 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-rose-500">
                  <LogOut className="w-4 h-4" />
                </button>
              </div>

              <div className="pt-2 border-t border-theme-border flex items-center justify-between text-xs text-theme-secondary">
                <span className="flex items-center gap-1.5 font-medium">
                  <Activity className="w-3.5 h-3.5 text-blue-500" />
                  API
                </span>
                {loading ? (
                  <span className="text-amber-500 flex items-center gap-1 text-xs">
                    <RefreshCw className="w-3 h-3 animate-spin" /> Checking...
                  </span>
                ) : healthData?.status === 'healthy' ? (
                  <span className="text-emerald-600 dark:text-emerald-400 font-semibold flex items-center gap-1 text-xs">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Ready
                  </span>
                ) : (
                  <span className="text-rose-500 font-semibold flex items-center gap-1 text-xs">
                    <AlertCircle className="w-3.5 h-3.5" /> Disconnected
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center py-2 gap-2 text-theme-secondary">
              <button onClick={logout} title="Sign out" aria-label="Sign out" className="w-9 h-9 rounded-full bg-gradient-to-tr from-[#355C7D] to-indigo-600 flex items-center justify-center text-white">
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0 flex flex-col bg-theme-bg overflow-hidden">

        <header className="h-20 bg-theme-sidebar/95 backdrop-blur-md border-b border-theme-border px-4 sm:px-8 lg:px-10 flex items-center justify-between gap-3 shrink-0 z-20 shadow-xs">
          <div className="flex items-center gap-3 min-w-0">
            <button onClick={() => setMobileOpen(true)} aria-label="Open menu" className="lg:hidden shrink-0 p-2.5 rounded-xl bg-theme-card border border-theme-border text-theme-primary">
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h2 className="text-xl sm:text-2xl lg:text-3xl font-bold text-theme-primary tracking-tight truncate" title={currentNav.label}>
                {currentNav.label}
              </h2>
              <p className="hidden sm:block text-sm text-theme-secondary mt-0.5 font-medium truncate" title={currentNav.desc}>
                {currentNav.desc}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3.5 shrink-0">

            {healthData?.clock && (
              <div className="hidden xl:flex items-center gap-2.5 px-4 py-2 rounded-xl bg-theme-card border border-theme-border text-sm shadow-xs">
                <Clock className="w-4 h-4 text-[#355C7D] dark:text-[#7CA8D0]" />
                <span className="text-theme-primary font-mono text-xs font-semibold">
                  {new Date(healthData.clock.current_time).toUTCString().replace('GMT', 'UTC')}
                </span>
                <span className={`px-2 py-0.5 rounded text-[11px] font-bold font-mono ${
                  healthData.clock.is_simulated
                    ? 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30'
                    : 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                }`}>
                  {healthData.clock.is_simulated ? 'SIMULATED' : 'LIVE'}
                </span>
              </div>
            )}

            <button
              onClick={toggleTheme}
              className="px-3.5 py-2 rounded-xl bg-theme-card hover:bg-theme-hover border border-theme-border text-theme-primary transition flex items-center gap-2 shadow-xs group"
              title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
            >
              {isDark ? (
                <>
                  <Sun className="w-4 h-4 text-amber-400 group-hover:rotate-45 transition-transform duration-200" />
                  <span className="text-xs font-semibold hidden md:inline">Light Mode</span>
                </>
              ) : (
                <>
                  <Moon className="w-4 h-4 text-[#355C7D] group-hover:-rotate-12 transition-transform duration-200" />
                  <span className="text-xs font-semibold hidden md:inline">Dark Mode</span>
                </>
              )}
            </button>

            <button
              onClick={fetchHealth}
              title="Refresh health status"
              className="p-2.5 rounded-xl bg-theme-card hover:bg-theme-hover border border-theme-border text-theme-secondary hover:text-theme-primary transition shadow-xs"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-10">
          {error && (
            <div className="mb-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 flex items-start gap-3.5 shadow-sm">
              <AlertCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />
              <div>
                <h4 className="font-semibold text-sm">Backend Connectivity Notice</h4>
                <p className="text-xs text-rose-600 dark:text-rose-400 mt-1">{error}</p>
              </div>
            </div>
          )}

          <div className="max-w-7xl mx-auto">
            {allowed.includes(activeTab) ? null : <div className="text-theme-secondary">You do not have access to this page.</div>}
            {activeTab === 'dashboard' && allowed.includes('dashboard') && <DashboardPage onOpenSettings={() => setActiveTab('settings')} />}
            {activeTab === 'chat' && <ChatPage key={user.id} />}
            {activeTab === 'escalations' && allowed.includes('escalations') && <EscalationsPage />}
            {activeTab === 'settings' && allowed.includes('settings') && <SettingsPage />}
            {activeTab === 'tickets' && allowed.includes('tickets') && <TicketsPage />}
            {activeTab === 'kb' && allowed.includes('kb') && <KnowledgeBasePage />}
            {activeTab === 'agents' && allowed.includes('agents') && <AgentsPage />}
            {activeTab === 'monitoring' && allowed.includes('monitoring') && <MonitoringPage />}
          </div>
        </div>
      </main>
    </div>
  );
}
