import React, { createContext, useContext, useEffect, useState } from 'react';
import { api, getStoredToken, setStoredToken } from '../api/client';
import type { HealthInfo, User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  health: HealthInfo | null;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: { full_name: string; email: string; phone?: string; password: string }) => Promise<User>;
  logout: () => void;
  refreshHealth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [health, setHealth] = useState<HealthInfo | null>(null);

  const refreshHealth = async () => {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  };

  useEffect(() => {
    let mounted = true;
    const init = async () => {
      await refreshHealth();
      const token = getStoredToken();
      if (token) {
        try {
          const me = await api.me();
          if (mounted) setUser(me);
        } catch {
          setStoredToken(null);
          if (mounted) setUser(null);
        }
      }
      if (mounted) setLoading(false);
    };
    init();
    return () => {
      mounted = false;
    };
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    setStoredToken(res.access_token);
    setUser(res.user);
    return res.user;
  };

  const register = async (payload: { full_name: string; email: string; phone?: string; password: string }) => {
    const res = await api.register(payload);
    setStoredToken(res.access_token);
    setUser(res.user);
    return res.user;
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, health, login, register, logout, refreshHealth }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
