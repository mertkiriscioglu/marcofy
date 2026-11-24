import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import axios from "axios";
import { useAuth } from "@clerk/react";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const MID_KEY = "bl_membership";
const REVOKED = "Bu çalışma alanına erişiminiz yok";

const WsCtx = createContext(null);
export const useWorkspace = () => useContext(WsCtx);

export function useApi() {
  const { getToken } = useAuth();
  return useMemo(() => {
    const inst = axios.create({ baseURL: API });
    inst.interceptors.request.use(async (cfg) => {
      const t = await getToken();
      cfg.headers.Authorization = `Bearer ${t}`;
      const mid = localStorage.getItem(MID_KEY);
      if (mid) cfg.headers["X-Membership-Id"] = mid;
      return cfg;
    });
    inst.interceptors.response.use((r) => r, (e) => {
      const d = e?.response?.data?.detail;
      if (e?.response?.status === 403 && (d === REVOKED || d === "Müşteri hesabı aktif değil") && localStorage.getItem(MID_KEY)) {
        localStorage.removeItem(MID_KEY);
        window.location.assign("/workspaces?revoked=1");
      }
      return Promise.reject(e);
    });
    return inst;
  }, [getToken]);
}

export function errMsg(e) {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => String(x.msg || "").replace(/^Value error, /, "")).join(", ");
  return d || "Bir hata oluştu";
}

export function WorkspaceProvider({ children }) {
  const api = useApi();
  const [me, setMe] = useState(null);
  const [ctx, setCtx] = useState(null);
  const [activeId, setActiveId] = useState(localStorage.getItem(MID_KEY));
  const [error, setError] = useState(null);

  const loadMe = useCallback(async () => {
    try {
      const { data } = await api.get("/me");
      setMe(data);
      const valid = data.memberships.find((m) => m.id === localStorage.getItem(MID_KEY));
      if (!valid) {
        const first = data.memberships.length === 1 ? data.memberships[0].id : null;
        if (first) localStorage.setItem(MID_KEY, first);
        else localStorage.removeItem(MID_KEY);
        setActiveId(first);
      }
    } catch (e) {
      setError(errMsg(e));
    }
  }, [api]);

  useEffect(() => { loadMe(); }, [loadMe]);

  useEffect(() => {
    if (!activeId) { setCtx(null); return; }
    api.get("/context").then((r) => setCtx(r.data)).catch(() => {
      if (localStorage.getItem(MID_KEY) !== activeId) return;
      localStorage.removeItem(MID_KEY);
      setActiveId(null);
    });
  }, [activeId, api]);

  const select = (id) => {
    localStorage.setItem(MID_KEY, id);
    setCtx(null);
    setActiveId(id);
  };
  const active = me?.memberships.find((m) => m.id === activeId) || null;
  const can = (perm) => !!ctx?.permissions?.includes(perm);

  return (
    <WsCtx.Provider value={{ me, ctx, active, select, can, error, reload: loadMe }}>
      {children}
    </WsCtx.Provider>
  );
}

export function useLoad(fn, deps = []) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const run = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fn());
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { run(); }, [run]);
  return { data, loading, error, reload: run, setData };
}
