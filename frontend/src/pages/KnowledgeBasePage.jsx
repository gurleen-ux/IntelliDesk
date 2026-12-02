import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Upload,
  Search,
  History,
  RotateCcw,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  Lock,
  Globe,
  Layers,
  RefreshCw,
  Plus,
  X,
  ExternalLink,
  Bot,
  HelpCircle,
  Hash,
  Activity,
  Calendar,
  Sparkles
} from 'lucide-react';
import api from '../services/api';
import KbPipelinePanel from '../components/KbPipelinePanel';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';

export default function KnowledgeBasePage() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [docVersions, setDocVersions] = useState([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [rollbackLoading, setRollbackLoading] = useState(false);
  const [healthChecking, setHealthChecking] = useState(false);
  const [healthResult, setHealthResult] = useState(null);

  const [showIngestModal, setShowIngestModal] = useState(false);
  const [ingestForm, setIngestForm] = useState({
    title: '',
    category: 'Refund Policy',
    content: '',
    access_level: 'public',
    region: 'GLOBAL',
    product: 'All',
    effective_date: '',
    expiry_date: '',
    force_activation: false,
  });
  const [ingestReport, setIngestReport] = useState(null);
  const [ingestLoading, setIngestLoading] = useState(false);
  const [ingestError, setIngestError] = useState(null);

  const [ragQuery, setRagQuery] = useState('');
  const [ragRegion, setRagRegion] = useState('GLOBAL');
  const [ragAccessLevel, setRagAccessLevel] = useState('public');
  const [ragDateOverride, setRagDateOverride] = useState('');
  const [ragResponse, setRagResponse] = useState(null);
  const [ragLoading, setRagLoading] = useState(false);

  const { isDark } = useTheme();
  const { user } = useAuth();

  const fetchDocuments = async () => {
    try {
      setLoading(true);
      const res = await api.get('/kb/documents');
      setDocuments(res.data);
    } catch (err) {
      console.error('Failed to load KB documents', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocuments();
  }, []);

  const openVersionsDrawer = async (doc) => {
    setSelectedDoc(doc);
    setLoadingVersions(true);
    try {
      const res = await api.get(`/kb/documents/${doc.id}/versions`);
      setDocVersions(res.data);
    } catch (err) {
      console.error('Failed to fetch versions', err);
    } finally {
      setLoadingVersions(false);
    }
  };

  const handleRollback = async (targetVersion) => {
    if (!selectedDoc || rollbackLoading) return;
    try {
      setRollbackLoading(true);
      await api.post(`/kb/documents/${selectedDoc.id}/rollback`, {
        target_version_number: targetVersion,
      });
      const [vRes, dRes] = await Promise.all([
        api.get(`/kb/documents/${selectedDoc.id}/versions`),
        api.get('/kb/documents'),
      ]);
      setDocVersions(vRes.data);
      setDocuments(dRes.data);
    } catch (err) {
      alert(err.response?.data?.detail || 'Rollback failed');
    } finally {
      setRollbackLoading(false);
    }
  };

  const handleIngestDocument = async (e) => {
    e?.preventDefault();
    try {
      setIngestLoading(true);
      setIngestError(null);
      const payload = {
        ...ingestForm,
        effective_date: ingestForm.effective_date ? new Date(ingestForm.effective_date).toISOString() : null,
        expiry_date: ingestForm.expiry_date ? new Date(ingestForm.expiry_date).toISOString() : null,
      };
      const res = await api.post('/kb/documents/ingest', payload);
      setIngestReport(res.data);
      await fetchDocuments();
    } catch (err) {
      setIngestError(err.response?.data?.detail || err.message || 'Ingestion failed');
    } finally {
      setIngestLoading(false);
    }
  };

  const handleRagQuery = async (e) => {
    e?.preventDefault();
    if (!ragQuery.trim() || ragLoading) return;
    try {
      setRagLoading(true);
      const payload = {
        question: ragQuery,
        customer_region: ragRegion,
        user_access_level: ragAccessLevel,
        target_date: ragDateOverride ? new Date(ragDateOverride).toISOString() : null,
      };
      const res = await api.post('/kb/query', payload);
      setRagResponse(res.data);
    } catch (err) {
      console.error('RAG Query failed', err);
    } finally {
      setRagLoading(false);
    }
  };

  const handleRunHealthCheck = async (simulateFailure) => {
    try {
      setHealthChecking(true);
      const res = await api.post(`/kb/run-health-check?simulated_failure=${simulateFailure}`);
      setHealthResult(res.data);
      await fetchDocuments();
      if (selectedDoc) {
        const vRes = await api.get(`/kb/documents/${selectedDoc.id}/versions`);
        setDocVersions(vRes.data);
      }
      setTimeout(() => setHealthResult(null), 6000);
    } catch (err) {
      console.error('Health check failed', err);
    } finally {
      setHealthChecking(false);
    }
  };

  return (
    <div className="space-y-6">
      <KbPipelinePanel canManage={user?.role === 'admin'} onChanged={fetchDocuments} />

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-theme-border">
        <div>
          <h2 className="text-2xl font-bold text-theme-primary flex items-center gap-2.5">
            <BookOpen className="w-6 h-6 text-[#355C7D] dark:text-[#7CA8D0]" />
            Knowledge Base Pipeline & Temporal RAG
          </h2>
          <p className="text-sm text-theme-secondary mt-1 font-medium">
            SHA-256 deduplication, quality gates, maintenance windows, rollbacks, and temporal resolution
          </p>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={() => handleRunHealthCheck(false)}
            disabled={healthChecking}
            className="px-4 py-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-theme-primary text-sm font-semibold border border-theme-border flex items-center gap-2 transition shadow-xs"
            title="Scan newly activated documents for 5-min health failures"
          >
            <Activity className="w-4 h-4 text-blue-500" />
            {healthChecking ? 'Checking...' : 'Post-Activation Health'}
          </button>

          <button
            onClick={() => {
              setIngestReport(null);
              setIngestError(null);
              setShowIngestModal(true);
            }}
            className="px-4 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white text-sm font-semibold flex items-center gap-2 transition shadow-md shadow-blue-500/10"
          >
            <Plus className="w-4 h-4" />
            Ingest Document
          </button>

          <button
            onClick={fetchDocuments}
            title="Refresh catalog"
            className="p-2.5 rounded-xl bg-theme-card hover:bg-theme-hover text-theme-secondary hover:text-theme-primary transition border border-theme-border shadow-xs"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {healthResult && (
        <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-500/30 text-blue-900 dark:text-cyan-200 text-sm flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="w-5 h-5 text-blue-600 dark:text-cyan-400 shrink-0" />
            <span>
              Health Check Complete: <strong>{healthResult.rollbacks_triggered}</strong> automatic rollbacks executed for failing documents.
            </span>
          </div>
          <span className="text-xs font-mono font-medium text-theme-secondary">
            {new Date(healthResult.checked_at).toLocaleTimeString()}
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">

        <div className="lg:col-span-7 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-bold text-theme-primary flex items-center gap-2">
              <Layers className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
              Published Policy Documents ({documents.length})
            </h3>
            <span className="text-xs font-medium text-theme-secondary">
              Maintenance Window: <span className="font-mono font-bold text-[#355C7D] dark:text-[#7CA8D0]">02:00 - 04:00 UTC</span>
            </span>
          </div>

          {loading ? (
            <div className="flex items-center justify-center p-16 text-theme-secondary gap-3">
              <RefreshCw className="w-6 h-6 animate-spin text-[#355C7D] dark:text-[#7CA8D0]" />
              <span className="text-sm font-medium">Loading knowledge base catalog...</span>
            </div>
          ) : documents.length === 0 ? (
            <div className="p-12 text-center rounded-2xl bg-theme-card border border-theme-border text-theme-secondary shadow-card">
              <BookOpen className="w-10 h-10 mx-auto text-theme-secondary/40 mb-2" />
              <p className="text-base font-bold text-theme-primary">No documents found</p>
              <p className="text-xs text-theme-secondary mt-1">Click "Ingest Document" above to publish policies.</p>
            </div>
          ) : (
            <div className="space-y-3.5">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="p-5 rounded-2xl bg-theme-card border border-theme-border shadow-card hover:shadow-card-hover transition space-y-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <h4 className="text-base font-bold text-theme-primary break-words">{doc.title}</h4>
                        <span className="text-xs px-2.5 py-0.5 rounded-full bg-theme-hover text-theme-primary font-mono font-bold border border-theme-border">
                          v{doc.active_version_number || 1}
                        </span>
                        {doc.is_quarantined ? (
                          <span className="text-xs px-2.5 py-0.5 rounded-full bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-500/30 font-bold flex items-center gap-1">
                            <ShieldAlert className="w-3.5 h-3.5" /> Quarantined
                          </span>
                        ) : (
                          <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30 font-semibold flex items-center gap-1">
                            <ShieldCheck className="w-3.5 h-3.5" /> Active
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-theme-secondary mt-1 font-mono truncate" title={doc.current_hash || ''}>
                        SHA-256: {doc.current_hash || 'Uncomputed'}
                      </p>
                    </div>

                    <button
                      onClick={() => openVersionsDrawer(doc)}
                      className="px-3 py-1.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-[#355C7D] dark:text-[#7CA8D0] text-xs font-bold border border-theme-border flex items-center gap-1.5 transition shrink-0 shadow-xs"
                    >
                      <History className="w-3.5 h-3.5" />
                      Versions & Rollback
                    </button>
                  </div>

                  <div className="flex items-center gap-2.5 text-xs text-theme-secondary pt-3 border-t border-theme-border flex-wrap font-medium">
                    <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-theme-hover/60 border border-theme-border">
                      <FileText className="w-3.5 h-3.5 text-theme-secondary" />
                      {doc.category}
                    </span>
                    <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-theme-hover/60 border border-theme-border">
                      <Globe className="w-3.5 h-3.5 text-theme-secondary" />
                      Region: {doc.region}
                    </span>
                    <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-theme-hover/60 border border-theme-border">
                      <Lock className="w-3.5 h-3.5 text-theme-secondary" />
                      Access: {doc.access_level}
                    </span>
                    <span className="ml-auto text-theme-secondary font-mono text-[11px]">
                      Updated {new Date(doc.updated_at).toLocaleDateString()}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-5 space-y-4">
          <div className="p-6 rounded-2xl bg-theme-card border border-theme-border shadow-card space-y-5">
            <div>
              <h3 className="text-base font-bold text-theme-primary flex items-center gap-2">
                <Bot className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                Interactive Temporal RAG Assistant
              </h3>
              <p className="text-xs text-theme-secondary mt-1 font-medium">
                Test prompt injection defense, source citations, regional scoping, and historical vs current policy resolution.
              </p>
            </div>

            <form onSubmit={handleRagQuery} className="space-y-4 text-sm">
              <div>
                <label className="block text-theme-primary font-semibold mb-1.5 text-xs">Customer Policy Question</label>
                <textarea
                  rows={2}
                  required
                  placeholder="e.g. Can I return my open-box laptop under the 2023 policy?"
                  value={ragQuery}
                  onChange={(e) => setRagQuery(e.target.value)}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-3 text-sm text-theme-primary placeholder-theme-secondary/70 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0] resize-none shadow-xs"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Scoping Region</label>
                  <select
                    value={ragRegion}
                    onChange={(e) => setRagRegion(e.target.value)}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  >
                    <option value="GLOBAL">GLOBAL</option>
                    <option value="US">US Statutory</option>
                    <option value="EU">EU (GDPR & Warranty)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Access Level</label>
                  <select
                    value={ragAccessLevel}
                    onChange={(e) => setRagAccessLevel(e.target.value)}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-medium text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  >
                    <option value="public">Public</option>
                    <option value="internal">Internal</option>
                    <option value="confidential">Confidential</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-theme-primary font-semibold mb-1 flex items-center justify-between text-xs">
                  <span>Target Date (Temporal Policy Override)</span>
                  <span className="text-[11px] text-theme-secondary font-normal">Optional historical point in time</span>
                </label>
                <input
                  type="date"
                  value={ragDateOverride}
                  onChange={(e) => setRagDateOverride(e.target.value)}
                  className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-mono text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                />
              </div>

              <button
                type="submit"
                disabled={ragLoading}
                className="w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-sm flex items-center justify-center gap-2 transition shadow-md shadow-emerald-600/10"
              >
                {ragLoading ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    Querying Knowledge Base...
                  </>
                ) : (
                  <>
                    <Search className="w-4 h-4" />
                    Query RAG Assistant
                  </>
                )}
              </button>
            </form>

            {ragResponse && (
              <div className="pt-4 border-t border-theme-border space-y-3.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-theme-secondary">Verified Answer</span>
                  <div className="flex items-center gap-2 text-xs">
                    {ragResponse.prompt_injection_neutralized && (
                      <span className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-700 dark:text-rose-300 font-bold border border-rose-500/30">
                        Injection Blocked
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded bg-theme-hover font-mono text-theme-primary font-semibold">
                      Grounding: {Math.round((ragResponse.grounding_score || 0) * 100)}%
                    </span>
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-theme-hover/40 border border-theme-border text-sm text-theme-primary leading-relaxed shadow-xs">
                  {ragResponse.answer}
                </div>

                {ragResponse.sources?.length > 0 && (
                  <div className="space-y-2">
                    <span className="text-xs font-bold text-theme-secondary uppercase tracking-wider block">
                      Cited Official Sources
                    </span>
                    <div className="space-y-1.5">
                      {ragResponse.sources.map((src, idx) => (
                        <div
                          key={idx}
                          className="p-2.5 rounded-lg bg-theme-hover/60 border border-theme-border text-xs flex items-center justify-between"
                        >
                          <span className="text-theme-primary font-semibold">{src.title}</span>
                          <span className="text-theme-secondary font-mono">v{src.version}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {selectedDoc && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-theme-card border border-theme-border rounded-2xl max-w-2xl w-full p-7 shadow-2xl relative max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-start justify-between pb-3 border-b border-theme-border">
              <div>
                <h3 className="text-lg font-bold text-theme-primary flex items-center gap-2">
                  <History className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                  Version History & One-Click Rollback
                </h3>
                <p className="text-xs text-theme-secondary mt-1">{selectedDoc.title}</p>
              </div>
              <button
                onClick={() => setSelectedDoc(null)}
                className="p-1 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-theme-primary"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {loadingVersions ? (
              <div className="text-center py-8 text-theme-secondary text-sm">Loading versions...</div>
            ) : (
              <div className="space-y-3">
                {docVersions.map((v) => {
                  const isActive = v.status === 'ACTIVE';
                  return (
                    <div
                      key={v.id}
                      className={`p-4 rounded-xl border text-sm transition ${
                        isActive
                          ? 'bg-blue-500/10 border-blue-500/30'
                          : 'bg-theme-hover/30 border-theme-border'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2.5">
                          <span className="font-bold text-theme-primary font-mono">Version {v.version_number}</span>
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                              v.status === 'ACTIVE'
                                ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30'
                                : v.status === 'SUPERSEDED'
                                ? 'bg-theme-hover text-theme-secondary'
                                : 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-500/30'
                            }`}
                          >
                            {v.status}
                          </span>
                          <span className="text-theme-secondary font-mono text-xs font-semibold">
                            Score: {v.validation_score}/100
                          </span>
                        </div>

                        {!isActive && v.status !== 'QUARANTINED' && (
                          <button
                            onClick={() => handleRollback(v.version_number)}
                            disabled={rollbackLoading}
                            className="px-3 py-1.5 rounded-lg bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white font-semibold text-xs flex items-center gap-1.5 transition shadow-xs"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            Rollback
                          </button>
                        )}
                      </div>

                      <div className="text-xs text-theme-secondary font-mono truncate max-w-lg">
                        Checksum: {v.file_hash}
                      </div>

                      {v.validation_report && (
                        <div className="mt-2.5 pt-2.5 border-t border-theme-border text-xs grid grid-cols-3 gap-2 text-theme-secondary">
                          <div>
                            Spelling/Grammar:{' '}
                            <span className="font-semibold text-theme-primary">
                              {v.validation_report.spelling_and_grammar ? 'Pass' : 'Flagged'}
                            </span>
                          </div>
                          <div>
                            Format Integrity:{' '}
                            <span className="font-semibold text-theme-primary">
                              {v.validation_report.format_integrity ? 'Pass' : 'Flagged'}
                            </span>
                          </div>
                          <div>
                            Policy Compliant:{' '}
                            <span className="font-semibold text-theme-primary">
                              {v.validation_report.contradiction_free ? 'Pass' : 'Flagged'}
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {showIngestModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-theme-card border border-theme-border rounded-2xl max-w-xl w-full p-7 shadow-2xl relative max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-theme-border">
              <h3 className="text-lg font-bold text-theme-primary flex items-center gap-2">
                <Upload className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                Ingest New Policy or Revision
              </h3>
              <button
                onClick={() => setShowIngestModal(false)}
                className="p-1 rounded-lg hover:bg-theme-hover text-theme-secondary hover:text-theme-primary"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {ingestError && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm flex items-start gap-2.5">
                <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                <span>{ingestError}</span>
              </div>
            )}

            {ingestReport ? (
              <div className="space-y-4">
                <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-900 dark:text-emerald-200 text-sm space-y-2">
                  <div className="flex items-center gap-2 font-bold text-base">
                    <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                    Document Successfully Ingested
                  </div>
                  <div>
                    Version Number: <strong>v{ingestReport.version_number}</strong> ({ingestReport.version_status})
                  </div>
                  <div className="font-mono text-xs">
                    Quality Gate Score: {ingestReport.quality_report?.validation_score}/100
                  </div>
                </div>

                <div className="flex justify-end">
                  <button
                    onClick={() => {
                      setShowIngestModal(false);
                      setIngestReport(null);
                    }}
                    className="px-5 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white font-semibold text-sm"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleIngestDocument} className="space-y-4 text-sm">
                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Document Title</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. 2026 Customer Hardware Return & Replacement Policy"
                    value={ingestForm.title}
                    onChange={(e) => setIngestForm({ ...ingestForm, title: e.target.value })}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary text-sm focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  />
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="block text-theme-primary font-semibold mb-1 text-xs">Category</label>
                    <select
                      value={ingestForm.category}
                      onChange={(e) => setIngestForm({ ...ingestForm, category: e.target.value })}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary text-xs font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    >
                      <option value="Refund Policy">Refund Policy</option>
                      <option value="Terms of Service">Terms of Service</option>
                      <option value="Privacy Policy">Privacy Policy</option>
                      <option value="Technical Manual">Technical Manual</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-theme-primary font-semibold mb-1 text-xs">Region</label>
                    <select
                      value={ingestForm.region}
                      onChange={(e) => setIngestForm({ ...ingestForm, region: e.target.value })}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary text-xs font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    >
                      <option value="GLOBAL">GLOBAL</option>
                      <option value="US">US Statutory</option>
                      <option value="EU">EU (GDPR)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-theme-primary font-semibold mb-1 text-xs">Access Level</label>
                    <select
                      value={ingestForm.access_level}
                      onChange={(e) => setIngestForm({ ...ingestForm, access_level: e.target.value })}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary text-xs font-medium focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    >
                      <option value="public">Public</option>
                      <option value="internal">Internal</option>
                      <option value="confidential">Confidential</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-theme-primary font-semibold mb-1 text-xs">Document Content</label>
                  <textarea
                    rows={5}
                    required
                    placeholder="Paste policy markdown or plaintext. SHA-256 deduplication and quality gates will evaluate format and contradictions."
                    value={ingestForm.content}
                    onChange={(e) => setIngestForm({ ...ingestForm, content: e.target.value })}
                    className="w-full bg-theme-input border border-theme-border rounded-xl p-3 text-theme-primary text-xs font-mono resize-none focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-theme-primary font-semibold mb-1 text-xs">Effective Date (Optional)</label>
                    <input
                      type="date"
                      value={ingestForm.effective_date}
                      onChange={(e) => setIngestForm({ ...ingestForm, effective_date: e.target.value })}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-mono text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    />
                  </div>
                  <div>
                    <label className="block text-theme-primary font-semibold mb-1 text-xs">Expiry Date (Optional)</label>
                    <input
                      type="date"
                      value={ingestForm.expiry_date}
                      onChange={(e) => setIngestForm({ ...ingestForm, expiry_date: e.target.value })}
                      className="w-full bg-theme-input border border-theme-border rounded-xl p-2.5 text-theme-primary font-mono text-xs focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
                    />
                  </div>
                </div>

                <div className="flex items-center gap-2.5 pt-1">
                  <input
                    type="checkbox"
                    id="force_act"
                    checked={ingestForm.force_activation}
                    onChange={(e) => setIngestForm({ ...ingestForm, force_activation: e.target.checked })}
                    className="rounded text-blue-600 focus:ring-0"
                  />
                  <label htmlFor="force_act" className="text-theme-primary text-xs font-medium">
                    Force immediate activation (bypass 02:00-04:00 UTC maintenance window)
                  </label>
                </div>

                <div className="flex justify-end gap-3 pt-4 border-t border-theme-border">
                  <button
                    type="button"
                    onClick={() => setShowIngestModal(false)}
                    className="px-4 py-2.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-secondary font-medium transition"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={ingestLoading}
                    className="px-5 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white font-semibold transition shadow-xs"
                  >
                    {ingestLoading ? 'Validating & Ingesting...' : 'Submit & Ingest'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
