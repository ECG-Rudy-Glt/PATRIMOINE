import { useEffect, useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, SimInput, SimResult, SimSetup } from "../api";
import { useFetch } from "../useFetch";
import { usePerson } from "../person";
import { ACCOUNT_TYPES, money0, PALETTE, pct, pretty, signed } from "../format";
import { legendText } from "./legend";
import { BigNumber, Card, ChartA11y, Chip, ErrorState, LoadingState, ProgressBar } from "./ui";

const axis = { stroke: "var(--muted)", fontSize: 12, tickLine: false, axisLine: false };
const tip = { contentStyle: { background: "var(--glass-solid)", border: "1px solid var(--glass-border)", borderRadius: 12, color: "var(--ink)", boxShadow: "var(--glass-shadow)" } };
const ORIGIN = { compte: "taux du compte", officiel: "taux officiel", hypothese: "hypothèse à régler", a_saisir: "taux à saisir" } as const;
const INVESTED = ["pea", "cto", "assurance_vie", "per"];
type Row = SimInput["accounts"][number] & { name: string; rate_source: keyof typeof ORIGIN };
const years = (n: number) => `${n} an${n > 1 ? "s" : ""}`;
const inMonths = (m: number) => m === 0 ? "dès maintenant" : m < 12 ? `dans ${m} mois` : `dans ${years(Math.floor(m / 12))}${m % 12 ? ` et ${m % 12} mois` : ""}`;

/** Simulateur : les comptes réels, des curseurs, et la projection calculée par /alloc/simulator. */
export default function Simulator() {
  const { person } = usePerson();
  const s = useFetch(() => api.simulatorSetup(person), [person]);
  if (s.error) return <ErrorState error={s.error} what="le simulateur" onRetry={() => location.reload()} />;
  if (!s.data) return <LoadingState />;
  return <Board key={`${person}:${s.data.accounts.map((a) => `${a.key}=${a.balance}`).join()}`} setup={s.data} />;
}

