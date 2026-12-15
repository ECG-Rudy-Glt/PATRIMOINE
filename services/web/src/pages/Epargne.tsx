import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Area, Bar, CartesianGrid, Cell, ComposedChart, LabelList, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, BankReading, SavingsAccount, SavingsProgress } from "../api";
import { useFetch } from "../useFetch";
import { usePerson } from "../person";
import { ACCOUNT_TYPES, cycleLabel, date, exact, money, money0, PALETTE, pretty, shortDate, signed } from "../format";
import { legendText } from "../components/legend";
import Simulator from "../components/Simulator";
import SavingsHint from "../components/SavingsHint";
import { BigNumber, Card, ChartA11y, Chip, ErrorState, LoadingState, Segmented, Stat } from "../components/ui";

const axis = { stroke: "var(--muted)", fontSize: 12, tickLine: false, axisLine: false };
const tip = { contentStyle: { background: "var(--glass-solid)", border: "1px solid var(--glass-border)", borderRadius: 12, color: "var(--ink)", boxShadow: "var(--glass-shadow)" } };
const VIEWS = [{ value: "mois", label: "Par mois" }, { value: "compte", label: "Par compte" }, { value: "cumul", label: "Cumulé" }] as const;
const short = (c: string) => new Date(c).toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });

const TABS = [{ value: "suivi", label: "Mon épargne" }, { value: "simulateur", label: "Simulateur" }] as const;

export default function Epargne() {
  const [q, setQ] = useSearchParams();     // lien direct : /epargne?vue=simulateur
  const tab = q.get("vue") === "simulateur" ? "simulateur" : "suivi";
  return (
    <>
      <h1 className="sr">Épargne</h1>
      <div className="mb-16"><Segmented label="Sections de l'épargne" value={tab} onChange={(v) => setQ(v === "suivi" ? {} : { vue: v }, { replace: true })} options={[...TABS]} /></div>
      {tab === "suivi" ? <Follow /> : <Simulator />}
    </>
  );
}

/** Combien on met de côté, et la vie de chaque livret, PEA, assurance-vie… */
function Follow() {
  const { person } = usePerson();
  const p = useFetch(() => api.savingsProgress(person), [person]);
  if (p.error) return <ErrorState error={p.error} what="l'épargne" onRetry={() => location.reload()} />;
  const d = p.data;
  if (!d) return <LoadingState />;
  if (!d.accounts.length && !d.since) return (
    <>
      <div className="card state"><b>Aucune épargne dans cette vue</b>
        <span className="sub">{person === -1 ? "Le compte commun n'a pas d'épargne à lui : choisissez une personne ou « Tous »." : "Connectez un livret, un PEA ou une assurance-vie pour suivre ce que vous mettez de côté."}</span>
        <Link to="/banques" className="btn primary">Connecter mon épargne</Link></div>
    </>
  );
  const cur = d.months.at(-1);
  const e = d.earnings;

  return (
    <>
      <BigNumber value={d.balance} label="Épargne totale">
        {d.since && <div><Chip tone={d.net >= 0 ? "good" : "warn"}>{signed(d.net)} {d.net >= 0 ? "mis de côté" : "repris"} depuis le {date(d.since)}</Chip></div>}
      </BigNumber>

      <div className="grid kpis">
        <Stat label="Ce mois-ci" value={cur ? signed(cur.net) : "—"} hint={cur ? `${money0(cur.deposits)} versés, ${money0(cur.withdrawals)} repris` : undefined} />
        <Stat label="Moyenne / mois" value={d.average != null ? signed(d.average) : "—"}
          hint={d.complete_cycles ? `sur ${d.complete_cycles} mois complet${d.complete_cycles > 1 ? "s" : ""}` : "après un premier mois complet"} />
        {e.invested_accounts > 0 && <Stat label="Plus-value des placements" value={e.gain != null ? exact(e.gain, true) : "—"} tone={e.gain == null ? undefined : e.gain < 0 ? "neg" : "pos"}
          hint={e.gain == null ? <>non communiquée : <Link to="/banques">actualiser la banque</Link></>
            : e.gain_accounts < e.invested_accounts ? `affichée par la banque, ${e.gain_accounts} placement${e.gain_accounts > 1 ? "s" : ""} sur ${e.invested_accounts}` : "affichée par la banque"} />}
        {e.interest != null && <Stat label="Intérêts reçus" value={exact(e.interest)} hint="versés sur les livrets, vus sur les relevés" />}
      </div>

      <Months d={d} />
      <div className="mb-16"><SavingsHint /></div>
      <div className="grid two ai-start">
        {[...d.accounts].sort((a, b) => b.balance - a.balance).map((a) => <Story key={a.id} a={a} />)}
      </div>
      <p className="explain">
        Un mois suit le cycle de budget (de paie à paie). « Mis de côté » compte ce qui entre dans l'épargne moins ce qui en ressort ; les
        virements entre deux comptes d'épargne et les intérêts n'y sont pas. Les versements « ≈ » sont estimés à partir des virements. Les plus-values et les intérêts sont
        recopiés de la banque, jamais calculés : s'ils manquent, c'est qu'elle ne les a pas donnés.
      </p>
    </>
  );
}

