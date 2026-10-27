import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Plus, LayoutGrid, List, CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useStaff, useProjects, useClients } from "../lib/options";
import { PageHeader, Field, StatusBadge, PriorityBadge, VisibilityBadge } from "../components/common";
import TaskDrawer from "../components/TaskDrawer";
import { KANBAN_COLS, TASK_STATUS, TRANSITIONS, PRIORITIES, fmtDate, fromLocalInput } from "../lib/labels";

function CreateTask({ open, onOpenChange, onDone, staff, defaultProject }) {
  const api = useApi();
  const projects = useProjects();
  const [f, setF] = useState({ project_id: defaultProject || "", title: "", assignee_id: "", priority: "P3", due_at: "", visibility: "internal", requires_approval: false });
  const save = async () => {
    try {
      await api.post("/tasks", { ...f, assignee_id: f.assignee_id || null, due_at: fromLocalInput(f.due_at) });
      toast.success("Görev oluşturuldu");
      onOpenChange(false);
      setF({ ...f, title: "" });
      onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader><DialogTitle>Yeni görev</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <Field label="Proje">
            <Select value={f.project_id} onValueChange={(v) => setF({ ...f, project_id: v })}>
              <SelectTrigger data-testid="task-project-select"><SelectValue placeholder="Proje seçin" /></SelectTrigger>
              <SelectContent>{projects.map((p) => <SelectItem key={p.id} value={p.id}>{p.client_name} · {p.name}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Başlık"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="task-new-title" /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Atanan">
              <Select value={f.assignee_id || "none"} onValueChange={(v) => setF({ ...f, assignee_id: v === "none" ? "" : v })}>
                <SelectTrigger data-testid="task-new-assignee"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="none">Atanmadı</SelectItem>{staff.map((s) => <SelectItem key={s.user_id} value={s.user_id}>{s.name}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Öncelik">
              <Select value={f.priority} onValueChange={(v) => setF({ ...f, priority: v })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(PRIORITIES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Teslim"><Input type="datetime-local" value={f.due_at} onChange={(e) => setF({ ...f, due_at: e.target.value })} data-testid="task-new-due" /></Field>
            <Field label="Görünürlük">
              <Select value={f.visibility} onValueChange={(v) => setF({ ...f, visibility: v })}>
                <SelectTrigger data-testid="task-new-visibility"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="internal">Yalnızca ajans</SelectItem><SelectItem value="client">Müşteriye açık</SelectItem></SelectContent>
              </Select>
            </Field>
          </div>
        </div>
        <DialogFooter><Button onClick={save} disabled={!f.project_id || !f.title.trim()} data-testid="task-create-submit">Oluştur</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const TaskCard = ({ t, onOpen, onDragStart }) => (
  <div draggable onDragStart={(e) => onDragStart(e, t)} onClick={() => onOpen(t.id)} data-testid={`task-card-${t.id}`}
    className="bg-background border rounded-lg p-3 cursor-pointer hover:border-primary/60 transition-colors space-y-2">
    <div className="flex items-center justify-between gap-2">
      <span className="font-mono text-[11px] text-primary">{t.number}</span><PriorityBadge p={t.priority} />
    </div>
    <p className="text-sm font-medium leading-snug">{t.title}</p>
    <div className="flex items-center justify-between text-xs text-muted-foreground">
      <span className="truncate">{t.assignee_name || "Atanmadı"}</span>
      <span className={t.due_at && new Date(t.due_at) < new Date() && t.status !== "completed" ? "text-red-400" : ""}>{t.due_at ? fmtDate(t.due_at) : ""}</span>
    </div>
  </div>
);

function Kanban({ tasks, onOpen, onMove }) {
  const [drag, setDrag] = useState(null);
  return (
    <div className="flex gap-4 overflow-x-auto pb-4" data-testid="kanban-board">
      {KANBAN_COLS.map((col) => {
        const items = tasks.filter((t) => t.status === col);
        const droppable = drag && TRANSITIONS[drag.status]?.includes(col);
        return (
          <div key={col} onDragOver={(e) => droppable && e.preventDefault()} onDrop={() => { if (droppable) onMove(drag, col); setDrag(null); }}
            className={`w-72 shrink-0 rounded-xl border p-3 transition-colors ${droppable ? "border-primary/60 bg-accent/30" : "bg-card/60"}`} data-testid={`kanban-col-${col}`}>
            <div className="flex items-center justify-between mb-3 px-1"><p className="text-sm font-semibold">{TASK_STATUS[col]}</p><span className="font-mono text-xs text-muted-foreground">{items.length}</span></div>
            <div className="space-y-2 min-h-16">{items.map((t) => <TaskCard key={t.id} t={t} onOpen={onOpen} onDragStart={(e, x) => setDrag(x)} />)}</div>
          </div>
        );
      })}
    </div>
  );
}

function MonthCalendar({ items, dateKey, render }) {
  const [cur, setCur] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const days = useMemo(() => {
    const start = new Date(cur);
    start.setDate(1 - ((cur.getDay() + 6) % 7));
    return Array.from({ length: 42 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
  }, [cur]);
  const key = (d) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
  const by = {};
  items.forEach((i) => { if (i[dateKey]) { const k = key(new Date(i[dateKey])); (by[k] = by[k] || []).push(i); } });
  return (
    <div className="bg-card border rounded-xl p-4" data-testid="month-calendar">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-semibold capitalize">{cur.toLocaleDateString("tr-TR", { month: "long", year: "numeric" })}</h3>
        <div className="flex gap-1">
          <Button size="icon" variant="ghost" onClick={() => setCur(new Date(cur.getFullYear(), cur.getMonth() - 1, 1))} data-testid="cal-prev"><ChevronLeft className="w-4 h-4" /></Button>
          <Button size="icon" variant="ghost" onClick={() => setCur(new Date(cur.getFullYear(), cur.getMonth() + 1, 1))} data-testid="cal-next"><ChevronRight className="w-4 h-4" /></Button>
        </div>
      </div>
      <div className="grid grid-cols-7 gap-px bg-border rounded-lg overflow-hidden text-xs">
        {["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"].map((d) => <div key={d} className="bg-card p-2 text-muted-foreground uppercase tracking-wider">{d}</div>)}
        {days.map((d) => {
          const today = key(d) === key(new Date());
          return (
            <div key={d.toISOString()} className={`bg-background min-h-24 p-1.5 ${d.getMonth() !== cur.getMonth() ? "opacity-40" : ""}`}>
              <p className={`text-[11px] mb-1 ${today ? "text-primary font-bold" : "text-muted-foreground"}`}>{d.getDate()}</p>
              <div className="space-y-1">{(by[key(d)] || []).slice(0, 4).map(render)}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
export { MonthCalendar };

export default function Tasks() {
  const api = useApi();
  const { can, ctx } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const staff = useStaff();
  const clients = useClients();
  const [view, setView] = useState("kanban");
  const [mine, setMine] = useState(!can("task:update_all"));
  const [filters, setFilters] = useState({ client_id: "", assignee_id: "", priority: "", q: "" });
  const [open, setOpen] = useState(false);
  const project = params.get("project") || "";
  const { data, reload, setData } = useLoad(async () => {
    const p = Object.fromEntries(Object.entries({ ...filters, project_id: project, mine: mine ? "true" : "" }).filter(([, v]) => v));
    return (await api.get("/tasks", { params: p })).data;
  }, [JSON.stringify(filters), project, mine]);
  const tasks = data || [];
  const taskId = params.get("task");
  const openTask = (id) => setParams((p) => { p.set("task", id); return p; });
  const closeTask = () => setParams((p) => { p.delete("task"); return p; });
  const move = async (t, status) => {
    setData(tasks.map((x) => (x.id === t.id ? { ...x, status } : x)));
    try {
      await api.patch(`/tasks/${t.id}`, { status, version: t.version });
      reload();
    } catch (e) {
      toast.error(errMsg(e));
      reload();
    }
  };
  const set = (k) => (v) => setFilters({ ...filters, [k]: v === "all" ? "" : v });

  return (
    <div>
      <PageHeader title={mine ? "Görevlerim" : "Tüm Görevler"} subtitle="Kanban, liste ve takvim aynı görevleri gösterir; her değişiklik tek kaynağa yazılır.">
        <Button variant={mine ? "default" : "outline"} onClick={() => setMine(!mine)} data-testid="task-mine-toggle">{mine ? "Yalnızca bana atananlar" : "Tüm görünür görevler"}</Button>
        <div className="flex border rounded-md p-0.5" data-testid="task-view-switch">
          {[["kanban", LayoutGrid, "Kanban"], ["list", List, "Liste"], ["calendar", CalendarDays, "Takvim"]].map(([k, Icon, l]) => (
            <Button key={k} size="sm" variant={view === k ? "secondary" : "ghost"} onClick={() => setView(k)} data-testid={`task-view-${k}`}><Icon className="w-4 h-4 mr-1" />{l}</Button>
          ))}
        </div>
        {can("task:create") && <Button onClick={() => setOpen(true)} data-testid="new-task-btn"><Plus className="w-4 h-4 mr-2" />Yeni görev</Button>}
      </PageHeader>
      <div className="flex flex-wrap gap-2 mb-6" data-testid="task-filters">
        <Input placeholder="Ara…" className="w-48" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} data-testid="task-filter-search" />
        {clients.length > 0 && (
          <Select value={filters.client_id || "all"} onValueChange={set("client_id")}>
            <SelectTrigger className="w-44" data-testid="task-filter-client"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="all">Tüm müşteriler</SelectItem>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
          </Select>
        )}
        <Select value={filters.assignee_id || "all"} onValueChange={set("assignee_id")}>
          <SelectTrigger className="w-44" data-testid="task-filter-assignee"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Tüm kişiler</SelectItem>{staff.map((s) => <SelectItem key={s.user_id} value={s.user_id}>{s.name}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={filters.priority || "all"} onValueChange={set("priority")}>
          <SelectTrigger className="w-36" data-testid="task-filter-priority"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Tüm öncelikler</SelectItem>{Object.entries(PRIORITIES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
        </Select>
        {project && <Button variant="outline" size="sm" onClick={() => setParams({})} data-testid="clear-project-filter">Proje filtresini kaldır</Button>}
      </div>
      {view === "kanban" && <Kanban tasks={tasks} onOpen={openTask} onMove={move} />}
      {view === "list" && (
        <div className="bg-card border rounded-xl overflow-x-auto">
          <Table data-testid="task-table">
            <TableHeader><TableRow><TableHead>No</TableHead><TableHead>Başlık</TableHead><TableHead>Durum</TableHead><TableHead>Öncelik</TableHead><TableHead>Atanan</TableHead><TableHead>Teslim</TableHead><TableHead>Görünürlük</TableHead></TableRow></TableHeader>
            <TableBody>
              {tasks.map((t) => (
                <TableRow key={t.id} className="cursor-pointer" onClick={() => openTask(t.id)} data-testid={`task-row-${t.id}`}>
                  <TableCell className="font-mono text-xs text-primary">{t.number}</TableCell><TableCell>{t.title}</TableCell>
                  <TableCell><StatusBadge status={t.status} /></TableCell><TableCell><PriorityBadge p={t.priority} /></TableCell>
                  <TableCell>{t.assignee_name || "—"}</TableCell><TableCell>{fmtDate(t.due_at)}</TableCell><TableCell><VisibilityBadge v={t.visibility} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {view === "calendar" && (
        <MonthCalendar items={tasks} dateKey="due_at" render={(t) => (
          <button key={t.id} onClick={() => openTask(t.id)} className="block w-full text-left truncate rounded px-1.5 py-0.5 bg-secondary hover:bg-accent text-[11px]">{t.title}</button>
        )} />
      )}
      <CreateTask open={open} onOpenChange={setOpen} onDone={reload} staff={staff} defaultProject={project} />
      <TaskDrawer taskId={taskId} onClose={closeTask} onChanged={reload} staff={staff} side={ctx.side} />
    </div>
  );
}
