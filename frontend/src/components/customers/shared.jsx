import { useEffect, useState } from "react";
import { Input } from "../ui/input";
import { Textarea } from "../ui/textarea";
import { Checkbox } from "../ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import { Field, Tone } from "../common";
import { useApi, useLoad } from "../../lib/workspace";
import { useLang } from "../../lib/i18n";

export const useCustomerSettings = () => {
  const api = useApi();
  return useLoad(async () => (await api.get("/customer-settings")).data, []).data;
};

export const statusLabel = (t, settings, k) =>
  settings?.custom_statuses?.find((s) => s.key === k)?.label || t(`cust.status.${k}`);

const STATUS_TONE = { prospect: "sky", negotiation: "amber", onboarding: "purple", active: "green", on_hold: "amber", inactive: "slate", lost: "red", archived: "slate" };
const PRIO_TONE = { low: "slate", normal: "blue", high: "amber", strategic: "purple", vip: "red" };

export function CustStatus({ k, settings }) {
  const { t } = useLang();
  return <Tone tone={STATUS_TONE[k] || "blue"} data-testid="customer-status-badge">{statusLabel(t, settings, k)}</Tone>;
}

export function Prio({ k }) {
  const { t } = useLang();
  return k ? <Tone tone={PRIO_TONE[k]}>{t(`cust.prio.${k}`)}</Tone> : null;
}

export function AuthImage({ src, alt = "", className, fallback }) {
  const api = useApi();
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let u = null;
    let off = false;
    setUrl(null);
    if (src) {
      api.get(src, { responseType: "blob" }).then((r) => { if (!off) { u = URL.createObjectURL(r.data); setUrl(u); } }).catch(() => {});
    }
    return () => { off = true; if (u) URL.revokeObjectURL(u); };
  }, [src, api]);
  return url ? <img src={url} alt={alt} className={className} /> : fallback;
}

export const Initials = ({ name, className = "w-12 h-12 text-base" }) => (
  <div className={`${className} rounded-lg bg-primary/10 text-primary grid place-items-center font-heading font-bold shrink-0`}>
    {(name || "?").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase()}
  </div>
);

export async function downloadFrom(api, url, params, fallbackName) {
  const r = await api.get(url, { params, responseType: "blob" });
  const m = /filename="?([^";]+)"?/.exec(r.headers["content-disposition"] || "");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data);
  a.download = m ? m[1] : fallbackName;
  a.click();
  const href = a.href;
  setTimeout(() => URL.revokeObjectURL(href), 1500);
}

