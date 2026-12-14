import { useState } from "react";
import { api, Account, Person } from "../api";
import { useFetch } from "../useFetch";
import { ACCOUNT_TYPES, money, pretty } from "../format";
import { ErrorState, LoadingState } from "../components/ui";

// Saisie rapide : un clic remplit le formulaire, il ne reste qu'à indiquer le solde.
const PRESETS = [
  { label: "Compte courant", type: "courant", joint: false },
  { label: "Compte commun", type: "courant", joint: true },
  { label: "Livret A", type: "livret", joint: false },
  { label: "LDDS", type: "livret", joint: false },
  { label: "LEP", type: "livret", joint: false },
  { label: "PEA", type: "pea", joint: false },
  { label: "Assurance-vie", type: "assurance_vie", joint: false },
  { label: "PER", type: "per", joint: false },
];

const errorText = (e: unknown) => {
  const m = String(e).match(/^Error: \d+ (.*)$/s);
  try { return m ? JSON.parse(m[1]).detail ?? m[1] : String(e); } catch { return m ? m[1] : String(e); }
};
const toNumber = (s: string) => Number(s.replace(/\s/g, "").replace(",", ".") || 0);

export default function Household() {
  const [tick, setTick] = useState(0);
  const persons = useFetch(api.persons, [tick]);
  const accounts = useFetch(api.accounts, [tick]);
  const [err, setErr] = useState<string | null>(null);
  const run = async (f: () => Promise<unknown>) => {
    setErr(null);
    try { await f(); } catch (e) { setErr(errorText(e)); return false; }
    setTick((n) => n + 1);
    window.dispatchEvent(new Event("persons-changed"));   // le sélecteur en haut de page se met à jour
    return true;
  };

  if (persons.error || accounts.error) return <ErrorState error={persons.error ?? accounts.error!} what="le foyer" onRetry={() => location.reload()} />;
  if (!persons.data || !accounts.data) return <LoadingState />;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Personnes et comptes</h1>
          <div className="sub">Les personnes du foyer, leurs comptes, et qui détient quoi.</div>
        </div>
      </div>
      {err && <div className="notice" role="alert"><span>{err}</span></div>}
      <Persons persons={persons.data} accounts={accounts.data} run={run} />
      <AddAccount persons={persons.data} run={run} />
      <Accounts persons={persons.data} accounts={accounts.data} run={run} />
    </>
  );
}

type Run = (f: () => Promise<unknown>) => Promise<boolean>;

function Persons({ persons, accounts, run }: { persons: Person[]; accounts: Account[]; run: Run }) {
  const [name, setName] = useState("");
  const add = async () => { if (name.trim() && (await run(() => api.addPerson(name)))) setName(""); };
  const remove = (p: Person) => {
    const n = accounts.filter((a) => a.holders.some((h) => h.person_id === p.id)).length;
    const note = n ? ` Ses ${n} compte(s) sont conservés ; les parts sont réparties entre les autres titulaires.` : "";
    if (window.confirm(`Supprimer ${p.name} ?${note}`)) run(() => api.deletePerson(p.id));
  };
  return (
    <div className="card mb-16">
      <h2>Personnes</h2>
      {!persons.length && <p className="explain mt-0">Commencez par ajouter les personnes du foyer (une seule suffit).</p>}
      <div className="stack">
        {persons.map((p) => (
          <div key={p.id} className="line gap-8">
            <input defaultValue={p.name} aria-label={`Nom de ${p.name}`} maxLength={31}
              onBlur={async (e) => {
                const field = e.currentTarget;
                if (field.value.trim() !== p.name && !(await run(() => api.updatePerson(p.id, field.value, p.email ?? "")))) field.value = p.name;
              }} />
            <button className="ghost" onClick={() => remove(p)}>Supprimer</button>
          </div>
        ))}
        <form className="line gap-8" onSubmit={(e) => { e.preventDefault(); add(); }}>
          <input placeholder="Prénom" value={name} maxLength={31} onChange={(e) => setName(e.target.value)} aria-label="Nouvelle personne" />
          <button type="submit" className="primary" disabled={!name.trim()}>Ajouter</button>
        </form>
      </div>
      {!!persons.length && <p className="explain">Le nom sert aussi à reconnaître les virements entre vous : utilisez celui qui figure dans les libellés bancaires.</p>}
    </div>
  );
}

