import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, Plus, Trash2, Save } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Progress } from "../components/ui/progress";
import { PageHeader, Panel } from "../components/common";
import { useApi, useWorkspace, errMsg } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { useStaff } from "../lib/options";
import { useCustomerSettings, SpecForm, companySpec, contactSpec, billingSpec, EMPTY_CONTACT, EMPTY_BILLING, clean } from "../components/customers/shared";

const STEPS = ["company", "contacts", "billing", "review"];
const EMPTY = { company: { name: "", industry: "", lifecycle_status: "prospect", priority: "normal", tags: [], subsidiaries: [] }, contacts: [], billing: [] };

function missingOf(t, data) {
  const m = [];
  if ((data.company.name || "").trim().length < 2) m.push(t("f.name"));
  if (!(data.company.industry || "").trim()) m.push(t("f.industry"));
  if (!data.company.lifecycle_status) m.push(t("f.lifecycle_status"));
  data.contacts.forEach((c, i) => { if (!c.first_name?.trim() || !c.last_name?.trim()) m.push(`${t("wiz.step.contacts")} #${i + 1}`); });
  data.billing.forEach((b, i) => { if ((b.company_name || "").trim().length < 2) m.push(`${t("wiz.step.billing")} #${i + 1}`); });
  return m;
}

function ListStep({ items, onChange, spec, empty, addLabel, emptyLabel, testPrefix, prefix }) {
  return (
    <div className="space-y-4">
      {!items.length && <p className="text-sm text-muted-foreground">{emptyLabel}</p>}
      {items.map((it, i) => (
        <Panel key={i} title={`#${i + 1}`} testid={`${testPrefix}-${i}`}
          action={<Button size="icon" variant="ghost" className="text-red-500" onClick={() => onChange(items.filter((_, j) => j !== i))} data-testid={`${testPrefix}-remove-${i}`}><Trash2 className="w-4 h-4" /></Button>}>
          <SpecForm spec={spec} value={it} prefix={prefix} testPrefix={`${testPrefix}-${i}`} onChange={(v) => onChange(items.map((x, j) => (j === i ? v : x)))} />
        </Panel>
      ))}
      <Button variant="outline" onClick={() => onChange([...items, { ...empty }])} data-testid={`${testPrefix}-add`}><Plus className="w-4 h-4 mr-1" />{addLabel}</Button>
    </div>
  );
}

function Review({ data, t }) {
  const rows = [[t("f.name"), data.company.name], [t("f.industry"), data.company.industry], [t("f.lifecycle_status"), t(`cust.status.${data.company.lifecycle_status}`)],
    [t("f.city"), data.company.city], [t("wiz.step.contacts"), data.contacts.map((c) => `${c.first_name} ${c.last_name}`).join(", ")],
    [t("wiz.step.billing"), data.billing.map((b) => b.company_name).join(", ")]];
  return (
    <dl className="grid sm:grid-cols-2 gap-4 text-sm" data-testid="wizard-review">
      {rows.map(([k, v]) => <div key={k}><dt className="text-xs text-muted-foreground">{k}</dt><dd className="font-medium">{v || "—"}</dd></div>)}
    </dl>
  );
}

