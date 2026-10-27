import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { useApi, useLoad, useWorkspace } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { PageHeader } from "../components/common";
import { Team } from "./Settings";
import { ROLE_LABELS } from "../lib/labels";

export default function TeamPage() {
  const api = useApi();
  const { t } = useLang();
  const { ctx } = useWorkspace();
  const { data } = useLoad(async () => (await api.get("/team/workload")).data, []);
  const max = Math.max(1, ...(data || []).map((s) => s.open));
  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.team")} subtitle="Ekip üyelerinin açık, geciken ve incelemedeki iş yükü; görünür müşteri kapsamınıza göre hesaplanır." />
      <div className="bg-card border rounded-xl overflow-x-auto shadow-sm">
        <Table data-testid="workload-table">
          <TableHeader><TableRow><TableHead>Kişi</TableHead><TableHead>Rol</TableHead><TableHead className="w-1/3">Yük</TableHead><TableHead className="text-right">Açık</TableHead><TableHead className="text-right">Geciken</TableHead><TableHead className="text-right">İncelemede</TableHead></TableRow></TableHeader>
          <TableBody>
            {(data || []).map((s) => (
              <TableRow key={s.id} data-testid={`workload-row-${s.id}`}>
                <TableCell className="font-medium">{s.name}</TableCell>
                <TableCell className="text-xs text-muted-foreground">{ROLE_LABELS[s.role]}</TableCell>
                <TableCell><div className="h-2 rounded bg-secondary"><div className="h-full rounded bg-primary" style={{ width: `${(s.open / max) * 100}%` }} /></div></TableCell>
                <TableCell className="text-right font-mono">{s.open}</TableCell>
                <TableCell className={`text-right font-mono ${s.overdue ? "text-red-600" : ""}`}>{s.overdue}</TableCell>
                <TableCell className="text-right font-mono">{s.in_review}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {ctx.side === "agency" && <Team side="agency" />}
    </div>
  );
}
