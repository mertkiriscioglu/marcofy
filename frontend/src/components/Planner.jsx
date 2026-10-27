import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./ui/button";
import { useApi, useLoad } from "../lib/workspace";
import { CHANNELS, CAMPAIGN_STATUS } from "../lib/labels";

const DAY = 86400000;
const startOfWeek = (d) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
const MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];

function period(view, anchor) {
  const y = anchor.getFullYear(), m = anchor.getMonth();
  if (view === "year") return { start: new Date(y, 0, 1), end: new Date(y + 1, 0, 1), units: MONTHS.map((l, i) => ({ l, s: new Date(y, i, 1), e: new Date(y, i + 1, 1) })), label: `${y}` };
  if (view === "quarter") {
    const q = Math.floor(m / 3), start = new Date(y, q * 3, 1), end = new Date(y, q * 3 + 3, 1);
    const units = [];
    for (let s = startOfWeek(start); s < end; s = new Date(s.getTime() + 7 * DAY)) units.push({ l: `${s.getDate()} ${MONTHS[s.getMonth()]}`, s, e: new Date(s.getTime() + 7 * DAY) });
    return { start, end, units, label: `${y} Ç${q + 1}` };
  }
  if (view === "month") {
    const start = new Date(y, m, 1), end = new Date(y, m + 1, 1), n = Math.round((end - start) / DAY);
    return { start, end, units: Array.from({ length: n }, (_, i) => ({ l: `${i + 1}`, s: new Date(y, m, i + 1), e: new Date(y, m, i + 2) })), label: `${MONTHS[m]} ${y}` };
  }
  const start = startOfWeek(anchor), end = new Date(start.getTime() + 7 * DAY);
  return { start, end, units: DAYS.map((l, i) => ({ l: `${l} ${new Date(start.getTime() + i * DAY).getDate()}`, s: new Date(start.getTime() + i * DAY), e: new Date(start.getTime() + (i + 1) * DAY) })), label: `${start.getDate()} ${MONTHS[start.getMonth()]} haftası` };
}

function shift(view, d, dir) {
  const x = new Date(d);
  if (view === "year") x.setFullYear(x.getFullYear() + dir);
  else if (view === "quarter") x.setMonth(x.getMonth() + 3 * dir);
  else if (view === "month") x.setMonth(x.getMonth() + dir);
  else x.setDate(x.getDate() + 7 * dir);
  return x;
}

export default function Planner({ onOpenCampaign, onOpenContent, clientId }) {
  const api = useApi();
  const [view, setView] = useState("quarter");
  const [anchor, setAnchor] = useState(new Date());
  const P = useMemo(() => period(view, anchor), [view, anchor]);
  const { data: camps } = useLoad(async () => (await api.get("/campaigns", { params: clientId ? { client_id: clientId } : {} })).data, [clientId]);
  const { data: content } = useLoad(async () => (await api.get("/content", { params: { date_from: P.start.toISOString(), date_to: P.end.toISOString(), ...(clientId ? { client_id: clientId } : {}) } })).data, [P.label, clientId]);
  const idx = (d) => P.units.findIndex((u) => d >= u.s && d < u.e);
  const visible = (camps || []).filter((c) => new Date(c.period_start) < P.end && new Date(c.period_end) >= P.start);
  const cols = `minmax(180px,220px) repeat(${P.units.length}, minmax(${view === "month" ? 28 : 56}px, 1fr))`;
  const rows = [...visible.map((c) => ({ c, items: (content || []).filter((i) => i.campaign_id === c.id) })), { c: null, items: (content || []).filter((i) => !visible.some((c) => c.id === i.campaign_id)) }];
  return (
    <div className="bg-card border rounded-xl p-4 shadow-sm" data-testid="planner">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex border rounded-md p-0.5">
          {[["year", "Yıllık"], ["quarter", "Çeyreklik"], ["month", "Aylık"], ["week", "Haftalık"]].map(([k, l]) => (
            <Button key={k} size="sm" variant={view === k ? "secondary" : "ghost"} onClick={() => setView(k)} data-testid={`planner-view-${k}`}>{l}</Button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <Button size="icon" variant="ghost" onClick={() => setAnchor(shift(view, anchor, -1))} data-testid="planner-prev"><ChevronLeft className="w-4 h-4" /></Button>
          <span className="text-sm font-semibold min-w-32 text-center" data-testid="planner-label">{P.label}</span>
          <Button size="icon" variant="ghost" onClick={() => setAnchor(shift(view, anchor, 1))} data-testid="planner-next"><ChevronRight className="w-4 h-4" /></Button>
          <Button size="sm" variant="outline" onClick={() => setAnchor(new Date())}>Bugün</Button>
        </div>
      </div>
      <div className="overflow-x-auto">
        <div className="grid text-xs min-w-max" style={{ gridTemplateColumns: cols }}>
          <div className="p-2 border-b font-semibold">Kampanya</div>
          {P.units.map((u) => <div key={u.l} className="p-2 border-b border-l text-muted-foreground text-center whitespace-nowrap">{u.l}</div>)}
          {rows.map(({ c, items }) => {
            if (!c && !items.length) return null;
            const s = c ? Math.max(0, idx(new Date(c.period_start)) === -1 ? 0 : idx(new Date(c.period_start))) : 0;
            let e = c ? idx(new Date(c.period_end)) : -1;
            if (c && e === -1) e = P.units.length - 1;
            return [
              <button key={`l-${c?.id || "none"}`} onClick={() => c && onOpenCampaign(c.id)} className="p-2 border-b text-left hover:text-primary truncate" data-testid={`planner-row-${c?.id || "none"}`}>
                <span className="block font-medium truncate">{c ? c.name : "Kampanyasız içerikler"}</span>
                {c && <span className="text-[10px] text-muted-foreground">{c.client_name} · {CAMPAIGN_STATUS[c.status]}</span>}
              </button>,
              <div key={`b-${c?.id || "none"}`} className="relative border-b border-l min-h-14" style={{ gridColumn: `2 / span ${P.units.length}` }}>
                {c && <div className="absolute top-2 h-3 rounded bg-primary/80" style={{ left: `${(s / P.units.length) * 100}%`, width: `${((e - s + 1) / P.units.length) * 100}%` }} />}
                <div className="absolute inset-x-0 bottom-1 top-6">
                  {items.map((i) => {
                    const k = idx(new Date(i.publish_at));
                    if (k < 0) return null;
                    return (
                      <button key={i.id} onClick={() => onOpenContent(i.id)} title={`${i.title} · ${CHANNELS[i.channel]}`} data-testid={`planner-item-${i.id}`}
                        className="absolute w-2.5 h-2.5 rounded-full bg-zinc-900 hover:bg-primary ring-2 ring-white" style={{ left: `calc(${((k + 0.5) / P.units.length) * 100}% - 5px)`, top: `${(items.indexOf(i) % 3) * 9}px` }} />
                    );
                  })}
                </div>
              </div>,
            ];
          })}
        </div>
      </div>
      <p className="text-[11px] text-muted-foreground mt-3">Çubuk: kampanya dönemi · Nokta: planlanan yayın (tıklayınca içerik kartı açılır).</p>
    </div>
  );
}
