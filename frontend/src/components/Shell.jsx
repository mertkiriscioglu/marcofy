import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { UserButton } from "@clerk/react";
import {
  LayoutDashboard, Inbox, Building2, FolderKanban, CheckSquare, FileCheck, Calendar, Megaphone, BarChart3,
  ShieldCheck, Settings, Home, PlusCircle, Bell, Search, Menu, Users, Repeat, Globe, Server,
} from "lucide-react";
import { Sheet, SheetContent } from "./ui/sheet";
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover";
import { Input } from "./ui/input";
import { Button } from "./ui/button";
import { useApi, useWorkspace } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { ROLE_LABELS, fmtDateTime } from "../lib/labels";

const AGENCY_NAV = [
  { to: "/a/overview", k: "nav.dashboard", icon: LayoutDashboard },
  { to: "/a/clients", k: "nav.clients", icon: Building2, perm: "client:read" },
  { to: "/a/projects", k: "nav.projects", icon: FolderKanban, perm: "project:read" },
  { to: "/a/tasks", k: "nav.myTasks", icon: CheckSquare, perm: "task:read" },
  { to: "/a/campaigns", k: "nav.planner", icon: Megaphone, perm: "campaign:read" },
  { to: "/a/calendar", k: "nav.calendar", icon: Calendar, perm: "content:read" },
  { to: "/a/approvals", k: "nav.approvals", icon: FileCheck, perm: "approval:read" },
  { to: "/a/requests", k: "nav.urgent", icon: Inbox, perm: "request:read" },
  { to: "/a/reports", k: "nav.reports", icon: BarChart3, perm: "report:read" },
  { to: "/a/team", k: "nav.team", icon: Users, perm: "member:read" },
  { to: "/a/notifications", k: "nav.notifications", icon: Bell },
  { to: "/a/settings", k: "nav.settings", icon: Settings, perm: "settings:manage" },
  { to: "/a/audit", k: "nav.audit", icon: ShieldCheck, perm: "audit:read" },
];
const CLIENT_NAV = [
  { to: "/c/home", k: "nav.home", icon: Home },
  { to: "/c/requests/new", k: "nav.newRequest", icon: PlusCircle, perm: "request:create" },
  { to: "/c/requests", k: "nav.myRequests", icon: Inbox, perm: "request:read" },
  { to: "/c/approvals", k: "nav.approvals", icon: FileCheck, perm: "approval:read" },
  { to: "/c/calendar", k: "nav.publishCalendar", icon: Calendar, perm: "content:read" },
  { to: "/c/notifications", k: "nav.notifications", icon: Bell },
  { to: "/c/team", k: "nav.myTeam", icon: Users, perm: "member:invite_client" },
];

