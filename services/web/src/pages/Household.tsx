import { useState } from "react";
import { Link } from "react-router-dom";
import { api, Account, Person } from "../api";
import { useFetch } from "../useFetch";
import { ACCOUNT_TYPES, accountKind, cardsUnderAccounts, money, pretty } from "../format";
import { ErrorState, LoadingState } from "../components/ui";

// Un toucher sur un type ouvre la saisie dans la carte de la personne : il ne reste que le solde.
const PRESETS = [
  { label: "Compte courant", type: "courant" },
  { label: "Livret A", type: "livret" },
  { label: "LDDS", type: "livret" },
  { label: "LEP", type: "livret" },
  { label: "PEA", type: "pea" },
  { label: "Assurance-vie", type: "assurance_vie" },
  { label: "PER", type: "per" },
  { label: "Autre", type: "autre" },
];

const errorText = (e: unknown) => {
  const m = String(e).match(/^Error: \d+ (.*)$/s);
  try { return m ? JSON.parse(m[1]).detail ?? m[1] : String(e); } catch { return m ? m[1] : String(e); }
};
const toNumber = (s: string) => Number(s.replace(/\s/g, "").replace(",", ".") || 0);

type Run = (f: () => Promise<unknown>) => Promise<boolean>;
const holderIds = (a: Account) => a.holders.map((h) => h.person_id);

export default function Household() {
  const [tick, setTick] = useState(0);
  const persons = useFetch(api.persons, [tick]);
  const accounts = useFetch(api.accounts, [tick]);
  const [err, setErr] = useState<string | null>(null);
  const run: Run = async (f) => {
    setErr(null);
    try { await f(); } catch (e) { setErr(errorText(e)); return false; }
    setTick((n) => n + 1);
    window.dispatchEvent(new Event("persons-changed"));   // le sélecteur en haut de page se met à jour
    return true;
  };

  if (persons.error || accounts.error) return <ErrorState error={persons.error ?? accounts.error!} what="le foyer" onRetry={() => location.reload()} />;
  if (!persons.data || !accounts.data) return <LoadingState />;
  const orphans = accounts.data.filter((a) => !a.holders.length);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Personnes et comptes</h1>
          <div className="sub">Chaque personne et ses comptes. Un compte commun apparaît chez chacun de ses titulaires.</div>
        </div>
      </div>
      {err && <div className="notice" role="alert"><span>{err}</span></div>}
      {persons.data.map((p) => <PersonCard key={p.id} person={p} persons={persons.data!} accounts={accounts.data!} run={run} />)}
      {!!orphans.length && (
        <div className="card mb-16">
          <h2>Sans titulaire <span className="sub">{orphans.length} compte(s)</span></h2>
          {orphans.map((a) => <AccountRow key={a.id} account={a} all={accounts.data!} run={run} persons={persons.data!} />)}
        </div>
      )}
      <AddPerson first={!persons.data.length} run={run} />
    </>
  );
}

function AddPerson({ first, run }: { first: boolean; run: Run }) {
  const [name, setName] = useState("");
  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (name.trim() && (await run(() => api.addPerson(name)))) setName("");
  };
  return (
    <form className="card mb-16" onSubmit={add}>
      <h2>{first ? "Qui fait partie du foyer ?" : "Ajouter une personne"}</h2>
      <div className="line gap-8">
        <input placeholder="Prénom" value={name} maxLength={31} onChange={(e) => setName(e.target.value)} aria-label="Nouvelle personne" />
        <button type="submit" className="primary" disabled={!name.trim()}>Ajouter</button>
      </div>
      <p className="explain">Le nom sert aussi à reconnaître les virements entre vous : utilisez celui qui figure dans les libellés bancaires.</p>
    </form>
  );
}

