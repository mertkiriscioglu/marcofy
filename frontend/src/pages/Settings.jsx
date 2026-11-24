import { useEffect, useState } from "react";
import { CustomerSettingsPanel } from "../components/customers/SettingsPanel";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Switch } from "../components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { PageHeader, Panel, Field, StatusBadge } from "../components/common";
import { ROLE_LABELS, AGENCY_ROLES, CLIENT_ROLES, WEEKDAYS } from "../lib/labels";

function MemberRow({ m, roles, onChange, self }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-2 py-3 border-b last:border-0" data-testid={`member-row-${m.id}`}>
      <div className="flex-1 min-w-0"><p className="text-sm truncate">{m.name}</p><p className="text-xs text-muted-foreground truncate">{m.email}</p></div>
      <StatusBadge status={m.status} />
      {!self && m.status !== "invited" ? (
        <>
          <Select value={m.role} onValueChange={(v) => onChange(m, { role: v })}>
            <SelectTrigger className="sm:w-52" data-testid={`member-role-${m.id}`}><SelectValue /></SelectTrigger>
            <SelectContent>{roles.map((r) => <SelectItem key={r} value={r}>{ROLE_LABELS[r]}</SelectItem>)}</SelectContent>
          </Select>
          <Button size="sm" variant="outline" onClick={() => onChange(m, { status: m.status === "active" ? "suspended" : "active" })} data-testid={`member-toggle-${m.id}`}>
            {m.status === "active" ? "Askıya al" : "Etkinleştir"}
          </Button>
        </>
      ) : <span className="text-xs text-muted-foreground sm:w-52">{ROLE_LABELS[m.role]}{self ? " (siz)" : ""}</span>}
      {m.status === "invited" && <Button size="sm" variant="ghost" onClick={() => onChange(m, { status: "removed" })} data-testid={`member-revoke-${m.id}`}>Daveti iptal et</Button>}
    </div>
  );
}

export function Team({ side }) {
  const api = useApi();
  const { ctx } = useWorkspace();
  const { data, reload } = useLoad(async () => (await api.get("/members", { params: { side } })).data, [side]);
  const roles = side === "agency" ? AGENCY_ROLES : CLIENT_ROLES;
  const [inv, setInv] = useState({ email: "", role: roles[roles.length - 1] });
  const invite = async () => {
    try { await api.post("/members", inv); toast.success("Davet e-postası gönderildi"); setInv({ ...inv, email: "" }); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const change = async (m, body) => {
    try { await api.patch(`/members/${m.id}`, body); toast.success("Güncellendi"); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const canInvite = side === "agency" ? ctx.role === "agency_admin" : ctx.side === "client" && ctx.role === "client_admin";
  return (
    <Panel title={side === "agency" ? "Ajans ekibi" : "Ekibim"} testid={`team-${side}`}>
      {canInvite && (
        <div className="flex flex-col sm:flex-row gap-2 mb-4">
          <Input placeholder="e-posta@ornek.com" value={inv.email} onChange={(e) => setInv({ ...inv, email: e.target.value })} data-testid="invite-email-input" />
          <Select value={inv.role} onValueChange={(v) => setInv({ ...inv, role: v })}>
            <SelectTrigger className="sm:w-56" data-testid="invite-role-select"><SelectValue /></SelectTrigger>
            <SelectContent>{roles.map((r) => <SelectItem key={r} value={r}>{ROLE_LABELS[r]}</SelectItem>)}</SelectContent>
          </Select>
          <Button onClick={invite} disabled={!inv.email} data-testid="invite-submit-btn">Davet et</Button>
        </div>
      )}
      {(data || []).map((m) => <MemberRow key={m.id} m={m} roles={roles} onChange={change} self={m.id === ctx.membership_id || !canInvite} />)}
    </Panel>
  );
}

function Digest() {
  const api = useApi();
  const { data } = useLoad(async () => (await api.get("/settings")).data, []);
  const [f, setF] = useState(null);
  useEffect(() => { if (data) setF({ timezone: data.timezone, digest_enabled: data.enabled, digest_weekday: data.weekday, digest_hour: data.hour }); }, [data]);
  if (!f) return null;
  const save = async () => { try { await api.put("/settings", f); toast.success("Ayarlar kaydedildi"); } catch (e) { toast.error(errMsg(e)); } };
  const test = async () => { try { await api.post("/settings/digest/test"); toast.success("Test özeti oluşturuldu ve kuyruğa alındı"); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Panel title="Haftalık özet & saat dilimi" testid="digest-settings">
      <div className="grid sm:grid-cols-4 gap-3 items-end">
        <Field label="Saat dilimi"><Input value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} data-testid="settings-timezone" /></Field>
        <Field label="Gün">
          <Select value={String(f.digest_weekday)} onValueChange={(v) => setF({ ...f, digest_weekday: Number(v) })}>
            <SelectTrigger data-testid="settings-digest-day"><SelectValue /></SelectTrigger>
            <SelectContent>{WEEKDAYS.map((d, i) => <SelectItem key={d} value={String(i)}>{d}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Saat"><Input type="number" min={0} max={23} value={f.digest_hour} onChange={(e) => setF({ ...f, digest_hour: Number(e.target.value) })} data-testid="settings-digest-hour" /></Field>
        <label className="flex items-center gap-2 text-sm pb-2"><Switch checked={f.digest_enabled} onCheckedChange={(v) => setF({ ...f, digest_enabled: v })} data-testid="settings-digest-enabled" />Etkin</label>
      </div>
      <p className="text-xs text-muted-foreground mt-3">Ajans yöneticileri, müşteri temsilcileri ve müşteri yöneticileri, yetkilerine göre filtrelenmiş özet alır; müşteri e-postalarına iç veriler girmez. Otomatik e-posta gönderimi şu an kapalıdır (EMAIL_DELIVERY_ENABLED); e-postalar kuyruğa alınır ancak gönderilmez.</p>
      <div className="flex gap-2 mt-4"><Button onClick={save} data-testid="settings-save-btn">Kaydet</Button><Button variant="outline" onClick={test} data-testid="settings-digest-test-btn">Test özeti oluştur (kuyruğa al)</Button></div>
    </Panel>
  );
}

export default function SettingsPage() {
  const { ctx, can } = useWorkspace();
  const client = ctx.side === "client";
  return (
    <div className="space-y-6">
      <PageHeader title={client ? "Ekibim" : "Ayarlar"} subtitle={client ? "Müşteri ekibinizi davet edin ve rollerini yönetin." : "Saat dilimi ve haftalık özet ayarları. Ekip yönetimi 'Ekip & İş Yükü' sayfasındadır."} />
      {client && <Team side="client" />}
      {can("settings:manage") && <Digest />}
      {can("settings:manage") && <CustomerSettingsPanel />}
    </div>
  );
}