export default function CustomerNew() {
  const api = useApi();
  const nav = useNavigate();
  const { t } = useLang();
  const { can } = useWorkspace();
  const allowed = can("client:manage");
  const staff = useStaff();
  const [params] = useSearchParams();
  const [mode, setMode] = useState("quick");
  const [step, setStep] = useState(0);
  const [data, setData] = useState(EMPTY);
  const [draftId, setDraftId] = useState(params.get("draft"));
  const [busy, setBusy] = useState(false);
  const settings = useCustomerSettings();
  useEffect(() => {
    if (draftId && allowed) {
      api.get(`/customer-drafts/${draftId}`).then((r) => { setMode(r.data.mode); setStep(r.data.step); setData({ ...EMPTY, ...r.data.data }); })
        .catch((e) => { toast.error(errMsg(e)); setDraftId(null); });
    }
  }, []); // eslint-disable-line
  const steps = mode === "quick" ? ["company", "review"] : STEPS;
  const missing = useMemo(() => missingOf(t, data), [t, data]);
  const progress = Math.round(((step + 1) / steps.length) * 100);
  const setCompany = (company) => setData({ ...data, company });
  const saveDraft = async () => {
    try {
      const body = { mode, step, data };
      if (draftId) await api.put(`/customer-drafts/${draftId}`, body);
      else setDraftId((await api.post("/customer-drafts", body)).data.id);
      toast.success(t("wiz.draftSaved"));
    } catch (e) { toast.error(errMsg(e)); }
  };
  const create = async () => {
    setBusy(true);
    try {
      const body = { mode, draft_id: draftId, company: clean(data.company), contacts: mode === "quick" ? [] : data.contacts.map(clean), billing: mode === "quick" ? [] : data.billing.map(clean) };
      const r = await api.post("/customers", body);
      toast.success(`${t("wiz.created")} · ${r.data.code}`);
      nav(`/a/clients/${r.data.id}`);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const cur = steps[Math.min(step, steps.length - 1)];
  if (!allowed) return <Panel testid="wizard-no-permission"><p className="text-sm text-muted-foreground">{t("wiz.noPermission")}</p></Panel>;
  return (
    <div className="max-w-5xl">
      <PageHeader title={t("cust.new")} subtitle={t(mode === "quick" ? "wiz.quickHint" : "wiz.advancedHint")}>
        <div className="inline-flex border rounded-lg p-1" data-testid="wizard-mode">
          {["quick", "advanced"].map((m) => (
            <button key={m} onClick={() => { setMode(m); setStep(0); }} data-testid={`wizard-mode-${m}`}
              className={`px-3 py-1.5 text-sm rounded-md transition-colors ${mode === m ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}>{t(`wiz.${m}`)}</button>
          ))}
        </div>
      </PageHeader>
      <div className="mb-6 space-y-3">
        <div className="flex items-center justify-between text-xs text-muted-foreground"><span>{t("wiz.progress")}</span><span data-testid="wizard-progress">{progress}%</span></div>
        <Progress value={progress} />
        <ol className="flex flex-wrap gap-2" data-testid="wizard-steps">
          {steps.map((k, i) => (
            <li key={k}>
              <button onClick={() => setStep(i)} data-testid={`wizard-step-${k}`}
                className={`flex items-center gap-2 text-sm px-3 py-1.5 rounded-full border transition-colors ${i === step ? "border-primary text-primary bg-primary/5" : i < step ? "text-foreground" : "text-muted-foreground"}`}>
                <span className="w-5 h-5 rounded-full grid place-items-center text-[11px] bg-secondary">{i < step ? <Check className="w-3 h-3" /> : i + 1}</span>{t(`wiz.step.${k}`)}
              </button>
            </li>
          ))}
        </ol>
        {mode === "advanced" && <p className="text-xs text-muted-foreground">{t("wiz.later")}</p>}
      </div>
      <Panel testid={`wizard-panel-${cur}`}>
        {cur === "company" && <SpecForm spec={companySpec(t, settings, staff, mode === "quick")} value={data.company} onChange={setCompany} prefix="f" testPrefix="company" />}
        {cur === "contacts" && <ListStep items={data.contacts} onChange={(contacts) => setData({ ...data, contacts })} spec={contactSpec(t, settings)} empty={EMPTY_CONTACT}
          addLabel={t("wiz.addContact")} emptyLabel={t("wiz.noContacts")} testPrefix="contact" prefix="c" />}
        {cur === "billing" && <ListStep items={data.billing} onChange={(billing) => setData({ ...data, billing })} spec={billingSpec(t, settings)} empty={EMPTY_BILLING}
          addLabel={t("wiz.addBilling")} emptyLabel={t("wiz.noBilling")} testPrefix="billing" prefix="b" />}
        {cur === "review" && <Review data={data} t={t} />}
        {!!missing.length && (
          <div className="mt-6 border border-amber-200 bg-amber-50 rounded-lg p-3 text-sm text-amber-900" data-testid="wizard-missing">
            <b>{t("wiz.missing")}:</b> {missing.join(", ")}
          </div>
        )}
      </Panel>
      <div className="flex flex-wrap justify-between gap-2 mt-6">
        <Button variant="outline" onClick={saveDraft} data-testid="wizard-save-draft"><Save className="w-4 h-4 mr-1" />{t("wiz.saveDraft")}</Button>
        <div className="flex gap-2">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep(step - 1)} data-testid="wizard-back">{t("wiz.back")}</Button>
          {step < steps.length - 1
            ? <Button onClick={() => setStep(step + 1)} data-testid="wizard-next">{t("wiz.next")}</Button>
            : <Button onClick={create} disabled={busy || !!missing.length} data-testid="wizard-create">{t("wiz.create")}</Button>}
        </div>
      </div>
    </div>
  );
}
