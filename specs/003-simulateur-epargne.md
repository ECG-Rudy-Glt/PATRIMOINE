# 003 — Simulateur d'épargne

## Besoin
Voir ce que deviendrait son argent en changeant ses versements ou ses comptes, à partir de ses vraies données, quelle que soit la
banque et le type de compte. Pas de page de conseils figés.

## Comportement
Onglet « Simulateur » de la page Épargne (`/epargne?vue=simulateur`). `GET /alloc/simulator` donne le point de départ,
`POST /alloc/simulator` calcule. Rien n'est enregistré.
1. Tous les comptes suivis (courant, livret, PEA, compte-titres, assurance-vie, PER, immobilier, autre) avec leur solde.
2. Réglages en direct : versement, rendement et part en Bourse par compte, durée, chute de la Bourse, montant à atteindre.
3. Ajout de comptes fictifs et transfert ponctuel entre deux comptes.
4. Courbe par compte, comparée à « si je ne change rien ».
5. Classement : ce que rapporteraient 100 € de plus par mois sur chaque compte, avec les mêmes réglages.
6. Alertes : budget mensuel dépassé, plafond de livret atteint, réserve entamée.

## Règles
- Versement habituel : le plus petit net des 3 derniers cycles complets, jamais négatif. Un virement ponctuel n'est pas une habitude.
- Rendement de départ : taux saisi du compte, sinon taux réglementé en vigueur (`regulated_rates`), sinon « à saisir ».
  Placements : hypothèse `fees_gross_return_pct` sur la part en Bourse, taux du Livret A sur le reste.
- Part en Bourse : lignes du relevé de la banque (`bank_readings`) hors espèces et fonds en euros ; sans relevé, 100 %.
- Le plafond limite les versements, pas les intérêts. Ce qui n'entre plus est compté à part, sans rendement.
- La courbe « si je ne change rien » subit les mêmes taux et la même chute.
- Aucun taux ni conseil n'est écrit dans l'écran : tout vient de la base ou de la personne.

## Hors périmètre
- Prévision des marchés, choix de titres, frais, impôts et inflation, crédits, plafond de versement du PEA.

## Vérification
`services/allocation-engine/tests/test_simulateur.py` et `services/ledger/tests/test_savings.py` (versement habituel).
