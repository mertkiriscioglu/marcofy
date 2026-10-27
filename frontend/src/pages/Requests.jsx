import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus, Flame } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../components/ui/sheet";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useStaff, useProjects } from "../lib/options";
import { PageHeader, Empty, Field, StatusBadge, SlaBadge, PriorityBadge, Tone, FileList, Comments, Panel } from "../components/common";
import { REQ_TYPES, CHANNELS, PRIORITIES, PAUSE_REASONS, fmtDateTime, fmtDate } from "../lib/labels";

function TriagePanel({ r, onDone }) {
  const api = useApi();
  const staff = useStaff();
  const projects = useProjects(r.client_id);
  const [prio, setPrio] = useState(r.urgency === "urgent" ? "P1" : "P3");
  const [msg, setMsg] = useState("");
  const [task, setTask] = useState({ title: r.title, project_id: r.project_id || "", assignee_id: r.assignee_id || "" });
  const [pause, setPause] = useState("awaiting_client_assets");
  const run = async (fn, ok) => {
    try { await fn(); toast.success(ok); onDone(); } catch (e) { toast.error(errMsg(e)); }
  };
  const canTriage = ["submitted", "triaged", "clarification_needed"].includes(r.status);
  const working = ["accepted", "linked_to_task", "triaged"].includes(r.status);
  return (
    <div className="space-y-4">
      {canTriage && (
        <Panel title="Sınıflandırma (triage)" testid="triage-panel">
          <p className="text-xs text-muted-foreground mb-3">Acil seçimi tek başına kritik statü vermez; P1 onaylandığında kural tabanlı otomatik atama ve SLA teslim sayacı başlar.</p>
          <div className="flex flex-wrap gap-2 items-end">
            <Field label="Öncelik">
              <Select value={prio} onValueChange={setPrio}>
                <SelectTrigger className="w-40" data-testid="triage-priority-select"><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(PRIORITIES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Button onClick={() => run(() => api.post(`/requests/${r.id}/triage`, { action: "accept", priority: prio }), "Talep kabul edildi")} data-testid="triage-accept-btn">Kabul et</Button>
            <Button variant="destructive" onClick={() => run(() => api.post(`/requests/${r.id}/triage`, { action: "decline" }), "Talep reddedildi")} data-testid="triage-decline-btn">Reddet</Button>
          </div>
          <div className="flex gap-2 mt-3">
            <Input placeholder="Müşteriden istenecek bilgi…" value={msg} onChange={(e) => setMsg(e.target.value)} data-testid="triage-clarify-input" />
            <Button variant="outline" disabled={!msg} onClick={() => run(() => api.post(`/requests/${r.id}/triage`, { action: "clarify", message_to_client: msg }), "Ek bilgi istendi")} data-testid="triage-clarify-btn">Ek bilgi iste</Button>
          </div>
        </Panel>
      )}
      {working && (
        <Panel title="Görev oluştur & ata" testid="request-task-panel">
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Görev başlığı"><Input value={task.title} onChange={(e) => setTask({ ...task, title: e.target.value })} data-testid="req-task-title" /></Field>
            <Field label="Proje">
              <Select value={task.project_id} onValueChange={(v) => setTask({ ...task, project_id: v })}>
                <SelectTrigger data-testid="req-task-project"><SelectValue placeholder="Proje seçin" /></SelectTrigger>
                <SelectContent>{projects.map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Atanan">
              <Select value={task.assignee_id || "none"} onValueChange={(v) => setTask({ ...task, assignee_id: v === "none" ? "" : v })}>
                <SelectTrigger data-testid="req-task-assignee"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="none">Talep sorumlusu</SelectItem>{staff.map((s) => <SelectItem key={s.user_id} value={s.user_id}>{s.name}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          </div>
          <div className="flex flex-wrap gap-2 mt-3">
            <Button disabled={!task.project_id || !task.title} onClick={() => run(() => api.post(`/requests/${r.id}/tasks`, { ...task, assignee_id: task.assignee_id || null }, { headers: { "Idempotency-Key": `${r.id}:${task.title}:${task.project_id}` } }), "Görev oluşturuldu")} data-testid="req-task-create-btn">Görev oluştur</Button>
            <Button variant="outline" onClick={() => run(() => api.post(`/requests/${r.id}/resolve`), "Talep çözüldü olarak işaretlendi")} data-testid="request-resolve-btn">Çözüldü</Button>
          </div>
          <div className="flex flex-wrap gap-2 mt-4 items-end">
            {r.sla_view && !r.sla_view.paused && (
              <>
                <Select value={pause} onValueChange={setPause}>
                  <SelectTrigger className="w-64" data-testid="sla-pause-reason"><SelectValue /></SelectTrigger>
                  <SelectContent>{Object.entries(PAUSE_REASONS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                </Select>
                <Button variant="ghost" onClick={() => run(() => api.post(`/requests/${r.id}/pause`, { reason: pause }), "SLA bekletildi")} data-testid="sla-pause-btn">SLA'yı beklet</Button>
              </>
            )}
            {r.sla_view?.paused && <Button variant="ghost" onClick={() => run(() => api.post(`/requests/${r.id}/resume`), "SLA devam ediyor")} data-testid="sla-resume-btn">SLA'yı sürdür</Button>}
          </div>
        </Panel>
      )}
    </div>
  );
}

function ClientActions({ r, onDone }) {
  const api = useApi();
  const [msg, setMsg] = useState("");
  const run = async (fn, ok) => { try { await fn(); toast.success(ok); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-3">
      {r.status === "draft" && <Button onClick={() => run(() => api.post(`/requests/${r.id}/submit`), "Talep gönderildi")} data-testid="request-submit-draft-btn">Taslağı gönder</Button>}
      {r.status === "clarification_needed" && (
        <Panel title="Ajans ek bilgi istiyor" testid="clarify-reply-panel">
          <Textarea value={msg} onChange={(e) => setMsg(e.target.value)} placeholder="Yanıtınız…" data-testid="clarify-reply-input" />
          <Button className="mt-2" disabled={!msg.trim()} onClick={() => run(() => api.post(`/requests/${r.id}/reply`, { message: msg }), "Yanıt gönderildi")} data-testid="clarify-reply-btn">Yanıtla</Button>
        </Panel>
      )}
      {["resolved", "declined"].includes(r.status) && <Button variant="outline" onClick={() => run(() => api.post(`/requests/${r.id}/close`), "Talep kapatıldı")} data-testid="request-close-btn">Talebi kapat</Button>}
    </div>
  );
}

function RequestDrawer({ id, onClose, onChanged }) {
  const api = useApi();
  const { ctx } = useWorkspace();
  const { data: r, reload } = useLoad(async () => (id ? (await api.get(`/requests/${id}`)).data : null), [id]);
  const done = () => { reload(); onChanged(); };
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full sm:max-w-2xl overflow-y-auto" data-testid="request-drawer">
        {r && (
          <div className="space-y-6">
            <SheetHeader>
              <p className="text-xs text-muted-foreground"><span className="font-mono text-primary">{r.number}</span> · {r.client_name} · {r.creator_name}</p>
              <SheetTitle className="text-2xl">{r.title}</SheetTitle>
            </SheetHeader>
            <div className="flex flex-wrap gap-2">
              <StatusBadge status={r.status} testid="request-status-badge" />
              {r.urgency === "urgent" && <Tone tone="red"><Flame className="w-3 h-3 mr-1" />Acil</Tone>}
              <PriorityBadge p={r.priority} />
              <SlaBadge sla={r.sla_view} kind="response" testid="request-sla-response" />
              <SlaBadge sla={r.sla_view} kind="resolution" testid="request-sla-resolution" />
              {r.sla_view?.paused && <Tone>{PAUSE_REASONS[r.sla_view.pause_reason]}</Tone>}
            </div>
            <dl className="grid sm:grid-cols-2 gap-4 text-sm bg-card border rounded-xl p-5">
              {[["İş türü", REQ_TYPES[r.type]], ["Kanallar", (r.channels || []).map((c) => CHANNELS[c] || c).join(", ")], ["Boyut / format", r.format],
                ["İstenen teslim", fmtDateTime(r.requested_due_at)], ["Amaç", r.purpose], ["Hedef kitle", r.audience],
                ["Marka materyalleri", r.brand_materials], ["Teslim beklentisi", r.delivery_expectation], ["Etki", r.impact],
                ["SLA teslim", r.sla_view?.resolution ? fmtDateTime(r.sla_view.resolution.due_at) : "—"], ["Sorumlu", r.assignee_name]].map(([k, v]) =>
                v ? <div key={k}><dt className="text-xs text-muted-foreground">{k}</dt><dd className="whitespace-pre-wrap">{v}</dd></div> : null)}
            </dl>
            {ctx.side === "agency" ? <TriagePanel r={r} onDone={done} /> : <ClientActions r={r} onDone={done} />}
            {r.tasks?.length > 0 && (
              <Panel title="Bağlı görevler">
                {r.tasks.map((t) => (
                  <div key={t.id} className="flex justify-between items-center py-2 border-b last:border-0 text-sm">
                    {ctx.side === "agency" ? <Link to={`/a/tasks?task=${t.id}`} className="hover:text-primary">{t.number} · {t.title}</Link> : <span>{t.title}</span>}
                    <StatusBadge status={t.status} />
                  </div>
                ))}
              </Panel>
            )}
            <Panel title="Dosyalar"><FileList entityType="request" entityId={r.id} /></Panel>
            <Panel title="Yorumlar"><Comments entityType="request" entityId={r.id} /></Panel>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

export default function Requests() {
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState("open");
  const { data, reload } = useLoad(async () => {
    const p = tab === "open" ? { open_only: true } : tab === "urgent" ? { urgency: "urgent", open_only: true } : {};
    return (await api.get("/requests", { params: p })).data;
  }, [tab]);
  const client = ctx.side === "client";
  return (
    <div>
      <PageHeader title={client ? "Taleplerim" : "Talepler & SLA"} subtitle={client ? "Gönderdiğiniz brifler ve durumları." : "Acil/normal ayrımı, SLA sayaçları, sınıflandırma ve atama."}>
        {can("request:create") && <Button asChild data-testid="new-request-btn"><Link to={client ? "/c/requests/new" : "/a/requests/new"}><Plus className="w-4 h-4 mr-2" />Yeni talep</Link></Button>}
      </PageHeader>
      <Tabs value={tab} onValueChange={setTab} className="mb-6">
        <TabsList>
          <TabsTrigger value="open" data-testid="requests-tab-open">Açık</TabsTrigger>
          <TabsTrigger value="urgent" data-testid="requests-tab-urgent">Acil kuyruk</TabsTrigger>
          <TabsTrigger value="all" data-testid="requests-tab-all">Tümü</TabsTrigger>
        </TabsList>
      </Tabs>
      {data && !data.length && <Empty>Talep yok.</Empty>}
      <div className="space-y-3">
        {(data || []).map((r) => (
          <button key={r.id} onClick={() => setParams({ id: r.id })} data-testid={`request-row-${r.id}`}
            className={`w-full text-left bg-card border rounded-xl p-4 sm:p-5 hover:border-primary/60 transition-colors flex flex-col sm:flex-row sm:items-center gap-3 ${r.urgency === "urgent" ? "border-l-4 border-l-red-500" : ""}`}>
            <div className="flex-1 min-w-0">
              <p className="text-xs text-muted-foreground"><span className="font-mono text-primary">{r.number}</span> · {r.client_name} · {REQ_TYPES[r.type]}</p>
              <p className="font-medium truncate mt-0.5">{r.title}</p>
              <p className="text-xs text-muted-foreground mt-1">İstenen: {fmtDate(r.requested_due_at)}</p>
            </div>
            <div className="flex flex-wrap gap-2 shrink-0">
              {r.urgency === "urgent" && <Tone tone="red">Acil</Tone>}
              <PriorityBadge p={r.priority} /><StatusBadge status={r.status} /><SlaBadge sla={r.sla_view} />
            </div>
          </button>
        ))}
      </div>
      <RequestDrawer id={params.get("id")} onClose={() => setParams({})} onChanged={reload} />
    </div>
  );
}
