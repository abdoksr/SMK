import { createContext, useContext, useEffect, useState } from "react";
import { api, formatApiErrorDetail } from "@/finance/lib/api";

localStorage.removeItem("smk_finance_token");
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null); // null=checking, false=guest, obj=auth
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = sessionStorage.getItem("smk_finance_token");
    if (!token) {
      setUser(false);
      setLoading(false);
      return;
    }
    api
      .get("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => {
        sessionStorage.removeItem("smk_finance_token");
        setUser(false);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email, password, otp) => {
    const { data } = await api.post("/auth/login", { email, password, ...(otp ? { otp } : {}) }, { timeout: 30000 });
    if (data?.mfa_required === true) return { mfa_required: true };
    if (!data?.user || typeof data.access_token !== "string" || !data.access_token) throw new Error("Invalid session");
    sessionStorage.setItem("smk_finance_token", data.access_token);
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } catch {}
    sessionStorage.removeItem("smk_finance_token");
    setUser(false);
    window.location.replace("/finance/login");
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
export { formatApiErrorDetail };
