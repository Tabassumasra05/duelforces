// Global authentication context: loads /api/auth/me and tracks server cold-start state.

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, subscribeSlowRequest } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [slowWakeup, setSlowWakeup] = useState(false);
  const [mockMode, setMockMode] = useState(false);
  const [environment, setEnvironment] = useState("development");

  useEffect(() => {
    return subscribeSlowRequest(setSlowWakeup);
  }, []);

  const refreshMe = useCallback(async () => {
    try {
      const [health, me] = await Promise.all([
        api.get("/api/health").catch(() => ({ mock_mode: false })),
        api.get("/api/auth/me"),
      ]);
      setMockMode(Boolean(health?.mock_mode));
      setEnvironment(health?.environment || "development");
      setUser(me);
      return me;
    } catch {
      try {
        const health = await api.get("/api/health");
        setMockMode(Boolean(health?.mock_mode));
        setEnvironment(health?.environment || "development");
      } catch {
        // ignore
      }
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshMe();
  }, [refreshMe]);

  const logout = useCallback(async () => {
    try {
      await api.post("/api/auth/logout");
    } finally {
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, setUser, loading, slowWakeup, mockMode, environment, refreshMe, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
