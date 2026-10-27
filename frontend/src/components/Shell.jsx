import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { UserButton } from "@clerk/react";
import {
  LayoutDashboard, Inbox, Building2, FolderKanban, CheckSquare, FileCheck, Calendar, Megaphone, BarChart3,
  ShieldCheck, Settings, Home, PlusCircle, Bell, Search, Menu, Users, Repeat,
} from "lucide-react";
import { Sheet, SheetContent } from "./ui/sheet";
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover";
import { Input } from "./ui/input";
import { Button } from "./ui/button";
import { useApi, useWorkspace } from "../lib/workspace";
import { ROLE_LABELS, fmtDateTime } from "../lib/labels";

const AGENCY_NAV = [
  { to: "/a/overview", label: "Genel Bakış", icon: LayoutDashboard },
  { to: "/a/requests", label: "Talepler & SLA", icon: Inbox, perm: "request:read" },
  { to: "/a/clients", label: "Müşteriler", icon: Building2, perm: "client:read" },
  { to: "/a/projects", label: "Projeler", icon: FolderKanban, perm: "project:read" },
  { to: "/a/tasks", label: "Görevler", icon: CheckSquare, perm: "task:read" },
  { to: "/a/approvals", label: "Onaylar", icon: FileCheck, perm: "approval:read" },
  { to: "/a/calendar", label: "İçerik Takvimi", icon: Calendar, perm: "content:read" },
  { to: "/a/campaigns", label: "Kampanyalar", icon: Megaphone, perm: "campaign:read" },
  { to: "/a/reports", label: "Raporlar", icon: BarChart3, perm: "report:read" },
  { to: "/a/audit", label: "Denetim Kayıtları", icon: ShieldCheck, perm: "audit:read" },
  { to: "/a/settings", label: "Ayarlar & Ekip", icon: Settings, perm: "member:read" },
];
const CLIENT_NAV = [
  { to: "/c/home", label: "Ana Sayfa", icon: Home },
  { to: "/c/requests/new", label: "Yeni Talep", icon: PlusCircle, perm: "request:create" },
  { to: "/c/requests", label: "Taleplerim", icon: Inbox, perm: "request:read" },
  { to: "/c/approvals", label: "Onaylar", icon: FileCheck, perm: "approval:read" },
  { to: "/c/calendar", label: "Yayın Takvimi", icon: Calendar, perm: "content:read" },
  { to: "/c/team", label: "Ekibim", icon: Users, perm: "member:invite_client" },
];

