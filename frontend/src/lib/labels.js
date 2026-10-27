export const ROLE_LABELS = {
  agency_admin: "Ajans Yöneticisi",
  account_manager: "Müşteri Temsilcisi",
  specialist: "Uzman / Tasarımcı",
  freelancer: "Serbest Çalışan",
  client_admin: "Müşteri Yöneticisi",
  client_approver: "Müşteri Onaylayıcı",
  client_contributor: "Müşteri Katkıda Bulunan",
};
export const AGENCY_ROLES = ["agency_admin", "account_manager", "specialist", "freelancer"];
export const CLIENT_ROLES = ["client_admin", "client_approver", "client_contributor"];

export const TASK_STATUS = {
  backlog: "Bekleyen",
  planned: "Planlandı",
  in_progress: "Devam Ediyor",
  internal_review: "İç İnceleme",
  client_review: "Müşteri İncelemesi",
  completed: "Tamamlandı",
  blocked: "Engellendi",
  cancelled: "İptal",
};
export const KANBAN_COLS = ["backlog", "planned", "in_progress", "internal_review", "client_review", "completed", "blocked"];
export const TRANSITIONS = {
  backlog: ["planned", "in_progress", "blocked", "cancelled"],
  planned: ["backlog", "in_progress", "blocked", "cancelled"],
  in_progress: ["planned", "internal_review", "blocked", "cancelled"],
  internal_review: ["in_progress", "client_review", "completed", "blocked"],
  client_review: ["in_progress", "completed", "blocked"],
  blocked: ["backlog", "planned", "in_progress", "cancelled"],
  completed: ["in_progress"],
  cancelled: ["backlog"],
};

export const REQ_STATUS = {
  draft: "Taslak",
  submitted: "Gönderildi",
  triaged: "Değerlendiriliyor",
  accepted: "Kabul Edildi",
  clarification_needed: "Ek Bilgi Gerekli",
  declined: "Reddedildi",
  linked_to_task: "Göreve Bağlandı",
  resolved: "Çözüldü",
  closed: "Kapatıldı",
};
export const REQ_TYPES = {
  social_post: "Sosyal medya gönderisi",
  banner: "Banner / Reklam görseli",
  video: "Video",
  print: "Basılı materyal",
  campaign: "Kampanya seti",
  web: "Web / Landing page",
  other: "Diğer",
};
export const PAUSE_REASONS = {
  awaiting_client_info: "Müşteriden bilgi bekleniyor",
  awaiting_client_assets: "Müşteriden materyal bekleniyor",
  client_requested_hold: "Müşteri beklemeye aldı",
};

export const CONTENT_STATUS = {
  draft: "Taslak",
  in_production: "Üretimde",
  internal_review: "İç İnceleme",
  internal_approved: "İç Onaylı",
  in_review: "Müşteri İncelemesi",
  revision_requested: "Değişiklik İstendi",
  approved: "Onaylandı",
  completed: "Tamamlandı",
  rejected: "Reddedildi",
  published: "Yayınlandı",
  archived: "Arşiv",
};
export const APPROVAL_STATUS = {
  pending: "Bekliyor",
  approved: "Onaylandı",
  revision_requested: "Değişiklik İstendi",
  rejected: "Reddedildi",
  cancelled: "İptal (yeni versiyon)",
  expired: "Süresi Doldu",
};
export const CAMPAIGN_STATUS = { draft: "Taslak", planned: "Planlandı", active: "Aktif", completed: "Tamamlandı", archived: "Arşiv" };
export const CAMPAIGN_TRANS = { draft: ["planned", "archived"], planned: ["draft", "active", "archived"], active: ["completed", "archived"], completed: ["archived"], archived: [] };
export const CHANNELS = { instagram: "Instagram", linkedin: "LinkedIn", x: "X", youtube: "YouTube", tiktok: "TikTok", facebook: "Facebook", web: "Web", email: "E-posta", print: "Basılı" };
export const PRIORITIES = { P1: "P1 · Kritik", P2: "P2 · Yüksek", P3: "P3 · Normal", P4: "P4 · Düşük" };
export const WEEKDAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"];

const dtf = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const df = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "short", year: "numeric" });
export const fmtDateTime = (v) => (v ? dtf.format(new Date(v)) : "—");
export const fmtDate = (v) => (v ? df.format(new Date(v)) : "—");
export const toLocalInput = (v) => {
  if (!v) return "";
  const d = new Date(v);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
export const fromLocalInput = (v) => (v ? new Date(v).toISOString() : null);

export function fmtRemaining(sec) {
  if (sec == null) return "";
  const neg = sec < 0;
  let s = Math.abs(sec);
  const d = Math.floor(s / 86400); s -= d * 86400;
  const h = Math.floor(s / 3600); s -= h * 3600;
  const m = Math.floor(s / 60);
  const txt = d ? `${d}g ${h}s` : h ? `${h}s ${m}dk` : `${m}dk`;
  return neg ? `${txt} gecikti` : `${txt} kaldı`;
}
