# 002 — Argent mis de côté

## Besoin
La vue « Évolution » ([001](001-evolution-par-compte.md)) montre les soldes. Elle ne dit pas **combien on met de côté**, ni
ce qu'un placement a reçu avant d'être connecté : sa courbe commence le jour de la connexion.

## Comportement
1. **Page Épargne** (`/epargne`) : total, net du mois, moyenne des mois complets, plus-value affichée par la banque, intérêts reçus.
2. **Graphique** par mois, par compte ou cumulé. Mis de côté = versé moins repris. Un mois suit le cycle de budget.
3. **Vie de chaque compte** : versé, repris, plus-value et lignes du placement, courbe du solde (et des versements pour les placements), derniers mouvements.
4. **Accueil** : total et net du mois. La courbe du patrimoine tient compte des versements passés des placements.
5. Respecte la vue choisie (personne, foyer, tous).

## Règles de calcul
- Un compte d'épargne qui donne ses opérations (livret) fait foi. Sinon (PEA, assurance-vie), on utilise les virements vus
  depuis les comptes courants. Jamais les deux.
- Les virements entre comptes d'épargne et les intérêts ne sont pas de l'argent mis de côté.
- La destination vient du libellé. Si la banque ne la précise pas, elle est déduite seulement s'il reste un unique compte
  inexpliqué, avec un solde compatible ; l'écran le signale.
- **Plus-values et intérêts : jamais calculés.** Plus-value = celle que la banque affiche, lue avec les lignes du placement
  (`bank_readings`) ; le total d'un compte n'est donné que si toutes ses lignes en ont une. Intérêts = opérations d'intérêts
  réellement versées. Sinon : « non communiquée ».
- Versements d'un placement : repris depuis l'ouverture si les virements connus expliquent le premier solde (à 5 % près).
  Les versements estimés portent « ≈ ».
- Fiscalité : les intérêts versés viennent des relevés ; l'estimation de l'année (« ≈ ») est masquée si le solde du début
  d'année est inconnu.
- Livret vers compte commun : versement pour le foyer, épargne reprise dans la vue « Tous » (et non un revenu).

## Hors périmètre
- Rendement annualisé (TWR/XIRR).
- Banques dont le connecteur ne lit pas les lignes : la plus-value reste « non communiquée ».
- Historique antérieur à ce que la banque fournit (environ 90 jours).

## Vérification
- `services/ledger/tests/test_savings.py` : attribution, doublons, cycles, plus-value recopiée, courbe, historique du patrimoine.
- `db/tests/retraits_epargne.sql` : livret vers compte commun, livret suivi ou non.
