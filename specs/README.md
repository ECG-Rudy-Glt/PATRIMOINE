# Specs

Une spec décrit **ce que fait une fonctionnalité** avant de la coder : le besoin, le comportement attendu, ce qui
est hors périmètre et comment on vérifie. Une spec = un fichier `NNN-nom.md`, liée à un ticket du dossier `.beads/`.

Suivi des tâches avec [beads](https://github.com/steveyegge/beads) :

```bash
bd ready              # tickets prêts à être pris
bd show <id>          # détail d'un ticket
bd update <id> --claim
bd close <id>
```

| Spec | Sujet | Ticket |
|---|---|---|
| [001](001-evolution-par-compte.md) | Évolution par compte et par type de placement | `bd list` |
| [002](002-argent-mis-de-cote.md) | Argent mis de côté, vie de chaque compte d'épargne | à créer |
| [003](003-simulateur-epargne.md) | Simulateur d'épargne sur les comptes réels | à créer |
