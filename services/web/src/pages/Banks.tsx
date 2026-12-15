import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { Account, api, BankSession, WebBank, WebStart } from "../api";
import { useFetch } from "../useFetch";
import { date, dateTime, pretty } from "../format";
import { ErrorState, LoadingState } from "../components/ui";
import Status, { Level } from "../components/Status";

const RENEW_DAYS = 14;
// pays couverts par Enable Banking (Espace économique européen et Royaume-Uni)
const COUNTRIES = "AT BE BG CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LI LT LU LV MT NL NO PL PT RO SE SI SK".split(" ");

function expiry(s: BankSession): [Level, string] {
  if (s.days_left < 0) return ["critical", "Expiré"];
  if (s.days_left <= RENEW_DAYS) return ["warning", `${s.days_left} j restants`];
  return ["good", `${s.days_left} j restants`];
}

export default function Banks() {
  const [params, setParams] = useSearchParams();
  const [tick, setTick] = useState(0);
  const sessions = useFetch(api.bankSessions, [tick]);
  const accounts = useFetch(api.accounts, [tick]);
  const persons = useFetch(api.persons);
  const refresh = () => setTick((n) => n + 1);
  // retour de la banque : la première synchro tourne en arrière-plan, la liste est relue jusqu'à l'arrivée des comptes
  const waiting = !!params.get("ok") && tick < 40 && !!sessions.data?.some((s) => s.accounts.some((a) => !a.account_id));
  useEffect(() => {
    if (!waiting) return;
    const t = setTimeout(refresh, 3000);
    return () => clearTimeout(t);
  }, [waiting, tick]);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // redirection vers la banque : l'URL Enable Banking renvoie ensuite sur /api/bank/callback puis ici
  const go = async (key: string, start: () => Promise<{ url: string }>) => {
    setBusy(key); setErr(null);
    try { window.location.assign((await start()).url); }
    catch (e) { setErr(String(e)); setBusy(null); }
  };

  const ok = params.get("ok"), erreur = params.get("erreur");
  const current = sessions.data?.filter((s) => s.status === "active") ?? [];
  const replaced = sessions.data?.filter((s) => s.status !== "active") ?? [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Banques</h1>
          <div className="sub">Accès DSP2 via Enable Banking : consentement à renouveler tous les 90 à 180 jours selon la banque.</div>
        </div>
      </div>

      {(ok || erreur) && (
        <div className="notice" style={ok ? { borderColor: "var(--pos)", color: "var(--pos)" } : undefined} role="status">
          <span>
            {ok ? <>
              <b>{ok}</b> connectée : {params.get("comptes")} compte(s), accès jusqu'au {date(params.get("jusqu"))}.
              {params.get("comptes") === "0"
                ? " Aucun compte renvoyé : déclarer les comptes dans le portail Enable Banking (« Link accounts »), puis renouveler."
                : " Première synchronisation en cours (quelques secondes à quelques minutes), puis indiquez ci-dessous à qui est chaque compte."}
            </> : erreur}
          </span>
          <button className="ghost" aria-label="Fermer" onClick={() => setParams({}, { replace: true })}>✕</button>
        </div>
      )}
      {err && <div className="notice" role="alert"><span>{err}</span></div>}

      <div className="card mb-16">
        <h2>Accès bancaires <span className="sub">{current.length} session(s) active(s)</span></h2>
        {sessions.error ? <ErrorState error={sessions.error} what="les accès bancaires" onRetry={() => location.reload()} /> : current.length ? (
          <div>
            {current.map((s) => {
              const [level, label] = expiry(s);
              return (
                <section key={s.session_id} className="bank-session">
                  <div className="line ai-flex-start">
                    <div>
                      <b className="fs-15">{s.bank}</b>
                      <div className="acct-meta mt-2">
                        {s.accounts.length ? s.accounts.map((a) => (
                          <div key={a.uid} className="mb-8">
                            <span className="d-block">{a.name ? pretty(a.name) : "Compte en attente de synchro"}</span>
                            <Owners account={accounts.data?.find((x) => x.id === a.account_id)} persons={persons.data ?? []} onChange={refresh} />
                          </div>
                        )) : "Aucun compte renvoyé (voir « Link accounts »)"}
                      </div>
                    </div>
                    <button className={s.days_left <= RENEW_DAYS ? "primary" : ""} disabled={!!busy}
                      onClick={() => go(s.session_id, () => api.bankRenew(s.session_id))}>
                      {busy === s.session_id ? "Redirection…" : "Renouveler"}
                    </button>
                  </div>
                  <div className="chips ai-center">
                    <Status level={level}>{label}</Status>
                    <span className="acct-meta">jusqu'au {date(s.valid_until)} · dernière synchro {dateTime(s.last_sync_at)}</span>
                  </div>
                  {s.last_error && <div className="acct-meta neg">{s.last_error}</div>}
                </section>
              );
            })}
          </div>
        ) : sessions.loading ? <LoadingState /> : <div className="empty">Aucune banque connectée.</div>}
        {!!replaced.length && (
          <details className="mt-12">
            <summary className="acct-meta">{replaced.length} ancienne(s) session(s) remplacée(s)</summary>
            <ul className="acct-meta">
              {replaced.map((s) => <li key={s.session_id}>{s.bank} — créée le {date(s.created_at)}, valable jusqu'au {date(s.valid_until)}</li>)}
            </ul>
          </details>
        )}
      </div>

      <SiteBanks persons={persons.data ?? []} />

      <div className="grid two">
        <AddBank persons={persons.data ?? []} busy={busy} onStart={(bank, holders, country) => go("add", () => api.bankAuth(bank, holders, country))} />
        <div className="card">
          <h2>À savoir</h2>
          <p className="explain mt-0">
            L'application Enable Banking est en <b>mode restreint</b> (gratuit, limité à nos propres comptes) :
            seuls les comptes déclarés dans le portail Enable Banking (<b>« Link accounts »</b>) sont renvoyés.
            Un compte absent après connexion : le lier dans le portail, puis « Renouveler ».
          </p>
          <p className="explain">
            L'adresse de retour <code>{window.location.origin}/api/bank/callback</code> doit figurer dans les
            URL de redirection autorisées de l'application, dans le portail.
          </p>
          <p className="explain">
            Pour ces comptes, les identifiants sont saisis sur le site de la banque, jamais ici. Une notification ntfy prévient
            {` ${RENEW_DAYS}`} jours avant l'expiration ; renouveler conserve les comptes et leur historique.
          </p>
        </div>
      </div>
    </>
  );
}

/** À qui est ce compte ? Un toucher rattache ou détache ; plusieurs personnes = compte commun. */
function Owners({ account, persons, onChange }: {
  account: Account | undefined; persons: { id: number; name: string }[]; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  if (!account) return null;                 // pas encore synchronisé
  if (!persons.length) return <Link to="/foyer" className="acct-meta">Ajouter les personnes du foyer pour le rattacher</Link>;
  const held = account.holders.map((h) => h.person_id);
  const toggle = async (id: number) => {
    setBusy(true);
    try { await api.setHolders(account.id, held.includes(id) ? held.filter((x) => x !== id) : [...held, id]); onChange(); }
    finally { setBusy(false); }
  };
  return (
    <div className="chips" role="group" aria-label={`Titulaires de ${account.name}`}>
      {persons.map((p) => (
        <button key={p.id} type="button" disabled={busy} aria-pressed={held.includes(p.id)}
          className={held.includes(p.id) ? "chip on" : "chip"} onClick={() => toggle(p.id)}>{held.includes(p.id) ? "✓" : "+"} {p.name}</button>
      ))}
    </div>
  );
}

function AddBank({ persons, busy, onStart }: {
  persons: { id: number; name: string }[]; busy: string | null; onStart: (bank: string, holders: number[], country: string) => void;
}) {
  const [country, setCountry] = useState(() => {
    const region = navigator.language.split("-")[1]?.toUpperCase() ?? "";
    return COUNTRIES.includes(region) ? region : "FR";
  });
  const banks = useFetch(() => api.aspsps(country), [country]);
  const [q, setQ] = useState("");
  const [bank, setBank] = useState("");
  const [params] = useSearchParams();
  const [holders, setHolders] = useState<number[]>(() => (params.get("personne") ? [Number(params.get("personne"))] : []));
  const list = useMemo(() => {
    const t = q.trim().toLocaleLowerCase("fr-FR");
    return (banks.data ?? []).filter((b) => !t || b.name.toLocaleLowerCase("fr-FR").includes(t));
  }, [banks.data, q]);
  const picked = banks.data?.find((b) => b.name === bank);
  const toggle = (id: number) => setHolders((h) => (h.includes(id) ? h.filter((x) => x !== id) : [...h, id]));

  return (
    <div className="card">
      <h2>Ajouter une banque</h2>
      {banks.error ? <div className="err p-0 ta-left">Liste des banques indisponible ({banks.error}).</div> : (
        <div className="stack">
          <select value={country} onChange={(e) => { setCountry(e.target.value); setBank(""); }} aria-label="Pays de la banque">
            {COUNTRIES.map((c) => <option key={c} value={c}>{new Intl.DisplayNames(["fr"], { type: "region" }).of(c)}</option>)}
          </select>
          <input type="search" placeholder="Rechercher votre banque" value={q} onChange={(e) => setQ(e.target.value)} />
          <select size={6} value={bank} onChange={(e) => setBank(e.target.value)} aria-label="Banque">
            {banks.loading && <option disabled>Chargement…</option>}
            {list.map((b) => <option key={b.name} value={b.name}>{b.name}{b.beta ? " (bêta)" : ""}</option>)}
          </select>
          {picked && <div className="acct-meta">Consentement maximal chez cette banque : {picked.max_days} jours.</div>}
          <div>
            <div className="acct-meta mb-6">Titulaire(s), facultatif : modifiable compte par compte après la connexion</div>
            {!persons.length && <Link to="/foyer" className="acct-meta">Ajouter d'abord les personnes du foyer</Link>}
            <div className="toolbar mb-0">
              {persons.map((p) => (
                <label key={p.id} className="inline-check">
                  <input type="checkbox" checked={holders.includes(p.id)} onChange={() => toggle(p.id)} />{p.name}
                </label>
              ))}
            </div>
          </div>
          <div>
            <button className="primary" disabled={!bank || !!busy} onClick={() => onStart(bank, holders, country)}>
              {busy === "add" ? "Redirection vers la banque…" : "Ajouter une banque"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Livrets, PEL, LEP, PER, assurance-vie : lus sur le site de la banque (connecteurs de Picsou) ──────────

const detail = (e: unknown) => {
  const m = String(e).match(/^Error: \d+ (.*)$/s);
  try { return m ? JSON.parse(m[1]).detail ?? m[1] : String(e); } catch { return m ? m[1] : String(e); }
};

function SiteBanks({ persons }: { persons: { id: number; name: string }[] }) {
  const [tick, setTick] = useState(0);
  const banks = useFetch(api.webBanks, [tick]);
  const waiting = banks.data?.some((b) => b.progress && ["validation", "synchro"].includes(b.progress.state));
  useEffect(() => {                      // validation sur le téléphone : l'état est relu toutes les 2 s
    if (!waiting) return;
    const t = setInterval(() => setTick((n) => n + 1), 2000);
    return () => clearInterval(t);
  }, [waiting]);
  const target = useLocation().hash.slice(1);    // « epargne-<banque> »
  const ready = !!banks.data;
  useEffect(() => {                      // lien « Connecter mon épargne »
    if (target && ready) document.getElementById(target)?.scrollIntoView({ block: "start" });
  }, [target, ready]);
  if (banks.data?.length === 0) return null;   // aucun connecteur de site installé
  return (
    <div className="card mb-16">
      <h2>Livrets, PEA et assurance-vie <span className="sub">lus sur le site de la banque : la DSP2 ne donne que les comptes courants</span></h2>
      {banks.error ? <ErrorState error={banks.error} what="les connexions aux sites" onRetry={() => setTick((n) => n + 1)} />
        : banks.loading && !banks.data ? <LoadingState />
        : <div className="grid two">{banks.data?.map((b) => <SiteBank key={b.bank} b={b} startOpen={target === `epargne-${b.bank}` && !b.connected} persons={persons} onChange={() => setTick((n) => n + 1)} />)}</div>}
      <p className="explain">
        Le mot de passe et les chiffres du clavier ne font que transiter vers le connecteur : ils ne sont ni gardés ni
        journalisés. Seule la session du site est conservée, chiffrée ; la banque la ferme d'elle-même au bout d'un
        moment, il suffit alors de se reconnecter. Les comptes déjà saisis à la main sont repris avec leur historique.
        Pour un PEA ou un compte-titres, seul le solde est lu (pas les lignes de titres) : les positions se saisissent ou
        s'importent en CSV dans Placements.
      </p>
    </div>
  );
}

function SiteBank({ b, startOpen, persons, onChange }: { b: WebBank; startOpen: boolean; persons: { id: number; name: string }[]; onChange: () => void }) {
  const [open, setOpen] = useState(startOpen);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [holders, setHolders] = useState<number[]>(() => Object.keys(b.holders).map(Number));
  const [start, setStart] = useState<WebStart | null>(null);
  const [positions, setPositions] = useState<number[]>([]);
  const [code, setCode] = useState("");
  const filled = b.fields.every((f) => !!(values[f.name] ?? "").trim());
  const p = b.progress;
  const working = !!p && ["validation", "synchro"].includes(p.state);

  const run = async (f: () => Promise<void>) => {
    setBusy(true); setErr(null);
    try { await f(); } catch (e) { setErr(detail(e)); } finally { setBusy(false); }
  };
  const reset = () => { setStart(null); setPositions([]); setCode(""); setValues({}); setOpen(false); };
  const begin = () => run(async () => {
    const r = await api.webStart(b.bank, values, holders);
    setValues({});                       // identifiant et mot de passe : jamais gardés dans la page
    if (r.step === "fini") { reset(); onChange(); return; }
    setStart(r);
    if (r.step === "appli") { await api.webComplete(b.bank, r.process_id!, null); reset(); onChange(); }
  });
  const sendKeypad = () => run(async () => {
    const r = await api.webKeypad(b.bank, start!.process_id!, positions);
    if (r.step === "sms") { setStart({ ...start!, step: "sms", keypad: undefined }); setPositions([]); return; }   // BNP : code SMS après le clavier
    reset(); onChange();
  });
  const sendSms = () => run(async () => { await api.webComplete(b.bank, start!.process_id!, code); reset(); onChange(); });
  const toggle = (id: number) => setHolders((h) => (h.includes(id) ? h.filter((x) => x !== id) : [...h, id]));

  return (
    <section className="bank-session" id={`epargne-${b.bank}`}>
      <div className="line ai-flex-start">
        <div>
          <b className="fs-15">{b.label}</b>
          <div className="acct-meta mt-2">{b.what}</div>
        </div>
        {b.connected
          ? <button disabled={busy || working} onClick={() => run(async () => { await api.webSync(b.bank); onChange(); })}>
              {busy ? "Lecture…" : "Synchroniser"}</button>
          : !open && <button className="primary" onClick={() => setOpen(true)}>Se connecter</button>}
      </div>
      <div className="chips ai-center">
        {b.connected ? <Status level="good">Connecté</Status>
          : b.last_sync_at ? <Status level="warning">À reconnecter</Status> : <span className="acct-meta">Non connecté</span>}
        {b.last_sync_at && <span className="acct-meta">dernière synchro {dateTime(b.last_sync_at)}</span>}
      </div>
      {!!b.accounts.length && (
        <div className="acct-meta">{b.accounts.map((a) => <span key={a.external_id} className="d-block">{pretty(a.name)}</span>)}
          {b.unsupported > 0 && <span className="d-block">{b.unsupported} contrat(s) non lu(s) (assurances, prêts…)</span>}</div>
      )}
      {p && <div className={`acct-meta ${p.state === "erreur" ? "neg" : ""}`} role="status">{p.message}</div>}
      {b.last_error && !p && <div className="acct-meta neg">{b.last_error}</div>}
      {err && <div className="acct-meta neg" role="alert">{err}</div>}

      {open && !start && (
        <div className="stack mt-10">
          {b.fields.map((f) => f.kind === "select" ? (
            <select key={f.name} value={values[f.name] ?? ""} aria-label={f.label} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}>
              <option value="">{f.label}…</option>
              {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <input key={f.name} type={f.kind === "password" ? "password" : "text"} inputMode={f.kind === "digits" ? "numeric" : undefined}
                   autoComplete={f.kind === "password" ? "current-password" : "username"} placeholder={f.label} value={values[f.name] ?? ""}
                   onChange={(e) => setValues({ ...values, [f.name]: f.kind === "digits" ? e.target.value.replace(/\D/g, "") : e.target.value })}
                   aria-label={`${f.label} ${b.label}`} />
          ))}
          <div className="toolbar mb-0">
            {persons.map((x) => (
              <label key={x.id} className="inline-check"><input type="checkbox" checked={holders.includes(x.id)} onChange={() => toggle(x.id)} />{x.name}</label>
            ))}
          </div>
          <div className="line gap-6">
            <button className="primary" disabled={busy || !filled} onClick={begin}>
              {busy ? "Connexion…" : "Continuer"}</button>
            <button className="ghost" onClick={reset}>Annuler</button>
          </div>
        </div>
      )}

      {start?.step === "clavier" && start.keypad && (
        <div className="stack mt-10">
          <div className="acct-meta">Tapez votre code sur le clavier de la banque ({positions.length} chiffre{positions.length > 1 ? "s" : ""}),
            puis validez la demande dans l'appli de votre banque sur votre téléphone.</div>
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${start.keypad.columns}, 56px)`, gap: 6 }}>
            {(start.keypad.images ?? start.keypad.keys ?? []).map((src, i) => (
              <button key={i} type="button" className="ghost" style={{ padding: 4, height: 56 }} disabled={busy || positions.length >= 12}
                      aria-label={`Touche ${i + 1}`} onClick={() => setPositions((x) => [...x, i])}>
                {start.keypad!.images ? <img src={src} alt="" style={{ maxWidth: "100%", maxHeight: "100%" }} /> : <b className="fs-15">{src}</b>}
              </button>
            ))}
          </div>
          <div className="mono" aria-live="polite">{"•".repeat(positions.length) || "\u00a0"}</div>
          <div className="line gap-6">
            <button className="primary" disabled={busy || positions.length < 6} onClick={sendKeypad}>{busy ? "Envoi…" : "Valider"}</button>
            <button className="ghost" disabled={busy} onClick={() => setPositions([])}>Effacer</button>
            <button className="ghost" disabled={busy} onClick={reset}>Annuler</button>
          </div>
        </div>
      )}

      {start?.step === "sms" && (
        <div className="stack mt-10">
          <input inputMode="numeric" autoComplete="one-time-code" placeholder="Code reçu par SMS" value={code}
                 onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} aria-label="Code SMS" />
          <div className="line gap-6">
            <button className="primary" disabled={busy || code.length < 4} onClick={sendSms}>Valider</button>
            <button className="ghost" onClick={reset}>Annuler</button>
          </div>
        </div>
      )}

      {b.connected && !working && (
        <div className="mt-6">
          <button className="ghost acct-meta" onClick={() => run(async () => { await api.webForget(b.bank); onChange(); })}>
            Oublier la session</button>
        </div>
      )}
    </section>
  );
}
