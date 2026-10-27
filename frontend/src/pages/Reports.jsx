import { useState } from "react";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { useApi, useLoad, errMsg } from "../lib/workspace";
import { useClients } from "../lib/options";
import { PageHeader, Empty } from "../components/common";

const COLS = [["tasks_total", "Görev"], ["tasks_completed", "Tamamlanan"], ["tasks_overdue", "Geciken"], ["on_time_rate", "Zamanında %"],
  ["requests_total", "Talep"], ["requests_urgent", "Acil"], ["sla_rate", "SLA %"], ["avg_resolution_hours", "Ort. çözüm (s)"],
  ["approvals_approved", "Onay"], ["approvals_revision", "Revizyon"], ["first_pass_rate", "İlk seferde %"]];

export default function Reports() {
  const api = useApi();
  const clients = useClients();
  const [f, setF] = useState({ client_id: "", date_from: "", date_to: "" });
  const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v));
  const { data } = useLoad(async () => (await api.get("/reports/operations", { params })).data, [JSON.stringify(f)]);
  const exportCsv = async () => {
    try {
      const r = await api.get("/reports/operations.csv", { params, responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "operasyon-raporu.csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) { toast.error(errMsg(e)); }
  };
  const rows = data?.rows || [];
  const sum = (k) => rows.reduce((a, r) => a + (r[k] || 0), 0);
  return (
    <div>
      <PageHeader title="Raporlar" subtitle="İş, onay, SLA ve teslim verileri — müşteri ve tarih aralığına göre filtrelenebilir.">
        <Button onClick={exportCsv} data-testid="export-csv-btn"><Download className="w-4 h-4 mr-2" />CSV indir</Button>
      </PageHeader>
      <div className="flex flex-wrap gap-2 mb-6">
        <Select value={f.client_id || "all"} onValueChange={(v) => setF({ ...f, client_id: v === "all" ? "" : v })}>
          <SelectTrigger className="w-48" data-testid="report-client-filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Tüm müşteriler</SelectItem>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
        </Select>
        <Input type="date" className="w-44" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} data-testid="report-date-from" />
        <Input type="date" className="w-44" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} data-testid="report-date-to" />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {[["Toplam görev", sum("tasks_total")], ["Geciken", sum("tasks_overdue")], ["SLA karşılandı / aşıldı", `${sum("sla_met")} / ${sum("sla_breached")}`], ["Onaylanan içerik", sum("approvals_approved")]].map(([l, v]) => (
          <div key={l} className="bg-card border rounded-xl p-5"><p className="text-xs uppercase tracking-wider text-muted-foreground">{l}</p><p className="font-heading text-3xl font-bold mt-2">{v}</p></div>
        ))}
      </div>
      {data && !rows.length ? <Empty>Veri yok.</Empty> : (
        <div className="bg-card border rounded-xl overflow-x-auto">
          <Table data-testid="report-table">
            <TableHeader><TableRow><TableHead>Müşteri</TableHead>{COLS.map(([, l]) => <TableHead key={l} className="text-right">{l}</TableHead>)}</TableRow></TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.client_id} data-testid={`report-row-${r.client_id}`}>
                  <TableCell className="font-medium">{r.client_name}</TableCell>
                  {COLS.map(([k]) => <TableCell key={k} className="text-right font-mono">{r[k] ?? "—"}</TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
