import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';
import api from '../services/api';

const AuthContext = createContext(null);

const readUser = () => {
  try {
    const raw = localStorage.getItem('intellidesk_user');
    return raw && localStorage.getItem('intellidesk_token') ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readUser);

  const login = useCallback(async (email, password) => {
    const res = await api.post('/auth/login', { email: email.trim().toLowerCase(), password });
    localStorage.setItem('intellidesk_token', res.data.access_token);
    localStorage.setItem('intellidesk_user', JSON.stringify(res.data.user));
    setUser(res.data.user);
    return res.data.user;
  }, []);

  const register = useCallback(async (fullName, email, password, role = 'customer', accessCode = '') => {
    const res = await api.post('/auth/register', { full_name: fullName.trim(), email: email.trim().toLowerCase(), password, role, access_code: accessCode });
    localStorage.setItem('intellidesk_token', res.data.access_token);
    localStorage.setItem('intellidesk_user', JSON.stringify(res.data.user));
    setUser(res.data.user);
    return res.data.user;
  }, []);

  const logout = useCallback(() => {
    Object.keys(localStorage).filter((k) => k.startsWith('intellidesk_')).forEach((k) => {
      if (k !== 'intellidesk_theme') localStorage.removeItem(k);
    });
    setUser(null);
  }, []);

  useEffect(() => {
    const id = api.interceptors.response.use(
      (r) => r,
      (err) => {
        if (err.response?.status === 401 && !String(err.config?.url || '').includes('/auth/login')) logout();
        return Promise.reject(err);
      }
    );
    return () => api.interceptors.response.eject(id);
  }, [logout]);

  return <AuthContext.Provider value={{ user, login, register, logout }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
