import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { toast } from "sonner";
import { Check, RotateCcw, X, ArrowLeft, FileText } from "lucide-react";
import { Button } from "../components/ui/button";
import { Textarea } from "../components/ui/textarea";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { Panel, StatusBadge, Comments } from "../components/common";
import { CHANNELS, fmtDateTime, APPROVAL_STATUS } from "../lib/labels";

export function VersionPreview({ fileId, mime, filename }) {
  const api = useApi();
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let u;
    if (!fileId) return undefined;
    api.get(`/files/${fileId}/download`, { responseType: "blob" }).then((r) => { u = URL.createObjectURL(r.data); setUrl(u); }).catch(() => setUrl(null));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [fileId, api]);
  if (!url) return <div className="aspect-video grid place-items-center text-sm text-muted-foreground">Önizleme yükleniyor…</div>;
  if (mime?.startsWith("image/")) return <img src={url} alt={filename} className="w-full max-h-[70vh] object-contain rounded-lg bg-black/40" data-testid="version-preview-image" />;
  if (mime === "application/pdf") return <iframe src={url} title={filename} className="w-full h-[70vh] rounded-lg bg-white" data-testid="version-preview-pdf" />;
  if (mime?.startsWith("video/")) return <video src={url} controls className="w-full rounded-lg" />;
  return <a href={url} download={filename} className="flex items-center gap-2 p-8 border rounded-lg text-sm"><FileText className="w-5 h-5" />{filename} — indir</a>;
}

export default function ApprovalDetail() {
  const { id } = useParams();
  const api = useApi();
  const { ctx, can } = useWorkspace();
  const { data: a, reload } = useLoad(async () => (await api.get(`/approvals/${id}`)).data, [id]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [viewVersion, setViewVersion] = useState(null);
  const decide = async (decision) => {
    setBusy(true);
    try {
      await api.post(`/approvals/${id}/decisions`, { decision, comment });
      toast.success("Kararınız kaydedildi");
      setComment("");
      reload();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  if (!a) return <p className="text-sm text-muted-foreground">Yükleniyor…</p>;
  const versions = a.content.versions;
  const shown = versions.find((v) => v.id === (viewVersion || a.artifact_version_id)) || a.version;
  const isLatest = a.version_no === a.content.latest_version;
  const base = ctx.side === "client" ? "/c" : "/a";
  return (
    <div>
      <Link to={`${base}/approvals`} className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4" data-testid="approval-back-link"><ArrowLeft className="w-4 h-4" />Onaylar</Link>
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3 mb-6">
        <div>
          <p className="text-xs text-muted-foreground">{a.content.client_name} · {CHANNELS[a.content.channel] || a.content.channel}</p>
          <h1 className="text-3xl font-bold tracking-tight" data-testid="approval-title">{a.content.title}</h1>
        </div>
        <div className="flex gap-2"><StatusBadge status={a.status} testid="approval-status" /><span className="font-mono text-sm px-2 py-0.5 rounded bg-secondary">v{a.version_no}</span></div>
      </div>
      <div className="grid lg:grid-cols-5 gap-6">
        <div className="lg:col-span-3 space-y-4">
          <Panel testid="version-preview">
            <div className="flex flex-wrap gap-2 mb-4" data-testid="version-switcher">
              {versions.map((v) => (
                <Button key={v.id} size="sm" variant={shown?.id === v.id ? "secondary" : "ghost"} onClick={() => setViewVersion(v.id)} data-testid={`version-btn-${v.version_no}`}>v{v.version_no}</Button>
              ))}
            </div>
            {shown && <VersionPreview fileId={shown.file_id} mime={shown.mime_type} filename={shown.filename} />}
            {shown?.note && <p className="text-sm text-muted-foreground mt-3">Not: {shown.note}</p>}
            {a.content.caption && <p className="text-sm mt-3 whitespace-pre-wrap border-t pt-3">{a.content.caption}</p>}
          </Panel>
        </div>
        <div className="lg:col-span-2 space-y-4">
          {can("approval:decide") && a.status === "pending" && isLatest && (
            <Panel title="Karar" testid="decision-panel">
              {a.message && <p className="text-sm text-muted-foreground mb-3">{a.message}</p>}
              <Textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Yorumunuz (revizyon ve ret için zorunlu)" data-testid="decision-comment-input" />
              <div className="grid grid-cols-3 gap-2 mt-3">
                <Button disabled={busy} onClick={() => decide("approved")} className="bg-emerald-600 hover:bg-emerald-500 text-white" data-testid="approve-version-btn"><Check className="w-4 h-4 mr-1" />Onayla</Button>
                <Button disabled={busy || !comment.trim()} variant="outline" onClick={() => decide("revision_requested")} data-testid="revision-version-btn"><RotateCcw className="w-4 h-4 mr-1" />Revizyon</Button>
                <Button disabled={busy || !comment.trim()} variant="destructive" onClick={() => decide("rejected")} data-testid="reject-version-btn"><X className="w-4 h-4 mr-1" />Reddet</Button>
              </div>
            </Panel>
          )}
          {a.status === "pending" && !isLatest && <p className="text-sm text-amber-400">Bu versiyonun yerini daha yeni bir versiyon aldı.</p>}
          <Panel title="Onay geçmişi" testid="approval-history">
            {a.content.cycles.map((cy) => (
              <div key={cy.id} className="border-b last:border-0 py-3 text-sm">
                <div className="flex justify-between"><span className="font-mono">v{cy.version_no}</span><StatusBadge status={cy.status} /></div>
                <p className="text-xs text-muted-foreground">{fmtDateTime(cy.requested_at)}</p>
                {cy.decisions.map((d) => (
                  <div key={d.id} className="mt-2 pl-3 border-l-2 border-primary/50">
                    <p className="text-xs"><b>{d.approver_name}</b> · {APPROVAL_STATUS[d.decision]} · {fmtDateTime(d.decided_at)}</p>
                    {d.comment && <p className="text-sm whitespace-pre-wrap">{d.comment}</p>}
                  </div>
                ))}
              </div>
            ))}
          </Panel>
          <Panel title="Yorumlar"><Comments entityType="content_item" entityId={a.content.id} /></Panel>
        </div>
      </div>
    </div>
  );
}
