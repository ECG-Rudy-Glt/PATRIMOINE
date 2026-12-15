import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AccountEvolution, AccountPoint, api } from "../api";
import { useFetch } from "../useFetch";
import { ACCOUNT_TYPES, date, money, money0, PALETTE, pct, pretty, shortDate } from "../format";
import { Card, ChartA11y, ErrorState, LoadingState, Segmented } from "./ui";

const PERIODS = [{ value: 30, label: "1 mois" }, { value: 90, label: "3 mois" }, { value: 365, label: "1 an" }, { value: 0, label: "Tout" }];
const GROUPS = [{ value: "type", label: "Par type" }, { value: "compte", label: "Par compte" }] as const;
const STEP: Record<number, number> = { 30: 1, 90: 2, 365: 7, 0: 14 };
const SAVINGS: Record<string, string> = { livret_a: "Livret A", ldds: "LDDS", lep: "LEP", autre: "Livret, PEL ou autre épargne" };
const axis = { stroke: "var(--muted)", fontSize: 12, tickLine: false, axisLine: false };
const tip = { contentStyle: { background: "var(--glass-solid)", border: "1px solid var(--glass-border)", borderRadius: 12, color: "var(--ink)", boxShadow: "var(--glass-shadow)" } };

/** Type de placement d'un compte : les livrets sont détaillés (Livret A, LDDS, LEP, PEL et autres). */
export const placementOf = (a: { type: string; savings_kind: string | null }) =>
  a.type === "livret" && a.savings_kind ? SAVINGS[a.savings_kind] ?? "Livret" : ACCOUNT_TYPES[a.type] ?? a.type;

const signed = (n: number) => `${n > 0 ? "+" : ""}${money(n)}`;
const tone = (n: number | null) => (n == null || n === 0 ? undefined : n > 0 ? "var(--good, #2f9e6b)" : "var(--critical, #d64545)");