// Spec-driven form: [key, type, options?, {required, span}]
export function SpecForm({ spec, value, onChange, prefix, errors = {}, testPrefix }) {
  const { t } = useLang();
  const set = (k, v) => onChange({ ...value, [k]: v });
  return (
    <div className="grid sm:grid-cols-2 gap-4">
      {spec.map(([k, type, opts, meta = {}]) => {
        const label = `${t(`${prefix}.${k}`)}${meta.required ? " *" : ""}`;
        const v = value[k];
        const tid = `${testPrefix}-${k}`;
        const err = errors[k] && <span className="text-xs text-red-600" data-testid={`${tid}-error`}>{errors[k]}</span>;
        const span = meta.span || ["textarea", "tags"].includes(type) ? "sm:col-span-2" : "";
        if (type === "check") {
          return (
            <label key={k} className={`flex items-center gap-2 text-sm pt-6 ${span}`}>
              <Checkbox checked={!!v} onCheckedChange={(c) => set(k, !!c)} data-testid={tid} />{label}
            </label>
          );
        }
        let input;
        if (type === "textarea") input = <Textarea value={v || ""} onChange={(e) => set(k, e.target.value)} data-testid={tid} />;
        else if (type === "select") {
          input = (
            <Select value={v || undefined} onValueChange={(x) => set(k, x)}>
              <SelectTrigger data-testid={tid}><SelectValue placeholder={t("f.select")} /></SelectTrigger>
              <SelectContent>{opts.map((o) => <SelectItem key={o.v} value={o.v}>{o.l}</SelectItem>)}</SelectContent>
            </Select>
          );
        } else if (type === "multi") {
          input = (
            <div className="flex flex-wrap gap-1.5" data-testid={tid}>
              {opts.map((o) => {
                const on = (v || []).includes(o.v);
                return (
                  <button type="button" key={o.v} onClick={() => set(k, on ? v.filter((x) => x !== o.v) : [...(v || []), o.v])}
                    className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${on ? "bg-primary text-primary-foreground border-primary" : "hover:border-primary"}`}
                    data-testid={`${tid}-${o.v}`}>{o.l}</button>
                );
              })}
            </div>
          );
        } else if (type === "tags") {
          input = <Input value={(v || []).join(", ")} onChange={(e) => set(k, e.target.value.split(",").map((x) => x.trimStart()))}
            onBlur={() => set(k, (v || []).map((x) => x.trim()).filter(Boolean))} list={opts ? `${tid}-list` : undefined} data-testid={tid} />;
        } else {
          input = <Input type={type} value={v ?? ""} onChange={(e) => set(k, type === "number" ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value)}
            list={opts ? `${tid}-list` : undefined} data-testid={tid} />;
        }
        return (
          <div key={k} className={span}>
            <Field label={label} hint={type === "tags" ? t("f.commaHint") : undefined}>{input}</Field>
            {opts && ["text", "tags"].includes(type) && <datalist id={`${tid}-list`}>{opts.map((o) => <option key={o} value={o} />)}</datalist>}
            {err}
          </div>
        );
      })}
    </div>
  );
}

const o = (t, pre, keys) => keys.map((k) => ({ v: k, l: t(`${pre}.${k}`) }));

export function companySpec(t, s, staff, quick) {
  const statuses = [...(s?.statuses || []).map((k) => ({ v: k, l: t(`cust.status.${k}`) })), ...(s?.custom_statuses || []).map((x) => ({ v: x.key, l: x.label }))];
  const req = { required: true };
  const base = [
    ["name", "text", null, req], ["industry", "text", s?.industries, req], ["lifecycle_status", "select", statuses, req],
    ["priority", "select", o(t, "cust.prio", s?.priorities || [])],
  ];
  if (quick) return [...base, ["city", "text"], ["account_owner_user_id", "select", staff.map((x) => ({ v: x.user_id, l: x.name }))]];
  return [
    ...base, ["legal_name", "text"], ["sub_industry", "text"], ["category", "text", s?.categories], ["company_type", "text"],
    ["customer_type", "text"], ["website", "url"], ["employees", "number"],
    ["company_size", "select", o(t, "size", ["micro", "small", "medium", "large", "enterprise"])], ["revenue_range", "text"],
    ["established_on", "date"], ["country", "text"], ["city", "text"], ["district", "text"], ["postal_code", "text"],
    ["phone", "tel"], ["email", "email"], ["parent_company", "text"], ["acquisition_source", "text", s?.sources],
    ["referred_by", "text"], ["acquired_on", "date"], ["account_owner_user_id", "select", staff.map((x) => ({ v: x.user_id, l: x.name }))],
    ["address", "textarea"], ["subsidiaries", "tags"], ["tags", "tags", s?.tags], ["description", "textarea"], ["internal_notes", "textarea"],
  ];
}

export function contactSpec(t, s) {
  return [
    ["first_name", "text", null, { required: true }], ["last_name", "text", null, { required: true }], ["job_title", "text"],
    ["department", "text"], ["email", "email"], ["email2", "email"], ["mobile_phone", "tel"], ["office_phone", "tel"],
    ["company_name", "text"], ["linkedin_url", "url"], ["language", "select", o(t, "lang", ["tr", "en", "de", "fr", "ar", "other"])],
    ["channel", "select", o(t, "ch", ["email", "phone", "whatsapp", "meeting", "portal"])],
    ["decision_authority", "select", o(t, "da", ["none", "influencer", "decision_maker", "final_approver"])],
    ["status", "select", o(t, "cs", ["active", "inactive"])], ["roles", "multi", o(t, "role", s?.contact_roles || []), { span: 2 }],
    ["is_primary", "check"], ["portal_access", "check"], ["internal_notes", "textarea"],
  ];
}

export function billingSpec(t, s) {
  return [
    ["company_name", "text", null, { required: true }], ["tax_id", "text"], ["tax_office", "text"], ["trade_registry_no", "text"],
    ["vat_no", "text"], ["currency", "select", (s?.currencies || []).map((c) => ({ v: c, l: c }))],
    ["payment_method", "select", o(t, "pm", ["bank_transfer", "credit_card", "direct_debit", "check", "other"])],
    ["payment_terms", "text"], ["email", "email"], ["country", "text"], ["city", "text"], ["postal_code", "text"],
    ["accounting_contact_name", "text"], ["accounting_contact_email", "email"], ["accounting_contact_phone", "tel"],
    ["e_invoice", "text"], ["address", "textarea"], ["po_required", "check"], ["is_default", "check"], ["notes", "textarea"],
  ];
}

export const EMPTY_CONTACT = { first_name: "", last_name: "", roles: [], language: "tr", channel: "email", decision_authority: "none", status: "active", is_primary: false, portal_access: false };
export const EMPTY_BILLING = { company_name: "", currency: "TRY", payment_method: "bank_transfer", po_required: false, is_default: false };

export const clean = (obj) => Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== "" && v !== null && v !== undefined));