function Board({ setup }: { setup: SimSetup }) {
  const initial = useMemo<Row[]>(() => setup.accounts.map((a) => ({ ...a, monthly: a.usual, added: false })), [setup]);
  const [rows, setRows] = useState(initial);
  const [n, setN] = useState(10);
  const [crash, setCrash] = useState(0);
  const [crashYear, setCrashYear] = useState(5);
  const [target, setTarget] = useState(0);
  const [move, setMove] = useState({ source: "", target: "", amount: 0 });
  const [added, setAdded] = useState(0);
  const [r, setR] = useState<SimResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const when = Math.min(crashYear, n);

  useEffect(() => {
    let alive = true;       // une réponse en retard ne remplace jamais un réglage plus récent
    const t = setTimeout(() => {
      api.simulateSavings({ accounts: rows.map(({ key, type, balance, monthly, usual, rate, ceiling, share, added }) => ({ key, type, balance, monthly, usual, rate, ceiling, share, added })),
        moves: move.source && move.target && move.amount > 0 ? [move] : [], years: n, crash_pct: crash, crash_year: when, target: target || null, reserve: setup.reserve })
        .then((x) => { if (alive) { setR(x); setError(null); } }).catch((e) => alive && setError(String(e)));
    }, 120);
    return () => { alive = false; clearTimeout(t); };
  }, [rows, n, crash, when, target, move, setup]);

  const edit = (key: string, p: Partial<Row>) => setRows((l) => l.map((a) => (a.key === key ? { ...a, ...p } : a)));
  const add = (kind: string) => {
    const o = setup.openable.find((x) => x.kind === kind);
    if (!o) return;
    setRows((l) => [...l, { ...o, name: `${o.name} (nouveau)`, key: `n${added}`, balance: 0, monthly: 0, usual: 0, added: true }]);
    setAdded(added + 1);
  };
  const remove = (key: string) => { setRows((l) => l.filter((a) => a.key !== key)); setMove((m) => (m.source === key || m.target === key ? { source: "", target: "", amount: 0 } : m)); };
  const reset = () => { setRows(initial); setCrash(0); setTarget(0); setMove({ source: "", target: "", amount: 0 }); };

  const name = (key: string) => pretty(rows.find((a) => a.key === key)?.name ?? "");
  const unknown = (key: string) => rows.find((a) => a.key === key)?.rate_source === "a_saisir";
  const source = rows.find((a) => a.key === move.source);
  const total = rows.reduce((t, a) => t + a.monthly, 0);
  const over = setup.capacity != null && total > setup.capacity + 1;
  const diff = r ? r.final - r.usual_final : 0;
  const shown = rows.filter((a) => a.balance > 0 || a.monthly > 0 || a.key === move.target);
  const data = r?.points.map((p) => ({ year: p.year, usual: p.usual, unplaced: p.unplaced, ...p.values }));
  const top = Math.max(1, ...(r?.compare.map((c) => Math.abs(c.gain)) ?? []));

  return (
    <>
      <BigNumber value={r?.final} label={`Dans ${years(n)}, vous auriez environ`}>
        {r && <div className="chips" style={{ justifyContent: "center" }}>
          <Chip tone={diff >= 0 ? "good" : "warn"}>{diff === 0 ? "comme avec vos habitudes" : `${signed(diff)} par rapport à vos habitudes${r.paid !== r.usual_paid ? `, dont ${signed(r.paid - r.usual_paid)} de versements` : ""}`}</Chip>
          <Chip tone={r.growth >= 0 ? "good" : "warn"}>{money0(r.paid)} versés, {signed(r.growth)} de gains simulés</Chip></div>}
      </BigNumber>
      {error && <div className="card err mb-16">Calcul impossible pour ces réglages. {error}</div>}

      <Card className="mb-16" title="Votre argent au fil des années" aside={<button className="ghost" onClick={reset}>Revenir à mes habitudes</button>}>
        <ChartA11y label="Projection par compte" summary={r ? `De ${money0(r.start)} à ${money0(r.final)} en ${years(n)} ; ${money0(r.usual_final)} sans rien changer.` : undefined}>
          <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={data ?? []} stackOffset="sign" margin={{ top: 12, left: 0, right: 8, bottom: 0 }}>
              <CartesianGrid stroke="var(--glass-border)" vertical={false} />
              <XAxis dataKey="year" {...axis} tickFormatter={(y) => (Number(y) === 0 ? "auj." : `${y} an${Number(y) > 1 ? "s" : ""}`)} minTickGap={24} />
              <YAxis {...axis} width={72} tickFormatter={(v) => money0(Number(v))} />
              <Tooltip {...tip} formatter={(v, k) => [money0(Number(v)), String(k)]} labelFormatter={(y) => (Number(y) === 0 ? "Aujourd'hui" : `Dans ${years(Number(y))}`)} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} formatter={legendText} />
              {shown.map((a) => { const c = PALETTE[rows.indexOf(a) % PALETTE.length];
                return <Area key={a.key} isAnimationActive={false} type="monotone" dataKey={a.key} name={pretty(a.name)} stackId="s" stroke={c} fill={c} fillOpacity={0.35} />; })}
              {r && r.points.at(-1)!.unplaced > 0 && <Area isAnimationActive={false} type="monotone" dataKey="unplaced" name="Non placé (livret plein)" stackId="s" stroke="var(--muted)" fill="var(--muted)" fillOpacity={0.2} />}
              <Line isAnimationActive={false} type="monotone" dataKey="usual" name="Si je ne change rien" stroke="var(--ink)" strokeWidth={2} strokeDasharray="5 4" dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </ChartA11y>
        <div className="cols-2 mt-12">
          <Slider label="Durée" text={years(n)} min={1} max={40} value={n} onChange={setN} />
          <Slider label="La Bourse chute de" text={crash ? `${crash} %` : "pas de chute"} min={0} max={70} step={5} value={crash} onChange={setCrash} />
          {crash > 0 && <Slider label="Année de la chute" text={`dans ${years(when)}`} min={1} max={n} value={when} onChange={setCrashYear} />}
          <label className="field"><span>Montant à atteindre (facultatif)</span>
            <input type="number" min={0} step={1000} value={target || ""} placeholder="ex. 30000" onChange={(e) => setTarget(Math.min(1e9, Math.max(0, Number(e.target.value) || 0)))} /></label>
        </div>
        {r && target > 0 && <p className="sub">{r.reached != null ? <><b>{money0(target)}</b> atteints {inMonths(r.reached)}</> : <>{money0(target)} pas atteints en {years(n)}</>}
          {" "}({r.usual_reached != null ? `${inMonths(r.usual_reached)} avec vos habitudes` : "pas atteints avec vos habitudes"}).</p>}
      </Card>

      <Card className="mb-16" title="Vos versements par mois" aside={`${money0(total)} au total`}>
        {over && <p className="sub"><span className="warn">Votre budget laisse environ {money0(setup.capacity)} par mois.</span> Au-delà, il faudrait puiser dans vos réserves ou dépenser moins.</p>}
        {rows.filter((a) => a.type !== "courant" && a.type !== "immobilier").map((a) => {
          const full = r?.accounts[a.key]?.full_month;
          return (
            <div key={a.key} className="mb-16">
              <div className="line"><span><b>{pretty(a.name)}</b> <span className="acct-meta">{ACCOUNT_TYPES[a.type]} · {money0(a.balance)}</span></span>
                {a.added && <button className="ghost" onClick={() => remove(a.key)}>Retirer</button>}</div>
              <Slider label={`Versement${a.usual ? ` (habitude : ${money0(a.usual)})` : ""}`} text={`${money0(a.monthly)} / mois`} min={0} max={Math.max(1000, 2 * a.usual)} step={10} value={a.monthly} onChange={(v) => edit(a.key, { monthly: v })} />
              <div className="line acct-meta">
                <label>Rendement par an <Num value={a.rate} min={-20} max={30} step={0.1} label={`Rendement de ${pretty(a.name)}`} onChange={(v) => edit(a.key, { rate: v, rate_source: "compte" })} /> % · {a.rate_source === "a_saisir" ? <span className="warn">{ORIGIN.a_saisir}</span> : ORIGIN[a.rate_source]}</label>
                {(INVESTED.includes(a.type) || a.type === "autre") && <label>En Bourse <Num value={a.share} min={0} max={100} step={5} label={`Part en Bourse de ${pretty(a.name)}`} onChange={(v) => edit(a.key, { share: v })} /> %</label>}
              </div>
              {full != null && <div className="acct-meta warn">Plafond de {money0(a.ceiling)} atteint {inMonths(full)} : la suite n'y entre plus.</div>}
            </div>
          );
        })}
        <label className="field"><span>Et si j'ouvrais…</span>
          <select value="" onChange={(e) => add(e.target.value)}>
            <option value="">Choisir un compte à ajouter</option>
            {setup.openable.map((o) => <option key={o.kind} value={o.kind}>{o.name}{o.rate_source === "officiel" ? ` · ${pct(o.rate, 2)}` : ""}</option>)}
          </select></label>
      </Card>

      <div className="grid two ai-start mb-16">
        <Card title="Déplacer de l'argent" aside="une seule fois, aujourd'hui">
          <label className="field"><span>De</span><select value={move.source} onChange={(e) => setMove({ ...move, source: e.target.value, amount: 0 })}>
            <option value="">Choisir</option>{rows.filter((a) => a.balance > 0 && a.type !== "immobilier").map((a) => <option key={a.key} value={a.key}>{pretty(a.name)} ({money0(a.balance)})</option>)}</select></label>
          <label className="field mt-8"><span>Vers</span><select value={move.target} onChange={(e) => setMove({ ...move, target: e.target.value })}>
            <option value="">Choisir</option>{rows.filter((a) => a.key !== move.source && a.type !== "immobilier").map((a) => <option key={a.key} value={a.key}>{pretty(a.name)}</option>)}</select></label>
          {source && move.target && <div className="mt-8"><Slider label="Montant" text={money0(move.amount)} min={0} max={Math.floor(source.balance)} step={Math.max(1, 10 ** Math.max(0, Math.floor(Math.log10(source.balance)) - 2))} value={move.amount} onChange={(v) => setMove({ ...move, amount: v })} /></div>}
          {r && move.amount > 0 && move.target && r.moved < move.amount && <div className="acct-meta warn">Seuls {money0(r.moved)} peuvent entrer : le plafond serait atteint.</div>}
          {r && r.reserve_gap > 0 && <p className="sub"><span className="warn">Il manquerait {money0(r.reserve_gap)} à votre réserve</span> de {setup.reserve_months} mois de dépenses ({money0(setup.reserve)}).</p>}
        </Card>
        <Card title={`Où ${money0(r?.extra ?? 100)} de plus par mois rapportent le plus`} aside={`sur ${years(n)}`}>
          {[...(r?.compare ?? [])].sort((a, b) => Number(unknown(a.key)) - Number(unknown(b.key))).map((c) => <div key={c.key} className="mb-12">
            <div className="line"><span>{name(c.key)}</span>{unknown(c.key) ? <span className="warn">taux à saisir</span> : <b className={c.gain < 0 ? "neg" : "pos"}>{signed(c.gain)}</b>}</div>
            <ProgressBar thin value={(100 * Math.abs(c.gain)) / top} color={c.gain < 0 ? "var(--neg)" : "var(--pos)"} label={name(c.key)} />
            {c.full != null && <div className="acct-meta">plafond atteint {inMonths(c.full)}</div>}</div>)}
          {r && !r.compare.length && <p className="sub">Ajoutez un compte ci-dessus pour comparer.</p>}
          <div className="acct-meta">{crash ? `Avec une chute de ${crash} % dans ${years(when)}.` : "Sans chute de la Bourse : faites-en une pour voir si le classement tient."}</div>
        </Card>
      </div>
      <p className="explain">Simulation seulement : rien n'est enregistré ni exécuté. Les soldes sont les vrais. Les rendements des placements sont des hypothèses, personne
        ne connaît ceux de demain. Avant frais, impôts et inflation.{setup.usual_cycles > 0 && ` Habitude : versement le plus bas de ${setup.usual_cycles > 1 ? `vos ${setup.usual_cycles} derniers mois complets` : "votre dernier mois complet"}.`}</p>
    </>
  );
}

function Slider({ label, text, value, min, max, step = 1, onChange }: { label: string; text: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void }) {
  return (
    <label className="field"><span>{label} : <b>{text}</b></span>
      <input type="range" min={min} max={max} step={step} value={value} aria-valuetext={text} onChange={(e) => onChange(Number(e.target.value))} /></label>
  );
}

/** Petit champ numérique : la saisie reste libre, la valeur n'est prise que si elle est valide. */
function Num({ value, min, max, step, label, onChange }: { value: number; min: number; max: number; step: number; label: string; onChange: (v: number) => void }) {
  const [t, setT] = useState(String(value));
  useEffect(() => { setT((x) => (x !== "" && Number(x) === value ? x : String(value))); }, [value]);
  return <input type="number" aria-label={label} min={min} max={max} step={step} value={t} style={{ width: 84 }}
    onChange={(e) => { setT(e.target.value); const v = Number(e.target.value); if (e.target.value !== "" && v >= min && v <= max) onChange(v); }} onBlur={() => setT(String(value))} />;
}
