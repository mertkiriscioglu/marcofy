import { useCallback, useRef, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { ArrowLeft, Upload, Plus, Pencil, Trash2, Star, Mail, Phone } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "../components/ui/dialog";
import { Panel, Empty, Tone } from "../components/common";
import { DeleteClientDialog } from "../components/DeleteClientDialog";
import { ClientDetail } from "./Clients";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { useStaff } from "../lib/options";
import { fmtDate, fmtDateTime } from "../lib/labels";
import { useCustomerSettings, SpecForm, companySpec, contactSpec, billingSpec, EMPTY_CONTACT, EMPTY_BILLING, CustStatus, Prio, AuthImage, Initials, clean } from "../components/customers/shared";

const NAV = [["prof.groupProfile", ["overview", "company", "contacts", "billing"]], ["prof.groupWork", ["workspace", "activity"]]];
export const tr = (t, k, fb) => { const v = t(k); return v === k ? fb : v; };

function FormDialog({ open, title, spec, prefix, initial, onClose, onSave, testid }) {
  const [v, setV] = useState(initial);
  const { t } = useLang();
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid={testid}>
        <DialogHeader><DialogTitle>{title}</DialogTitle></DialogHeader>
        <SpecForm spec={spec} value={v} onChange={setV} prefix={prefix} testPrefix={testid} />
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>{t("prof.cancel")}</Button>
          <Button onClick={() => onSave(v)} data-testid={`${testid}-save`}>{t("prof.save")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Header({ d, settings, admin, reload }) {
  const api = useApi();
  const { t } = useLang();
  const ref = useRef();
  const c = d.customer;
  const upload = async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try { await api.post(`/customers/${c.id}/logo`, fd); reload(); } catch (err) { toast.error(errMsg(err)); } finally { e.target.value = ""; }
  };
  return (
    <div className="flex flex-col md:flex-row md:items-center gap-5 mb-6 fade-up" data-testid="customer-header">
      <div className="relative group">
        <AuthImage key={c.logo_blob_id} src={c.has_logo ? `/customers/${c.id}/logo` : null} className="w-20 h-20 rounded-xl object-contain bg-secondary border" fallback={<Initials name={c.name} className="w-20 h-20 text-2xl" />} />
        {admin && (
          <button onClick={() => ref.current.click()} title={t("prof.uploadLogo")} className="absolute inset-0 rounded-xl bg-black/50 text-white opacity-0 group-hover:opacity-100 grid place-items-center transition-opacity" data-testid="logo-upload-btn">
            <Upload className="w-5 h-5" />
          </button>
        )}
        <input ref={ref} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={upload} data-testid="logo-upload-input" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs font-mono text-muted-foreground" data-testid="customer-code">{c.code}</p>
        <h1 className="text-3xl font-bold tracking-tight truncate" data-testid="page-title">{c.name}</h1>
        <div className="flex flex-wrap items-center gap-2 mt-2 text-sm">
          <CustStatus k={c.lifecycle_status} settings={settings} /><Prio k={c.priority} />
          {c.industry && <Tone>{c.industry}</Tone>}
          <span className="text-muted-foreground">{t("f.account_owner")}: {c.account_owner_name || "—"}</span>
          <span className="text-muted-foreground">· {t("prof.since")}: {fmtDate(c.acquired_on || c.created_at)}</span>
        </div>
      </div>
    </div>
  );
}

function Overview({ d }) {
  const { t } = useLang();
  const s = d.stats;
  const primary = d.contacts.find((x) => x.is_primary);
  const cards = [["activeProjects", s.active_projects], ["openTasks", s.open_tasks], ["overdue", s.overdue_tasks], ["openRequests", s.open_requests], ["pendingApprovals", s.pending_approvals], ["portalUsers", s.portal_users]];
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        {cards.map(([k, v]) => (
          <div key={k} className="bg-card border rounded-xl p-4" data-testid={`kpi-${k}`}>
            <p className="font-heading text-3xl font-bold">{v}</p><p className="text-xs text-muted-foreground mt-1">{t(`prof.${k}`)}</p>
          </div>
        ))}
      </div>
      <div className="grid lg:grid-cols-2 gap-6">
        <Panel title={t("prof.primary")}>
          {primary ? <ContactCard c={primary} cid={d.customer.id} /> : <p className="text-sm text-muted-foreground">{t("wiz.noContacts")}</p>}
        </Panel>
        <Panel title={t("prof.activity")}><Activity items={d.activity.slice(0, 8)} /></Panel>
      </div>
    </div>
  );
}

function Activity({ items }) {
  const { t } = useLang();
  if (!items.length) return <p className="text-sm text-muted-foreground">{t("prof.noActivity")}</p>;
  return (
    <ol className="space-y-3" data-testid="activity-list">
      {items.map((a, i) => (
        <li key={i} className="flex gap-3 text-sm">
          <span className="w-2 h-2 rounded-full bg-primary mt-1.5 shrink-0" />
          <div><p><b>{a.actor_name || "—"}</b> · {tr(t, `ent.${a.entity_type}`, a.entity_type)} · {tr(t, `act.${a.action}`, a.action)}</p><p className="text-xs text-muted-foreground">{fmtDateTime(a.at)}</p></div>
        </li>
      ))}
    </ol>
  );
}

function ContactCard({ c, cid, onEdit, onDelete }) {
  const { t } = useLang();
  return (
    <div className="border rounded-xl p-4 flex gap-3 bg-card" data-testid={`contact-card-${c.id}`}>
      <AuthImage src={c.photo_blob_id ? `/customers/${cid}/contacts/${c.id}/photo` : null} className="w-12 h-12 rounded-full object-cover" fallback={<Initials name={c.full_name} className="w-12 h-12 text-sm rounded-full" />} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <Link to={`/a/clients/${cid}/contacts/${c.id}`} className="font-semibold truncate hover:text-primary" data-testid={`contact-link-${c.id}`}>{c.full_name}</Link>
          {c.is_primary && <Star className="w-3.5 h-3.5 text-amber-500 fill-amber-500" />}
        </div>
        <p className="text-xs text-muted-foreground truncate">{[c.job_title, c.department].filter(Boolean).join(" · ") || "—"}</p>
        <div className="flex flex-wrap gap-1 mt-2">{(c.roles || []).slice(0, 4).map((r) => <Tone key={r}>{t(`role.${r}`)}</Tone>)}</div>
        <div className="flex flex-wrap gap-3 mt-2 text-xs text-muted-foreground">
          {c.email && <span className="flex items-center gap-1"><Mail className="w-3 h-3" />{c.email}</span>}
          {c.mobile_phone && <span className="flex items-center gap-1"><Phone className="w-3 h-3" />{c.mobile_phone}</span>}
        </div>
      </div>
      {onEdit && (
        <div className="flex flex-col gap-1">
          <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => onEdit(c)} data-testid={`contact-edit-${c.id}`}><Pencil className="w-4 h-4" /></Button>
          <Button size="icon" variant="ghost" className="h-8 w-8 text-red-500" onClick={() => onDelete(c)} data-testid={`contact-delete-${c.id}`}><Trash2 className="w-4 h-4" /></Button>
        </div>
      )}
    </div>
  );
}

