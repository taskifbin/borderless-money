"use client";
import { createContext, useContext, useEffect, useState } from "react";
type User = { email: string; role: string } | null;
const Ctx = createContext<{ user: User; loading: boolean; signout: () => void; refresh: () => Promise<void> }>({ user: null, loading: true, signout: () => {}, refresh: async () => {} });
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User>(null);
  const [loading, setLoading] = useState(true);
  const refresh = async () => {
    const token = localStorage.getItem("xpay_token");
    if (!token) { setUser(null); setLoading(false); return; }
    try {
      const res = await fetch(`${API_BASE}/api/users`, { headers: { Authorization: `Bearer ${token}` } });
      // /api/users requires admin; use token decode instead
      const payload = JSON.parse(atob(token.split(".")[1] || ""));
      if (payload?.sub) setUser({ email: payload.sub, role: payload.role || "user" });
      else setUser(null);
    } catch { setUser(null); }
    setLoading(false);
  };
  useEffect(()=>{ refresh(); },[]);
  const signout = () => {
    localStorage.removeItem("xpay_token"); localStorage.removeItem("xpay_role"); localStorage.removeItem("xpay_email");
    document.cookie = "xpay_token=; path=/; max-age=0";
    setUser(null);
  };
  return <Ctx.Provider value={{ user, loading, signout, refresh }}>{children}</Ctx.Provider>;
}
export const useAuth2 = () => useContext(Ctx);
