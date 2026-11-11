import { useState } from "react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "../components/ui/sheet";
import { AgencyManage } from "../components/AgencyManage";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { PageHeader, Panel, Field, StatusBadge, Empty } from "../components/common";
import { fmtDateTime } from "../lib/labels";

export default function Platform() {
  const api = useApi();
  const { me } = useWorkspace();
  const { data, reload, error } = useLoad(async () => (await api.get("/platform/agencies")).data, []);
  const [f, setF] = useState({ name: "", timezone: "Europe/Istanbul", admin_email: "" });
  const [sel, setSel] = useState(null);
  const selected = (data || []).find((a) => a.id === sel);
  if (!me?.user.platform_role) return <Empty>Bu sayfa yalnızca platform yöneticilerine açıktır.</Empty>;
  const create = async () => {
    try {
      await api.post("/platform/agencies", f);
      toast.success("Yeni ajans (tenant) oluşturuldu; yönetici daveti bekliyor");
      setF({ name: "", timezone: "Europe/Istanbul", admin_email: "" });
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6">
      <PageHeader title="Platform Yönetimi" subtitle="Tenant (ajans) metadatası. Platform yöneticisi müşteri içeriklerine varsayılan olarak erişemez." />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <Panel title="Yeni ajans oluştur" testid="platform-create-agency">
        <div className="grid sm:grid-cols-4 gap-3 items-end">
          <Field label="Ajans adı"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="platform-agency-name" /></Field>
          <Field label="Saat dilimi"><Input value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} data-testid="platform-agency-timezone" /></Field>
          <Field label="İlk yönetici e-postası"><Input value={f.admin_email} onChange={(e) => setF({ ...f, admin_email: e.target.value })} data-testid="platform-agency-admin" /></Field>
          <Button onClick={create} disabled={!f.name || !f.admin_email} data-testid="platform-agency-create-btn">Oluştur</Button>
        </div>
      </Panel>
      <div className="bg-card border rounded-xl overflow-x-auto shadow-sm">
        <Table data-testid="platform-agencies-table">
          <TableHeader><TableRow><TableHead>Ajans</TableHead><TableHead>Saat dilimi</TableHead><TableHead>Durum</TableHead><TableHead className="text-right">Müşteri</TableHead><TableHead className="text-right">Aktif üye</TableHead><TableHead>Oluşturulma</TableHead></TableRow></TableHeader>
          <TableBody>
            {(data || []).map((a) => (
              <TableRow key={a.id} className="cursor-pointer" onClick={() => setSel(a.id)} data-testid={`platform-agency-row-${a.id}`}><TableCell className="font-medium">{a.name}</TableCell><TableCell>{a.timezone}</TableCell><TableCell><StatusBadge status={a.status} /></TableCell>
                <TableCell className="text-right font-mono">{a.clients}</TableCell><TableCell className="text-right font-mono">{a.members}</TableCell><TableCell className="text-xs">{fmtDateTime(a.created_at)}</TableCell></TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="text-xs text-muted-foreground">Düzenlemek, yöneticileri ve müşteri çalışma alanlarını yönetmek veya silmek için bir ajansa tıklayın.</p>
      <Sheet open={!!selected} onOpenChange={(o) => !o && setSel(null)}>
        <SheetContent className="w-full sm:max-w-xl overflow-y-auto" data-testid="platform-agency-sheet">
          <SheetHeader><SheetTitle>{selected?.name}</SheetTitle></SheetHeader>
          {selected && <AgencyManage agency={selected} onChanged={reload} onDeleted={() => { setSel(null); reload(); }} />}
        </SheetContent>
      </Sheet>
    </div>
  );
}