function useCrud(path, reload) {
  const api = useApi();
  const { t } = useLang();
  return async (method, id, body) => {
    try {
      await api[method](id ? `${path}/${id}` : path, body);
      toast.success(t("prof.saved"));
      reload();
      return true;
    } catch (e) { toast.error(errMsg(e)); return false; }
  };
}

function Contacts({ d, settings, admin, reload }) {
  const { t } = useLang();
  const [edit, setEdit] = useState(null);
  const crud = useCrud(`/customers/${d.customer.id}/contacts`, reload);
  const save = async (v) => { if (await crud(edit.id ? "patch" : "post", edit.id, clean(v))) setEdit(null); };
  return (
    <Panel title={t("prof.contacts")} action={admin && <Button size="sm" onClick={() => setEdit(EMPTY_CONTACT)} data-testid="contact-add-btn"><Plus className="w-4 h-4 mr-1" />{t("wiz.addContact")}</Button>}>
      {!d.contacts.length && <Empty>{t("wiz.noContacts")}</Empty>}
      <div className="grid md:grid-cols-2 gap-3">
        {d.contacts.map((c) => <ContactCard key={c.id} c={c} cid={d.customer.id} onEdit={admin ? setEdit : null} onDelete={(x) => crud("delete", x.id)} />)}
      </div>
      {edit && <FormDialog open title={edit.id ? edit.full_name : t("wiz.addContact")} spec={contactSpec(t, settings)} prefix="c" initial={edit} onClose={() => setEdit(null)} onSave={save} testid="contact-form" />}
    </Panel>
  );
}

