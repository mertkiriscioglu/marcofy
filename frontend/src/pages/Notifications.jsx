import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { useApi, useLoad } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { PageHeader, Empty } from "../components/common";
import { fmtDateTime } from "../lib/labels";

export default function NotificationsPage() {
  const api = useApi();
  const { t } = useLang();
  const navigate = useNavigate();
  const { data, reload } = useLoad(async () => (await api.get("/notifications")).data, []);
  const markAll = async () => {
    await api.post("/notifications/read");
    toast.success(t("notif.markAll"));
    reload();
  };
  return (
    <div className="max-w-3xl">
      <PageHeader title={t("notif.title")} subtitle="Uygulama içi bildirimler. E-posta altyapısı hazır; otomatik e-posta gönderimi şu an kapalı.">
        <Button variant="outline" onClick={markAll} disabled={!data?.unread} data-testid="notifications-mark-all-btn">{t("notif.markAll")}</Button>
      </PageHeader>
      {data && !data.items.length && <Empty>{t("notif.none")}</Empty>}
      <div className="bg-card border rounded-xl divide-y">
        {(data?.items || []).map((n) => (
          <button key={n.id} onClick={() => navigate(n.link)} className="w-full text-left px-5 py-4 hover:bg-secondary/60 transition-colors flex gap-3" data-testid={`notification-${n.id}`}>
            <span className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${n.read ? "bg-transparent" : "bg-primary"}`} />
            <span className="min-w-0">
              <span className={`block text-sm ${n.read ? "" : "font-semibold"}`}>{n.title}</span>
              {n.body && <span className="block text-xs text-muted-foreground">{n.body}</span>}
              <span className="block text-[11px] text-muted-foreground mt-1">{fmtDateTime(n.created_at)}{!n.read && ` · ${t("notif.unread")}`}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
