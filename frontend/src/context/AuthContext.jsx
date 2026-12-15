// Global authentication context: loads /api/auth/me and tracks server cold-start state.

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, subscribeSlowRequest } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [slowWakeup, setSlowWakeup] = useState(false);

  useEffect(() => {
    return subscribeSlowRequest(setSlowWakeup);
  }, []);

  const refreshMe = useCallback(async () => {
    try {
      const me = await api.get("/api/auth/me");
      setUser(me);
      return me;
    } catch {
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
    <AuthContext.Provider value={{ user, setUser, loading, slowWakeup, refreshMe, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
