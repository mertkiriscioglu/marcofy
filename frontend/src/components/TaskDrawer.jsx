import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "./ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { StatusBadge, PriorityBadge, VisibilityBadge, Field, FileList, Comments } from "./common";
import { TASK_STATUS, TRANSITIONS, PRIORITIES, toLocalInput, fromLocalInput } from "../lib/labels";

export default function TaskDrawer({ taskId, onClose, onChanged, staff }) {
  const api = useApi();
  const { can, ctx } = useWorkspace();
  const { data: t, reload, setData } = useLoad(async () => (taskId ? (await api.get(`/tasks/${taskId}`)).data : null), [taskId]);
  const [f, setF] = useState(null);
  const [sub, setSub] = useState("");
  const full = can("task:update_all");
  const addSub = async () => {
    try {
      await api.post("/tasks", { project_id: t.project_id, parent_task_id: t.id, title: sub, visibility: t.visibility, priority: t.priority });
      setSub("");
      toast.success("Alt görev eklendi");
      reload();
      onChanged?.();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const remove = async () => {
    if (!window.confirm("Bu görev silinsin mi? (Arşivlenir, denetim kaydı korunur)")) return;
    try { await api.delete(`/tasks/${t.id}`); toast.success("Görev silindi"); onChanged?.(); onClose(); } catch (e) { toast.error(errMsg(e)); }
  };
  useEffect(() => {
    if (t) setF({ title: t.title, description: t.description || "", internal_notes: t.internal_notes || "", assignee_id: t.assignee_id || "", priority: t.priority, due_at: toLocalInput(t.due_at), visibility: t.visibility, requires_approval: !!t.requires_approval });
  }, [t]);

  const patch = async (body) => {
    try {
      const { data } = await api.patch(`/tasks/${t.id}`, { ...body, version: t.version });
      setData({ ...t, ...data });
      toast.success("Görev güncellendi");
      onChanged?.();
    } catch (e) {
      toast.error(errMsg(e));
      if (e?.response?.status === 409) reload();
    }
  };
  const saveDetails = () => {
    const body = full
      ? { title: f.title, description: f.description, internal_notes: f.internal_notes, assignee_id: f.assignee_id || null, priority: f.priority, due_at: fromLocalInput(f.due_at), visibility: f.visibility, requires_approval: f.requires_approval }
      : { description: f.description, internal_notes: f.internal_notes };
    patch(body);
  };

  return (
    <Sheet open={!!taskId} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full sm:max-w-2xl overflow-y-auto" data-testid="task-drawer">
        {t && f && (
          <>
            <SheetHeader>
              <p className="text-xs text-muted-foreground" data-testid="task-breadcrumb">{t.client_name} / {t.project_name} · <span className="font-mono text-primary">{t.number}</span></p>
              <SheetTitle className="text-2xl">{t.title}</SheetTitle>
            </SheetHeader>
            <div className="flex flex-wrap gap-2 mt-3">
              <StatusBadge status={t.status} testid="task-status-badge" /><PriorityBadge p={t.priority} />
              {ctx.side === "agency" && <VisibilityBadge v={t.visibility} />}
              {t.requires_approval && <StatusBadge status="pending" />}
            </div>
            {can("task:update") && TRANSITIONS[t.status]?.length > 0 && (
              <div className="flex flex-wrap gap-2 mt-4" data-testid="task-transitions">
                {TRANSITIONS[t.status].map((s) => (
                  <Button key={s} size="sm" variant="outline" onClick={() => patch({ status: s })} data-testid={`task-move-${s}`}>→ {TASK_STATUS[s]}</Button>
                ))}
              </div>
            )}
            <Tabs defaultValue="general" className="mt-6">
              <TabsList>
                <TabsTrigger value="general" data-testid="task-tab-general">Genel Bilgiler</TabsTrigger>
                {ctx.side === "agency" && <TabsTrigger value="internal" data-testid="task-tab-internal">Ajans İçi Notlar</TabsTrigger>}
                <TabsTrigger value="files" data-testid="task-tab-files">Dosyalar</TabsTrigger>
                <TabsTrigger value="activity" data-testid="task-tab-activity">Yorumlar</TabsTrigger>
              </TabsList>
              <TabsContent value="general" className="space-y-4 mt-4">
                {full && <Field label="Başlık"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="task-title-input" /></Field>}
                <Field label="Açıklama"><Textarea rows={4} value={f.description} disabled={!can("task:update")} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="task-description-input" /></Field>
                {full && (
                  <div className="grid sm:grid-cols-2 gap-3">
                    <Field label="Atanan">
                      <Select value={f.assignee_id || "none"} onValueChange={(v) => setF({ ...f, assignee_id: v === "none" ? "" : v })}>
                        <SelectTrigger data-testid="task-assignee-select"><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="none">Atanmadı</SelectItem>{staff.map((s) => <SelectItem key={s.user_id} value={s.user_id}>{s.name}</SelectItem>)}</SelectContent>
                      </Select>
                    </Field>
                    <Field label="Öncelik">
                      <Select value={f.priority} onValueChange={(v) => setF({ ...f, priority: v })}>
                        <SelectTrigger data-testid="task-priority-select"><SelectValue /></SelectTrigger>
                        <SelectContent>{Object.entries(PRIORITIES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                      </Select>
                    </Field>
                    <Field label="Teslim tarihi"><Input type="datetime-local" value={f.due_at} onChange={(e) => setF({ ...f, due_at: e.target.value })} data-testid="task-due-input" /></Field>
                    <Field label="Görünürlük">
                      <Select value={f.visibility} onValueChange={(v) => setF({ ...f, visibility: v })}>
                        <SelectTrigger data-testid="task-visibility-select"><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="internal">Yalnızca ajans</SelectItem><SelectItem value="client">Müşteriye açık</SelectItem></SelectContent>
                      </Select>
                    </Field>
                  </div>
                )}
                {!full && <p className="text-sm text-muted-foreground">Atanan: {t.assignee_name || "—"} · Teslim: {t.due_at ? new Date(t.due_at).toLocaleString("tr-TR") : "—"}</p>}
                {t.subtasks?.length > 0 && (
                  <div><p className="text-xs uppercase tracking-wider text-muted-foreground mb-2">Alt görevler</p>
                    {t.subtasks.map((s) => <div key={s.id} className="flex justify-between text-sm py-1.5 border-b"><span>{s.title}</span><StatusBadge status={s.status} /></div>)}
                  </div>
                )}
                {can("task:create") && !t.parent_task_id && (
                  <div className="flex gap-2">
                    <Input placeholder="Alt görev ekle…" value={sub} onChange={(e) => setSub(e.target.value)} data-testid="subtask-input" />
                    <Button variant="outline" disabled={!sub.trim()} onClick={addSub} data-testid="subtask-add-btn">Ekle</Button>
                  </div>
                )}
                <div className="flex justify-between">
                  {can("task:update") && <Button onClick={saveDetails} data-testid="task-save-btn">Kaydet</Button>}
                  {can("task:delete") && <Button variant="ghost" className="text-red-600" onClick={remove} data-testid="task-delete-btn">Görevi sil</Button>}
                </div>
              </TabsContent>
              {ctx.side === "agency" && (
                <TabsContent value="internal" className="space-y-3 mt-4">
                  <p className="text-xs text-violet-700">Bu notlar müşteri portalında ve API yanıtlarında asla gösterilmez.</p>
                  <Textarea rows={6} value={f.internal_notes} onChange={(e) => setF({ ...f, internal_notes: e.target.value })} data-testid="task-internal-notes-input" />
                  {can("task:update") && <Button onClick={saveDetails} data-testid="task-save-notes-btn">Notları kaydet</Button>}
                </TabsContent>
              )}
              <TabsContent value="files" className="mt-4"><FileList entityType="task" entityId={t.id} allowUpload={ctx.side === "agency"} /></TabsContent>
              <TabsContent value="activity" className="mt-4"><Comments entityType="task" entityId={t.id} /></TabsContent>
            </Tabs>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
