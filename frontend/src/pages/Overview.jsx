import { Link } from "react-router-dom";
import { AlertTriangle, Flame, FileCheck, Users, PlusCircle } from "lucide-react";
import { Button } from "../components/ui/button";
import { useApi, useLoad, useWorkspace } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { PageHeader, Panel, StatusBadge, SlaBadge, PriorityBadge, Empty } from "../components/common";
import { fmtDate, fmtDateTime, CHANNELS } from "../lib/labels";

const Kpi = ({ icon: Icon, label, value, tone, testid }) => (
  <div className="bg-card border rounded-xl p-5 relative overflow-hidden fade-up" data-testid={testid}>
    <div className={`absolute left-0 top-0 bottom-0 w-1 ${tone}`} />
    <div className="flex items-center justify-between">
      <p className="text-xs uppercase tracking-wider text-muted-foreground">{label}</p>
      <Icon className="w-4 h-4 text-muted-foreground" />
    </div>
    <p className="font-heading text-4xl font-bold mt-3">{value ?? "—"}</p>
  </div>
);

const Row = ({ to, children, testid }) => (
  <Link to={to} className="flex items-center justify-between gap-3 py-2.5 border-b last:border-0 hover:bg-secondary/30 -mx-2 px-2 rounded transition-colors" data-testid={testid}>{children}</Link>
);

