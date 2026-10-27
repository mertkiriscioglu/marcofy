import { useState } from "react";
import { Upload, Download, Trash2, Lock, Eye } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { Switch } from "./ui/switch";
import { useApi, useLoad, errMsg, useWorkspace } from "../lib/workspace";
import { TASK_STATUS, REQ_STATUS, CONTENT_STATUS, APPROVAL_STATUS, CAMPAIGN_STATUS, fmtDateTime, fmtRemaining } from "../lib/labels";

const TONE = {
  red: "bg-red-500/15 text-red-400 border-red-500/30",
  amber: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  blue: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  green: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  purple: "bg-purple-500/15 text-purple-400 border-purple-500/30",
  sky: "bg-sky-500/15 text-sky-400 border-sky-500/30",
  slate: "bg-slate-500/15 text-slate-300 border-slate-500/30",
};
const STATUS_TONE = {
  completed: "green", approved: "green", resolved: "green", closed: "slate", active: "blue", published: "green",
  in_progress: "blue", in_production: "blue", accepted: "blue", linked_to_task: "blue", triaged: "blue", planned: "sky",
  internal_review: "purple", client_review: "amber", in_review: "amber", pending: "amber", submitted: "amber",
  clarification_needed: "amber", revision_requested: "amber", blocked: "red", rejected: "red", declined: "red",
  cancelled: "slate", draft: "slate", backlog: "slate", archived: "slate", expired: "slate", suspended: "red", invited: "amber",
};
const ALL_LABELS = { ...CAMPAIGN_STATUS, ...CONTENT_STATUS, ...REQ_STATUS, ...APPROVAL_STATUS, ...TASK_STATUS, active: "Aktif", suspended: "Askıda", invited: "Davet Edildi" };

export const Tone = ({ tone = "slate", children, className = "", ...rest }) => (
  <Badge variant="outline" className={`${TONE[tone]} font-medium whitespace-nowrap ${className}`} {...rest}>{children}</Badge>
);

export const StatusBadge = ({ status, testid }) => (
  <Tone tone={STATUS_TONE[status] || "slate"} data-testid={testid}>{ALL_LABELS[status] || status}</Tone>
);

export const PriorityBadge = ({ p }) => {
  if (!p) return null;
  const tone = { P1: "red", P2: "amber", P3: "blue", P4: "slate" }[p];
  return <Tone tone={tone} className="font-mono">{p}</Tone>;
};

export const VisibilityBadge = ({ v }) =>
  v === "client" ? (
    <Tone tone="sky" data-testid="visibility-client"><Eye className="w-3 h-3 mr-1" />Müşteriye Açık</Tone>
  ) : (
    <Tone tone="purple" data-testid="visibility-internal"><Lock className="w-3 h-3 mr-1" />Yalnızca Ajans</Tone>
  );

export function SlaBadge({ sla, kind = "resolution", testid }) {
  const c = sla?.[kind];
  if (!c) return null;
  const tone = { met: "green", missed: "red", breached: "red", at_risk: "amber", running: "blue", paused: "slate" }[c.state];
  const label = { met: "SLA karşılandı", missed: "SLA kaçırıldı", paused: "Bekletiliyor" }[c.state] || fmtRemaining(c.remaining_seconds);
  return (
    <Tone tone={tone} className={`font-mono ${c.state === "breached" ? "animate-pulse" : ""}`} data-testid={testid}>
      {kind === "response" ? "Yanıt: " : ""}{label}
    </Tone>
  );
}

export const PageHeader = ({ title, subtitle, children }) => (
  <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between mb-8 fade-up">
    <div>
      <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary mb-2">Blacklion Operations</p>
      <h1 className="text-3xl sm:text-4xl font-bold tracking-tight" data-testid="page-title">{title}</h1>
      {subtitle && <p className="text-sm text-muted-foreground mt-2 max-w-2xl">{subtitle}</p>}
    </div>
    <div className="flex flex-wrap gap-2">{children}</div>
  </div>
);

export const Empty = ({ children, testid = "empty-state" }) => (
  <div className="border border-dashed rounded-lg p-10 text-center text-sm text-muted-foreground" data-testid={testid}>{children}</div>
);

export const Panel = ({ title, action, children, className = "", testid }) => (
  <section className={`bg-card border rounded-xl p-5 sm:p-6 ${className}`} data-testid={testid}>
    {(title || action) && (
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-base font-semibold">{title}</h3>
        {action}
      </div>
    )}
    {children}
  </section>
);

