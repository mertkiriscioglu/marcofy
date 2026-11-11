import { useCallback, useState } from "react";
import { Trash2, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { useApi, useLoad, errMsg } from "../lib/workspace";
import { Panel, Field, StatusBadge } from "./common";
import { NameConfirmDialog } from "./NameConfirmDialog";

const AGENCY_ROWS = [["clients", "Müşteri"], ["projects", "Proje"], ["tasks", "Görev"], ["content_items", "İçerik"],
  ["requests", "Acil talep"], ["files", "Dosya"], ["memberships", "Üyelik"]];
const CLIENT_ROWS = [["projects", "Proje"], ["tasks", "Görev"], ["campaigns", "Kampanya"], ["content_items", "İçerik"],
  ["approvals", "Onay talebi"], ["requests", "Acil talep"], ["files", "Dosya"], ["client_users", "Müşteri kullanıcısı"]];

function AgencyEdit({ agency, onSaved }) {
  const api = useApi();
  const [f, setF] = useState({ name: agency.name, timezone: agency.timezone });
  const save = async () => {
    try {
      await api.patch(`/platform/agencies/${agency.id}`, f);
      toast.success("Ajans güncellendi");
      onSaved();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Panel title="Ajans bilgileri" testid="platform-agency-edit">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Ajans adı"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="platform-edit-name" /></Field>
        <Field label="Saat dilimi"><Input value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} data-testid="platform-edit-timezone" /></Field>
      </div>
      <Button size="sm" className="mt-3" onClick={save} disabled={!f.name.trim() || !f.timezone.trim()} data-testid="platform-edit-save">Kaydet</Button>
    </Panel>
  );
}

function AgencyAdmins({ aid }) {
  const api = useApi();
  const { data, reload } = useLoad(async () => (await api.get(`/platform/agencies/${aid}/admins`)).data, [aid]);
  const [email, setEmail] = useState("");
  const add = async () => {
    try {
      await api.post(`/platform/agencies/${aid}/admins`, { email });
      toast.success("Yönetici davet edildi");
      setEmail("");
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const remove = async (mid) => {
    try {
      await api.delete(`/platform/agencies/${aid}/admins/${mid}`);
      toast.success("Yönetici kaldırıldı");
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Panel title="Ajans yöneticileri" testid="platform-agency-admins">
      {(data || []).map((m) => (
        <div key={m.id} className="flex items-center justify-between gap-2 py-2 border-b last:border-0 text-sm" data-testid={`platform-admin-${m.id}`}>
          <div className="min-w-0"><p className="truncate">{m.name || m.email}</p><p className="text-xs text-muted-foreground truncate">{m.email}</p></div>
          <div className="flex items-center gap-1">
            <StatusBadge status={m.status} />
            <Button variant="ghost" size="icon" className="h-8 w-8 text-red-500" onClick={() => remove(m.id)} disabled={data.length <= 1} data-testid={`platform-admin-remove-${m.id}`}><Trash2 className="w-4 h-4" /></Button>
          </div>
        </div>
      ))}
      <div className="flex gap-2 mt-3">
        <Input placeholder="yonetici@ajans.com" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="platform-admin-email" />
        <Button onClick={add} disabled={!email} data-testid="platform-admin-add">Davet et</Button>
      </div>
    </Panel>
  );
}

function AgencyClients({ aid, onChanged }) {
  const api = useApi();
  const { data, reload } = useLoad(async () => (await api.get(`/platform/agencies/${aid}/clients`)).data, [aid]);
  const [f, setF] = useState({ name: "", sector: "", admin_email: "" });
  const [del, setDel] = useState(null);
  const close = useCallback((o) => { if (!o) setDel(null); }, []);
  const create = async () => {
    try {
      await api.post(`/platform/agencies/${aid}/clients`, { ...f, admin_email: f.admin_email || null });
      toast.success("Müşteri çalışma alanı oluşturuldu");
      setF({ name: "", sector: "", admin_email: "" });
      reload();
      onChanged();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Panel title="Müşteri çalışma alanları" testid="platform-agency-clients">
      {data && !data.length && <p className="text-sm text-muted-foreground">Henüz müşteri yok.</p>}
      {(data || []).map((c) => (
        <div key={c.id} className="flex items-center justify-between gap-2 py-2 border-b last:border-0 text-sm" data-testid={`platform-client-${c.id}`}>
          <div className="min-w-0"><p className="truncate font-medium">{c.name}</p><p className="text-xs text-muted-foreground">{c.sector || "—"} · {c.client_users} kullanıcı</p></div>
          <Button variant="ghost" size="icon" className="h-8 w-8 text-red-500" onClick={() => setDel(c.id)} data-testid={`platform-client-delete-${c.id}`}><Trash2 className="w-4 h-4" /></Button>
        </div>
      ))}
      <div className="grid sm:grid-cols-3 gap-2 mt-3">
        <Input placeholder="Müşteri adı" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="platform-client-name" />
        <Input placeholder="Sektör" value={f.sector} onChange={(e) => setF({ ...f, sector: e.target.value })} data-testid="platform-client-sector" />
        <Input placeholder="Müşteri yöneticisi e-postası (isteğe bağlı)" value={f.admin_email} onChange={(e) => setF({ ...f, admin_email: e.target.value })} data-testid="platform-client-admin" />
      </div>
      <Button size="sm" className="mt-2" onClick={create} disabled={f.name.trim().length < 2} data-testid="platform-client-create"><Plus className="w-4 h-4 mr-1" />Müşteri oluştur</Button>
      <NameConfirmDialog summaryUrl={del && `/platform/agencies/${aid}/clients/${del}/delete-summary`} deleteUrl={del && `/platform/agencies/${aid}/clients/${del}`}
        title="Müşteriyi sil" rows={CLIENT_ROWS} testid="platform-client-delete-dialog" successText="Müşteri silindi"
        onOpenChange={close} onDeleted={() => { reload(); onChanged(); }} />
    </Panel>
  );
}

export function AgencyManage({ agency, onChanged, onDeleted }) {
  const [del, setDel] = useState(false);
  const close = useCallback((o) => { if (!o) setDel(false); }, []);
  return (
    <div className="space-y-6 mt-6">
      <AgencyEdit key={agency.id + agency.name + agency.timezone} agency={agency} onSaved={onChanged} />
      <AgencyAdmins aid={agency.id} />
      <AgencyClients aid={agency.id} onChanged={onChanged} />
      <div className="pt-2 border-t">
        <Button variant="ghost" size="sm" className="text-red-500 hover:text-red-600 hover:bg-red-500/10" onClick={() => setDel(true)} data-testid="platform-agency-delete-btn">
          <Trash2 className="w-4 h-4 mr-2" />Ajansı sil
        </Button>
      </div>
      <NameConfirmDialog summaryUrl={del && `/platform/agencies/${agency.id}/delete-summary`} deleteUrl={`/platform/agencies/${agency.id}`}
        title="Ajansı sil" rows={AGENCY_ROWS} testid="platform-agency-delete-dialog" successText="Ajans silindi"
        onOpenChange={close} onDeleted={onDeleted} />
    </div>
  );
}
