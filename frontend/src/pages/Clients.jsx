import { useCallback, useState } from "react";
import { Plus, MoreHorizontal, Trash2 } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "../components/ui/dropdown-menu";
import { DeleteClientDialog } from "../components/DeleteClientDialog";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../components/ui/sheet";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Checkbox } from "../components/ui/checkbox";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useStaff } from "../lib/options";
import { PageHeader, Panel, Empty, Field, StatusBadge, Tone } from "../components/common";
import { ROLE_LABELS, CLIENT_ROLES, WEEKDAYS } from "../lib/labels";

function StaffPicker({ staff, value, onChange }) {
  const toggle = (id) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (
    <div className="grid sm:grid-cols-2 gap-2 max-h-40 overflow-y-auto border rounded-md p-2">
      {staff.map((s) => (
        <label key={s.user_id} className="flex items-center gap-2 text-sm cursor-pointer">
          <Checkbox checked={value.includes(s.user_id)} onCheckedChange={() => toggle(s.user_id)} data-testid={`team-pick-${s.user_id}`} />
          <span className="truncate">{s.name}</span>
        </label>
      ))}
      {!staff.length && <p className="text-xs text-muted-foreground">Aktif ajans personeli yok.</p>}
    </div>
  );
}

function SlaEditor({ sla, onChange }) {
  const set = (k, v) => onChange({ ...sla, [k]: v });
  const setPol = (p, k, v) => onChange({ ...sla, policies: { ...sla.policies, [p]: { ...sla.policies[p], [k]: Number(v) } } });
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-3">
        <Field label="Mesai başlangıcı"><Input type="number" min={0} max={23} value={sla.work_start} onChange={(e) => set("work_start", Number(e.target.value))} data-testid="sla-work-start" /></Field>
        <Field label="Mesai bitişi"><Input type="number" min={1} max={24} value={sla.work_end} onChange={(e) => set("work_end", Number(e.target.value))} data-testid="sla-work-end" /></Field>
        <Field label="Saat dilimi"><Input value={sla.timezone} onChange={(e) => set("timezone", e.target.value)} /></Field>
      </div>
      <Field label="Çalışma günleri">
        <div className="flex flex-wrap gap-2">
          {WEEKDAYS.map((d, i) => (
            <label key={d} className="flex items-center gap-1.5 text-xs">
              <Checkbox checked={sla.work_days.includes(i)} onCheckedChange={() => set("work_days", sla.work_days.includes(i) ? sla.work_days.filter((x) => x !== i) : [...sla.work_days, i].sort())} />{d.slice(0, 3)}
            </label>
          ))}
        </div>
      </Field>
      <Field label="Tatil günleri" hint="YYYY-AA-GG, virgülle ayırın">
        <Input value={sla.holidays.join(", ")} onChange={(e) => set("holidays", e.target.value.split(",").map((x) => x.trim()).filter(Boolean))} data-testid="sla-holidays" />
      </Field>
      <div className="border rounded-md overflow-hidden">
        <div className="grid grid-cols-3 text-xs uppercase tracking-wider text-muted-foreground bg-secondary/40 px-3 py-2"><span>Öncelik</span><span>İlk yanıt (dk)</span><span>Teslim (iş dk)</span></div>
        {["P1", "P2", "P3", "P4"].map((p) => (
          <div key={p} className="grid grid-cols-3 gap-2 px-3 py-2 items-center border-t">
            <span className="font-mono">{p}</span>
            <Input type="number" value={sla.policies[p].response_minutes} onChange={(e) => setPol(p, "response_minutes", e.target.value)} data-testid={`sla-${p}-response`} />
            <Input type="number" value={sla.policies[p].resolution_minutes} onChange={(e) => setPol(p, "resolution_minutes", e.target.value)} data-testid={`sla-${p}-resolution`} />
          </div>
        ))}
      </div>
    </div>
  );
}

const DEFAULT_SLA = {
  enabled: true, timezone: "Europe/Istanbul", work_start: 9, work_end: 18, work_days: [0, 1, 2, 3, 4], holidays: [],
  policies: { P1: { response_minutes: 30, resolution_minutes: 240 }, P2: { response_minutes: 60, resolution_minutes: 960 }, P3: { response_minutes: 240, resolution_minutes: 2700 }, P4: { response_minutes: 480, resolution_minutes: 5400 } },
};

