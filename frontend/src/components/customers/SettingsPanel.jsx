import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "../ui/button";
import { Input } from "../ui/input";
import { Textarea } from "../ui/textarea";
import { Panel, Field } from "../common";
import { useApi, useLoad, errMsg } from "../../lib/workspace";
import { useLang } from "../../lib/i18n";

const LISTS = ["industries", "categories", "tags", "sources", "currencies"];

export function CustomerSettingsPanel() {
  const api = useApi();
  const { t } = useLang();
  const { data, reload } = useLoad(async () => (await api.get("/customer-settings")).data, []);
  const [f, setF] = useState(null);
  useEffect(() => {
    if (data) {
      setF({ code_prefix: data.code_prefix, ...Object.fromEntries(LISTS.map((k) => [k, data[k].join("\n")])),
        custom_statuses: data.custom_statuses.map((s) => `${s.key}=${s.label}`).join("\n") });
    }
  }, [data]);
  if (!f) return null;
  const save = async () => {
    const lines = (s) => s.split("\n").map((x) => x.trim()).filter(Boolean);
    try {
      await api.put("/customer-settings", {
        code_prefix: f.code_prefix.toUpperCase(), ...Object.fromEntries(LISTS.map((k) => [k, lines(f[k])])),
        custom_statuses: lines(f.custom_statuses).map((l) => { const [key, ...rest] = l.split("="); return { key: key.trim(), label: rest.join("=").trim() }; }),
      });
      toast.success(t("prof.saved"));
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Panel title={t("set.title")} testid="customer-settings">
      <div className="grid md:grid-cols-3 gap-4">
        <Field label={t("set.prefix")} hint="BLA → BLA-0004"><Input value={f.code_prefix} maxLength={5} onChange={(e) => setF({ ...f, code_prefix: e.target.value.replace(/[^a-zA-Z]/g, "") })} data-testid="settings-prefix" /></Field>
        {LISTS.map((k) => (
          <Field key={k} label={t(`set.${k}`)}><Textarea rows={5} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`settings-${k}`} /></Field>
        ))}
        <Field label={t("set.customStatuses")} hint={t("set.customHint")}><Textarea rows={5} value={f.custom_statuses} onChange={(e) => setF({ ...f, custom_statuses: e.target.value })} data-testid="settings-custom-statuses" /></Field>
      </div>
      <Button className="mt-4" onClick={save} data-testid="settings-save">{t("prof.save")}</Button>
    </Panel>
  );
}
