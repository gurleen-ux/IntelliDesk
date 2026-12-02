import React, { useState } from 'react';
import { Bot, LogIn, UserPlus, Loader2, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const field = 'mt-1.5 w-full px-3.5 py-2.5 rounded-xl bg-theme-input border border-theme-border text-theme-primary focus:outline-none focus:ring-1 focus:ring-[#355C7D] dark:focus:ring-[#7CA8D0]';

export default function LoginPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [role, setRole] = useState('customer');
  const [accessCode, setAccessCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const signup = mode === 'signup';

  const switchMode = (next) => {
    setMode(next);
    setError(null);
    setPassword('');
    setConfirm('');
    setAccessCode('');
  };

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    if (signup && password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      if (signup) await register(name, email, password, role, accessCode);
      else await login(email, password);
    } catch (err) {
      setError(err.response?.data?.detail || 'Cannot reach the server. Is the backend running?');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-theme-bg text-theme-primary p-4 sm:p-6">
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl bg-theme-card border border-theme-border shadow-card p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 shrink-0 rounded-xl bg-gradient-to-tr from-[#355C7D] to-[#7CA8D0] flex items-center justify-center text-white shadow-md">
            <Bot className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-xl font-bold tracking-tight">IntelliDesk</h1>
            <p className="text-sm text-theme-secondary">{signup ? 'Create your account' : 'Sign in to continue'}</p>
          </div>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2.5 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" /> <span className="min-w-0 break-words">{error}</span>
          </div>
        )}

        {signup && (
          <label className="block text-sm font-medium">
            Full name
            <input type="text" required minLength={2} maxLength={80} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} className={field} />
          </label>
        )}
        {signup && (
          <label className="block text-sm font-medium">
            Account type
            <select value={role} onChange={(e) => setRole(e.target.value)} className={field}>
              <option value="customer">Customer (chat with support)</option>
              <option value="agent">Support agent (tickets, escalations, knowledge base)</option>
              <option value="admin">Administrator (everything, including settings)</option>
            </select>
          </label>
        )}
        {signup && role !== 'customer' && (
          <label className="block text-sm font-medium">
            Access code
            <input type="password" required autoComplete="off" value={accessCode} onChange={(e) => setAccessCode(e.target.value)} className={field} />
            <span className="block mt-1 text-xs font-normal text-theme-secondary">The code is printed in the backend terminal when the server starts and saved in backend/data/staff_signup_codes.json (or choose your own in .env).</span>
          </label>
        )}
        <label className="block text-sm font-medium">
          Email
          <input type="email" required autoFocus autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={field} />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input type="password" required minLength={signup ? 8 : undefined} autoComplete={signup ? 'new-password' : 'current-password'}
            value={password} onChange={(e) => setPassword(e.target.value)} className={field} />
          {signup && <span className="block mt-1 text-xs font-normal text-theme-secondary">At least 8 characters, with a letter and a number.</span>}
        </label>
        {signup && (
          <label className="block text-sm font-medium">
            Confirm password
            <input type="password" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} className={field} />
          </label>
        )}

        <button type="submit" disabled={busy}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-[#355C7D] hover:bg-[#2c4d69] text-white font-semibold transition disabled:opacity-60">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : signup ? <UserPlus className="w-4 h-4" /> : <LogIn className="w-4 h-4" />}
          {signup ? 'Create account' : 'Sign in'}
        </button>

        <p className="text-sm text-center text-theme-secondary">
          {signup ? 'Already have an account?' : 'New here?'}{' '}
          <button type="button" onClick={() => switchMode(signup ? 'login' : 'signup')} className="font-semibold text-[#355C7D] dark:text-[#7CA8D0] hover:underline">
            {signup ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </form>
    </div>
  );
}
