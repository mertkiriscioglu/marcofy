import { createContext, useContext, useState } from "react";
import { CUSTOMER_DICT } from "./i18n_customers";

const DICT = {
  tr: {
    "nav.dashboard": "Genel Bakış", "nav.clients": "Müşteriler", "nav.projects": "Projeler", "nav.myTasks": "Görevlerim",
    "nav.planner": "Pazarlama Planlayıcı", "nav.calendar": "Sosyal Medya Takvimi", "nav.approvals": "İçerik Onayı",
    "nav.urgent": "Acil Talep Merkezi", "nav.reports": "Raporlar", "nav.team": "Ekip & İş Yükü", "nav.notifications": "Bildirimler",
    "nav.settings": "Ayarlar", "nav.audit": "Denetim Kayıtları", "nav.platform": "Platform Yönetimi", "nav.home": "Ana Sayfa",
    "nav.newRequest": "Yeni Talep", "nav.myRequests": "Taleplerim", "nav.publishCalendar": "Yayın Takvimi", "nav.myTeam": "Ekibim",
    "ws.agency": "Ajans Çalışma Alanı", "ws.client": "Müşteri Portalı", "ws.switch": "Çalışma alanı değiştir", "ws.choose": "Çalışma alanı seçin",
    "ws.signedInAs": "olarak giriş yaptınız.", "ws.noAccessTitle": "Henüz bir çalışma alanına erişiminiz yok",
    "ws.noAccess": "Bu platform yalnızca davetle kullanılabilir. Ajans yöneticinizden bu e-posta adresine davet göndermesini isteyin.",
    "search.placeholder": "Görev, talep, içerik ara…", "search.none": "Sonuç yok.", "notif.title": "Bildirimler", "notif.none": "Bildirim yok.",
    "notif.markAll": "Tümünü okundu işaretle", "notif.unread": "Okunmadı", "common.loading": "Yükleniyor…", "common.newRequest": "Yeni talep",
    "dash.title": "Genel Bakış", "dash.subtitle": "Atanan işler, gecikmeler, acil kuyruk, bekleyen onaylar ve yaklaşan kampanyalar.",
    "dash.delayed": "Geciken görevler", "dash.urgent": "Acil kuyruk", "dash.pending": "Onay bekleyen", "dash.open": "Açık görev",
    "dash.myTasks": "Bana atanan görevler", "dash.noMyTasks": "Size atanmış açık görev yok.", "dash.urgentQueue": "Acil talep kuyruğu",
    "dash.noUrgent": "Acil talep yok.", "dash.teamLoad": "Ekip yükü", "dash.noLoad": "Atanmış açık görev yok.", "dash.noDelayed": "Geciken görev yok.",
    "dash.upcomingApprovals": "Bekleyen onaylar", "dash.noApprovals": "Bekleyen onay yok.", "dash.campaigns": "Yaklaşan kampanyalar",
    "dash.noCampaigns": "Yaklaşan kampanya yok.", "dash.welcome": "Hoş geldiniz",
    "lang.toggle": "EN",
    ...CUSTOMER_DICT.tr,
  },
  en: {
    "nav.dashboard": "Dashboard", "nav.clients": "Clients", "nav.projects": "Projects", "nav.myTasks": "My Tasks",
    "nav.planner": "Marketing Planner", "nav.calendar": "Social Media Calendar", "nav.approvals": "Content Approval",
    "nav.urgent": "Urgent Request Center", "nav.reports": "Reports", "nav.team": "Team & Workload", "nav.notifications": "Notifications",
    "nav.settings": "Settings", "nav.audit": "Audit Log", "nav.platform": "Platform Admin", "nav.home": "Home",
    "nav.newRequest": "New Request", "nav.myRequests": "My Requests", "nav.publishCalendar": "Publishing Calendar", "nav.myTeam": "My Team",
    "ws.agency": "Agency Workspace", "ws.client": "Client Portal", "ws.switch": "Switch workspace", "ws.choose": "Choose a workspace",
    "ws.signedInAs": "is signed in.", "ws.noAccessTitle": "You don't have access to a workspace yet",
    "ws.noAccess": "This platform is invitation-only. Ask your agency admin to send an invitation to this email address.",
    "search.placeholder": "Search tasks, requests, content…", "search.none": "No results.", "notif.title": "Notifications", "notif.none": "No notifications.",
    "notif.markAll": "Mark all as read", "notif.unread": "Unread", "common.loading": "Loading…", "common.newRequest": "New request",
    "dash.title": "Dashboard", "dash.subtitle": "Assigned work, overdue tasks, urgent queue, pending approvals and upcoming campaigns.",
    "dash.delayed": "Overdue tasks", "dash.urgent": "Urgent queue", "dash.pending": "Pending approvals", "dash.open": "Open tasks",
    "dash.myTasks": "Assigned to me", "dash.noMyTasks": "No open tasks assigned to you.", "dash.urgentQueue": "Urgent request queue",
    "dash.noUrgent": "No urgent requests.", "dash.teamLoad": "Team workload", "dash.noLoad": "No assigned open tasks.", "dash.noDelayed": "No overdue tasks.",
    "dash.upcomingApprovals": "Pending approvals", "dash.noApprovals": "No pending approvals.", "dash.campaigns": "Upcoming campaigns",
    "dash.noCampaigns": "No upcoming campaigns.", "dash.welcome": "Welcome",
    "lang.toggle": "TR",
    ...CUSTOMER_DICT.en,
  },
};

const LangCtx = createContext({ lang: "tr", t: (k) => k, setLang: () => {} });
export const useLang = () => useContext(LangCtx);

export function LangProvider({ children }) {
  const [lang, setLangState] = useState(localStorage.getItem("bl_lang") || "tr");
  const setLang = (l) => { localStorage.setItem("bl_lang", l); document.documentElement.lang = l; setLangState(l); };
  const t = (k) => DICT[lang]?.[k] ?? DICT.tr[k] ?? k;
  return <LangCtx.Provider value={{ lang, setLang, t }}>{children}</LangCtx.Provider>;
}