function Nav({ onNavigate }) {
  const { ctx, active, can, me } = useWorkspace();
  const { t } = useLang();
  const navigate = useNavigate();
  const items = (ctx?.side === "client" ? CLIENT_NAV : AGENCY_NAV).filter((i) => !i.perm || can(i.perm));
  if (ctx?.side === "agency" && me?.user.platform_role) items.push({ to: "/a/platform", k: "nav.platform", icon: Server });
  return (
    <div className="flex flex-col h-full bg-[#0b0b0d] text-zinc-300">
      <div className="px-5 pt-6 pb-5 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-md bg-white text-black grid place-items-center font-heading font-extrabold">B</div>
          <div>
            <p className="font-heading font-bold leading-tight text-white">Blacklion</p>
            <p className="text-[11px] uppercase tracking-[0.2em] text-zinc-500">Operations</p>
          </div>
        </div>
        <div className="mt-5 rounded-lg border border-white/10 bg-white/5 p-3" data-testid="workspace-switcher">
          <p className="text-[10px] uppercase tracking-wider text-zinc-500">{t(ctx?.side === "client" ? "ws.client" : "ws.agency")}</p>
          <p className="text-sm font-semibold truncate text-white">{active?.client_name || active?.agency_name}</p>
          <p className="text-xs text-blue-400">{ROLE_LABELS[active?.role]}</p>
          {me?.memberships.length > 1 && (
            <button className="mt-2 text-xs flex items-center gap-1 text-zinc-400 hover:text-white transition-colors" onClick={() => navigate("/workspaces")} data-testid="switch-workspace-btn">
              <Repeat className="w-3 h-3" />{t("ws.switch")}
            </button>
          )}
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto p-3 space-y-0.5">
        {items.map(({ to, k, icon: Icon }) => (
          <NavLink key={to} to={to} end onClick={onNavigate} data-testid={`nav-${to.replace(/\//g, "-").slice(1)}`}
            className={({ isActive }) => `flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors border-l-2 ${isActive ? "bg-white/10 text-white font-semibold border-blue-500" : "border-transparent hover:text-white hover:bg-white/5"}`}>
            <Icon className="w-4 h-4" />{t(k)}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function Notifications() {
  const api = useApi();
  const navigate = useNavigate();
  const { t } = useLang();
  const [data, setData] = useState({ items: [], unread: 0 });
  useEffect(() => {
    let alive = true;
    const load = () => api.get("/notifications").then((r) => alive && setData(r.data)).catch(() => {});
    load();
    const timer = setInterval(load, 30000);
    return () => { alive = false; clearInterval(timer); };
  }, [api]);
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" data-testid="notifications-btn">
          <Bell className="w-5 h-5" />
          {data.unread > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-1 rounded-full bg-primary text-[10px] font-bold text-primary-foreground grid place-items-center" data-testid="notifications-unread">{data.unread}</span>}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0" data-testid="notifications-panel">
        <p className="px-4 py-3 border-b text-sm font-semibold">{t("notif.title")}</p>
        <div className="max-h-96 overflow-y-auto">
          {data.items.length === 0 && <p className="p-4 text-sm text-muted-foreground">{t("notif.none")}</p>}
          {data.items.slice(0, 10).map((n) => (
            <button key={n.id} onClick={() => navigate(n.link)} className="block w-full text-left px-4 py-3 border-b hover:bg-secondary transition-colors">
              <p className={`text-sm ${n.read ? "" : "font-semibold"}`}>{!n.read && <span className="inline-block w-1.5 h-1.5 rounded-full bg-primary mr-2 align-middle" />}{n.title}</p>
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
  const { t } = useLang();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return undefined; }
    const timer = setTimeout(() => api.get("/search", { params: { q } }).then((r) => setRes(r.data)).catch(() => {}), 300);
    return () => clearTimeout(timer);
  }, [q, api]);
  if (!can("search")) return <div className="flex-1" />;
  const base = ctx?.side === "client" ? "/c" : "/a";
  const go = (path) => { setQ(""); navigate(path); };
  return (
    <div className="relative flex-1 max-w-md">
      <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search.placeholder")} className="pl-9 bg-secondary/60" data-testid="global-search-input" />
      {res && (
        <div className="absolute z-50 mt-2 w-full rounded-lg border bg-popover shadow-xl p-2 text-sm" data-testid="global-search-results">
          {[["tasks", (i) => (ctx?.side === "client" ? `${base}/home` : `${base}/tasks?task=${i.id}`)],
            ["requests", (i) => `${base}/requests?id=${i.id}`],
            ["content", () => `${base}/calendar`]].map(([k, link]) =>
            res[k]?.length ? (
              <div key={k} className="mb-2">
                {res[k].map((i) => (
                  <button key={i.id} onClick={() => go(link(i))} className="block w-full text-left px-2 py-1.5 rounded hover:bg-secondary truncate">
                    {i.number && <span className="font-mono text-xs text-primary mr-2">{i.number}</span>}{i.title}
                  </button>
                ))}
              </div>
            ) : null)}
          {!res.tasks.length && !res.requests.length && !res.content.length && <p className="p-2 text-muted-foreground">{t("search.none")}</p>}
        </div>
      )}
    </div>
  );
}

export function LangToggle() {
  const { lang, setLang, t } = useLang();
  return (
    <Button variant="ghost" size="sm" onClick={() => setLang(lang === "tr" ? "en" : "tr")} data-testid="lang-toggle-btn">
      <Globe className="w-4 h-4 mr-1" />{t("lang.toggle")}
    </Button>
  );
}

export default function Shell({ children }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen">
      <aside className="hidden lg:block fixed inset-y-0 left-0 w-64 z-30"><Nav /></aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="p-0 w-72 border-0"><Nav onNavigate={() => setOpen(false)} /></SheetContent>
      </Sheet>
      <div className="lg:pl-64 relative z-10">
        <header className="sticky top-0 z-20 h-16 border-b bg-white/80 backdrop-blur-xl flex items-center gap-3 px-4 sm:px-8">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} data-testid="mobile-menu-btn"><Menu className="w-5 h-5" /></Button>
          <GlobalSearch />
          <div className="flex items-center gap-2 ml-auto">
            <LangToggle />
            <Notifications />
            <UserButton />
          </div>
        </header>
        <main className="px-4 sm:px-8 py-8 max-w-[1500px]">{children}</main>
      </div>
    </div>
  );
}
