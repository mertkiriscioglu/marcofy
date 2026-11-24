import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Search, LayoutGrid, Rows3, Columns3, Bookmark, Download, ArrowUpDown, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuCheckboxItem, DropdownMenuTrigger, DropdownMenuSeparator, DropdownMenuLabel } from "../components/ui/dropdown-menu";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { PageHeader, Empty, Tone } from "../components/common";
import { useApi, useLoad, useWorkspace, errMsg } from "../lib/workspace";
import { useLang } from "../lib/i18n";
import { fmtDate } from "../lib/labels";
import { useCustomerSettings, CustStatus, Prio, AuthImage, Initials, downloadFrom } from "../components/customers/shared";

const ALL_COLS = ["code", "name", "status", "priority", "industry", "category", "city", "tags", "primary", "owner", "acquired", "openTasks", "created"];
const DEFAULT_COLS = ["code", "name", "status", "priority", "industry", "city", "primary", "owner"];
const EXPORT_KEY = { code: "code", name: "name", status: "lifecycle_status", priority: "priority", industry: "industry", category: "category",
  city: "city", tags: "tags", primary: "primary_contact_name", owner: "account_owner_name", acquired: "acquired_on", openTasks: "open_tasks", created: "created_at" };
const SEGMENTS = ["all", "active", "prospect", "inactive"];
const FILTERS = ["status", "priority", "industry", "category", "tag", "city"];

function Cell({ col, c, settings }) {
  if (col === "name") {
    return (
      <div className="flex items-center gap-3 min-w-0">
        <AuthImage src={c.has_logo ? `/customers/${c.id}/logo` : null} className="w-8 h-8 rounded-md object-contain bg-secondary" fallback={<Initials name={c.name} className="w-8 h-8 text-xs" />} />
        <span className="font-medium truncate">{c.name}</span>
      </div>
    );
  }
  const map = {
    code: <span className="font-mono text-xs">{c.code}</span>, status: <CustStatus k={c.lifecycle_status} settings={settings} />,
    priority: <Prio k={c.priority} />, industry: c.industry, category: c.category, city: c.city,
    tags: <div className="flex flex-wrap gap-1">{(c.tags || []).slice(0, 3).map((x) => <Tone key={x}>{x}</Tone>)}</div>,
    primary: c.primary_contact_name, owner: c.account_owner_name, acquired: fmtDate(c.acquired_on), openTasks: c.open_tasks, created: fmtDate(c.created_at),
  };
  return map[col] || "—";
}

function Drafts({ onOpen }) {
  const api = useApi();
  const { t } = useLang();
  const { data, reload } = useLoad(async () => (await api.get("/customer-drafts")).data, []);
  const del = async (id) => { try { await api.delete(`/customer-drafts/${id}`); reload(); } catch (e) { toast.error(errMsg(e)); } };
  if (data && !data.length) return <Empty testid="drafts-empty">{t("cust.noDrafts")}</Empty>;
  return (
    <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
      {(data || []).map((d) => (
        <div key={d.id} className="bg-card border rounded-xl p-5 space-y-3" data-testid={`draft-${d.id}`}>
          <div><p className="font-semibold">{d.title}</p><p className="text-xs text-muted-foreground">{d.created_by_name} · {fmtDate(d.updated_at)}</p></div>
          <div className="flex gap-2">
            <Button size="sm" onClick={() => onOpen(d.id)} data-testid={`draft-continue-${d.id}`}>{t("cust.continue")}</Button>
            <Button size="sm" variant="ghost" className="text-red-500" onClick={() => del(d.id)} data-testid={`draft-delete-${d.id}`}><Trash2 className="w-4 h-4" /></Button>
          </div>
        </div>
      ))}
    </div>
  );
}