function CreateClient({ open, onOpenChange, onDone, staff }) {
  const api = useApi();
  const [f, setF] = useState({ name: "", sector: "", contract_note: "", account_owner_user_id: "", team_user_ids: [], sla: DEFAULT_SLA });
  const save = async () => {
    try {
      await api.post("/clients", { ...f, account_owner_user_id: f.account_owner_user_id || null });
      toast.success("Müşteri oluşturuldu");
      onOpenChange(false);
      onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Yeni müşteri</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Müşteri adı"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="client-name-input" /></Field>
            <Field label="Sektör"><Input value={f.sector} onChange={(e) => setF({ ...f, sector: e.target.value })} data-testid="client-sector-input" /></Field>
          </div>
          <Field label="Sözleşme notu"><Textarea value={f.contract_note} onChange={(e) => setF({ ...f, contract_note: e.target.value })} /></Field>
          <Field label="Müşteri sorumlusu">
            <Select value={f.account_owner_user_id} onValueChange={(v) => setF({ ...f, account_owner_user_id: v })}>
              <SelectTrigger data-testid="client-owner-select"><SelectValue placeholder="Seçin" /></SelectTrigger>
              <SelectContent>{staff.map((s) => <SelectItem key={s.user_id} value={s.user_id}>{s.name}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Ekip (bu müşteriyi görebilecek ajans personeli)"><StaffPicker staff={staff} value={f.team_user_ids} onChange={(v) => setF({ ...f, team_user_ids: v })} /></Field>
          <Field label="SLA profili"><SlaEditor sla={f.sla} onChange={(sla) => setF({ ...f, sla })} /></Field>
        </div>
        <DialogFooter><Button onClick={save} disabled={!f.name.trim()} data-testid="client-create-submit">Oluştur</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ClientDetail({ id, onClose, staff, onChanged, onDelete }) {
  const api = useApi();
  const { can } = useWorkspace();
  const isAdmin = can("client:manage");
  const { data: c, reload } = useLoad(async () => (await api.get(`/clients/${id}`)).data, [id]);
  const { data: members, reload: reloadMembers } = useLoad(async () => (await api.get("/members", { params: { client_id: id } })).data, [id]);
  const [inv, setInv] = useState({ email: "", role: "client_approver" });
  const [edit, setEdit] = useState(null);
  const invite = async () => {
    try {
      await api.post("/members", { ...inv, client_id: id });
      toast.success("Davet e-postası gönderildi");
      setInv({ email: "", role: "client_approver" });
      reloadMembers();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const save = async () => {
    try {
      await api.patch(`/clients/${id}`, edit);
      toast.success("Kaydedildi");
      setEdit(null);
      reload();
      onChanged();
    } catch (e) { toast.error(errMsg(e)); }
  };
  if (!c) return null;
  const nameOf = (uid) => staff.find((s) => s.user_id === uid)?.name || "—";
  return (
    <div className="space-y-6 mt-6">
      <div className="flex flex-wrap items-center gap-2"><span className="text-xs text-muted-foreground">Portal erişimi:</span><StatusBadge status={c.status} /><Tone>{c.sector || "Sektör yok"}</Tone></div>
      {edit ? (
        <div className="space-y-4">
          <Field label="Müşteri adı"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
          <Field label="Ekip"><StaffPicker staff={staff} value={edit.team_user_ids} onChange={(v) => setEdit({ ...edit, team_user_ids: v })} /></Field>
          <Field label="SLA profili"><SlaEditor sla={edit.sla} onChange={(sla) => setEdit({ ...edit, sla })} /></Field>
          <Field label="Durum">
            <Select value={edit.status} onValueChange={(v) => setEdit({ ...edit, status: v })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="active">Aktif</SelectItem><SelectItem value="suspended">Askıya al</SelectItem></SelectContent>
            </Select>
          </Field>
          <div className="flex gap-2"><Button onClick={save} data-testid="client-save-btn">Kaydet</Button><Button variant="ghost" onClick={() => setEdit(null)}>Vazgeç</Button></div>
        </div>
      ) : (
        <Panel title="Hesap & SLA" action={can("client:manage") && <Button size="sm" variant="outline" onClick={() => setEdit({ name: c.name, team_user_ids: c.team_user_ids || [], sla: c.sla, status: c.status })} data-testid="client-edit-btn">Düzenle</Button>}>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-xs text-muted-foreground">Sorumlu</dt><dd>{nameOf(c.account_owner_user_id)}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Ekip</dt><dd>{(c.team_user_ids || []).map(nameOf).join(", ") || "—"}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Mesai</dt><dd className="font-mono">{c.sla.work_start}:00–{c.sla.work_end}:00 · {c.sla.timezone}</dd></div>
            <div><dt className="text-xs text-muted-foreground">P1 SLA</dt><dd className="font-mono">{c.sla.policies.P1.response_minutes} dk / {c.sla.policies.P1.resolution_minutes} dk</dd></div>
          </dl>
        </Panel>
      )}
      <Panel title="Müşteri kullanıcıları" testid="client-members">
        {(members || []).filter((m) => m.side === "client").map((m) => (
          <div key={m.id} className="flex items-center justify-between py-2 border-b last:border-0 text-sm">
            <div className="min-w-0"><p className="truncate">{m.name}</p><p className="text-xs text-muted-foreground">{ROLE_LABELS[m.role]}</p></div>
            <StatusBadge status={m.status} />
          </div>
        ))}
        {can("member:invite_client") && (
          <div className="flex flex-col sm:flex-row gap-2 mt-4">
            <Input placeholder="e-posta@musteri.com" value={inv.email} onChange={(e) => setInv({ ...inv, email: e.target.value })} data-testid="client-invite-email" />
            <Select value={inv.role} onValueChange={(v) => setInv({ ...inv, role: v })}>
              <SelectTrigger className="sm:w-56" data-testid="client-invite-role"><SelectValue /></SelectTrigger>
              <SelectContent>{CLIENT_ROLES.map((r) => <SelectItem key={r} value={r}>{ROLE_LABELS[r]}</SelectItem>)}</SelectContent>
            </Select>
            <Button onClick={invite} disabled={!inv.email} data-testid="client-invite-btn">Davet et</Button>
          </div>
        )}
      </Panel>
      {isAdmin && (
        <div className="pt-2 border-t">
          <Button variant="ghost" size="sm" className="text-red-500 hover:text-red-600 hover:bg-red-500/10" onClick={() => onDelete(id)} data-testid="client-detail-delete-btn">
            <Trash2 className="w-4 h-4 mr-2" />Müşteriyi sil
          </Button>
        </div>
      )}
    </div>
  );
}

export default function Clients() {
  const api = useApi();
  const { can } = useWorkspace();
  const isAdmin = can("client:manage");
  const staff = useStaff();
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(null);
  const [delId, setDelId] = useState(null);
  const { data, reload } = useLoad(async () => (await api.get("/clients")).data, []);
  const closeDel = useCallback((o) => { if (!o) setDelId(null); }, []);
  const afterDelete = () => { setSel(null); reload(); };
  return (
    <div>
      <PageHeader title="Müşteriler" subtitle="Müşteri hesapları, sözleşme/SLA profilleri ve kullanıcılar.">
        {can("client:manage") && <Button onClick={() => setOpen(true)} data-testid="new-client-btn"><Plus className="w-4 h-4 mr-2" />Yeni müşteri</Button>}
      </PageHeader>
      {data && !data.length && <Empty>Henüz müşteri yok.</Empty>}
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data || []).map((c) => (
          <div key={c.id} role="button" tabIndex={0} onClick={() => setSel(c.id)} onKeyDown={(e) => e.key === "Enter" && setSel(c.id)} className="cursor-pointer text-left bg-card border rounded-xl p-5 hover:border-primary transition-colors fade-up" data-testid={`client-card-${c.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0"><h3 className="font-semibold text-lg truncate">{c.name}</h3><p className="text-xs text-muted-foreground">{c.sector || "—"}</p></div>
              <div className="flex items-center gap-1">
                <StatusBadge status={c.status} />
                {isAdmin && (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild onClick={(e) => e.stopPropagation()}>
                      <Button variant="ghost" size="icon" className="h-8 w-8" data-testid={`client-menu-${c.id}`}><MoreHorizontal className="w-4 h-4" /></Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end" onClick={(e) => e.stopPropagation()}>
                      <DropdownMenuItem className="text-red-500 focus:text-red-600" onSelect={() => setDelId(c.id)} data-testid={`client-delete-${c.id}`}>
                        <Trash2 className="w-4 h-4 mr-2" />Müşteriyi sil
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                )}
              </div>
            </div>
            <div className="flex gap-6 mt-5 text-sm">
              <div><p className="font-heading text-2xl font-bold">{c.open_tasks}</p><p className="text-xs text-muted-foreground">Açık görev</p></div>
              <div><p className="font-heading text-2xl font-bold">{c.open_requests}</p><p className="text-xs text-muted-foreground">Açık talep</p></div>
            </div>
          </div>
        ))}
      </div>
      <CreateClient open={open} onOpenChange={setOpen} onDone={reload} staff={staff} />
      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)}>
        <SheetContent className="w-full sm:max-w-xl overflow-y-auto">
          <SheetHeader><SheetTitle>{data?.find((c) => c.id === sel)?.name}</SheetTitle></SheetHeader>
          {sel && <ClientDetail id={sel} staff={staff} onChanged={reload} onDelete={setDelId} />}
        </SheetContent>
      </Sheet>
      <DeleteClientDialog clientId={delId} onOpenChange={closeDel} onDeleted={afterDelete} />
    </div>
  );
}
