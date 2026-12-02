import React, { useState, useEffect, useRef } from 'react';
import {
  Send,
  Paperclip,
  Bot,
  User,
  Sparkles,
  AlertTriangle,
  FileText,
  Languages,
  Clock,
  ShieldAlert,
  CheckCircle2,
  X,
  TicketCheck,
  ChevronRight,
  Maximize2,
  Building,
  Mail,
  Phone,
  Shield,
  Layers,
  ArrowRight,
  RefreshCw,
  Search,
  BookOpen
} from 'lucide-react';
import api from '../services/api';
import { useTheme } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';

const friendlyError = (err) => {
  if (err.code === 'ECONNABORTED') return 'The server took too long to answer. Please try again in a moment.';
  if (!err.response) return 'Cannot reach the server. Check that the backend is running and try again.';
  const detail = err.response.data?.detail;
  return typeof detail === 'string' ? detail : 'Something went wrong while sending your message. Please try again.';
};

export default function ChatPage() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [selectedLanguage, setSelectedLanguage] = useState('auto');
  const { user } = useAuth();
  const [aiConfigured, setAiConfigured] = useState(true);
  useEffect(() => { api.get('/chat/ai-health').then((r) => setAiConfigured(r.data.configured)).catch(() => {}); }, []);
  const isStaff = user?.role !== 'customer';
  const [customers, setCustomers] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [ocrModalData, setOcrModalData] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [activeCustomer, setActiveCustomer] = useState({
    id: user?.customer_id ?? null,
    name: user?.full_name || user?.email || 'Customer',
    email: user?.email || '',
    phone: '',
    tier: 'Standard',
    sentimentTrend: 'Neutral',
  });
  const storageKey = `intellidesk_session_${user?.id}_${activeCustomer.id ?? 'self'}`;
  const [sessionId, setSessionId] = useState(() => {
    try { return localStorage.getItem(storageKey) || null; } catch { return null; }
  });

  useEffect(() => {
    if (!isStaff) return;
    api.get('/directory/customers').then((res) => {
      setCustomers(res.data);
      if (res.data.length && activeCustomer.id == null) selectCustomer(res.data[0]);
    }).catch(() => setCustomers([]));
  }, [isStaff]);

  const selectCustomer = (c) => {
    const key = `intellidesk_session_${user?.id}_${c.id}`;
    setActiveCustomer({ id: c.id, name: c.name, email: c.email, phone: c.phone || '', tier: (c.account_tier || 'standard').replace(/^./, (x) => x.toUpperCase()), sentimentTrend: 'Neutral' });
    try { setSessionId(localStorage.getItem(key) || null); } catch { setSessionId(null); }
    setConversationId(null);
    setMessages([]);
  };

  const messagesEndRef = useRef(null);
  const { isDark } = useTheme();

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  useEffect(() => {
    if (messages.length === 0 && activeCustomer.id !== null) {
      setMessages([
        {
          id: 0,
          sender_type: 'assistant',
          content: `Hello ${activeCustomer.name.split(' ')[0]}! Welcome to IntelliDesk AI Support. How can I assist you today? You can communicate in English, Spanish, French, or Hindi / Hinglish, or upload receipts and invoices for instant verification.`,
          created_at: new Date().toISOString(),
          tone: 'warm_helpful',
          confidence: 1.0,
        },
      ]);
    }
  }, [messages.length, activeCustomer.id]);

  const handleSendMessage = async (e) => {
    e?.preventDefault();
    if (!input.trim() || loading) return;

    const userText = input.trim();
    setInput('');

    const tempUserMsg = {
      id: Date.now(),
      sender_type: 'customer',
      content: userText,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);
    setLoading(true);

    try {
      const res = await api.post('/chat/message', {
        customer_id: isStaff ? activeCustomer.id : undefined,
        session_id: sessionId,
        content: userText,
        language: selectedLanguage === 'auto' ? null : selectedLanguage,
      });

      if (res.data.session_id) {
        setSessionId(res.data.session_id);
        try {
          localStorage.setItem(storageKey, res.data.session_id);
        } catch {
        }
      }
      if (res.data.conversation_id) {
        setConversationId(res.data.conversation_id);
      }

      const botMsg = {
        id: res.data.message_id || Date.now() + 1,
        sender_type: 'assistant',
        content: res.data.content,
        sentiment: res.data.sentiment,
        emotion: res.data.emotion,
        confidence: res.data.confidence,
        tone: res.data.tone,
        high_risk_issue: res.data.high_risk_issue,
        is_escalated: res.data.is_escalated,
        escalation_reason: res.data.escalation_reason,
        queue_type: res.data.queue_type,
        citations: res.data.citations || [],
        detected_language: res.data.detected_language,
        ai_status: res.data.ai_status,
        ai_error: res.data.ai_error,
        ticket_number: res.data.ticket_number,
        ticket_action: res.data.ticket_action,
        missing_ticket_info: res.data.missing_ticket_info,
        needs_clarification: res.data.needs_clarification,
        is_restored: res.data.is_restored,
        created_at: res.data.created_at || new Date().toISOString(),
      };
      setMessages((prev) => [...prev, botMsg]);

      if (res.data.sentiment) {
        setActiveCustomer((prev) => ({
          ...prev,
          sentimentTrend: res.data.sentiment,
        }));
      }
    } catch (err) {
      console.error('Failed to send message', err);
      const errorMsg = {
        id: Date.now() + 1,
        sender_type: 'system',
        content: friendlyError(err),
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setLoading(false);
    }
  };

  const pollUpload = (uploadId, tries = 0) => {
    if (tries > 60) return;
    setTimeout(async () => {
      try {
        const res = await api.get(`/ocr/${uploadId}`);
        if (['BACKGROUND', 'RETRY', 'PROCESSING', 'PENDING'].includes(res.data.ocr_status)) return pollUpload(uploadId, tries + 1);
        setMessages((prev) => [...prev, { id: Date.now(), sender_type: 'system', ocr_data: res.data,
          content: `Background processing finished for ${res.data.file_name}: ${res.data.message}`, created_at: new Date().toISOString() }]);
      } catch { }
    }, 3000);
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!conversationId) {
      alert('Send a message first so the file can be attached to this conversation.');
      e.target.value = null;
      return;
    }
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('conversation_id', conversationId);

    try {
      const res = await api.post('/ocr/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 60000,
      });
      setOcrModalData(res.data);
      setMessages((prev) => [...prev, {
        id: Date.now(), sender_type: 'system', ocr_data: res.data, created_at: new Date().toISOString(),
        content: `Document uploaded: ${res.data.file_name} (${(res.data.file_size / 1024).toFixed(1)} KB)\n${res.data.message}`,
      }]);
      if (res.data.ocr_status === 'BACKGROUND') pollUpload(res.data.upload_id);
    } catch (err) {
      alert(`Upload failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setUploading(false);
      e.target.value = null;
    }
  };

  const mentionedOrders = Array.from(new Set(
    messages.filter((m) => m.sender_type === 'customer').flatMap((m) => m.content.match(/\b(?:ORD-?[A-Za-z0-9_-]+|#[0-9]{4,8})\b/gi) || [])
      .map((o) => o.toUpperCase())));

  return (
    <div className="h-[calc(100vh-9.5rem)] min-h-[28rem] flex gap-4 lg:gap-6">
      <div className={`${isStaff ? 'hidden xl:flex' : 'hidden'} w-64 flex-col rounded-2xl bg-theme-card border border-theme-border shadow-card overflow-hidden shrink-0`}>
        <div className="p-4 border-b border-theme-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <h3 className="font-bold text-sm text-theme-primary">Chat as customer</h3>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-theme-hover text-theme-secondary font-mono">
              {customers.length}
            </span>
          </div>
          <button
            onClick={() => { setMessages([]); setConversationId(null); setSessionId(null); try { localStorage.removeItem(storageKey); } catch { } }}
            className="text-xs text-[#355C7D] dark:text-[#7CA8D0] hover:underline font-semibold"
          >
            New
          </button>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-theme-border p-2 space-y-1">
          {customers.length === 0 && <p className="p-3 text-xs text-theme-secondary">No customers found.</p>}
          {customers.map((c) => (
            <div
              key={c.id}
              onClick={() => selectCustomer(c)}
              className={`p-3 rounded-xl cursor-pointer transition ${
                c.id === activeCustomer.id
                  ? isDark ? 'bg-[#243247] border border-[#344256]' : 'bg-[#F0F3F7] border border-[#E4E7EC]'
                  : 'hover:bg-theme-hover'
              }`}
            >
              <span className="font-semibold text-sm text-theme-primary truncate block">{c.name}</span>
              <p className="text-xs text-theme-secondary truncate">{c.email}</p>
              <span className="mt-2 inline-block px-2 py-0.5 rounded bg-theme-hover font-mono text-[11px] text-theme-secondary capitalize">{c.account_tier}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="flex-1 min-w-0 flex flex-col rounded-2xl bg-theme-card border border-theme-border shadow-card overflow-hidden">
        <div className="min-h-16 px-4 sm:px-6 py-2 border-b border-theme-border bg-theme-sidebar/50 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-600 dark:text-cyan-400 border border-blue-500/20 flex items-center justify-center shrink-0">
              <Sparkles className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 min-w-0">
                <h3 className="font-bold text-base text-theme-primary truncate" title={activeCustomer.name}>{activeCustomer.name}</h3>
                <span className="w-2 h-2 rounded-full bg-emerald-500" title="Connected" />
                <span className="text-xs px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-cyan-400 font-semibold font-mono whitespace-nowrap">
                  {activeCustomer.tier} Tier
                </span>
              </div>
              <p className="text-xs text-theme-secondary font-medium truncate" title={sessionId || ''}>Session ID: {sessionId || 'Live Active'}</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 min-w-0">
            {isStaff && (
              <select aria-label="Chat as customer" value={activeCustomer.id ?? ""} onChange={(e) => { const c = customers.find((x) => x.id === Number(e.target.value)); if (c) selectCustomer(c); }}
                className="xl:hidden max-w-[10rem] bg-theme-input border border-theme-border rounded-xl text-xs font-medium text-theme-primary px-3 py-2 focus:outline-none">
                {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            )}
            <Languages className="w-4 h-4 text-theme-secondary shrink-0" />
            <select
              value={selectedLanguage}
              onChange={(e) => setSelectedLanguage(e.target.value)}
              className="max-w-[11rem] bg-theme-input border border-theme-border rounded-xl text-xs font-medium text-theme-primary px-3 py-2 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]"
            >
              <option value="auto">Auto-Detect Language</option>
              <option value="en">English (US/UK)</option>
              <option value="es">Español (Spanish)</option>
              <option value="fr">Français (French)</option>
              <option value="hi">हिन्दी (Hindi / Hinglish)</option>
            </select>
          </div>
        </div>

        {!aiConfigured && (
          <div role="alert" className="mx-4 mt-4 mb-3 p-3 rounded-xl shrink-0 bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-200 text-sm">
            {user?.role === 'admin'
              ? 'No AI model is connected, so the assistant can only quote the knowledge base. Open Settings, then AI model connection, to add a key.'
              : 'The AI assistant is currently offline. Your messages are still saved and checked for urgent issues.'}
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 space-y-6">
          {messages.map((msg) => {
            const isUser = msg.sender_type === 'customer';
            const isSystem = msg.sender_type === 'system';

            return (
              <div
                key={msg.id}
                className={`flex gap-3.5 ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                {!isUser && (
                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 text-white shadow-xs ${
                    isSystem
                      ? 'bg-amber-600'
                      : 'bg-gradient-to-tr from-[#355C7D] to-[#7CA8D0]'
                  }`}>
                    {isSystem ? <AlertTriangle className="w-5 h-5" /> : <Bot className="w-5 h-5" />}
                  </div>
                )}

                <div className={`max-w-2xl flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
                  <div className={`p-4 lg:p-5 rounded-2xl text-[15px] leading-relaxed shadow-sm ${
                    isUser
                      ? 'bg-[#355C7D] text-white rounded-br-xs dark:bg-[#7CA8D0] dark:text-[#111827] font-normal'
                      : isSystem
                      ? 'bg-amber-500/10 border border-amber-500/30 text-amber-900 dark:text-amber-200 rounded-bl-xs'
                      : 'bg-theme-elevated border border-theme-border text-theme-primary rounded-bl-xs shadow-card'
                  }`}>
                    <p className="whitespace-pre-wrap">{msg.content}</p>

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="mt-3.5 pt-3 border-t border-theme-border/60 space-y-2">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-[#355C7D] dark:text-[#7CA8D0]">
                          <BookOpen className="w-3.5 h-3.5 shrink-0" />
                          <span>Verified Knowledge Sources</span>
                        </div>
                        <div className="flex flex-wrap gap-2 pt-0.5">
                          {msg.citations.map((cite, cIdx) => (
                            <div
                              key={cIdx}
                              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-theme-hover/80 border border-theme-border text-xs text-theme-primary shadow-xs"
                              title={cite.snippet || cite.document_title}
                            >
                              <span className="font-semibold">{cite.document_title}</span>
                              {cite.version && (
                                <span className="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-600 dark:text-cyan-400 font-mono text-[10px] font-bold">
                                  v{cite.version}
                                </span>
                              )}
                              {cite.section && (
                                <span className="text-[11px] text-theme-secondary font-medium">
                                  • {cite.section}
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {msg.ocr_data && (
                      <button
                        onClick={() => setOcrModalData(msg.ocr_data)}
                        className="mt-3 inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-theme-card hover:bg-theme-hover border border-theme-border text-xs font-semibold text-[#355C7D] dark:text-[#7CA8D0] transition shadow-xs"
                      >
                        <FileText className="w-4 h-4" />
                        Inspect Extracted Invoice Data
                      </button>
                    )}
                  </div>

                  <div className="mt-2 flex items-center gap-2 text-xs text-theme-secondary px-1 flex-wrap">
                    <span className="font-mono text-[11px]">
                      {new Date(msg.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>

                    {msg.sentiment && (
                      <span className={`px-2 py-0.5 rounded-md font-semibold text-[11px] ${
                        msg.sentiment === 'Positive' ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' :
                        msg.sentiment === 'Negative' ? 'bg-rose-500/15 text-rose-600 dark:text-rose-400' :
                        'bg-theme-hover text-theme-secondary'
                      }`}>
                        {msg.sentiment}
                      </span>
                    )}

                    {msg.emotion && msg.emotion !== 'Neutral' && (
                      <span className="px-2 py-0.5 rounded-md bg-purple-500/15 text-purple-600 dark:text-purple-400 font-semibold text-[11px]">
                        {msg.emotion}
                      </span>
                    )}

                    {msg.high_risk_issue && (
                      <span className="px-2 py-0.5 rounded-md bg-rose-600/20 text-rose-600 dark:text-rose-400 font-bold border border-rose-500/30 text-[11px]">
                        RISK: {msg.high_risk_issue}
                      </span>
                    )}

                    {msg.is_escalated && (
                      <span className="px-2 py-0.5 rounded-md bg-amber-500/20 text-amber-600 dark:text-amber-400 font-bold border border-amber-500/30 text-[11px]">
                        ESCALATED TO AGENT
                      </span>
                    )}

                    {msg.ticket_number && (
                      <span className="px-2 py-0.5 rounded-md bg-blue-500/15 text-blue-600 dark:text-cyan-400 font-bold border border-blue-500/30 text-[11px]">
                        {msg.ticket_action === 'updated' ? 'TICKET UPDATED' : msg.ticket_action === 'duplicate' ? 'EXISTING TICKET' : 'TICKET'} {msg.ticket_number}
                      </span>
                    )}
                    {msg.ticket_action === 'needs_info' && (
                      <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-600 dark:text-amber-400 font-bold border border-amber-500/30 text-[11px]">
                        INFO NEEDED: {(msg.missing_ticket_info || []).join(', ')}
                      </span>
                    )}
                    {msg.needs_clarification && (
                      <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-600 dark:text-amber-400 font-bold border border-amber-500/30 text-[11px]">
                        CLARIFICATION REQUESTED
                      </span>
                    )}
                    {msg.is_restored && (
                      <span className="px-2 py-0.5 rounded-md bg-theme-hover text-theme-secondary font-semibold text-[11px]">
                        SESSION RESTORED
                      </span>
                    )}

                    {msg.ai_status === 'unavailable' && (
                      <span className="px-2 py-0.5 rounded-md bg-rose-500/15 text-rose-600 dark:text-rose-400 font-bold border border-rose-500/30 text-[11px]">
                        AI UNAVAILABLE
                      </span>
                    )}
                    {msg.ai_status === 'degraded' && (
                      <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-700 dark:text-amber-300 font-bold border border-amber-500/30 text-[11px]">
                        DOCUMENTATION ONLY
                      </span>
                    )}
                    {msg.ai_error && (
                      <span className="basis-full text-[11px] text-amber-700 dark:text-amber-300 break-words">Reason (staff only): {msg.ai_error}</span>
                    )}

                    {msg.detected_language && (
                      <span className="px-2 py-0.5 rounded-md bg-theme-hover text-theme-secondary font-mono text-[11px]">
                        {msg.detected_language.toUpperCase()}
                      </span>
                    )}
                  </div>
                </div>

                {isUser && (
                  <div className="w-10 h-10 rounded-xl bg-blue-600/10 text-[#355C7D] dark:text-[#7CA8D0] border border-blue-500/20 flex items-center justify-center shrink-0 shadow-xs">
                    <User className="w-5 h-5" />
                  </div>
                )}
              </div>
            );
          })}

          {loading && (
            <div className="flex gap-3 items-center text-theme-secondary text-sm">
              <div className="w-9 h-9 rounded-xl bg-theme-hover flex items-center justify-center">
                <Bot className="w-4 h-4 animate-spin" />
              </div>
              <span className="font-medium animate-pulse">IntelliDesk AI is formulating a response...</span>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        <form onSubmit={handleSendMessage} className="p-4 lg:p-5 border-t border-theme-border bg-theme-sidebar/40 flex items-end gap-3">
          <label
            className="p-3 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-secondary hover:text-theme-primary cursor-pointer border border-theme-border transition shadow-xs mb-1"
            title="Upload image or PDF invoice for OCR verification"
          >
            <Paperclip title={conversationId ? 'Attach a screenshot, invoice or PDF' : 'Send a message first, then attach a file'} className={`w-5 h-5 ${uploading ? 'animate-spin text-blue-500' : ''}`} />
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.webp,.pdf"
              className="hidden"
              onChange={handleFileUpload}
              disabled={uploading}
            />
          </label>

          <div className="flex-1 relative">
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage(e);
                }
              }}
              disabled={loading}
              placeholder="Type a message (Enter to send)"
              className="w-full resize-none bg-theme-input border border-theme-border rounded-xl px-4 py-2.5 text-[15px] text-theme-primary placeholder-theme-secondary/70 focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0] shadow-xs"
            />
          </div>

          <button
            type="submit"
            disabled={!input.trim() || loading}
            className="px-6 py-3 rounded-xl bg-[#355C7D] hover:bg-[#2A4A65] dark:bg-[#7CA8D0] dark:text-[#111827] text-white disabled:opacity-40 font-semibold text-[15px] flex items-center gap-2 transition shadow-md shadow-blue-500/10 shrink-0 mb-1"
          >
            <span>Send</span>
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>

      <div className="hidden 2xl:flex w-72 flex-col rounded-2xl bg-theme-card border border-theme-border shadow-card p-5 space-y-6 shrink-0 overflow-y-auto">
        <div className="flex items-center gap-3 pb-4 border-b border-theme-border">
          <div className="w-12 h-12 rounded-full bg-gradient-to-tr from-[#355C7D] to-indigo-600 text-white font-bold text-base flex items-center justify-center shrink-0 shadow-sm">
            {activeCustomer.name.split(' ').map(n => n[0]).join('')}
          </div>
          <div>
            <h4 className="font-bold text-base text-theme-primary">{activeCustomer.name}</h4>
            <span className="text-xs px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-cyan-400 font-semibold">
              {activeCustomer.tier} Account
            </span>
          </div>
        </div>

        <div className="space-y-3 text-xs">
          <span className="font-bold uppercase tracking-wider text-theme-secondary text-[11px] block">
            Customer Profile
          </span>
          <div className="flex items-center gap-2.5 text-theme-secondary">
            <Mail className="w-4 h-4 text-theme-secondary shrink-0" />
            <span className="text-theme-primary truncate font-medium">{activeCustomer.email}</span>
          </div>
          <div className="flex items-center gap-2.5 text-theme-secondary">
            <Phone className="w-4 h-4 text-theme-secondary shrink-0" />
            <span className="text-theme-primary font-medium">{activeCustomer.phone || 'Not provided'}</span>
          </div>
          <div className="flex items-center gap-2.5 text-theme-secondary">
            <Shield className="w-4 h-4 text-theme-secondary shrink-0" />
            <span className="text-theme-primary font-medium">Signed in as {user?.role}</span>
          </div>
        </div>

        <div className="space-y-2 pt-4 border-t border-theme-border text-xs">
          <span className="font-bold uppercase tracking-wider text-theme-secondary text-[11px] block">
            Order IDs mentioned in this chat
          </span>
          {mentionedOrders.length === 0 && <p className="text-theme-secondary">None yet.</p>}
          {mentionedOrders.map((ord, idx) => (
            <div key={idx} className="p-2.5 rounded-lg bg-theme-hover/60 border border-theme-border font-mono text-xs text-theme-primary flex items-center justify-between">
              <span>{ord}</span>
            </div>
          ))}
        </div>

        <div className="space-y-2 pt-4 border-t border-theme-border text-xs">
          <span className="font-bold uppercase tracking-wider text-theme-secondary text-[11px] block">
            Sentiment Tracker
          </span>
          <div className="p-3 rounded-xl bg-theme-hover/50 border border-theme-border flex items-center justify-between">
            <span className="text-theme-secondary">Current State:</span>
            <span className={`font-bold px-2 py-0.5 rounded text-xs ${
              activeCustomer.sentimentTrend === 'Positive' ? 'text-emerald-500' :
              activeCustomer.sentimentTrend === 'Negative' ? 'text-rose-500' :
              'text-theme-primary'
            }`}>
              {activeCustomer.sentimentTrend}
            </span>
          </div>
        </div>
      </div>

      {ocrModalData && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-theme-card border border-theme-border rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-theme-border">
              <h4 className="text-base font-bold text-theme-primary flex items-center gap-2">
                <FileText className="w-5 h-5 text-[#355C7D] dark:text-[#7CA8D0]" />
                OCR Document Analysis
              </h4>
              <button
                onClick={() => setOcrModalData(null)}
                className="p-1 rounded-lg text-theme-secondary hover:text-theme-primary hover:bg-theme-hover"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3.5 text-sm">
              <div>
                <span className="text-xs text-theme-secondary font-semibold uppercase">File Name</span>
                <p className="text-theme-primary font-mono mt-0.5 font-medium">{ocrModalData.file_name}</p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="p-3 rounded-xl bg-theme-hover/60 border border-theme-border">
                  <span className="text-xs text-theme-secondary block">Status</span>
                  <span className="font-bold text-blue-600 dark:text-cyan-400 mt-1 block">{ocrModalData.ocr_status}</span>
                </div>
                <div className="p-3 rounded-xl bg-theme-hover/60 border border-theme-border">
                  <span className="text-xs text-theme-secondary block">Confidence</span>
                  <span className="font-bold text-emerald-600 dark:text-emerald-400 mt-1 block">{(ocrModalData.confidence * 100).toFixed(0)}%</span>
                </div>
              </div>

              {ocrModalData.conflict_detected && (
                <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300">
                  <div className="font-bold flex items-center gap-1.5 text-xs">
                    <AlertTriangle className="w-4 h-4 text-rose-500" />
                    DISCREPANCY DETECTED
                  </div>
                  <p className="mt-1 text-xs leading-relaxed">{ocrModalData.conflict_notes}</p>
                </div>
              )}

              {ocrModalData.is_blurry && (
                <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-200 text-xs">
                  ⚠️ Image quality is low or blurred (Sharpness variance: {ocrModalData.blur_score}).
                </div>
              )}

              <div className="pt-3 border-t border-theme-border space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-theme-secondary">Extracted Order ID:</span>
                  <span className="font-mono font-semibold text-theme-primary">{ocrModalData.extracted_data?.order_id || 'Not found'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-theme-secondary">Invoice Total:</span>
                  <span className="font-mono font-bold text-emerald-600 dark:text-emerald-400 text-sm">
                    {ocrModalData.extracted_data?.amount ? `$${ocrModalData.extracted_data.amount}` : 'Not found'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-theme-secondary">Invoice Date:</span>
                  <span className="font-mono text-theme-primary">{ocrModalData.extracted_data?.invoice_date || 'Not found'}</span>
                </div>
              </div>
            </div>

            <button
              onClick={() => setOcrModalData(null)}
              className="w-full py-2.5 rounded-xl bg-theme-hover hover:bg-theme-border/60 text-theme-primary text-sm font-semibold transition border border-theme-border"
            >
              Close Inspector
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
