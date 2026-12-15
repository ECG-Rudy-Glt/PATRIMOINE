-- Livret vers le compte commun, livret suivi ou non : épargne reprise pour l'ensemble, versement pour le foyer (données fictives).
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex'), (902, 'Sam');
INSERT INTO accounts (id, external_id, name, type) VALUES (901, 't:joint', 'Joint', 'courant'), (902, 't:livret', 'Livret A', 'livret');
INSERT INTO account_holders VALUES (901, 901, 0.5), (901, 902, 0.5), (902, 901, 1);
UPDATE settings SET value = 1 WHERE key = 'cycle_start_day';
UPDATE settings SET value = 0 WHERE key = 'cycle_auto';
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (901, 'suivi+', '2026-10-05', 300, 'VIR Virement depuis LIVRET A DURAND ALEX'), (902, 'suivi-', '2026-10-05', -300, 'Virement'),
  (901, 'autre+', '2026-10-09', 120, 'VIR Virement depuis LIVRET JEUNE MARTIN SAM'),
  (901, 'sam+',   '2026-10-12', 600, 'VIR INST MARTIN SAM');
SELECT categorize(TRUE);
DO $$ DECLARE m record; BEGIN
  SELECT * INTO m FROM budget_monthly(NULL);
  ASSERT (m.income, m.savings) = (600, -420), format('ensemble : attendu 600 / -420, vu %s', m);
  SELECT * INTO m FROM budget_monthly(-1);
  ASSERT (m.income, m.savings) = (1020, 0), format('foyer : attendu 1020 / 0, vu %s', m);
END $$;
ROLLBACK;
