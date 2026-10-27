import { useState } from "react";
import { Link } from "react-router-dom";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { useApi, useLoad, useWorkspace } from "../lib/workspace";
import { PageHeader, Empty, StatusBadge } from "../components/common";
import { CHANNELS, fmtDateTime, fmtDate } from "../lib/labels";

export default function Approvals() {
  const api = useApi();
  const { ctx } = useWorkspace();
  const [tab, setTab] = useState("pending");
  const { data } = useLoad(async () => (await api.get("/approvals", { params: { status: tab } })).data, [tab]);
  const base = ctx.side === "client" ? "/c" : "/a";
  return (
    <div>
      <PageHeader title="Onaylar" subtitle="Versiyonlu onay döngüleri: her revizyon yeni versiyon ve yeni döngü oluşturur, geçmiş korunur." />
      <Tabs value={tab} onValueChange={setTab} className="mb-6">
        <TabsList>
          {[["pending", "Bekleyen"], ["approved", "Onaylanan"], ["revision_requested", "Revizyon"], ["rejected", "Reddedilen"], ["all", "Tümü"]].map(([k, v]) => (
            <TabsTrigger key={k} value={k} data-testid={`approvals-tab-${k}`}>{v}</TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {data && !data.length && <Empty>Kayıt yok.</Empty>}
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data || []).map((a) => (
          <Link key={a.id} to={`${base}/approvals/${a.id}`} className="bg-card border rounded-xl p-5 hover:border-primary transition-colors fade-up" data-testid={`approval-card-${a.id}`}>
            <div className="flex justify-between items-start gap-2">
              <p className="text-xs text-muted-foreground">{a.client_name} · {CHANNELS[a.channel] || a.channel}</p>
              <span className="font-mono text-xs px-2 py-0.5 rounded bg-secondary">v{a.version_no}</span>
            </div>
            <h3 className="font-semibold mt-2">{a.content_title}</h3>
            <div className="flex flex-wrap gap-2 mt-3"><StatusBadge status={a.status} />{!a.is_latest && <StatusBadge status="archived" />}</div>
            <p className="text-xs text-muted-foreground mt-3">Talep: {fmtDateTime(a.requested_at)}{a.publish_at && ` · Yayın: ${fmtDate(a.publish_at)}`}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
