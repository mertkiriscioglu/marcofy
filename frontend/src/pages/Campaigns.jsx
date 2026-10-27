import { useState } from "react";
import { Plus, Sparkles } from "lucide-react";
import Planner from "../components/Planner";
import PlanImport from "../components/PlanImport";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Checkbox } from "../components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../components/ui/sheet";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useClients } from "../lib/options";
import { PageHeader, Field, StatusBadge, VisibilityBadge, Panel, Empty } from "../components/common";
import { ContentForm, ContentDrawer } from "./ContentCalendar";
import { CHANNELS, CAMPAIGN_STATUS, CAMPAIGN_TRANS, fmtDate, fmtDateTime } from "../lib/labels";

function CampaignForm({ open, onOpenChange, onDone }) {
  const api = useApi();
  const clients = useClients();
  const [f, setF] = useState({ client_id: "", name: "", objective: "", period_start: "", period_end: "", channels: [], budget: "", visibility: "client" });
  const save = async () => {
    try {
      await api.post("/campaigns", { ...f, budget: f.budget ? Number(f.budget) : null });
      toast.success("Kampanya oluşturuldu");
      onOpenChange(false);
      onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader><DialogTitle>Yeni kampanya</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <Field label="Müşteri">
            <Select value={f.client_id} onValueChange={(v) => setF({ ...f, client_id: v })}>
              <SelectTrigger data-testid="campaign-client-select"><SelectValue placeholder="Müşteri seçin" /></SelectTrigger>
              <SelectContent>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Kampanya adı"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="campaign-name-input" /></Field>
          <Field label="Hedef"><Textarea value={f.objective} onChange={(e) => setF({ ...f, objective: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Başlangıç"><Input type="date" value={f.period_start} onChange={(e) => setF({ ...f, period_start: e.target.value })} data-testid="campaign-start-input" /></Field>
            <Field label="Bitiş"><Input type="date" value={f.period_end} onChange={(e) => setF({ ...f, period_end: e.target.value })} data-testid="campaign-end-input" /></Field>
          </div>
          <Field label="Kanallar">
            <div className="flex flex-wrap gap-3">{Object.entries(CHANNELS).map(([k, v]) => (
              <label key={k} className="flex items-center gap-1.5 text-sm"><Checkbox checked={f.channels.includes(k)} onCheckedChange={() => setF({ ...f, channels: f.channels.includes(k) ? f.channels.filter((x) => x !== k) : [...f.channels, k] })} />{v}</label>
            ))}</div>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Bütçe (yalnızca ajans)"><Input type="number" value={f.budget} onChange={(e) => setF({ ...f, budget: e.target.value })} data-testid="campaign-budget-input" /></Field>
            <Field label="Görünürlük">
              <Select value={f.visibility} onValueChange={(v) => setF({ ...f, visibility: v })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="client">Müşteriye açık</SelectItem><SelectItem value="internal">Yalnızca ajans</SelectItem></SelectContent>
              </Select>
            </Field>
          </div>
        </div>
        <DialogFooter><Button onClick={save} disabled={!f.client_id || !f.name || !f.period_start || !f.period_end} data-testid="campaign-create-submit">Oluştur</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function CampaignDetail({ id, onChanged }) {
  const api = useApi();
  const { can } = useWorkspace();
  const { data: c, reload } = useLoad(async () => (await api.get(`/campaigns/${id}`)).data, [id]);
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(null);
  const move = async (status) => {
    try { await api.patch(`/campaigns/${id}`, { status }); toast.success("Durum güncellendi"); reload(); onChanged(); } catch (e) { toast.error(errMsg(e)); }
  };
  if (!c) return null;
  return (
    <div className="space-y-5 mt-4">
      <div className="flex flex-wrap gap-2"><StatusBadge status={c.status} testid="campaign-status" /><VisibilityBadge v={c.visibility} /><span className="font-mono text-xs px-2 py-0.5 rounded bg-secondary">Plan v{c.plan_version}</span></div>
      <p className="text-sm text-muted-foreground">{fmtDate(c.period_start)} → {fmtDate(c.period_end)} · {(c.channels || []).map((x) => CHANNELS[x]).join(", ")}</p>
      {c.objective && <p className="text-sm">{c.objective}</p>}
      {c.budget != null && <p className="text-sm">Bütçe: <span className="font-mono">{c.budget.toLocaleString("tr-TR")}</span></p>}
      {can("campaign:manage") && CAMPAIGN_TRANS[c.status].length > 0 && (
        <div className="flex flex-wrap gap-2">{CAMPAIGN_TRANS[c.status].map((s) => <Button key={s} size="sm" variant="outline" onClick={() => move(s)} data-testid={`campaign-move-${s}`}>→ {CAMPAIGN_STATUS[s]}</Button>)}</div>
      )}
      <Panel title="İçerik kartları" action={can("content:manage") && <Button size="sm" onClick={() => setOpen(true)} data-testid="campaign-add-content-btn"><Plus className="w-4 h-4 mr-1" />Kart</Button>}>
        {!c.content.length && <p className="text-xs text-muted-foreground">Henüz kart yok.</p>}
        {c.content.map((x) => (
          <button key={x.id} onClick={() => setSel(x.id)} className="flex justify-between w-full py-2 border-b last:border-0 text-sm hover:text-primary">
            <span className="truncate">{x.title} · <span className="text-muted-foreground">{CHANNELS[x.channel]} · {fmtDate(x.publish_at)}</span></span><StatusBadge status={x.status} />
          </button>
        ))}
      </Panel>
      {c.versions && (
        <Panel title="Plan versiyonları" testid="plan-versions">
          {c.versions.map((v) => (
            <div key={v.id} className="flex justify-between py-1.5 border-b last:border-0 text-xs">
              <span className="font-mono">v{v.version_no} · {v.snapshot.name} · {CAMPAIGN_STATUS[v.snapshot.status]}</span><span className="text-muted-foreground">{fmtDateTime(v.created_at)}</span>
            </div>
          ))}
        </Panel>
      )}
      <ContentForm open={open} onOpenChange={setOpen} onDone={reload} campaignId={id} clientId={c.client_id} />
      <ContentDrawer id={sel} onClose={() => setSel(null)} onChanged={reload} />
    </div>
  );
}

export default function Campaigns() {
  const api = useApi();
  const { can } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(null);
  const [selContent, setSelContent] = useState(null);
  const [importOpen, setImportOpen] = useState(false);
  const [tab, setTab] = useState("planner");
  const [key, setKey] = useState(0);
  const { data, reload } = useLoad(async () => (await api.get("/campaigns")).data, [key]);
  const refresh = () => { reload(); setKey((k) => k + 1); };
  return (
    <div>
      <PageHeader title="Pazarlama Planlayıcı" subtitle="Yıllık, çeyreklik, aylık ve haftalık plan: kampanya → içerik kartları. Her değişiklik yeni plan versiyonu olarak saklanır.">
        {can("content:manage") && can("ai:use") && <Button variant="outline" onClick={() => setImportOpen(true)} data-testid="plan-import-btn"><Sparkles className="w-4 h-4 mr-2" />Plan içe aktar (AI)</Button>}
        {can("campaign:manage") && <Button onClick={() => setOpen(true)} data-testid="new-campaign-btn"><Plus className="w-4 h-4 mr-2" />Yeni kampanya</Button>}
      </PageHeader>
      <div className="flex gap-1 mb-4">
        <Button size="sm" variant={tab === "planner" ? "secondary" : "ghost"} onClick={() => setTab("planner")} data-testid="campaigns-tab-planner">Planlayıcı</Button>
        <Button size="sm" variant={tab === "list" ? "secondary" : "ghost"} onClick={() => setTab("list")} data-testid="campaigns-tab-list">Kampanya listesi</Button>
      </div>
      {tab === "planner" && <Planner key={key} onOpenCampaign={setSel} onOpenContent={setSelContent} />}
      {tab === "list" && data && !data.length && <Empty>Henüz kampanya yok.</Empty>}
      <div className={`space-y-3 ${tab === "list" ? "" : "hidden"}`}>
        {(data || []).map((c) => (
          <button key={c.id} onClick={() => setSel(c.id)} className="w-full text-left bg-card border rounded-xl p-5 hover:border-primary transition-colors flex flex-col sm:flex-row sm:items-center gap-3" data-testid={`campaign-row-${c.id}`}>
            <div className="flex-1 min-w-0">
              <p className="text-xs text-muted-foreground">{c.client_name}</p>
              <p className="font-semibold">{c.name}</p>
              <p className="text-xs text-muted-foreground mt-1">{fmtDate(c.period_start)} → {fmtDate(c.period_end)} · {c.content_count} içerik</p>
            </div>
            <div className="flex gap-2"><StatusBadge status={c.status} /><VisibilityBadge v={c.visibility} /></div>
          </button>
        ))}
      </div>
      <CampaignForm open={open} onOpenChange={setOpen} onDone={refresh} />
      <PlanImport open={importOpen} onOpenChange={setImportOpen} onDone={refresh} />
      <ContentDrawer id={selContent} onClose={() => setSelContent(null)} onChanged={refresh} />
      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)}>
        <SheetContent className="w-full sm:max-w-xl overflow-y-auto">
          <SheetHeader><SheetTitle>{data?.find((c) => c.id === sel)?.name}</SheetTitle></SheetHeader>
          {sel && <CampaignDetail id={sel} onChanged={reload} />}
        </SheetContent>
      </Sheet>
    </div>
  );
}
