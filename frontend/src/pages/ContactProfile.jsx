import { useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Upload } from "lucide-react";
import { toast } from "sonner";
import { Panel, Tone, StatusBadge } from "../components/common";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { fmtDateTime } from "../lib/labels";
import { useCustomerSettings, contactSpec, AuthImage, Initials } from "../components/customers/shared";
import { tr } from "./CustomerProfile";

export default function ContactProfile() {
  const { id, ctid } = useParams();
  const api = useApi();
  const { t } = useLang();
  const { can } = useWorkspace();
  const settings = useCustomerSettings();
  const ref = useRef();
  const { data, error, reload } = useLoad(async () => (await api.get(`/customers/${id}/contacts/${ctid}`)).data, [id, ctid]);
  if (error) return <p className="text-sm text-red-600" data-testid="contact-error">{error}</p>;
  if (!data) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  const c = data.contact;
  const upload = async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try { await api.post(`/customers/${id}/contacts/${ctid}/photo`, fd); reload(); } catch (err) { toast.error(errMsg(err)); } finally { e.target.value = ""; }
  };
  const fields = contactSpec(t, settings).filter(([k]) => !["first_name", "last_name", "roles", "is_primary"].includes(k));
  const show = (k, v) => {
    if (typeof v === "boolean") return v ? "✓" : "—";
    if (!v) return "—";
    const pre = { language: "lang", channel: "ch", decision_authority: "da", status: "cs" }[k];
    return pre ? t(`${pre}.${v}`) : v;
  };
  return (
    <div className="max-w-5xl">
      <Link to={`/a/clients/${id}`} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground mb-4" data-testid="back-to-customer"><ArrowLeft className="w-4 h-4" />{data.customer.name}</Link>
      <div className="flex items-center gap-5 mb-8">
        <div className="relative group">
          <AuthImage key={c.photo_blob_id} src={c.photo_blob_id ? `/customers/${id}/contacts/${ctid}/photo` : null} className="w-20 h-20 rounded-full object-cover border" fallback={<Initials name={c.full_name} className="w-20 h-20 text-2xl rounded-full" />} />
          {can("client:manage") && (
            <button onClick={() => ref.current.click()} className="absolute inset-0 rounded-full bg-black/50 text-white opacity-0 group-hover:opacity-100 grid place-items-center transition-opacity" data-testid="photo-upload-btn"><Upload className="w-5 h-5" /></button>
          )}
          <input ref={ref} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={upload} data-testid="photo-upload-input" />
        </div>
        <div>
          <h1 className="text-3xl font-bold tracking-tight" data-testid="page-title">{c.full_name}</h1>
          <p className="text-sm text-muted-foreground">{[c.job_title, c.department, data.customer.name].filter(Boolean).join(" · ")}</p>
          <div className="flex flex-wrap gap-1 mt-2">
            {c.is_primary && <Tone tone="amber">{t("prof.primary")}</Tone>}
            {(c.roles || []).map((r) => <Tone key={r}>{t(`role.${r}`)}</Tone>)}
          </div>
        </div>
      </div>
      <div className="grid lg:grid-cols-3 gap-6">
        <Panel title={t("ct.business")} className="lg:col-span-2" testid="contact-info">
          <dl className="grid sm:grid-cols-2 gap-4 text-sm">
            {fields.map(([k, type]) => <div key={k} className={type === "textarea" ? "sm:col-span-2" : ""}><dt className="text-xs text-muted-foreground">{t(`c.${k}`)}</dt><dd className="break-words whitespace-pre-wrap">{show(k, c[k])}</dd></div>)}
          </dl>
        </Panel>
        <div className="space-y-6">
          <Panel title={t("ct.portal")} testid="contact-portal">
            {data.portal_membership ? <div className="flex items-center gap-2 text-sm"><span>{t("ct.portalMember")}</span><StatusBadge status={data.portal_membership.status} /></div>
              : <p className="text-sm text-muted-foreground">{t("ct.noPortal")}</p>}
          </Panel>
          <Panel title={t("ct.timeline")} testid="contact-timeline">
            {!data.activity.length && <p className="text-sm text-muted-foreground">{t("prof.noActivity")}</p>}
            <ol className="space-y-2">{data.activity.map((a, i) => <li key={i} className="text-sm"><b>{a.actor_name}</b> · {tr(t, `act.${a.action}`, a.action)}<p className="text-xs text-muted-foreground">{fmtDateTime(a.at)}</p></li>)}</ol>
          </Panel>
          <p className="text-xs text-muted-foreground">{t("ct.later")}</p>
        </div>
      </div>
    </div>
  );
}
