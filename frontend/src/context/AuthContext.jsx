import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('robot_dashboard_token'));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function verify() {
      if (!token) {
        if (active) {
          setUser(null);
          setLoading(false);
        }
        return;
      }
      try {
        const res = await api.me();
        if (active) setUser(res.username);
      } catch {
        localStorage.removeItem('robot_dashboard_token');
        if (active) {
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    verify();

    const onExpired = () => {
      localStorage.removeItem('robot_dashboard_token');
      setToken(null);
      setUser(null);
    };
    window.addEventListener('robot-auth-expired', onExpired);
    return () => {
      active = false;
      window.removeEventListener('robot-auth-expired', onExpired);
    };
  }, [token]);

  const login = async (username, password) => {
    const data = await api.login(username, password);
    localStorage.setItem('robot_dashboard_token', data.access_token);
    setToken(data.access_token);
    setUser(data.username);
    return data;
  };

  const logout = () => {
    localStorage.removeItem('robot_dashboard_token');
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ token, user, loading, isAuthenticated: Boolean(token && user), login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