function AgencyOverview({ d }) {
  const { t } = useLang();
  const max = Math.max(1, ...(d.team_load || []).map((x) => x.open));
  return (
    <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Kpi icon={AlertTriangle} label={t("dash.delayed")} value={d.delayed_count} tone="bg-amber-500" testid="kpi-delayed" />
        <Kpi icon={Flame} label={t("dash.urgent")} value={d.urgent_queue?.length} tone="bg-red-500" testid="kpi-urgent" />
        <Kpi icon={FileCheck} label={t("dash.pending")} value={d.pending_approvals_count} tone="bg-sky-500" testid="kpi-approvals" />
        <Kpi icon={Users} label={t("dash.open")} value={d.open_tasks} tone="bg-primary" testid="kpi-open-tasks" />
      </div>
      <div className="grid lg:grid-cols-3 gap-6">
        <Panel title={t("dash.myTasks")} className="lg:col-span-2" testid="my-tasks">
          {!d.my_tasks?.length && <Empty>{t("dash.noMyTasks")}</Empty>}
          {d.my_tasks?.map((x) => (
            <Row key={x.id} to={`/a/tasks?task=${x.id}`}>
              <span className="text-sm truncate"><span className="font-mono text-xs text-primary mr-2">{x.number}</span>{x.title}</span>
              <span className="flex gap-2 shrink-0"><StatusBadge status={x.status} /><span className="text-xs text-muted-foreground">{fmtDate(x.due_at)}</span></span>
            </Row>
          ))}
        </Panel>
        <Panel title={t("dash.campaigns")} testid="upcoming-campaigns">
          {!d.upcoming_campaigns?.length && <Empty>{t("dash.noCampaigns")}</Empty>}
          {d.upcoming_campaigns?.map((c) => (
            <Row key={c.id} to="/a/campaigns">
              <span className="text-sm truncate">{c.name}</span>
              <span className="text-xs text-muted-foreground shrink-0">{fmtDate(c.period_start)}</span>
            </Row>
          ))}
        </Panel>
        <Panel title={t("dash.urgentQueue")} className="lg:col-span-2" testid="urgent-queue">
          {!d.urgent_queue?.length && <Empty>{t("dash.noUrgent")}</Empty>}
          {d.urgent_queue?.map((r) => (
            <Row key={r.id} to={`/a/requests?id=${r.id}`} testid={`urgent-${r.id}`}>
              <div className="min-w-0">
                <p className="text-sm truncate"><span className="font-mono text-xs text-primary mr-2">{r.number}</span>{r.title}</p>
                <p className="text-xs text-muted-foreground">{fmtDateTime(r.submitted_at)}</p>
              </div>
              <div className="flex gap-2 shrink-0"><PriorityBadge p={r.priority} /><SlaBadge sla={r.sla_view} /></div>
            </Row>
          ))}
        </Panel>
        <Panel title={t("dash.teamLoad")} testid="team-load">
          {!d.team_load?.length && <Empty>{t("dash.noLoad")}</Empty>}
          <div className="space-y-3">
            {d.team_load?.map((m) => (
              <div key={m.user_id}>
                <div className="flex justify-between text-sm mb-1"><span className="truncate">{m.name}</span><span className="font-mono">{m.open}</span></div>
                <div className="h-1.5 rounded bg-secondary"><div className="h-full rounded bg-primary" style={{ width: `${(m.open / max) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        </Panel>
        <Panel title={t("dash.delayed")} testid="delayed-tasks">
          {!d.delayed_tasks?.length && <Empty>{t("dash.noDelayed")}</Empty>}
          {d.delayed_tasks?.map((x) => (
            <Row key={x.id} to={`/a/tasks?task=${x.id}`}>
              <span className="text-sm truncate">{x.title}</span>
              <span className="text-xs text-red-600 shrink-0">{fmtDate(x.due_at)}</span>
            </Row>
          ))}
        </Panel>
        <Panel title={t("dash.upcomingApprovals")} className="lg:col-span-2" testid="pending-approvals">
          {!d.pending_approvals?.length && <Empty>{t("dash.noApprovals")}</Empty>}
          {d.pending_approvals?.map((a) => (
            <Row key={a.id} to={`/a/approvals/${a.id}`}>
              <span className="text-sm truncate">{a.content_title} <span className="font-mono text-xs text-muted-foreground">v{a.version_no}</span></span>
              <span className="text-xs text-muted-foreground shrink-0">{a.client_name} · {fmtDateTime(a.requested_at)}</span>
            </Row>
          ))}
        </Panel>
      </div>
    </>
  );
}

function ClientHome({ d }) {
  return (
    <div className="grid lg:grid-cols-3 gap-6">
      <Panel title="Onayınızı bekleyenler" className="lg:col-span-2" testid="client-pending-approvals">
        {!d.pending_approvals?.length && <Empty>Bekleyen onay yok.</Empty>}
        {d.pending_approvals?.map((a) => (
          <Row key={a.id} to={`/c/approvals/${a.id}`}>
            <span className="text-sm truncate">{a.content_title} <span className="font-mono text-xs text-muted-foreground">v{a.version_no}</span></span>
            <span className="text-xs text-amber-400 shrink-0">İncele →</span>
          </Row>
        ))}
      </Panel>
      <Panel title="Taleplerim" testid="client-my-requests">
        {!d.my_requests?.length && <Empty>Henüz talep yok.</Empty>}
        {d.my_requests?.map((r) => (
          <Row key={r.id} to={`/c/requests?id=${r.id}`}>
            <span className="text-sm truncate"><span className="font-mono text-xs text-primary mr-1">{r.number}</span>{r.title}</span>
            <StatusBadge status={r.status} />
          </Row>
        ))}
      </Panel>
      <Panel title="Planlanan işler" testid="client-planned-tasks">
        {!d.planned_tasks?.length && <Empty>Planlanan iş yok.</Empty>}
        {d.planned_tasks?.map((t) => (
          <div key={t.id} className="flex items-center justify-between py-2 border-b last:border-0 text-sm">
            <span className="truncate">{t.title}</span><StatusBadge status={t.status} />
          </div>
        ))}
      </Panel>
      <Panel title="Yaklaşan yayınlar" testid="client-upcoming">
        {!d.upcoming_content?.length && <Empty>Yaklaşan yayın yok.</Empty>}
        {d.upcoming_content?.map((c) => (
          <div key={c.id} className="flex items-center justify-between py-2 border-b last:border-0 text-sm">
            <span className="truncate">{c.title} <span className="text-xs text-muted-foreground">· {CHANNELS[c.channel] || c.channel}</span></span>
            <span className="text-xs text-muted-foreground">{fmtDate(c.publish_at)}</span>
          </div>
        ))}
      </Panel>
      <Panel title="Teslim edilenler" testid="client-delivered">
        {!d.delivered?.length && <Empty>Henüz teslim yok.</Empty>}
        {d.delivered?.map((c) => (
          <div key={c.id} className="flex items-center justify-between py-2 border-b last:border-0 text-sm">
            <span className="truncate">{c.title}</span><StatusBadge status="approved" />
          </div>
        ))}
      </Panel>
    </div>
  );
}

export default function Overview() {
  const api = useApi();
  const { ctx, active, can } = useWorkspace();
  const { t } = useLang();
  const { data } = useLoad(async () => (await api.get("/overview")).data, [ctx?.membership_id]);
  const client = ctx?.side === "client";
  return (
    <div>
      <PageHeader title={client ? `${t("dash.welcome")}${ctx?.name ? ", " + ctx.name.split(" ")[0] : ""}` : t("dash.title")}
        subtitle={client ? `${active?.client_name} için planlanan işler, onaylar ve teslimler.` : t("dash.subtitle")}>
        {can("request:create") && (
          <Button asChild data-testid="overview-new-request-btn"><Link to={client ? "/c/requests/new" : "/a/requests/new"}><PlusCircle className="w-4 h-4 mr-2" />{t("common.newRequest")}</Link></Button>
        )}
      </PageHeader>
      {!data ? <p className="text-sm text-muted-foreground">Yükleniyor…</p> : client ? <ClientHome d={data} /> : <AgencyOverview d={data} />}
    </div>
  );
}
