import { Link } from "react-router-dom";
import { api } from "../api";
import { date, money0 } from "../format";
import { usePerson } from "../person";
import { useFetch } from "../useFetch";
import { Card } from "./ui";

/** Livrets, PEA, assurance-vie vus dans les virements mais pas encore suivis : les montrer, et proposer de les connecter. */
export default function SavingsHint({ compact = false }: { compact?: boolean }) {
  const { person } = usePerson();
  const found = useFetch(() => api.detectedSavings(person), [person]);
  const accounts = useFetch(api.accounts);
  const sites = useFetch(api.webBanks);
  if (!found.data?.length) return null;
  // « Banque Populaire » et « Banque Populaire Grand Ouest » désignent la même banque
  const mine = (accounts.data ?? []).map((a) => (a.institution ?? "").toLocaleLowerCase("fr-FR"));
  const site = sites.data?.find((b) => !b.connected && (b.last_sync_at || mine.some((m) => m.startsWith(b.institution.toLocaleLowerCase("fr-FR")))));
  const action = site
    ? <Link to={`/banques#epargne-${site.bank}`} className="btn primary">Connecter mon épargne {site.label}</Link>
    : <Link to="/foyer" className="btn primary">Ajouter ces comptes</Link>;
  const names = found.data.filter((g) => g.code !== "inconnu").map((g) => g.label);

  if (compact) return (
    <div className="notice">
      <span><b>Votre épargne n'est pas encore dans ce total.</b> {names.length > 0 && <>Repéré dans vos virements : {names.join(", ")}.</>}</span>
      {action}
    </div>
  );
  return (
    <Card title="Épargne repérée, pas encore connectée" aside="solde inconnu">
      <div className="stack">
        {found.data.map((g) => (
          <div key={g.code} className="line">
            <div>
              <b>{g.label}</b>
              <div className="acct-meta">
                {g.n} virement{g.n > 1 ? "s" : ""} depuis le {date(g.first)}{g.code === "inconnu" && " · la banque ne précise pas la destination"}
              </div>
            </div>
            <div className="acct-meta ta-right">
              {g.deposits > 0 && <div>{money0(g.deposits)} versés</div>}
              {g.withdrawals > 0 && <div>{money0(g.withdrawals)} retirés</div>}
            </div>
          </div>
        ))}
        <p className="explain">
          Ces montants viennent des virements de vos comptes courants : ce ne sont pas des soldes.
          {site ? " Connectez l'épargne pour voir les soldes et les opérations." : " Ajoutez ces comptes à la main pour suivre leur solde."}
        </p>
        <div>{action}</div>
      </div>
    </Card>
  );
}
