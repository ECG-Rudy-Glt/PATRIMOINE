# 001 — Évolution par compte et par type de placement

## Besoin
Aujourd'hui l'application montre l'évolution du **patrimoine total**. On ne peut pas voir comment un compte en
particulier a évolué : un PEA, une assurance-vie, un PEL, un livret. On veut pouvoir répondre à « mon PEA a gagné
combien depuis un an ? » sans passer par un tableur.

## Comportement attendu
1. **Page d'un compte** : courbe de son solde sur 1 mois, 3 mois, 1 an, tout. Valeur de départ, valeur actuelle,
   écart en € et en %.
2. **Par type de placement** : courbes regroupées par type (comptes courants, livrets, PEL/CEL, PEA, compte-titres,
   assurance-vie, PER, immobilier, autre), avec une courbe par compte ou un cumul au choix.
3. **Versements séparés de la performance** pour les placements (PEA, CTO, assurance-vie, PER) : l'écart entre deux
   dates se décompose en versements/retraits et en gain réel, quand les opérations sont connues. Sinon, on affiche
   seulement l'évolution brute et on le dit.
4. **Périmètre** : respecte la personne choisie en haut de page (et la quote-part des comptes joints).
5. Les points **estimés** (avant la première valorisation connue) ne sont pas tracés pour un compte seul ; dans un cumul par type ils sont reportés à plat pour éviter un saut. Le tableau indique « suivi depuis le … ».

## Déjà en place
- `GET /networth/accounts?days=&step=&person=` (service ledger) renvoie le solde de chaque compte, un point tous les
  `step` jours, avec un indicateur `estimated`. Aucune page ne l'utilise encore.
- Table `valuations (account_id, day, balance, estimated)`.

## Réalisé
- `GET /networth/accounts/summary?days=&person=` (`days=0` : tout) : départ, solde actuel, écart, versements nets et gain.
- `GET /networth/accounts` : ajoute `savings_kind` ; `days=0` : depuis la première valeur.
- Page Comptes, vue « Évolution » : période (1 mois, 3 mois, 1 an, tout), regroupement par type ou par compte, clic sur un compte pour isoler sa courbe.
- Type d'un livret détaillé : Livret A, LDDS, LEP, « livret, PEL ou autre ».

## Reste à faire
- PEL distinct des autres livrets (aujourd'hui rangé avec « autre » dans `savings_kind`).
- Versements/retraits cumulés tracés sur la courbe.

## Plan initial
- Ledger : type et nature du compte dans la réponse (`type`, `savings_kind`) ; `GET /accounts/{id}/history` avec
  versements/retraits cumulés quand les transactions existent.
- Web : page détail d'un compte (lien depuis la liste des comptes), vue « par type » sur l'accueil ou une page dédiée.
- Textes en français et en anglais, comme le reste de l'interface.

## Hors périmètre
- Détail des titres d'un PEA (cours, lignes) : seule la valeur du compte est suivie.
- Calcul de rendement pondéré dans le temps (TWR/XIRR) : à traiter dans une spec séparée.

## Vérification
- Test SQL ou unitaire du découpage versements / gain sur un jeu fictif (un PEA avec deux versements).
- Compte joint : la courbe d'une personne vaut la quote-part, la somme des personnes vaut le compte.
- Compte sans historique : message clair, pas de courbe vide.