function PersonCard({ person, persons, accounts, run }: { person: Person; persons: Person[]; accounts: Account[]; run: Run }) {
  const [preset, setPreset] = useState<(typeof PRESETS)[number] | null>(null);
  const mine = accounts.filter((a) => holderIds(a).includes(person.id));
  const others = accounts.filter((a) => !a.card_of && !holderIds(a).includes(person.id));
  const remove = () => {
    const note = mine.length ? ` Ses ${mine.length} compte(s) sont conservés.` : "";
    if (window.confirm(`Supprimer ${person.name} ?${note}`)) run(() => api.deletePerson(person.id));
  };
  return (
    <div className="card mb-16">
      <div className="line gap-8">
        <input defaultValue={person.name} aria-label={`Nom de ${person.name}`} maxLength={31}
          onBlur={async (e) => {
            const field = e.currentTarget;
            if (field.value.trim() !== person.name && !(await run(() => api.updatePerson(person.id, field.value, person.email ?? "")))) field.value = person.name;
          }} />
        <button className="ghost" onClick={remove}>Supprimer la personne</button>
      </div>

      {cardsUnderAccounts(mine).map((a) => <AccountRow key={a.id} account={a} all={accounts} person={person} persons={persons} run={run} />)}

      <div className="acct-meta mt-12 mb-6">Ajouter un compte à {person.name}</div>
      <div className="chips">
        {PRESETS.map((x) => (
          <button type="button" key={x.label} className={preset?.label === x.label ? "chip on" : "chip"}
            aria-pressed={preset?.label === x.label} onClick={() => setPreset(x)}>+ {x.label}</button>
        ))}
      </div>
      <div className="mt-8"><Link to={`/banques?personne=${person.id}`} className="btn ghost">Connecter une banque pour {person.name}</Link></div>
      {preset && <NewAccount key={preset.label} preset={preset} person={person} persons={persons} run={run} close={() => setPreset(null)} />}

      {!!others.length && (
        <select className="mt-10" value="" aria-label={`Rattacher un compte existant à ${person.name}`}
          onChange={(e) => {
            const a = others.find((x) => x.id === Number(e.target.value));
            if (a) run(() => api.setHolders(a.id, [...holderIds(a), person.id]));
          }}>
          <option value="" disabled>Rattacher un compte déjà créé…</option>
          {others.map((a) => <option key={a.id} value={a.id}>{pretty(a.name)}{a.holders.length ? ` (${a.holders.map((h) => h.name).join(", ")})` : ""}</option>)}
        </select>
      )}
    </div>
  );
}

