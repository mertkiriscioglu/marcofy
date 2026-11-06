import { useEffect, useState } from "react";
import { AlertTriangle, Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "./ui/dialog";
import { useApi, errMsg } from "../lib/workspace";

const ROWS = [
  ["projects", "Proje"], ["tasks", "Görev"], ["campaigns", "Kampanya"], ["content_items", "İçerik"],
  ["approvals", "Onay talebi"], ["requests", "Acil talep"], ["files", "Dosya"], ["client_users", "Müşteri kullanıcısı"],
];

export function DeleteClientDialog({ clientId, onOpenChange, onDeleted }) {
  const api = useApi();
  const [info, setInfo] = useState(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exported, setExported] = useState(false);
  useEffect(() => {
    setInfo(null);
    setTyped("");
    setExported(false);
    if (clientId) {
      api.get(`/clients/${clientId}/delete-summary`).then((r) => setInfo(r.data)).catch((e) => { toast.error(errMsg(e)); onOpenChange(false); });
    }
  }, [clientId, api, onOpenChange]);
  const download = async () => {
    setExporting(true);
    try {
      const r = await api.get(`/clients/${clientId}/export`, { responseType: "blob" });
      const m = /filename\*=UTF-8''([^;]+)/.exec(r.headers["content-disposition"] || "");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(r.data);
      a.download = m ? decodeURIComponent(m[1]) : "musteri-verileri.zip";
      a.click();
      const href = a.href;
      setTimeout(() => URL.revokeObjectURL(href), 1000);
      setExported(true);
      toast.success("Veriler indirildi");
    } catch (e) { toast.error("Veriler indirilemedi, lütfen tekrar deneyin"); } finally { setExporting(false); }
  };
  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/clients/${clientId}`, { data: { confirm_name: typed } });
      toast.success("Müşteri silindi");
      onOpenChange(false);
      onDeleted();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const match = info && typed.trim() === info.name.trim();
  return (
    <Dialog open={!!clientId} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md" data-testid="delete-client-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><AlertTriangle className="w-5 h-5 text-red-500" />Müşteriyi sil</DialogTitle>
          <DialogDescription>Bu işlem geri alınamaz. <b>{info?.name}</b> ve aşağıdaki tüm veriler kalıcı olarak silinir.</DialogDescription>
        </DialogHeader>
        {!info ? <p className="text-sm text-muted-foreground">Yükleniyor…</p> : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2" data-testid="delete-client-summary">
              {ROWS.map(([k, label]) => (
                <div key={k} className="border rounded-lg px-3 py-2 flex items-baseline justify-between">
                  <span className="text-xs text-muted-foreground">{label}</span>
                  <span className="font-heading font-bold" data-testid={`delete-count-${k}`}>{info.counts[k] ?? 0}</span>
                </div>
              ))}
            </div>
            <div className="border rounded-lg p-3 flex items-center justify-between gap-3 bg-secondary/40" data-testid="delete-client-export-box">
              <p className="text-xs text-muted-foreground">{exported ? "Veriler indirildi." : "Silmeden önce tüm verileri ve dosyaları tek ZIP olarak indirmeniz önerilir."}</p>
              <Button size="sm" variant="outline" onClick={download} disabled={exporting} data-testid="delete-client-export-btn">
                <Download className="w-4 h-4 mr-2" />{exporting ? "Hazırlanıyor…" : "Önce verileri indir"}
              </Button>
            </div>
            <div>
              <p className="text-sm mb-2">Onaylamak için müşteri adını yazın: <span className="font-mono font-semibold">{info.name}</span></p>
              <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={info.name} data-testid="delete-client-confirm-input" />
            </div>
          </div>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)} data-testid="delete-client-cancel">Vazgeç</Button>
          <Button variant="destructive" disabled={!match || busy} onClick={remove} data-testid="delete-client-submit">
            {busy ? "Siliniyor…" : "Kalıcı olarak sil"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