function Nav({ onNavigate }) {
  const { ctx, active, can, me } = useWorkspace();
  const items = (ctx?.side === "client" ? CLIENT_NAV : AGENCY_NAV).filter((i) => !i.perm || can(i.perm));
  const navigate = useNavigate();
  return (
    <div className="flex flex-col h-full">
      <div className="px-5 pt-6 pb-5 border-b">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-md bg-primary text-primary-foreground grid place-items-center font-heading font-extrabold">B</div>
          <div>
            <p className="font-heading font-bold leading-tight">Blacklion</p>
            <p className="text-[11px] uppercase tracking-[0.2em] text-muted-foreground">Operations</p>
          </div>
        </div>
        <div className="mt-5 rounded-lg border bg-secondary/40 p-3" data-testid="workspace-switcher">
          <p className="text-[10px] uppercase tracking-wider text-muted-foreground">{ctx?.side === "client" ? "Müşteri Portalı" : "Ajans Çalışma Alanı"}</p>
          <p className="text-sm font-semibold truncate">{active?.client_name || active?.agency_name}</p>
          <p className="text-xs text-primary">{ROLE_LABELS[active?.role]}</p>
          {me?.memberships.length > 1 && (
            <button className="mt-2 text-xs flex items-center gap-1 text-muted-foreground hover:text-foreground transition-colors" onClick={() => navigate("/workspaces")} data-testid="switch-workspace-btn">
              <Repeat className="w-3 h-3" />Çalışma alanı değiştir
            </button>
          )}
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto p-3 space-y-0.5">
        {items.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end onClick={onNavigate} data-testid={`nav-${to.replace(/\//g, "-").slice(1)}`}
            className={({ isActive }) => `flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors ${isActive ? "bg-accent text-accent-foreground font-semibold" : "text-muted-foreground hover:text-foreground hover:bg-secondary/60"}`}>
            <Icon className="w-4 h-4" />{label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function Notifications() {
  const api = useApi();
  const navigate = useNavigate();
  const [data, setData] = useState({ items: [], unread: 0 });
  useEffect(() => {
    let alive = true;
    const load = () => api.get("/notifications").then((r) => alive && setData(r.data)).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    return () => { alive = false; clearInterval(t); };
  }, [api]);
  const markRead = async () => {
    await api.post("/notifications/read");
    setData((d) => ({ ...d, unread: 0, items: d.items.map((i) => ({ ...i, read: true })) }));
  };
  return (
    <Popover onOpenChange={(o) => o && data.unread && markRead()}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" data-testid="notifications-btn">
          <Bell className="w-5 h-5" />
          {data.unread > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-1 rounded-full bg-primary text-[10px] font-bold text-primary-foreground grid place-items-center" data-testid="notifications-unread">{data.unread}</span>}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0" data-testid="notifications-panel">
        <p className="px-4 py-3 border-b text-sm font-semibold">Bildirimler</p>
        <div className="max-h-96 overflow-y-auto">
          {data.items.length === 0 && <p className="p-4 text-sm text-muted-foreground">Bildirim yok.</p>}
          {data.items.map((n) => (
            <button key={n.id} onClick={() => navigate(n.link)} className="block w-full text-left px-4 py-3 border-b hover:bg-secondary/50 transition-colors">
              <p className={`text-sm ${n.read ? "" : "font-semibold"}`}>{n.title}</p>
              {n.body && <p className="text-xs text-muted-foreground line-clamp-2">{n.body}</p>}
              <p className="text-[10px] text-muted-foreground mt-1">{fmtDateTime(n.created_at)}</p>
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function GlobalSearch() {
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return; }
    const t = setTimeout(() => api.get("/search", { params: { q } }).then((r) => setRes(r.data)).catch(() => {}), 300);
    return () => clearTimeout(t);
  }, [q, api]);
  if (!can("search")) return <div className="flex-1" />;
  const base = ctx?.side === "client" ? "/c" : "/a";
  const go = (path) => { setQ(""); navigate(path); };
  return (
    <div className="relative flex-1 max-w-md">
      <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Görev, talep, içerik ara…" className="pl-9 bg-secondary/40" data-testid="global-search-input" />
      {res && (
        <div className="absolute z-50 mt-2 w-full rounded-lg border bg-popover shadow-xl p-2 text-sm" data-testid="global-search-results">
          {[["tasks", "Görevler", (i) => ctx?.side === "client" ? `${base}/home` : `${base}/tasks?task=${i.id}`],
            ["requests", "Talepler", (i) => `${base}/requests?id=${i.id}`],
            ["content", "İçerikler", () => `${base}/calendar`]].map(([k, label, link]) =>
            res[k]?.length ? (
              <div key={k} className="mb-2">
                <p className="px-2 text-[10px] uppercase tracking-wider text-muted-foreground">{label}</p>
                {res[k].map((i) => (
                  <button key={i.id} onClick={() => go(link(i))} className="block w-full text-left px-2 py-1.5 rounded hover:bg-secondary truncate">
                    {i.number && <span className="font-mono text-xs text-primary mr-2">{i.number}</span>}{i.title}
                  </button>
                ))}
              </div>
            ) : null)}
          {!res.tasks.length && !res.requests.length && !res.content.length && <p className="p-2 text-muted-foreground">Sonuç yok.</p>}
        </div>
      )}
    </div>
  );
}

export default function Shell({ children }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen grain">
      <aside className="hidden lg:block fixed inset-y-0 left-0 w-64 border-r bg-card/60 backdrop-blur-xl z-30"><Nav /></aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="p-0 w-72"><Nav onNavigate={() => setOpen(false)} /></SheetContent>
      </Sheet>
      <div className="lg:pl-64 relative z-10">
        <header className="sticky top-0 z-20 h-16 border-b bg-background/80 backdrop-blur-xl flex items-center gap-3 px-4 sm:px-8">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} data-testid="mobile-menu-btn"><Menu className="w-5 h-5" /></Button>
          <GlobalSearch />
          <div className="flex items-center gap-2 ml-auto">
            <Notifications />
            <UserButton />
          </div>
        </header>
        <main className="px-4 sm:px-8 py-8 max-w-[1500px]">{children}</main>
      </div>
    </div>
  );
}
