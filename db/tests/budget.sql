-- Reste après dépenses : ni les virements entre ses comptes, ni l'épargne, ni les opérations de livret ne le faussent.
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex'), (902, 'Sam');
INSERT INTO accounts (id, external_id, name, type, card_mode) VALUES
  (901, 't:perso', 'Compte Alex', 'courant', NULL), (902, 't:joint', 'Compte joint', 'courant', NULL),
  (903, 't:livret', 'Livret A', 'livret', NULL), (904, 't:carte', 'Carte différée', 'courant', 'differe');
INSERT INTO account_holders VALUES (901, 901, 1), (902, 901, 0.5), (902, 902, 0.5), (903, 901, 1);
UPDATE settings SET value = 1 WHERE key = 'cycle_start_day';
UPDATE settings SET value = 0 WHERE key = 'cycle_auto';
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (901, 'paie',  '2026-10-02', 2000, 'VIR SEPA EMPLOYEUR SALAIRE'),
  (901, 'com-',  '2026-10-03', -800, 'VIR Virement M DURAND A OU MME MARTIN'), (902, 'com+', '2026-10-03', 800, 'VIR Virement DURAND ALEX'),
  (901, 'liv-',  '2026-10-04', -500, 'VIR vers LIVRET A'), (903, 'liv+', '2026-10-04', 500, 'VIR de DURAND ALEX'),
  (901, 'lidl',  '2026-10-05', -100, 'CARTE 04/10/26 LIDL'),
  (902, 'sam',   '2026-10-06', 600, 'VIR INST MARTIN SAM'),
  (902, 'loyer', '2026-10-07', -700, 'PRLV LOYER'),
  (904, 'c1',    '2026-10-08', -300, 'CARTE 20/09/26 IKEA'), (902, 'rel', '2026-10-08', -300, 'Relevé différé Carte 0000');
INSERT INTO valuations VALUES (901, current_date, 600, false), (902, current_date, 400, false), (904, current_date, -250, false);
SELECT categorize(TRUE);
DO $$
DECLARE r record; m record;
BEGIN
  FOR r IN SELECT * FROM (VALUES           -- vue, revenus, fixes + commun, variables, épargne, reste
      (NULL::int, 2600, 700, 400, 500, 1500),
      (901,       2000, 800, 100, 500, 1100),
      (-1,        1400, 700, 300, 0,   400)) v(p, inc, fix, var, sav, rest) LOOP
    SELECT * INTO m FROM budget_monthly(r.p) WHERE starts <= '2026-10-05' AND ends >= '2026-10-05';
    ASSERT (m.income, m.fixed, m.variable, m.savings, m.available) = (r.inc, r.fix, r.var, r.sav, r.rest),
      format('vue %s : attendu %s, vu %s', r.p, r, m);
  END LOOP;
  ASSERT (SELECT array_agg(tracked ORDER BY person_id) FROM household_split() WHERE person_id > 900) = ARRAY[true, false],
    'Sam n''a que le compte commun : revenus inconnus';
  ASSERT (SELECT count(*) FROM balance_forecast(NULL)) = 2, 'une carte n''a pas de prévision de solde propre';
  ASSERT (SELECT card_due FROM balance_forecast(NULL) WHERE account_id = 902) = 250, 'encours de la carte attendu sur le compte joint';
END $$;
ROLLBACK;
