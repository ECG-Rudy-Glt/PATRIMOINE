-- Livrets (migration 039 du dépôt privé) : natures Livret Jeune / PEL / CEL, taux propre à un compte et historique daté des taux réglementés,
-- pour projeter les intérêts de l'année selon la règle de la quinzaine (calcul dans budget-engine).

ALTER TABLE accounts DROP CONSTRAINT IF EXISTS accounts_savings_kind_check;
ALTER TABLE accounts ADD CONSTRAINT accounts_savings_kind_check
  CHECK (savings_kind IN ('livret_a','ldds','lep','livret_jeune','pel','cel','autre'));

-- Taux propre au compte (% annuel brut) : Livret Jeune (fixé par la banque, au moins le Livret A),
-- PEL (fixé à l'ouverture), livret bancaire. Prioritaire sur le taux réglementé.
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS interest_rate NUMERIC(6,3)
  CHECK (interest_rate IS NULL OR (interest_rate >= 0 AND interest_rate <= 20));

UPDATE accounts SET savings_kind = 'livret_jeune'
 WHERE type = 'livret' AND (savings_kind IS NULL OR savings_kind = 'autre') AND name ~* 'LIVRET\s+JEUNE';
UPDATE accounts SET savings_kind = 'pel'
 WHERE type = 'livret' AND (savings_kind IS NULL OR savings_kind = 'autre') AND name ~* '\mPEL\M|PLAN [EÉé]PARGNE LOGEMENT';
UPDATE accounts SET savings_kind = 'cel'
 WHERE type = 'livret' AND (savings_kind IS NULL OR savings_kind = 'autre') AND name ~* '\mCEL\M|COMPTE [EÉé]PARGNE LOGEMENT';

-- Taux réglementés datés (changent au 1er février et au 1er août, toujours un début de quinzaine).
CREATE TABLE IF NOT EXISTS regulated_rates (
  kind       TEXT NOT NULL CHECK (kind IN ('livret_a','ldds','lep','cel')),
  valid_from DATE NOT NULL,
  rate       NUMERIC(6,3) NOT NULL CHECK (rate >= 0),
  source     TEXT NOT NULL,
  verified   BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (kind, valid_from)
);

INSERT INTO regulated_rates (kind, valid_from, rate, source, verified) VALUES
  ('livret_a', '2025-08-01', 1.7,  'Banque de France — taux au 1er août 2025', TRUE),
  ('ldds',     '2025-08-01', 1.7,  'Banque de France — taux au 1er août 2025', TRUE),
  ('lep',      '2025-08-01', 2.7,  'Banque de France — taux au 1er août 2025', TRUE),
  ('cel',      '2025-08-01', 1.25, 'Banque de France — taux au 1er août 2025', TRUE),
  ('livret_a', '2026-02-01', 1.5,  'Arrêté du 28/01/2026 (economie.gouv.fr, Banque de France)', TRUE),
  ('ldds',     '2026-02-01', 1.5,  'Arrêté du 28/01/2026 (economie.gouv.fr, Banque de France)', TRUE),
  ('lep',      '2026-02-01', 2.5,  'Arrêté du 28/01/2026 (economie.gouv.fr, Banque de France)', TRUE),
  ('cel',      '2026-02-01', 1.0,  'Arrêté du 28/01/2026 (economie.gouv.fr, Banque de France)', TRUE),
  ('livret_a', '2026-08-01', 1.7,  'Arrêté du 28/07/2026 (info.gouv.fr, service-public.fr)', TRUE),
  ('ldds',     '2026-08-01', 1.7,  'Arrêté du 28/07/2026 (info.gouv.fr, service-public.fr)', TRUE),
  ('lep',      '2026-08-01', 2.5,  'Arrêté du 28/07/2026 (info.gouv.fr, service-public.fr)', TRUE),
  -- CEL = 2/3 du Livret A arrondi au quart de point : déduit de la formule, non relu sur l'arrêté
  ('cel',      '2026-08-01', 1.25, 'Formule (2/3 du Livret A, arrondi au quart de point) — à vérifier', FALSE)
ON CONFLICT (kind, valid_from) DO NOTHING;

-- Plafond du Livret Jeune (versements, hors intérêts)
INSERT INTO tax_rules (year, key, value, unit, label, source, verified) VALUES
  (2026, 'livret_jeune.plafond', 1600, '€', 'Plafond du Livret Jeune', 'service-public.fr — Livret Jeune', TRUE)
ON CONFLICT (year, key) DO NOTHING;