function Months({ d }: { d: SavingsProgress }) {
  const [view, setView] = useState<"mois" | "compte" | "cumul">("mois");
  const keys = [...new Set(d.months.flatMap((m) => Object.keys(m.by)))];
  const data = d.months.map((m) => ({ cycle: m.cycle, total: m.total, net: m.net, ...Object.fromEntries(keys.map((k) => [`k:${k}`, m.by[k] ?? 0])) }));
  return (
    <Card className="mb-16" title="Argent mis de côté" aside={view === "cumul" ? "total depuis le début" : "versé moins repris"}>
      <div className="mb-12"><Segmented label="Affichage" value={view} onChange={setView} options={[...VIEWS]} /></div>
      <ChartA11y label="Argent mis de côté par mois" summary={d.months.map((m) => `${cycleLabel(m.cycle)} : ${signed(m.net)}`).join(", ")}>
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={data} stackOffset="sign" margin={{ top: 26, left: 0, right: 8, bottom: 0 }}>
            <CartesianGrid stroke="var(--glass-border)" vertical={false} />
            <XAxis dataKey="cycle" {...axis} tickFormatter={(c) => short(String(c))} />
            <YAxis {...axis} width={64} tickFormatter={(v) => money0(Number(v))} />
            <Tooltip {...tip} formatter={(v, n) => [signed(Number(v)), String(n)]} labelFormatter={(c) => cycleLabel(String(c))} />
            {view === "compte" && <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} formatter={legendText} />}
            <ReferenceLine y={0} stroke="var(--muted)" />
            {view === "mois" && <Bar isAnimationActive={false} dataKey="net" name="Mis de côté" fill="var(--series-3)" maxBarSize={56}>
              {data.map((m) => <Cell key={m.cycle} fill={m.net < 0 ? "var(--series-2)" : "var(--series-3)"} />)}
              <LabelList dataKey="net" position="top" formatter={(v: unknown) => signed(Number(v))} style={{ fill: "var(--ink)", fontSize: 12 }} />
            </Bar>}
            {view === "compte" && keys.map((k, i) => <Bar key={k} isAnimationActive={false} dataKey={`k:${k}`} name={k.length > 24 ? `${k.slice(0, 23)}…` : pretty(k)} stackId="s" fill={PALETTE[i % PALETTE.length]} maxBarSize={56} />)}
            {view === "compte" && <Line isAnimationActive={false} dataKey="net" name="Total du mois" stroke="var(--ink)" strokeWidth={2} dot={{ r: 3 }} />}
            {view === "cumul" && <Area isAnimationActive={false} type="monotone" dataKey="total" name="Mis de côté depuis le début" stroke="var(--series-3)" strokeWidth={2} fill="var(--series-3)" fillOpacity={0.15} />}
          </ComposedChart>
        </ResponsiveContainer>
      </ChartA11y>
      {d.months.some((m) => !m.complete) && <div className="acct-meta mt-8">Le premier et le dernier mois peuvent être incomplets.</div>}
    </Card>
  );
}

