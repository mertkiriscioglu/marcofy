import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Check, Upload } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Checkbox } from "../components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { useApi, useWorkspace, errMsg } from "../lib/workspace";
import { useClients, useProjects } from "../lib/options";
import { PageHeader, Field, Panel } from "../components/common";
import BriefAssist from "../components/BriefAssist";
import { REQ_TYPES, CHANNELS, fromLocalInput } from "../lib/labels";

const STEPS = ["İş tanımı", "Hedef & materyal", "Teslim & öncelik", "Dosyalar & gönder"];

export default function NewRequest() {
  const api = useApi();
  const { ctx } = useWorkspace();
  const navigate = useNavigate();
  const clients = useClients();
  const [f, setF] = useState({ client_id: "", project_id: "", title: "", type: "social_post", channels: [], format: "", purpose: "", audience: "", brand_materials: "", delivery_expectation: "", requested_due_at: "", urgency: "normal", impact: "" });
  const projects = useProjects(ctx.side === "client" ? undefined : f.client_id);
  const [step, setStep] = useState(0);
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [idem] = useState(() => crypto.randomUUID());
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const toggleCh = (c) => setF({ ...f, channels: f.channels.includes(c) ? f.channels.filter((x) => x !== c) : [...f.channels, c] });
  const base = ctx.side === "client" ? "/c" : "/a";

  const save = async (submit) => {
    setBusy(true);
    try {
      const body = { ...f, client_id: f.client_id || null, project_id: f.project_id || null, requested_due_at: fromLocalInput(f.requested_due_at), submit: false };
      const { data } = await api.post("/requests", body, { headers: { "Idempotency-Key": idem } });
      for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("entity_type", "request");
        fd.append("entity_id", data.id);
        fd.append("visibility", "client");
        await api.post("/files", fd);
      }
      if (submit) await api.post(`/requests/${data.id}/submit`);
      toast.success(submit ? `Talep ${data.number} gönderildi` : "Taslak kaydedildi");
      navigate(`${base}/requests?id=${data.id}`);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-3xl">
      <PageHeader title="Yeni talep / brif" subtitle="Zorunlu alanlar gönderimde doğrulanır. Taslak olarak kaydedip daha sonra gönderebilirsiniz." />
      <div className="flex gap-2 mb-6 overflow-x-auto" data-testid="brief-steps">
        {STEPS.map((s, i) => (
          <button key={s} onClick={() => setStep(i)} className={`flex items-center gap-2 px-3 py-2 rounded-md border text-sm whitespace-nowrap transition-colors ${i === step ? "border-primary text-primary" : i < step ? "text-foreground" : "text-muted-foreground"}`} data-testid={`brief-step-${i}`}>
            <span className={`w-5 h-5 rounded-full grid place-items-center text-[11px] ${i < step ? "bg-primary text-primary-foreground" : "bg-secondary"}`}>{i < step ? <Check className="w-3 h-3" /> : i + 1}</span>{s}
          </button>
        ))}
      </div>
      <BriefAssist form={f} setForm={setF} />
      <Panel>
        {step === 0 && (
          <div className="space-y-4">
            {ctx.side === "agency" && (
              <Field label="Müşteri *">
                <Select value={f.client_id} onValueChange={set("client_id")}>
                  <SelectTrigger data-testid="brief-client-select"><SelectValue placeholder="Müşteri seçin" /></SelectTrigger>
                  <SelectContent>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
            )}
            <Field label="Başlık *"><Input value={f.title} onChange={set("title")} placeholder="Örn. Kasım kampanyası Instagram post seti" data-testid="brief-title-input" /></Field>
            <Field label="İş türü *">
              <Select value={f.type} onValueChange={set("type")}>
                <SelectTrigger data-testid="brief-type-select"><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(REQ_TYPES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Kanallar *">
              <div className="flex flex-wrap gap-3">{Object.entries(CHANNELS).map(([k, v]) => (
                <label key={k} className="flex items-center gap-2 text-sm"><Checkbox checked={f.channels.includes(k)} onCheckedChange={() => toggleCh(k)} data-testid={`brief-channel-${k}`} />{v}</label>
              ))}</div>
            </Field>
            <Field label="Boyut / format *"><Input value={f.format} onChange={set("format")} placeholder="1080x1350, 9:16 video, A4…" data-testid="brief-format-input" /></Field>
            {projects.length > 0 && (
              <Field label="Proje (opsiyonel)">
                <Select value={f.project_id || "none"} onValueChange={(v) => setF({ ...f, project_id: v === "none" ? "" : v })}>
                  <SelectTrigger data-testid="brief-project-select"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="none">Seçilmedi</SelectItem>{projects.map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
            )}
          </div>
        )}
        {step === 1 && (
          <div className="space-y-4">
            <Field label="Amaç *"><Textarea value={f.purpose} onChange={set("purpose")} data-testid="brief-purpose-input" /></Field>
            <Field label="Hedef kitle *"><Textarea value={f.audience} onChange={set("audience")} data-testid="brief-audience-input" /></Field>
            <Field label="Marka materyalleri / referanslar"><Textarea value={f.brand_materials} onChange={set("brand_materials")} data-testid="brief-brand-input" /></Field>
          </div>
        )}
        {step === 2 && (
          <div className="space-y-4">
            <Field label="İstenen teslim tarihi *"><Input type="datetime-local" value={f.requested_due_at} onChange={set("requested_due_at")} data-testid="brief-due-input" /></Field>
            <Field label="Teslim beklentisi"><Textarea value={f.delivery_expectation} onChange={set("delivery_expectation")} data-testid="brief-delivery-input" /></Field>
            <Field label="Aciliyet" hint="Acil seçimi ajans tarafından değerlendirilir; kritik öncelik ajans onayıyla verilir.">
              <div className="flex gap-2">
                {[["normal", "Normal"], ["urgent", "Acil"]].map(([k, v]) => (
                  <Button key={k} type="button" variant={f.urgency === k ? (k === "urgent" ? "destructive" : "secondary") : "outline"} onClick={() => setF({ ...f, urgency: k })} data-testid={`brief-urgency-${k}`}>{v}</Button>
                ))}
              </div>
            </Field>
            {f.urgency === "urgent" && <Field label="Etki * (gecikirse ne olur?)"><Textarea value={f.impact} onChange={set("impact")} data-testid="brief-impact-input" /></Field>}
          </div>
        )}
        {step === 3 && (
          <div className="space-y-4">
            <label className="flex items-center justify-center gap-2 border border-dashed rounded-lg p-8 cursor-pointer hover:border-primary transition-colors text-sm">
              <Upload className="w-4 h-4" />Dosya ekle (en fazla 25 MB)
              <input type="file" multiple className="hidden" onChange={(e) => setFiles([...files, ...Array.from(e.target.files || [])])} data-testid="brief-file-input" />
            </label>
            {files.map((file, i) => (
              <div key={i} className="flex justify-between text-sm border rounded-md px-3 py-2"><span className="truncate">{file.name}</span>
                <button className="text-xs text-muted-foreground hover:text-red-400" onClick={() => setFiles(files.filter((_, j) => j !== i))}>Kaldır</button></div>
            ))}
            <div className="flex flex-wrap gap-2 pt-2">
              <Button onClick={() => save(true)} disabled={busy} data-testid="new-request-submit-btn">{busy ? "Gönderiliyor…" : "Talebi gönder"}</Button>
              <Button variant="outline" onClick={() => save(false)} disabled={busy} data-testid="new-request-draft-btn">Taslak kaydet</Button>
            </div>
          </div>
        )}
        <div className="flex justify-between mt-6">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep(step - 1)} data-testid="brief-prev-btn">Geri</Button>
          {step < 3 && <Button variant="secondary" onClick={() => setStep(step + 1)} data-testid="brief-next-btn">İleri</Button>}
        </div>
      </Panel>
    </div>
  );
}