export const Field = ({ label, children, hint }) => (
  <label className="block space-y-1.5">
    <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</span>
    {children}
    {hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
  </label>
);

export function FileList({ entityType, entityId, allowUpload = true }) {
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [clientVisible, setClientVisible] = useState(false);
  const { data, reload } = useLoad(async () => (await api.get("/files", { params: { entity_type: entityType, entity_id: entityId } })).data, [entityType, entityId]);

  const upload = async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    fd.append("entity_type", entityType);
    fd.append("entity_id", entityId);
    fd.append("visibility", clientVisible ? "client" : "internal");
    setBusy(true);
    try {
      await api.post("/files", fd);
      toast.success("Dosya yüklendi");
      reload();
    } catch (err) {
      toast.error(errMsg(err));
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };
  const download = async (file) => {
    try {
      const r = await api.get(`/files/${file.id}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = file.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (err) {
      toast.error(errMsg(err));
    }
  };
  const remove = async (file) => {
    try {
      await api.delete(`/files/${file.id}`);
      reload();
    } catch (err) {
      toast.error(errMsg(err));
    }
  };

  return (
    <div className="space-y-3" data-testid="file-list">
      {allowUpload && can("file:upload") && (
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 px-3 py-2 rounded-md border border-dashed cursor-pointer text-sm hover:border-primary transition-colors">
            <Upload className="w-4 h-4" />{busy ? "Yükleniyor…" : "Dosya yükle"}
            <input type="file" className="hidden" onChange={upload} disabled={busy} data-testid="file-upload-input" />
          </label>
          {ctx?.side === "agency" && (
            <span className="flex items-center gap-2 text-xs text-muted-foreground">
              <Switch checked={clientVisible} onCheckedChange={setClientVisible} data-testid="file-visibility-switch" />Müşteriye açık
            </span>
          )}
        </div>
      )}
      {(data || []).length === 0 && <p className="text-xs text-muted-foreground">Henüz dosya yok.</p>}
      {(data || []).map((f) => (
        <div key={f.id} className="flex items-center justify-between gap-3 border rounded-md px-3 py-2 text-sm" data-testid={`file-${f.id}`}>
          <div className="min-w-0">
            <p className="truncate">{f.filename}</p>
            <p className="text-xs text-muted-foreground">{(f.size_bytes / 1024).toFixed(0)} KB · {f.uploader_name} · {fmtDateTime(f.created_at)}</p>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {ctx?.side === "agency" && <VisibilityBadge v={f.visibility} />}
            <Button size="icon" variant="ghost" onClick={() => download(f)} data-testid={`file-download-${f.id}`}><Download className="w-4 h-4" /></Button>
            {f.uploader_id === ctx?.user_id && (
              <Button size="icon" variant="ghost" onClick={() => remove(f)} data-testid={`file-delete-${f.id}`}><Trash2 className="w-4 h-4" /></Button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export function Comments({ entityType, entityId }) {
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const { data, reload } = useLoad(async () => (await api.get("/comments", { params: { entity_type: entityType, entity_id: entityId } })).data, [entityType, entityId]);
  const send = async () => {
    try {
      await api.post("/comments", { entity_type: entityType, entity_id: entityId, body, visibility: internal ? "internal" : "client" });
      setBody("");
      reload();
    } catch (e) {
      toast.error(errMsg(e));
    }
  };
  return (
    <div className="space-y-3" data-testid="comments">
      {(data || []).map((c) => (
        <div key={c.id} className={`rounded-md border px-3 py-2 ${c.visibility === "internal" ? "border-purple-500/30 bg-purple-500/5" : ""}`}>
          <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
            <span>{c.author_name} {c.author_side === "client" && "· Müşteri"}</span>
            <span>{fmtDateTime(c.created_at)}</span>
          </div>
          <p className="text-sm whitespace-pre-wrap">{c.body}</p>
          {c.visibility === "internal" && <p className="text-[10px] uppercase tracking-wider text-purple-400 mt-1">İç not</p>}
        </div>
      ))}
      {can("comment:create") && (
        <div className="space-y-2">
          <Textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="Yorum yazın…" data-testid="comment-input" />
          <div className="flex items-center justify-between">
            {ctx?.side === "agency" && can("comment:internal") ? (
              <span className="flex items-center gap-2 text-xs text-muted-foreground">
                <Switch checked={internal} onCheckedChange={setInternal} data-testid="comment-internal-switch" />Yalnızca ajans görsün
              </span>
            ) : <span />}
            <Button size="sm" onClick={send} disabled={!body.trim()} data-testid="comment-submit-btn">Gönder</Button>
          </div>
        </div>
      )}
    </div>
  );
}
