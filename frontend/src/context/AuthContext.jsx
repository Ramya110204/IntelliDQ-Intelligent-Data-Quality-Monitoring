import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { authApi } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = useCallback(async () => {
    // Clear any legacy persistent tokens so new tabs/sessions start at the Login page
    localStorage.removeItem("intellidq_access");
    localStorage.removeItem("intellidq_refresh");

    const token = sessionStorage.getItem("intellidq_access");
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await authApi.getProfile();
      setUser(res.data);
    } catch {
      sessionStorage.removeItem("intellidq_access");
      sessionStorage.removeItem("intellidq_refresh");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const login = async (credentials) => {
    const res = await authApi.login(credentials);
    sessionStorage.setItem("intellidq_access", res.data.access);
    sessionStorage.setItem("intellidq_refresh", res.data.refresh);
    setUser(res.data.user);
    return res.data.user;
  };

  const register = async (payload) => {
    const res = await authApi.register(payload);
    sessionStorage.setItem("intellidq_access", res.data.access);
    sessionStorage.setItem("intellidq_refresh", res.data.refresh);
    setUser(res.data.user);
    return res.data.user;
  };

  const logout = async () => {
    const refresh = sessionStorage.getItem("intellidq_refresh");
    try {
      await authApi.logout(refresh);
    } catch {
      // ignore network/blacklist errors during logout
    } finally {
      sessionStorage.removeItem("intellidq_access");
      sessionStorage.removeItem("intellidq_refresh");
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{ user, setUser, loading, login, register, logout, refreshProfile: loadProfile }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
