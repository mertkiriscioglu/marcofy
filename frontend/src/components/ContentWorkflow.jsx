import { useState } from "react";
import { toast } from "sonner";
import { Check } from "lucide-react";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { useApi, useWorkspace, errMsg } from "../lib/workspace";
import { fmtDateTime } from "../lib/labels";

const STEPS = [
  ["draft", "Taslak"], ["internal_review", "İç İnceleme"], ["in_review", "Müşteri İncelemesi"], ["approved", "Onaylandı"], ["completed", "Tamamlandı"],
];
const STEP_OF = { draft: 0, in_production: 0, revision_requested: 0, rejected: 0, internal_review: 1, internal_approved: 1, in_review: 2, approved: 3, completed: 4, published: 4 };

export default function ContentWorkflow({ c, onDone }) {
  const api = useApi();
  const { can, ctx } = useWorkspace();
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = c.versions?.[0];
  const run = async (fn, ok) => {
    setBusy(true);
    try { await fn(); toast.success(ok); setComment(""); onDone(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const cur = STEP_OF[c.status] ?? 0;
  const agency = ctx.side === "agency";
  return (
    <div className="space-y-4" data-testid="content-workflow">
      <ol className="flex flex-wrap items-center gap-1 text-xs">
        {STEPS.map(([k, label], i) => (
          <li key={k} className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${i < cur ? "bg-primary/10 border-primary/30 text-primary" : i === cur ? "bg-primary text-primary-foreground border-primary" : "text-muted-foreground"}`} data-testid={`workflow-step-${k}`}>
            {i < cur && <Check className="w-3 h-3" />}{label}
          </li>
        ))}
      </ol>
      {c.status === "revision_requested" && <p className="text-sm text-amber-700">Müşteri değişiklik istedi. Yeni versiyon yükleyip tekrar iç incelemeye gönderin.</p>}
      {agency && latest && (
        <div className="flex flex-wrap gap-2">
          {can("approval:request") && ["draft", "in_production", "revision_requested", "rejected"].includes(c.status) && (
            <Button disabled={busy} onClick={() => run(() => api.post(`/content/${c.id}/internal-review`), "İç incelemeye gönderildi")} data-testid="send-internal-review-btn">v{latest.version_no} iç incelemeye gönder</Button>
          )}
          {can("approval:request") && c.status === "internal_approved" && (
            <Button disabled={busy} onClick={() => run(() => api.post(`/content/${c.id}/request-approval`, {}), "Müşteri onayı istendi")} data-testid="request-approval-btn">Müşteri onayı iste</Button>
          )}
          {can("content:manage") && c.status === "approved" && (
            <Button disabled={busy} variant="outline" onClick={() => run(() => api.post(`/content/${c.id}/complete`), "Tamamlandı")} data-testid="complete-content-btn">Tamamlandı olarak işaretle</Button>
          )}
        </div>
      )}
      {agency && c.status === "internal_review" && can("approval:internal") && (
        <div className="space-y-2 border rounded-lg p-3" data-testid="internal-decision-panel">
          <p className="text-sm font-medium">İç inceleme kararı (v{latest?.version_no})</p>
          <Textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Yorum (değişiklik talebinde zorunlu)" data-testid="internal-comment-input" />
          <div className="flex gap-2">
            <Button disabled={busy} onClick={() => run(() => api.post(`/content/${c.id}/internal-decision`, { decision: "approved", comment }), "İç onay verildi")} data-testid="internal-approve-btn">İç onay ver</Button>
            <Button disabled={busy || !comment.trim()} variant="outline" onClick={() => run(() => api.post(`/content/${c.id}/internal-decision`, { decision: "changes_requested", comment }), "Değişiklik istendi")} data-testid="internal-changes-btn">Değişiklik iste</Button>
          </div>
        </div>
      )}
      {agency && c.internal_reviews?.length > 0 && (
        <div className="text-xs space-y-1" data-testid="internal-review-history">
          {c.internal_reviews.slice().reverse().map((r) => (
            <p key={r.id}><span className="font-mono">v{r.version_no}</span> · {r.reviewer_name} · {r.decision === "approved" ? "iç onay" : "değişiklik istedi"} · {fmtDateTime(r.decided_at)}{r.comment && ` — ${r.comment}`}</p>
          ))}
        </div>
      )}
    </div>
  );
}