function NewAccount({ preset, person, persons, run, close }: {
  preset: (typeof PRESETS)[number]; person: Person; persons: Person[]; run: Run; close: () => void }) {
  const [name, setName] = useState(preset.type === "autre" ? "" : preset.label);
  const [balance, setBalance] = useState("");
  const [institution, setInstitution] = useState("");
  const [type, setType] = useState(preset.type);
  const [shared, setShared] = useState<number[]>([]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await run(() => api.addAccount({ name, type, institution, balance: toNumber(balance), holders: [person.id, ...shared] }))) close();
  };
  return (
    <form className="stack mt-10" onSubmit={submit}>
      <input autoFocus inputMode="decimal" placeholder="Solde actuel (€)" value={balance} onChange={(e) => setBalance(e.target.value)} aria-label="Solde actuel" />
      <input placeholder="Nom du compte" value={name} onChange={(e) => setName(e.target.value)} aria-label="Nom du compte" />
      {preset.type === "autre" && (
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type de compte">
          {Object.entries(ACCOUNT_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      )}
      <input placeholder="Banque (facultatif)" value={institution} onChange={(e) => setInstitution(e.target.value)} aria-label="Banque" />
      {persons.length > 1 && (
        <div className="toolbar mb-0">
          <span className="acct-meta">Compte commun avec :</span>
          {persons.filter((p) => p.id !== person.id).map((p) => (
            <label key={p.id} className="inline-check">
              <input type="checkbox" checked={shared.includes(p.id)}
                onChange={() => setShared((v) => (v.includes(p.id) ? v.filter((x) => x !== p.id) : [...v, p.id]))} />{p.name}
            </label>
          ))}
        </div>
      )}
      <div className="line gap-6">
        <button type="submit" className="primary" disabled={!name.trim() || Number.isNaN(toNumber(balance))}>Ajouter le compte</button>
        <button type="button" className="ghost" onClick={close}>Annuler</button>
      </div>
    </form>
  );
}

/** Une ligne de compte, dans la carte d'une personne (`person`) ou dans « Sans titulaire ». */
function AccountRow({ account: a, all, person, persons, run }: { account: Account; all: Account[]; person?: Person; persons: Person[]; run: Run }) {
  const [editing, setEditing] = useState(false);
  const manual = a.source === "manuel";
  const co = a.holders.filter((h) => h.person_id !== person?.id).map((h) => h.name);
  return (
    <section className="bank-session">
      <div className="line ai-flex-start">
        <div>
          <b className="fs-15">{pretty(a.name)}</b>
          <div className="acct-meta mt-2">
            {accountKind(a, all)}{a.institution ? ` · ${a.institution}` : ""}{person && co.length ? ` · commun avec ${co.join(", ")}` : ""} · {manual ? "saisi à la main" : "synchronisé avec la banque"}
          </div>
        </div>
        <b>{money(a.balance)}</b>
      </div>
      {editing ? <EditAccount account={a} run={run} close={() => setEditing(false)} /> : (
        <div className="line gap-8 mt-6">
          <button className="ghost" onClick={() => setEditing(true)}>Modifier</button>
          {a.card_of ? null : person   /* une carte suit les titulaires de son compte */
            ? <button className="ghost" onClick={() => run(() => api.setHolders(a.id, holderIds(a).filter((x) => x !== person.id)))}>Détacher</button>
            : !!persons.length && (
              <select value="" aria-label={`Titulaire de ${a.name}`} onChange={(e) => run(() => api.setHolders(a.id, [Number(e.target.value)]))}>
                <option value="" disabled>Rattacher à…</option>
                {persons.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            )}
          {manual && <button className="ghost" onClick={() => window.confirm(`Supprimer « ${a.name} » et son historique ?`) && run(() => api.deleteAccount(a.id))}>Supprimer</button>}
        </div>
      )}
    </section>
  );
}

function EditAccount({ account: a, run, close }: { account: Account; run: Run; close: () => void }) {
  const manual = a.source === "manuel";
  const [name, setName] = useState(a.name);
  const [type, setType] = useState<string>(a.type);
  const [institution, setInstitution] = useState(a.institution ?? "");
  const [balance, setBalance] = useState(String(a.balance ?? ""));
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const ok = await run(async () => {
      await api.editAccount(a.id, { name, type, institution });
      if (manual && toNumber(balance) !== Number(a.balance)) await api.setBalance(a.id, toNumber(balance));
    });
    if (ok) close();
  };
  return (
    <form className="stack mt-10" onSubmit={submit}>
      <input value={name} onChange={(e) => setName(e.target.value)} aria-label="Nom du compte" placeholder="Nom du compte" />
      {manual && (
        <>
          <input inputMode="decimal" value={balance} onChange={(e) => setBalance(e.target.value)} aria-label="Solde actuel" placeholder="Solde actuel (€)" />
          <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type de compte">
            {Object.entries(ACCOUNT_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <input value={institution} onChange={(e) => setInstitution(e.target.value)} aria-label="Banque" placeholder="Banque (facultatif)" />
        </>
      )}
      <div className="line gap-6">
        <button type="submit" className="primary" disabled={!name.trim() || Number.isNaN(toNumber(balance))}>Enregistrer</button>
        <button type="button" className="ghost" onClick={close}>Annuler</button>
      </div>
    </form>
  );
}
