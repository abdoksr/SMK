import { createContext, useContext, useState, useEffect, useCallback } from "react";
import api from "@/org/lib/api";

localStorage.removeItem("smk_org_token");
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);

  const loadMe = useCallback(async () => {
    const token = sessionStorage.getItem("smk_org_token");
    if (!token) {
      setChecking(false);
      return;
    }
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch {
      sessionStorage.removeItem("smk_org_token");
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    loadMe();
  }, [loadMe]);

  const login = async (email, password, otp) => {
    const { data } = await api.post("/auth/login", { email, password, ...(otp ? { otp } : {}) }, { timeout: 30000 });
    if (data?.mfa_required === true) return { mfa_required: true };
    if (!data?.user || typeof data.token !== "string" || !data.token) throw new Error("Invalid session");
    sessionStorage.setItem("smk_org_token", data.token);
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try { await api.post("/auth/logout"); } catch { /* Always clear this browser session. */ }
    sessionStorage.removeItem("smk_org_token");
    setUser(null);
    window.location.href = "/org/login";
  };

  return (
    <AuthContext.Provider value={{ user, checking, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