function Billing({ d, settings, admin, reload }) {
  const { t } = useLang();
  const [edit, setEdit] = useState(null);
  const crud = useCrud(`/customers/${d.customer.id}/billing`, reload);
  const save = async (v) => { if (await crud(edit.id ? "patch" : "post", edit.id, clean(v))) setEdit(null); };
  if (!d.billing_visible) return <Empty testid="billing-hidden">{t("prof.billingHidden")}</Empty>;
  return (
    <Panel title={t("prof.billing")} action={admin && <Button size="sm" onClick={() => setEdit(EMPTY_BILLING)} data-testid="billing-add-btn"><Plus className="w-4 h-4 mr-1" />{t("wiz.addBilling")}</Button>}>
      {!d.billing.length && <Empty>{t("wiz.noBilling")}</Empty>}
      <div className="grid md:grid-cols-2 gap-3">
        {d.billing.map((b) => (
          <div key={b.id} className="border rounded-xl p-4 text-sm space-y-1" data-testid={`billing-card-${b.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="font-semibold flex items-center gap-2">{b.company_name} {b.is_default && <Tone tone="blue">{t("prof.default")}</Tone>}</div>
              {admin && <div className="flex">
                <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => setEdit(b)} data-testid={`billing-edit-${b.id}`}><Pencil className="w-4 h-4" /></Button>
                <Button size="icon" variant="ghost" className="h-8 w-8 text-red-500" onClick={() => crud("delete", b.id)} data-testid={`billing-delete-${b.id}`}><Trash2 className="w-4 h-4" /></Button>
              </div>}
            </div>
            <p className="text-muted-foreground">{t("b.tax_id")}: {b.tax_id || "—"} · {b.tax_office || "—"}</p>
            <p className="text-muted-foreground">{b.currency} · {t(`pm.${b.payment_method || "other"}`)} · {b.payment_terms || "—"}</p>
            <p className="text-muted-foreground">{[b.address, b.city, b.country].filter(Boolean).join(", ") || "—"}</p>
          </div>
        ))}
      </div>
      {edit && <FormDialog open title={edit.id ? edit.company_name : t("wiz.addBilling")} spec={billingSpec(t, settings)} prefix="b" initial={edit} onClose={() => setEdit(null)} onSave={save} testid="billing-form" />}
    </Panel>
  );
}

function Company({ d, settings, staff, admin, reload }) {
  const api = useApi();
  const { t } = useLang();
  const [edit, setEdit] = useState(null);
  const spec = companySpec(t, settings, staff, false);
  const c = d.customer;
  const save = async () => {
    try {
      const body = Object.fromEntries(spec.map(([k]) => [k, edit[k] === "" ? null : edit[k]]).filter(([k, v]) => v !== undefined && !(v === null && ["name", "industry", "lifecycle_status", "priority"].includes(k))));
      await api.patch(`/customers/${c.id}`, body);
      toast.success(t("prof.saved"));
      setEdit(null);
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Panel title={t("prof.company")} action={admin && !edit && <Button size="sm" variant="outline" onClick={() => setEdit({ ...c })} data-testid="company-edit-btn"><Pencil className="w-4 h-4 mr-1" />{t("wiz.edit")}</Button>}>
      {edit ? (
        <>
          <SpecForm spec={spec} value={edit} onChange={setEdit} prefix="f" testPrefix="company-edit" />
          <div className="flex gap-2 mt-4"><Button onClick={save} data-testid="company-save-btn">{t("prof.save")}</Button><Button variant="ghost" onClick={() => setEdit(null)}>{t("prof.cancel")}</Button></div>
        </>
      ) : (
        <dl className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm" data-testid="company-info">
          <div><dt className="text-xs text-muted-foreground">{t("f.code")}</dt><dd className="font-mono">{c.code}</dd></div>
          {spec.filter(([k]) => k !== "account_owner_user_id").map(([k, type]) => {
            let v = c[k];
            if (Array.isArray(v)) v = v.join(", ");
            if (type === "date") v = v && fmtDate(v);
            if (k === "lifecycle_status") v = <CustStatus k={v} settings={settings} />;
            if (k === "priority") v = t(`cust.prio.${v}`);
            if (k === "company_size" && v) v = t(`size.${v}`);
            return <div key={k} className={type === "textarea" ? "sm:col-span-2 lg:col-span-3" : ""}><dt className="text-xs text-muted-foreground">{t(`f.${k}`)}</dt><dd className="whitespace-pre-wrap break-words">{v || "—"}</dd></div>;
          })}
        </dl>
      )}
    </Panel>
  );
}

export default function CustomerProfile() {
  const { id } = useParams();
  const api = useApi();
  const nav = useNavigate();
  const { t } = useLang();
  const { can } = useWorkspace();
  const admin = can("client:manage");
  const settings = useCustomerSettings();
  const staff = useStaff();
  const [tab, setTab] = useState("overview");
  const [delId, setDelId] = useState(null);
  const { data: d, error, reload } = useLoad(async () => (await api.get(`/customers/${id}`)).data, [id]);
  const closeDel = useCallback((o) => { if (!o) setDelId(null); }, []);
  if (error) return <Empty testid="customer-error">{error}</Empty>;
  if (!d) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  const props = { d, settings, staff, admin, reload };
  return (
    <div>
      <Link to="/a/clients" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground mb-4" data-testid="back-to-customers"><ArrowLeft className="w-4 h-4" />{t("prof.back")}</Link>
      <Header {...props} />
      <div className="flex flex-col lg:flex-row gap-6">
        <nav className="lg:w-56 shrink-0 flex lg:flex-col gap-4 overflow-x-auto" data-testid="customer-subnav">
          {NAV.map(([g, items]) => (
            <div key={g} className="flex lg:flex-col gap-1">
              <p className="hidden lg:block text-[11px] uppercase tracking-wider text-muted-foreground px-3 mb-1">{t(g)}</p>
              {items.filter((k) => k !== "billing" || d.billing_visible).map((k) => (
                <button key={k} onClick={() => setTab(k)} data-testid={`customer-tab-${k}`}
                  className={`text-left text-sm px-3 py-2 rounded-md whitespace-nowrap transition-colors ${tab === k ? "bg-primary/10 text-primary font-medium" : "text-muted-foreground hover:bg-secondary"}`}>{t(`prof.${k}`)}</button>
              ))}
            </div>
          ))}
        </nav>
        <div className="flex-1 min-w-0">
          {tab === "overview" && <Overview d={d} />}
          {tab === "company" && <Company {...props} />}
          {tab === "contacts" && <Contacts {...props} />}
          {tab === "billing" && <Billing {...props} />}
          {tab === "workspace" && <Panel><ClientDetail id={id} staff={staff} onChanged={reload} onDelete={setDelId} /></Panel>}
          {tab === "activity" && <Panel title={t("prof.activity")}><Activity items={d.activity} /></Panel>}
        </div>
      </div>
      <DeleteClientDialog clientId={delId} onOpenChange={closeDel} onDeleted={() => nav("/a/clients")} />
    </div>
  );
}