export default function Evolution({ person }: { person: number | null }) {
  const [days, setDays] = useState(365);
  const [group, setGroup] = useState<"type" | "compte">("type");
  const [only, setOnly] = useState<number | null>(null);      // un compte isolé dans le graphique
  const summary = useFetch(() => api.accountsEvolution(person, days), [person, days]);
  const points = useFetch(() => api.accountsHistory(person, days, STEP[days]), [person, days]);

  const rows = summary.data ?? [];
  const keyOf = (a: { account_id: number; name: string; type: string; savings_kind: string | null }) => (group === "type" ? placementOf(a) : pretty(a.name));
  const { data, keys } = useMemo(() => build(points.data ?? [], group, only, keyOf), [points.data, group, only]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (summary.error) return <ErrorState error={summary.error} what="l'évolution des comptes" onRetry={() => location.reload()} />;
  if (!summary.data || !points.data) return <LoadingState />;
  if (!rows.length) return <div className="card state"><b>Pas encore d'historique</b><span className="sub">L'évolution apparaît dès qu'un compte a au moins un solde enregistré.</span></div>;

  const byType = new Map<string, AccountEvolution[]>();
  rows.forEach((r) => byType.set(placementOf(r), [...(byType.get(placementOf(r)) ?? []), r]));
  const total = rows.reduce((t, r) => ({ start: t.start + r.start, end: t.end + r.end }), { start: 0, end: 0 });
  const last = data.at(-1);

  return (
    <div className="grid">
      <div className="toolbar jc-center" style={{ gap: 12, flexWrap: "wrap" }}>
        <Segmented label="Période" value={days} onChange={(v) => setDays(Number(v))} options={PERIODS} />
        <Segmented label="Regroupement" value={group} onChange={(v) => { setGroup(v); setOnly(null); }} options={[...GROUPS]} />
      </div>

      <Card title={only ? pretty(rows.find((r) => r.account_id === only)?.name ?? "") : "Évolution des soldes"}
        aside={only ? <button className="ghost" onClick={() => setOnly(null)}>Tout afficher</button> : `${signed(total.end - total.start)} sur la période`}>
        <ChartA11y label="Évolution des soldes par compte ou par type de placement"
          summary={last ? keys.map((k) => `${k} : ${money0(Number(last[k] ?? 0))}`).join(", ") : undefined}>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={data} margin={{ top: 12, left: 0, right: 8, bottom: 0 }}>
              <CartesianGrid stroke="var(--glass-border)" vertical={false} />
              <XAxis dataKey="day" {...axis} tickFormatter={(d) => shortDate(String(d))} minTickGap={40} />
              <YAxis {...axis} width={56} tickFormatter={(v) => money0(Number(v))} />
              <Tooltip {...tip} formatter={(v, n) => [money0(Number(v)), String(n)]} labelFormatter={(d) => date(String(d))} />
              {keys.map((k, i) => <Line key={k} isAnimationActive={false} type="monotone" dataKey={k} stroke={PALETTE[i % PALETTE.length]} strokeWidth={2} dot={false} connectNulls={false} />)}
            </LineChart>
          </ResponsiveContainer>
        </ChartA11y>
        <div className="chips mt-8">
          {keys.map((k, i) => <span key={k} className="chip"><span style={{ color: PALETTE[i % PALETTE.length] }} aria-hidden>●</span> {k}{last?.[k] != null ? ` ${money0(Number(last[k]))}` : ""}</span>)}
        </div>
        {group === "compte" && <div className="acct-meta mt-8">Un compte n'est tracé qu'à partir de sa première valeur connue.</div>}
      </Card>

      <Card title="Détail par type" aside="écart sur la période">
        {[...byType].map(([type, list]) => {
          const t = list.reduce((s, r) => ({ start: s.start + r.start, end: s.end + r.end }), { start: 0, end: 0 });
          return (
            <div key={type} className="mb-12">
              <div className="line"><b>{type}</b><span className="num">{money0(t.end)} <span className="sub" style={{ color: tone(t.end - t.start) }}>{signed(t.end - t.start)}{t.start ? ` · ${pct(((t.end - t.start) / t.start) * 100, 1)}` : ""}</span></span></div>
              {list.map((r) => (
                <button key={r.account_id} className="line ghost" style={{ width: "100%", textAlign: "left" }} onClick={() => { setGroup("compte"); setOnly(r.account_id); }} title="Afficher la courbe de ce compte">
                  <span>{pretty(r.name)}<span className="sub"> · {r.institution ?? "établissement non précisé"}</span>
                    {r.since && <span className="sub"> · suivi depuis le {date(r.since)}</span>}
                    {r.gain != null && <span className="sub"> · versé {signed(r.contributions ?? 0)}, gain {signed(r.gain)}</span>}
                  </span>
                  <span className="num">{money0(r.end)} <span className="sub" style={{ color: tone(r.delta) }}>{signed(r.delta)}{r.pct != null ? ` · ${pct(r.pct, 1)}` : ""}</span></span>
                </button>
              ))}
            </div>
          );
        })}
        <div className="acct-meta">Pour un PEA, un compte-titres, une assurance-vie ou un PER, le gain est l'écart moins les versements nets quand les opérations du compte sont connues ; sinon seul l'écart brut est affiché. Cliquez un compte pour isoler sa courbe.</div>
      </Card>
    </div>
  );
}

/** Une ligne par jour, une colonne par compte ou par type. Un compte isolé ou tracé seul ne montre pas ses jours estimés. */
function build(pts: AccountPoint[], group: "type" | "compte", only: number | null, keyOf: (a: AccountPoint) => string) {
  const days = new Map<string, Record<string, number | string | null>>();
  const keys: string[] = [];
  for (const p of pts) {
    if (only && p.account_id !== only) continue;
    const k = only || group === "compte" ? pretty(p.name) : keyOf(p);
    if (!keys.includes(k)) keys.push(k);
    const row = days.get(p.day) ?? { day: p.day };
    const hide = p.estimated && (only || group === "compte");
    row[k] = hide ? row[k] ?? null : Number(row[k] ?? 0) + p.balance;
    days.set(p.day, row);
  }
  return { data: [...days.values()].sort((a, b) => String(a.day).localeCompare(String(b.day))), keys };
}
