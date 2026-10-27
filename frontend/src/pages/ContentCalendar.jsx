import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Upload, Send } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../components/ui/sheet";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useClients } from "../lib/options";
import { PageHeader, Field, StatusBadge, VisibilityBadge, Panel, Comments } from "../components/common";
import { MonthCalendar } from "./Tasks";
import { VersionPreview } from "./ApprovalDetail";
import { CHANNELS, CONTENT_STATUS, fmtDateTime, fromLocalInput, toLocalInput } from "../lib/labels";

const DOT = { draft: "bg-slate-400", in_production: "bg-blue-400", in_review: "bg-amber-400", revision_requested: "bg-amber-600", approved: "bg-emerald-400", rejected: "bg-red-400", published: "bg-emerald-600", archived: "bg-slate-600" };

export function ContentForm({ open, onOpenChange, onDone, campaignId, clientId }) {
  const api = useApi();
  const clients = useClients();
  const [f, setF] = useState({ client_id: clientId || "", title: "", channel: "instagram", content_type: "post", publish_at: "", caption: "", visibility: "internal", campaign_id: campaignId || null });
  const { data: campaigns } = useLoad(async () => (f.client_id ? (await api.get("/campaigns", { params: { client_id: f.client_id } })).data : []), [f.client_id]);
  const save = async () => {
    try {
      await api.post("/content", { ...f, publish_at: fromLocalInput(f.publish_at), campaign_id: f.campaign_id || null });
      toast.success("İçerik kartı oluşturuldu");
      onOpenChange(false);
      onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader><DialogTitle>Yeni içerik kartı</DialogTitle></DialogHeader>
        <div className="space-y-3">
          {!clientId && (
            <Field label="Müşteri">
              <Select value={f.client_id} onValueChange={(v) => setF({ ...f, client_id: v, campaign_id: null })}>
                <SelectTrigger data-testid="content-client-select"><SelectValue placeholder="Müşteri seçin" /></SelectTrigger>
                <SelectContent>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          )}
          <Field label="Başlık"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="content-title-input" /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Platform">
              <Select value={f.channel} onValueChange={(v) => setF({ ...f, channel: v })}>
                <SelectTrigger data-testid="content-channel-select"><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(CHANNELS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Format">
              <Select value={f.content_type} onValueChange={(v) => setF({ ...f, content_type: v })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>{[["post", "Gönderi"], ["story", "Hikaye"], ["reel", "Reels / Kısa video"], ["carousel", "Karusel"], ["video", "Video"], ["banner", "Banner"]].map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          </div>
          <Field label="Yayın tarihi"><Input type="datetime-local" value={f.publish_at} onChange={(e) => setF({ ...f, publish_at: e.target.value })} data-testid="content-publish-input" /></Field>
          {!campaignId && (campaigns || []).length > 0 && (
            <Field label="Kampanya">
              <Select value={f.campaign_id || "none"} onValueChange={(v) => setF({ ...f, campaign_id: v === "none" ? null : v })}>
                <SelectTrigger data-testid="content-campaign-select"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="none">Yok</SelectItem>{campaigns.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
          )}
          <Field label="Metin / caption"><Textarea value={f.caption} onChange={(e) => setF({ ...f, caption: e.target.value })} /></Field>
          <Field label="Görünürlük">
            <Select value={f.visibility} onValueChange={(v) => setF({ ...f, visibility: v })}>
              <SelectTrigger data-testid="content-visibility-select"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="internal">Yalnızca ajans (taslak)</SelectItem><SelectItem value="client">Müşteriye açık</SelectItem></SelectContent>
            </Select>
          </Field>
        </div>
        <DialogFooter><Button onClick={save} disabled={!f.client_id || !f.title.trim()} data-testid="content-create-submit">Oluştur</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ContentDrawer({ id, onClose, onChanged }) {
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const { data: c, reload } = useLoad(async () => (id ? (await api.get(`/content/${id}`)).data : null), [id]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const done = () => { reload(); onChanged(); };
  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("note", note);
    setBusy(true);
    try { await api.post(`/content/${id}/versions`, fd); toast.success("Yeni versiyon yüklendi"); setNote(""); done(); } catch (err) { toast.error(errMsg(err)); } finally { setBusy(false); e.target.value = ""; }
  };
  const requestApproval = async () => {
    try { await api.post(`/content/${id}/request-approval`, {}); toast.success("Onay talebi müşteriye gönderildi"); done(); } catch (err) { toast.error(errMsg(err)); }
  };
  const updatePublish = async (v) => {
    try { await api.patch(`/content/${id}`, { publish_at: fromLocalInput(v) }); done(); } catch (err) { toast.error(errMsg(err)); }
  };
  const latest = c?.versions?.[0];
  const base = ctx.side === "client" ? "/c" : "/a";
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full sm:max-w-2xl overflow-y-auto" data-testid="content-drawer">
        {c && (
          <div className="space-y-5">
            <SheetHeader>
              <p className="text-xs text-muted-foreground">{c.client_name} · {CHANNELS[c.channel] || c.channel} · {c.content_type}</p>
              <SheetTitle className="text-2xl">{c.title}</SheetTitle>
            </SheetHeader>
            <div className="flex flex-wrap gap-2"><StatusBadge status={c.status} testid="content-status" />{ctx.side === "agency" && <VisibilityBadge v={c.visibility} />}</div>
            {can("content:manage") ? (
              <Field label="Yayın tarihi"><Input type="datetime-local" defaultValue={toLocalInput(c.publish_at)} onBlur={(e) => updatePublish(e.target.value)} data-testid="content-drawer-publish" /></Field>
            ) : <p className="text-sm">Yayın: {fmtDateTime(c.publish_at)}</p>}
            {c.caption && <p className="text-sm whitespace-pre-wrap">{c.caption}</p>}
            {latest && <Panel title={`Son versiyon · v${latest.version_no}`}><VersionPreview fileId={latest.file_id} mime={latest.mime_type} filename={latest.filename} /></Panel>}
            {can("content:manage") && (
              <Panel title="Versiyon & onay" testid="content-version-panel">
                <Input placeholder="Versiyon notu (opsiyonel)" value={note} onChange={(e) => setNote(e.target.value)} className="mb-2" data-testid="version-note-input" />
                <div className="flex flex-wrap gap-2">
                  <label className="inline-flex items-center gap-2 px-3 py-2 rounded-md border border-dashed cursor-pointer text-sm hover:border-primary transition-colors">
                    <Upload className="w-4 h-4" />{busy ? "Yükleniyor…" : `v${(c.latest_version || 0) + 1} yükle`}
                    <input type="file" className="hidden" onChange={upload} disabled={busy} data-testid="version-upload-input" />
                  </label>
                  {can("approval:request") && latest && !c.cycles.some((cy) => cy.artifact_version_id === latest.id && cy.status !== "cancelled") && (
                    <Button onClick={requestApproval} data-testid="request-approval-btn"><Send className="w-4 h-4 mr-2" />v{latest.version_no} için onay iste</Button>
                  )}
                </div>
              </Panel>
            )}
            <Panel title="Onay döngüleri">
              {!c.cycles.length && <p className="text-xs text-muted-foreground">Henüz onay istenmedi.</p>}
              {c.cycles.map((cy) => (
                <Link key={cy.id} to={`${base}/approvals/${cy.id}`} className="flex justify-between py-2 border-b last:border-0 text-sm hover:text-primary">
                  <span className="font-mono">v{cy.version_no} · {fmtDateTime(cy.requested_at)}</span><StatusBadge status={cy.status} />
                </Link>
              ))}
            </Panel>
            <Panel title="Yorumlar"><Comments entityType="content_item" entityId={c.id} /></Panel>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
export { ContentDrawer };

export default function ContentCalendar() {
  const api = useApi();
  const { can, ctx } = useWorkspace();
  const clients = useClients();
  const [clientId, setClientId] = useState("");
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(null);
  const { data, reload } = useLoad(async () => (await api.get("/content", { params: clientId ? { client_id: clientId } : {} })).data, [clientId]);
  return (
    <div>
      <PageHeader title={ctx.side === "client" ? "Yayın Takvimi" : "İçerik Takvimi"} subtitle="Platform, format, yayın tarihi, durum ve onay — aylık görünüm.">
        {clients.length > 0 && (
          <Select value={clientId || "all"} onValueChange={(v) => setClientId(v === "all" ? "" : v)}>
            <SelectTrigger className="w-48" data-testid="calendar-client-filter"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="all">Tüm müşteriler</SelectItem>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
          </Select>
        )}
        {can("content:manage") && <Button onClick={() => setOpen(true)} data-testid="new-content-btn"><Plus className="w-4 h-4 mr-2" />Yeni içerik</Button>}
      </PageHeader>
      <div className="flex flex-wrap gap-3 mb-4 text-xs text-muted-foreground">
        {Object.entries(CONTENT_STATUS).map(([k, v]) => <span key={k} className="flex items-center gap-1.5"><span className={`w-2 h-2 rounded-full ${DOT[k]}`} />{v}</span>)}
      </div>
      <MonthCalendar items={data || []} dateKey="publish_at" render={(c) => (
        <button key={c.id} onClick={() => setSel(c.id)} className="flex items-center gap-1.5 w-full text-left truncate rounded px-1.5 py-0.5 bg-secondary hover:bg-accent text-[11px]" data-testid={`calendar-item-${c.id}`}>
          <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${DOT[c.status]}`} /><span className="truncate">{CHANNELS[c.channel]?.slice(0, 2)} · {c.title}</span>
        </button>
      )} />
      {(data || []).some((c) => !c.publish_at) && (
        <Panel title="Tarihsiz içerikler" className="mt-6">
          {(data || []).filter((c) => !c.publish_at).map((c) => (
            <button key={c.id} onClick={() => setSel(c.id)} className="flex justify-between w-full py-2 border-b last:border-0 text-sm hover:text-primary"><span>{c.title}</span><StatusBadge status={c.status} /></button>
          ))}
        </Panel>
      )}
      <ContentForm open={open} onOpenChange={setOpen} onDone={reload} />
      <ContentDrawer id={sel} onClose={() => setSel(null)} onChanged={reload} />
    </div>
  );
}