function Holders({ persons, value, onChange }: { persons: Person[]; value: number[]; onChange: (v: number[]) => void }) {
  return (
    <div className="toolbar mb-0">
      {persons.map((p) => (
        <label key={p.id} className="inline-check">
          <input type="checkbox" checked={value.includes(p.id)}
            onChange={() => onChange(value.includes(p.id) ? value.filter((x) => x !== p.id) : [...value, p.id])} />{p.name}
        </label>
      ))}
    </div>
  );
}

function AddAccount({ persons, run }: { persons: Person[]; run: Run }) {
  const [form, setForm] = useState({ name: "", type: "courant", institution: "", balance: "" });
  const [picked, setPicked] = useState<number[] | null>(null);
  const holders = picked ?? (persons.length === 1 ? [persons[0].id] : []);
  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const preset = (p: (typeof PRESETS)[number]) => {
    setForm((f) => ({ ...f, name: p.label, type: p.type }));
    if (p.joint) setPicked(persons.map((x) => x.id));
  };
  const balance = toNumber(form.balance);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await run(() => api.addAccount({ name: form.name, type: form.type, institution: form.institution, balance, holders }))) {
      setForm({ name: "", type: "courant", institution: "", balance: "" });
      setPicked(null);
    }
  };
  return (
    <form className="card mb-16" onSubmit={submit}>
      <h2>Ajouter un compte <span className="sub">saisi à la main, sans connexion bancaire</span></h2>
      <div className="stack">
        <div className="chips">
          {PRESETS.map((p) => <button type="button" key={p.label} className="chip" onClick={() => preset(p)}>{p.label}</button>)}
        </div>
        <input placeholder="Nom du compte" value={form.name} onChange={(e) => set("name", e.target.value)} aria-label="Nom du compte" />
        <select value={form.type} onChange={(e) => set("type", e.target.value)} aria-label="Type de compte">
          {Object.entries(ACCOUNT_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input placeholder="Banque ou établissement (facultatif)" value={form.institution} onChange={(e) => set("institution", e.target.value)} aria-label="Établissement" />
        <input inputMode="decimal" placeholder="Solde actuel (€)" value={form.balance} onChange={(e) => set("balance", e.target.value)} aria-label="Solde actuel" />
        {persons.length ? <><div className="acct-meta">Titulaire(s)</div><Holders persons={persons} value={holders} onChange={setPicked} /></>
          : <div className="acct-meta">Ajoutez d'abord une personne pour rattacher le compte.</div>}
        <div><button type="submit" className="primary" disabled={!form.name.trim() || Number.isNaN(balance) || (!!persons.length && !holders.length)}>Ajouter le compte</button></div>
      </div>
    </form>
  );
}

function Accounts({ persons, accounts, run }: { persons: Person[]; accounts: Account[]; run: Run }) {
  if (!accounts.length) return <div className="card"><div className="empty">Aucun compte pour l'instant.</div></div>;
  return (
    <div className="card">
      <h2>Comptes <span className="sub">{accounts.length}</span></h2>
      {accounts.map((a) => {
        const manual = a.source === "manuel";
        const held = a.holders.map((h) => h.person_id);
        return (
          <section key={`${a.id}-${a.balance}`} className="bank-session">
            <div className="line ai-flex-start">
              <div>
                <b className="fs-15">{pretty(a.name)}</b>
                <div className="acct-meta mt-2">{ACCOUNT_TYPES[a.type] ?? a.type}{a.institution ? ` · ${a.institution}` : ""} · {manual ? "saisi à la main" : "synchronisé avec la banque"}</div>
              </div>
              <b>{money(a.balance)}</b>
            </div>
            {!!persons.length && (
              <Holders persons={persons} value={held}
                onChange={(ids) => run(() => api.setHolders(a.id, ids))} />
            )}
            {manual && (
              <div className="line gap-8 mt-6">
                <input inputMode="decimal" defaultValue={a.balance ?? ""} aria-label={`Solde de ${a.name}`}
                  onBlur={(e) => {
                    const v = toNumber(e.target.value);
                    if (!Number.isNaN(v) && v !== Number(a.balance)) run(() => api.setBalance(a.id, v));
                  }} />
                <button className="ghost" onClick={() => window.confirm(`Supprimer « ${a.name} » et son historique ?`) && run(() => api.deleteAccount(a.id))}>Supprimer</button>
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
