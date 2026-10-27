import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Checkbox } from "../components/ui/checkbox";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useStaff, useClients } from "../lib/options";
import { PageHeader, Empty, Field, StatusBadge, VisibilityBadge } from "../components/common";
import { fmtDate } from "../lib/labels";

function CreateProject({ open, onOpenChange, onDone }) {
  const api = useApi();
  const clients = useClients();
  const staff = useStaff();
  const [f, setF] = useState({ client_id: "", name: "", description: "", visibility: "client", member_ids: [], start_date: "", end_date: "" });
  const save = async () => {
    try {
      await api.post("/projects", { ...f, start_date: f.start_date || null, end_date: f.end_date || null });
      toast.success("Proje oluşturuldu");
      onOpenChange(false);
      onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const toggle = (id) => setF({ ...f, member_ids: f.member_ids.includes(id) ? f.member_ids.filter((x) => x !== id) : [...f.member_ids, id] });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader><DialogTitle>Yeni proje</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <Field label="Müşteri">
            <Select value={f.client_id} onValueChange={(v) => setF({ ...f, client_id: v })}>
              <SelectTrigger data-testid="project-client-select"><SelectValue placeholder="Müşteri seçin" /></SelectTrigger>
              <SelectContent>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Proje adı"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="project-name-input" /></Field>
          <Field label="Açıklama"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Başlangıç"><Input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
            <Field label="Bitiş"><Input type="date" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
          </div>
          <Field label="Görünürlük">
            <Select value={f.visibility} onValueChange={(v) => setF({ ...f, visibility: v })}>
              <SelectTrigger data-testid="project-visibility-select"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="client">Müşteriye açık</SelectItem><SelectItem value="internal">Yalnızca ajans</SelectItem></SelectContent>
            </Select>
          </Field>
          <Field label="Proje üyeleri (uzmanlar yalnızca üyesi oldukları projeleri görür)">
            <div className="grid grid-cols-2 gap-2 max-h-36 overflow-y-auto border rounded-md p-2">
              {staff.map((s) => (
                <label key={s.user_id} className="flex items-center gap-2 text-sm"><Checkbox checked={f.member_ids.includes(s.user_id)} onCheckedChange={() => toggle(s.user_id)} />{s.name}</label>
              ))}
            </div>
          </Field>
        </div>
        <DialogFooter><Button onClick={save} disabled={!f.client_id || !f.name.trim()} data-testid="project-create-submit">Oluştur</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function Projects() {
  const api = useApi();
  const { can } = useWorkspace();
  const [open, setOpen] = useState(false);
  const { data, reload } = useLoad(async () => (await api.get("/projects")).data, []);
  return (
    <div>
      <PageHeader title="Projeler" subtitle="Müşteri bazlı projeler, ilerleme ve görünürlük.">
        {can("project:manage") && <Button onClick={() => setOpen(true)} data-testid="new-project-btn"><Plus className="w-4 h-4 mr-2" />Yeni proje</Button>}
      </PageHeader>
      {data && !data.length && <Empty>Henüz proje yok.</Empty>}
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data || []).map((p) => {
          const pct = p.task_count ? Math.round((p.done_count / p.task_count) * 100) : 0;
          return (
            <Link key={p.id} to={`/a/tasks?project=${p.id}`} className="bg-card border rounded-xl p-5 hover:border-primary transition-colors fade-up" data-testid={`project-card-${p.id}`}>
              <p className="text-xs text-muted-foreground">{p.client_name}</p>
              <h3 className="font-semibold text-lg mt-1">{p.name}</h3>
              <div className="flex flex-wrap gap-2 mt-3"><StatusBadge status={p.status} /><VisibilityBadge v={p.visibility} /></div>
              <div className="mt-5">
                <div className="flex justify-between text-xs mb-1"><span>{p.done_count}/{p.task_count} görev</span><span className="font-mono">{pct}%</span></div>
                <div className="h-1.5 rounded bg-secondary"><div className="h-full rounded bg-primary" style={{ width: `${pct}%` }} /></div>
              </div>
              <p className="text-xs text-muted-foreground mt-3">{fmtDate(p.start_date)} → {fmtDate(p.end_date)}</p>
              {can("project:manage") && (
                <button className="text-xs text-red-600 mt-3 hover:underline" data-testid={`project-delete-${p.id}`}
                  onClick={async (e) => { e.preventDefault(); if (!window.confirm("Proje ve görevleri arşivlensin mi?")) return; try { await api.delete(`/projects/${p.id}`); toast.success("Proje silindi"); reload(); } catch (err) { toast.error(errMsg(err)); } }}>Projeyi sil</button>
              )}
            </Link>
          );
        })}
      </div>
      <CreateProject open={open} onOpenChange={setOpen} onDone={reload} />
    </div>
  );
}
