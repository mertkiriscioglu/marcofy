import { useState } from "react";
import { toast } from "sonner";
import { Upload, Sparkles } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Checkbox } from "./ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "./ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { useApi, useLoad, errMsg } from "../lib/workspace";
import { useClients } from "../lib/options";
import { Field } from "./common";
import { CHANNELS, toLocalInput, fromLocalInput } from "../lib/labels";

export default function PlanImport({ open, onOpenChange, onDone }) {
  const api = useApi();
  const clients = useClients();
  const [clientId, setClientId] = useState("");
  const [campaignId, setCampaignId] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [imp, setImp] = useState(null);
  const [cards, setCards] = useState([]);
  const { data: camps } = useLoad(async () => (clientId ? (await api.get("/campaigns", { params: { client_id: clientId } })).data : []), [clientId]);
  const reset = () => { setImp(null); setCards([]); setFile(null); };
  const parse = async () => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("client_id", clientId);
    if (campaignId) fd.append("campaign_id", campaignId);
    setBusy(true);
    try {
      const { data } = await api.post("/ai/plan-import", fd);
      setImp(data);
      setCards(data.cards.map((c) => ({ ...c, selected: true, publish_at: toLocalInput(c.publish_at) })));
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const confirm = async () => {
    setBusy(true);
    try {
      const sel = cards.filter((c) => c.selected).map(({ title, channel, content_type, caption, publish_at }) => ({ title, channel, content_type, caption, publish_at: fromLocalInput(publish_at) }));
      const { data } = await api.post(`/ai/plan-imports/${imp.id}/confirm`, { cards: sel });
      toast.success(`${data.created} taslak içerik kartı oluşturuldu`);
      reset();
      onOpenChange(false);
      onDone();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const upd = (i, k, v) => setCards(cards.map((c, j) => (j === i ? { ...c, [k]: v } : c)));
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) reset(); onOpenChange(o); }}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto" data-testid="plan-import-dialog">
        <DialogHeader><DialogTitle><Sparkles className="w-4 h-4 inline mr-2 text-primary" />Plan tablosunu içe aktar (AI)</DialogTitle></DialogHeader>
        {!imp ? (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">.xlsx veya .csv pazarlama planı yükleyin. AI satırları taslak içerik kartlarına dönüştürür; kaydetmeden önce hepsini inceleyip düzenleyebilirsiniz.</p>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Müşteri">
                <Select value={clientId} onValueChange={(v) => { setClientId(v); setCampaignId(""); }}>
                  <SelectTrigger data-testid="import-client-select"><SelectValue placeholder="Müşteri seçin" /></SelectTrigger>
                  <SelectContent>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              <Field label="Kampanya (opsiyonel)">
                <Select value={campaignId || "none"} onValueChange={(v) => setCampaignId(v === "none" ? "" : v)}>
                  <SelectTrigger data-testid="import-campaign-select"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="none">Yok</SelectItem>{(camps || []).map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
            </div>
            <label className="flex items-center justify-center gap-2 border border-dashed rounded-lg p-8 cursor-pointer hover:border-primary text-sm">
              <Upload className="w-4 h-4" />{file ? file.name : "Dosya seçin (.xlsx, .csv – en fazla 5 MB)"}
              <input type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} data-testid="import-file-input" />
            </label>
            <DialogFooter><Button onClick={parse} disabled={!file || !clientId || busy} data-testid="import-parse-btn">{busy ? "AI çözümlüyor…" : "Çözümle"}</Button></DialogFooter>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">{imp.row_count} satırdan {cards.length} kart önerildi. Kaydedilen kartlar "Yalnızca ajans" görünürlüğünde taslak olarak oluşturulur.</p>
            {imp.warnings?.length > 0 && <ul className="text-xs text-amber-700 list-disc pl-5">{imp.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
            <div className="space-y-2" data-testid="import-cards">
              {cards.map((c, i) => (
                <div key={c.key} className={`grid grid-cols-12 gap-2 items-center border rounded-md p-2 ${c.selected ? "" : "opacity-50"}`}>
                  <Checkbox checked={c.selected} onCheckedChange={(v) => upd(i, "selected", !!v)} data-testid={`import-card-check-${i}`} />
                  <Input className="col-span-4" value={c.title} onChange={(e) => upd(i, "title", e.target.value)} data-testid={`import-card-title-${i}`} />
                  <div className="col-span-2">
                    <Select value={c.channel} onValueChange={(v) => upd(i, "channel", v)}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>{Object.entries(CHANNELS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                  <div className="col-span-2">
                    <Select value={c.content_type} onValueChange={(v) => upd(i, "content_type", v)}>
                      <SelectTrigger data-testid={`import-card-type-${i}`}><SelectValue /></SelectTrigger>
                      <SelectContent>{[["post", "Gönderi"], ["story", "Hikaye"], ["reel", "Reels"], ["carousel", "Karusel"], ["video", "Video"], ["banner", "Banner"]].map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                  <Input className="col-span-3" type="datetime-local" value={c.publish_at} onChange={(e) => upd(i, "publish_at", e.target.value)} />
                </div>
              ))}
            </div>
            <DialogFooter>
              <Button variant="ghost" onClick={reset}>Başka dosya</Button>
              <Button onClick={confirm} disabled={busy || !cards.some((c) => c.selected)} data-testid="import-confirm-btn">{cards.filter((c) => c.selected).length} kartı oluştur</Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
