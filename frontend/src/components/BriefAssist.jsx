import { useState } from "react";
import { toast } from "sonner";
import { Sparkles } from "lucide-react";
import { Button } from "./ui/button";
import { useApi, errMsg } from "../lib/workspace";
import { CHANNELS } from "../lib/labels";

const LABELS = { title: "Başlık", format: "Boyut / format", purpose: "Amaç", audience: "Hedef kitle", brand_materials: "Marka materyalleri", delivery_expectation: "Teslim beklentisi", impact: "Etki" };

export default function BriefAssist({ form, setForm }) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const ask = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/ai/brief-assist", { ...form, client_id: form.client_id || null, requested_due_at: undefined, project_id: undefined });
      setRes(data);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const apply = (k) => setForm((f) => ({ ...f, [k]: res.suggestions[k] }));
  const applyAll = () => setForm((f) => ({ ...f, ...res.suggestions, channels: f.channels.length ? f.channels : res.suggested_channels }));
  return (
    <div className="border border-primary/30 bg-accent/40 rounded-xl p-4 mb-6" data-testid="brief-assist">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm"><Sparkles className="w-4 h-4 inline mr-1 text-primary" />AI brif yardımcısı eksik alanlar için öneri üretir. Öneriler siz uygulayana kadar forma yazılmaz.</p>
        <Button size="sm" onClick={ask} disabled={busy} data-testid="brief-assist-btn">{busy ? "Hazırlanıyor…" : "AI ile tamamla"}</Button>
      </div>
      {res && (
        <div className="mt-4 space-y-3" data-testid="brief-assist-result">
          {res.quality_note && <p className="text-xs text-muted-foreground">{res.quality_note}</p>}
          {Object.entries(res.suggestions).map(([k, v]) => (
            <div key={k} className="bg-card border rounded-md p-3 text-sm">
              <div className="flex justify-between items-center mb-1">
                <span className="text-xs uppercase tracking-wider text-muted-foreground">{LABELS[k]}</span>
                <Button size="sm" variant="ghost" onClick={() => apply(k)} data-testid={`brief-apply-${k}`}>Uygula</Button>
              </div>
              <p className="whitespace-pre-wrap">{v}</p>
            </div>
          ))}
          {res.suggested_channels?.length > 0 && <p className="text-xs">Önerilen kanallar: {res.suggested_channels.map((c) => CHANNELS[c]).join(", ")}</p>}
          {res.questions?.length > 0 && (
            <div className="text-sm"><p className="text-xs uppercase tracking-wider text-muted-foreground mb-1">Netleştirilmesi gerekenler</p>
              <ul className="list-disc pl-5 space-y-0.5">{res.questions.map((q) => <li key={q}>{q}</li>)}</ul></div>
          )}
          <Button size="sm" variant="outline" onClick={applyAll} data-testid="brief-apply-all-btn">Tüm önerileri uygula</Button>
        </div>
      )}
    </div>
  );
}