function useListState() {
  const [s, setS] = useState(() => {
    try { return { ...defaults(), ...JSON.parse(localStorage.getItem("mc_customer_list") || "{}"), page: 1 }; } catch { return defaults(); }
  });
  useEffect(() => { localStorage.setItem("mc_customer_list", JSON.stringify({ cols: s.cols, mode: s.mode, sort: s.sort, order: s.order })); }, [s]);
  return [s, (patch) => setS((x) => ({ ...x, page: 1, ...patch }))];
}
function defaults() { return { q: "", segment: "all", filters: {}, cols: DEFAULT_COLS, mode: "table", sort: "name", order: "asc", page: 1 }; }

export default function Customers() {
  const api = useApi();
  const nav = useNavigate();
  const { t } = useLang();
  const { can } = useWorkspace();
  const settings = useCustomerSettings();
  const [s, set] = useListState();
  const [qInput, setQInput] = useState(s.q);
  useEffect(() => { const h = setTimeout(() => qInput !== s.q && set({ q: qInput }), 350); return () => clearTimeout(h); }, [qInput]); // eslint-disable-line
  const params = useMemo(() => ({ q: s.q, segment: s.segment === "all" ? "" : s.segment, ...s.filters, sort: s.sort, order: s.order, page: s.page, page_size: 25 }), [s]);
  const { data } = useLoad(async () => (s.segment === "drafts" ? null : (await api.get("/customers", { params })).data), [JSON.stringify(params)]);
  const { data: views, reload: reloadViews } = useLoad(async () => (await api.get("/customer-views")).data, []);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const saveView = async () => {
    const name = window.prompt(t("cust.viewName"));
    if (!name) return;
    try {
      await api.post("/customer-views", { name, filters: { ...s.filters, q: s.q, segment: s.segment }, columns: s.cols, view_mode: s.mode, sort: s.sort, order: s.order });
      reloadViews();
      toast.success(t("cust.saveView"));
    } catch (e) { toast.error(errMsg(e)); }
  };
  const applyView = (v) => {
    const { q = "", segment = "all", ...filters } = v.filters || {};
    setQInput(q);
    set({ q, segment, filters, cols: v.columns?.length ? v.columns : DEFAULT_COLS, mode: v.view_mode, sort: v.sort, order: v.order });
  };
  const exportAs = async (format) => {
    try {
      await downloadFrom(api, "/customers/export", { ...params, format, columns: s.cols.map((c) => EXPORT_KEY[c]).join(",") }, `musteriler.${format}`);
    } catch (e) { toast.error(errMsg(e)); }
  };
  const setFilter = (k, v) => set({ filters: { ...s.filters, [k]: v || undefined } });
  const statusOpts = [...(settings?.statuses || []).map((k) => [k, t(`cust.status.${k}`)]), ...(settings?.custom_statuses || []).map((x) => [x.key, x.label])];
  const filterOpts = {
    status: statusOpts, priority: (settings?.priorities || []).map((k) => [k, t(`cust.prio.${k}`)]),
    industry: (settings?.industries || []).map((x) => [x, x]), category: (settings?.categories || []).map((x) => [x, x]), tag: (settings?.tags || []).map((x) => [x, x]),
  };
  const counts = data?.segment_counts || {};
  return (
    <div>
      <PageHeader title={t("cust.title")} subtitle={t("cust.subtitle")}>
        {can("client:manage") && <Button onClick={() => nav("/a/clients/new")} data-testid="new-customer-btn"><Plus className="w-4 h-4 mr-2" />{t("cust.new")}</Button>}
      </PageHeader>
      <div className="flex flex-wrap gap-1 border-b mb-5" data-testid="customer-segments">
        {[...SEGMENTS, ...(can("client:manage") ? ["drafts"] : [])].map((k) => (
          <button key={k} onClick={() => set({ segment: k })} data-testid={`segment-${k}`}
            className={`px-3 py-2 text-sm border-b-2 -mb-px transition-colors ${s.segment === k ? "border-primary text-foreground font-medium" : "border-transparent text-muted-foreground hover:text-foreground"}`}>
            {t(`cust.seg.${k}`)} <span className="text-xs text-muted-foreground ml-1">{k === "drafts" ? data?.drafts ?? "" : counts[k] ?? ""}</span>
          </button>
        ))}
      </div>
      {s.segment === "drafts" ? <Drafts onOpen={(id) => nav(`/a/clients/new?draft=${id}`)} /> : (
        <>
          <div className="flex flex-col lg:flex-row gap-3 mb-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <Input className="pl-9" placeholder={t("cust.search")} value={qInput} onChange={(e) => setQInput(e.target.value)} data-testid="customer-search" />
            </div>
            <div className="flex flex-wrap gap-2">
              <Select value={s.sort} onValueChange={(v) => set({ sort: v })}>
                <SelectTrigger className="w-40" data-testid="customer-sort"><ArrowUpDown className="w-3.5 h-3.5 mr-1" /><SelectValue /></SelectTrigger>
                <SelectContent>{[["name", "name"], ["code", "code"], ["created_at", "created"], ["status", "status"], ["priority", "priority"], ["city", "city"], ["acquired_on", "acquired"]].map(([v, l]) => <SelectItem key={v} value={v}>{t(`col.${l}`)}</SelectItem>)}</SelectContent>
              </Select>
              <Button variant="outline" size="icon" onClick={() => set({ order: s.order === "asc" ? "desc" : "asc" })} data-testid="customer-order">{s.order === "asc" ? "A↓" : "Z↓"}</Button>
              <Button variant="outline" size="icon" onClick={() => set({ mode: s.mode === "table" ? "cards" : "table" })} title={t(s.mode === "table" ? "cust.cards" : "cust.table")} data-testid="customer-view-toggle">
                {s.mode === "table" ? <LayoutGrid className="w-4 h-4" /> : <Rows3 className="w-4 h-4" />}
              </Button>
              <DropdownMenu>
                <DropdownMenuTrigger asChild><Button variant="outline" data-testid="customer-columns-btn"><Columns3 className="w-4 h-4 mr-1" />{t("cust.columns")}</Button></DropdownMenuTrigger>
                <DropdownMenuContent>{ALL_COLS.map((c) => (
                  <DropdownMenuCheckboxItem key={c} checked={s.cols.includes(c)} disabled={c === "name"} onCheckedChange={(on) => set({ cols: on ? ALL_COLS.filter((x) => x === c || s.cols.includes(x)) : s.cols.filter((x) => x !== c) })} data-testid={`col-toggle-${c}`}>{t(`col.${c}`)}</DropdownMenuCheckboxItem>
                ))}</DropdownMenuContent>
              </DropdownMenu>
              <DropdownMenu>
                <DropdownMenuTrigger asChild><Button variant="outline" data-testid="customer-views-btn"><Bookmark className="w-4 h-4 mr-1" />{t("cust.views")}</Button></DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-60">
                  {(views || []).map((v) => (
                    <DropdownMenuItem key={v.id} onSelect={() => applyView(v)} className="justify-between" data-testid={`view-${v.id}`}>
                      <span className="truncate">{v.name}</span>
                      <X className="w-3.5 h-3.5 text-muted-foreground hover:text-red-500" onClick={async (e) => { e.stopPropagation(); await api.delete(`/customer-views/${v.id}`); reloadViews(); }} data-testid={`view-delete-${v.id}`} />
                    </DropdownMenuItem>
                  ))}
                  {!!views?.length && <DropdownMenuSeparator />}
                  <DropdownMenuItem onSelect={saveView} data-testid="view-save">{t("cust.saveView")}</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
              <DropdownMenu>
                <DropdownMenuTrigger asChild><Button variant="outline" data-testid="customer-export-btn"><Download className="w-4 h-4" /></Button></DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onSelect={() => exportAs("csv")} data-testid="export-csv">{t("cust.exportCsv")}</DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => exportAs("xlsx")} data-testid="export-xlsx">{t("cust.exportXlsx")}</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 mb-5" data-testid="customer-filters">
            {FILTERS.map((k) => k === "city" ? (
              <Input key={k} className="w-36 h-9" placeholder={t("col.city")} value={s.filters.city || ""} onChange={(e) => setFilter("city", e.target.value)} data-testid="filter-city" />
            ) : (
              <DropdownMenu key={k}>
                <DropdownMenuTrigger asChild>
                  <Button variant={s.filters[k] ? "secondary" : "outline"} size="sm" data-testid={`filter-${k}`}>
                    {t(`col.${k === "tag" ? "tags" : k}`)}{s.filters[k] ? `: ${s.filters[k].split(",").length}` : ""}
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent className="max-h-72 overflow-y-auto">
                  <DropdownMenuLabel>{t(`col.${k === "tag" ? "tags" : k}`)}</DropdownMenuLabel>
                  {(filterOpts[k] || []).map(([v, l]) => {
                    const sel = (s.filters[k] || "").split(",").filter(Boolean);
                    return <DropdownMenuCheckboxItem key={v} checked={sel.includes(v)} onCheckedChange={(on) => setFilter(k, (on ? [...sel, v] : sel.filter((x) => x !== v)).join(","))} data-testid={`filter-${k}-${v}`}>{l}</DropdownMenuCheckboxItem>;
                  })}
                </DropdownMenuContent>
              </DropdownMenu>
            ))}
            {Object.values(s.filters).some(Boolean) && <Button variant="ghost" size="sm" onClick={() => set({ filters: {} })} data-testid="filters-clear">{t("cust.clear")}</Button>}
            <span className="text-xs text-muted-foreground ml-auto" data-testid="customer-total">{data?.total ?? "…"} {t("cust.results")}</span>
          </div>
          {data && !data.items.length && <Empty testid="customers-empty">{t("cust.empty")}</Empty>}
          {data && !!data.items.length && (s.mode === "table" ? (
            <div className="bg-card border rounded-xl overflow-x-auto">
              <Table>
                <TableHeader><TableRow>{s.cols.map((c) => <TableHead key={c} className="whitespace-nowrap">{t(`col.${c}`)}</TableHead>)}</TableRow></TableHeader>
                <TableBody>
                  {data.items.map((c) => (
                    <TableRow key={c.id} className="cursor-pointer" onClick={() => nav(`/a/clients/${c.id}`)} data-testid={`customer-row-${c.id}`}>
                      {s.cols.map((col) => <TableCell key={col} className="max-w-[260px]"><Cell col={col} c={c} settings={settings} /></TableCell>)}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
              {data.items.map((c) => (
                <button key={c.id} onClick={() => nav(`/a/clients/${c.id}`)} className="text-left bg-card border rounded-xl p-5 hover:border-primary transition-colors fade-up" data-testid={`customer-card-${c.id}`}>
                  <div className="flex items-start gap-3">
                    <AuthImage src={c.has_logo ? `/customers/${c.id}/logo` : null} className="w-12 h-12 rounded-lg object-contain bg-secondary" fallback={<Initials name={c.name} />} />
                    <div className="min-w-0 flex-1"><h3 className="font-semibold truncate">{c.name}</h3><p className="text-xs text-muted-foreground font-mono">{c.code} · {c.industry || "—"}</p></div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 mt-4"><CustStatus k={c.lifecycle_status} settings={settings} /><Prio k={c.priority} /></div>
                  <p className="text-xs text-muted-foreground mt-3 truncate">{c.primary_contact_name || "—"} · {c.city || "—"}</p>
                </button>
              ))}
            </div>
          ))}
          {data && pages > 1 && (
            <div className="flex items-center justify-end gap-2 mt-4 text-sm" data-testid="customer-pagination">
              <Button variant="outline" size="sm" disabled={s.page <= 1} onClick={() => set({ page: s.page - 1 })} data-testid="page-prev">‹</Button>
              <span>{t("cust.page")} {s.page} {t("cust.of")} {pages}</span>
              <Button variant="outline" size="sm" disabled={s.page >= pages} onClick={() => set({ page: s.page + 1 })} data-testid="page-next">›</Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
