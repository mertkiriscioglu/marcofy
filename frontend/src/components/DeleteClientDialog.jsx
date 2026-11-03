import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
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
  useEffect(() => {
    setInfo(null);
    setTyped("");
    if (clientId) {
      api.get(`/clients/${clientId}/delete-summary`).then((r) => setInfo(r.data)).catch((e) => { toast.error(errMsg(e)); onOpenChange(false); });
    }
  }, [clientId, api, onOpenChange]);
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
