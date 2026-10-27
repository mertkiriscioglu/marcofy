import { useState } from "react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { useApi, useLoad } from "../lib/workspace";
import { PageHeader } from "../components/common";
import { fmtDateTime, ROLE_LABELS } from "../lib/labels";

const TYPES = { task: "Görev", membership: "Üyelik", approval: "Onay", request: "Talep", client: "Müşteri", project: "Proje", content_item: "İçerik", campaign: "Kampanya", file: "Dosya", agency: "Ajans" };
const fmt = (o) => (o ? Object.entries(o).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(", ") : "");

export default function Audit() {
  const api = useApi();
  const [type, setType] = useState("");
  const { data } = useLoad(async () => (await api.get("/audit", { params: type ? { entity_type: type } : {} })).data, [type]);
  return (
    <div>
      <PageHeader title="Denetim Kayıtları" subtitle="Görev, üyelik, onay, rol, aciliyet ve görünürlük değişiklikleri. Kayıtlar değiştirilemez; hassas alanlar maskelenir.">
        <Select value={type || "all"} onValueChange={(v) => setType(v === "all" ? "" : v)}>
          <SelectTrigger className="w-44" data-testid="audit-type-filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Tüm kayıtlar</SelectItem>{Object.entries(TYPES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
        </Select>
      </PageHeader>
      <div className="bg-card border rounded-xl overflow-x-auto">
        <Table data-testid="audit-table">
          <TableHeader><TableRow><TableHead>Zaman</TableHead><TableHead>Kişi</TableHead><TableHead>Kayıt</TableHead><TableHead>İşlem</TableHead><TableHead>Önce</TableHead><TableHead>Sonra</TableHead></TableRow></TableHeader>
          <TableBody>
            {(data || []).map((e) => (
              <TableRow key={e.id}>
                <TableCell className="whitespace-nowrap text-xs">{fmtDateTime(e.at)}</TableCell>
                <TableCell className="text-xs">{e.actor_name}<br /><span className="text-muted-foreground">{ROLE_LABELS[e.actor_role]}</span></TableCell>
                <TableCell className="text-xs">{TYPES[e.entity_type] || e.entity_type}<br /><span className="font-mono text-muted-foreground">{e.entity_id.slice(0, 8)}</span></TableCell>
                <TableCell className="font-mono text-xs text-primary">{e.action}</TableCell>
                <TableCell className="text-xs text-muted-foreground max-w-xs truncate">{fmt(e.old)}</TableCell>
                <TableCell className="text-xs max-w-xs truncate">{fmt(e.new)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