function Story({ a }: { a: SavingsAccount }) {
  const approx = a.reconstructed || a.inferred ? "≈ " : "";
  const points = a.curve.map((c) => ({ ...c, t: new Date(c.day).getTime() }));
  const invested = a.type !== "livret";
  return (
    <Card title={pretty(a.name)} aside={`${ACCOUNT_TYPES[a.type] ?? a.type}${a.institution ? ` · ${a.institution}` : ""}`}>
      <div className="line ai-flex-start">
        <div className="stat-value">{money(a.balance)}</div>
        <div className="acct-meta ta-right">
          {a.deposits > 0 && <div>{approx}{money0(a.deposits)} versés</div>}
          {a.withdrawals > 0 && <div>{approx}{money0(a.withdrawals)} repris</div>}
          {!invested && a.interest != null && <div>{a.interest > 0 ? `${exact(a.interest)} d'intérêts reçus` : "pas encore d'intérêts versés"}</div>}
          {invested && (a.bank?.gain != null
            ? <div className={a.bank.gain < 0 ? "neg" : "pos"}>plus-value {exact(a.bank.gain, true)}</div> : <div>plus-value non communiquée</div>)}
        </div>
      </div>
      {a.curve.length > 1 ? (
        <ChartA11y label={`Évolution de ${pretty(a.name)}`} summary={`De ${money0(a.opening)} le ${date(a.since)} à ${money0(a.balance)} le ${date(a.as_of)}.`}>
          <ResponsiveContainer width="100%" height={180}>
            <ComposedChart data={points} margin={{ top: 12, left: 0, right: 8, bottom: 0 }}>
              <CartesianGrid stroke="var(--glass-border)" vertical={false} />
              <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} {...axis} tickFormatter={(x) => shortDate(new Date(Number(x)).toISOString())} minTickGap={40} />
              <YAxis {...axis} width={64} domain={[0, "auto"]} tickFormatter={(v) => money0(Number(v))} />
              <Tooltip {...tip} formatter={(v, n) => [money(Number(v)), String(n)]} labelFormatter={(x) => date(new Date(Number(x)).toISOString())} />
              {invested && <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} formatter={legendText} />}
              {invested && <Area isAnimationActive={false} type="stepAfter" dataKey="paid" name={a.opened ? "Versé" : "Solde de départ + versements"} stroke="var(--series-1)" strokeDasharray="4 3" fill="var(--series-1)" fillOpacity={0.1} />}
              <Line isAnimationActive={false} type={invested ? "monotone" : "stepAfter"} dataKey="value" name="Solde" stroke="var(--series-3)" strokeWidth={2} dot={a.curve.filter((c) => c.value != null).length < 3} connectNulls />
            </ComposedChart>
          </ResponsiveContainer>
        </ChartA11y>
      ) : <div className="sub">Suivi depuis le {date(a.since)} : la courbe se dessinera au fil des jours.</div>}
      {a.reconstructed && <div className="acct-meta mt-8">Avant la connexion du compte, seuls les versements sont connus, pas la valeur.
        {a.inferred && " La banque ne précisait pas leur destination : elle est déduite."}</div>}
      {a.bank && a.bank.lines.length > 0 && <Lines b={a.bank} />}
      {a.events.length > 0 && (
        <details className="mt-8">
          <summary className="acct-meta">Derniers mouvements</summary>
          {a.events.map((e, i) => (
            <div key={i} className="line acct-meta">
              <span>{date(e.day)} · {e.interest ? "Intérêts" : e.transfer ? "Virement entre vos comptes d'épargne" : e.amount > 0 ? "Versement" : "Retrait"}</span>
              <span className={e.amount > 0 ? "pos" : undefined}>{signed(e.amount)}</span>
            </div>
          ))}
        </details>
      )}
    </Card>
  );
}

/** Lignes du placement, telles que la banque les affiche. */
function Lines({ b }: { b: BankReading }) {
  return (
    <details className="mt-8">
      <summary className="acct-meta">Détail du placement au {date(b.day)}</summary>
      {b.lines.map((l, i) => (
        <div key={`${l.isin ?? l.label}-${i}`} className="line acct-meta">
          <span>{l.label ?? l.isin ?? "Ligne sans nom"}</span>
          <span className="ta-right">{l.value != null ? exact(l.value) : "—"}{" · "}
            {l.gain != null ? <span className={l.gain < 0 ? "neg" : "pos"}>{exact(l.gain, true)}</span> : "plus-value non communiquée"}</span>
        </div>
      ))}
      {!!b.cash && <div className="line acct-meta"><span>Espèces ou fonds en euros</span><span>{exact(b.cash)}</span></div>}
    </details>
  );
}
