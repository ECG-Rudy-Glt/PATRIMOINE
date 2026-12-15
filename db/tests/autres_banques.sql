-- Autres profils que celui d'un client BoursoBank en couple : mêmes règles, autres libellés et autres dates (données fictives).

-- 1. Couple, deux cartes différées sur le compte joint, un relevé par carte le même jour ; l'une a un détail tronqué.
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex'), (902, 'Sam');
INSERT INTO accounts (id, external_id, name, type, card_mode) VALUES (901, 't:joint', 'Joint', 'courant', NULL),
  (902, 't:ca', 'Carte A', 'courant', 'differe'), (903, 't:cb', 'Carte B', 'courant', 'differe');
INSERT INTO account_holders VALUES (901, 901, 0.5), (901, 902, 0.5);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (902, 'a1', '2026-11-02', -100, 'LIDL'), (902, 'a2', '2026-11-02', -60, 'SNCF'),
  (903, 'b1', '2026-11-02', -40, 'IKEA'), (903, 'b2', '2026-11-02', -30, 'FNAC'),
  (901, 'ra', '2026-11-02', -160, 'FACTURE CARTE 1111'), (901, 'rb', '2026-11-02', -500, 'FACTURE CARTE 2222');
SELECT categorize(TRUE);
DO $$ DECLARE v numeric; BEGIN
  SELECT sum(fixed + variable) INTO v FROM budget_monthly(NULL);
  ASSERT v = 160 + 500, 'deux cartes différées : attendu 660, vu ' || v;
END $$;
ROLLBACK;

-- 2. Achats datés du jour d'achat, arrêté le 25, débit le 30 ; personne seule ; avec puis sans libellé de relevé reconnaissable.
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex');
INSERT INTO accounts (id, external_id, name, type, card_mode) VALUES (901, 't:cc', 'Compte', 'courant', NULL), (902, 't:ca', 'Carte', 'courant', 'differe');
INSERT INTO account_holders VALUES (901, 901, 1), (902, 901, 1);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (902, 'c1', '2026-10-01', -11.10, 'LIDL'), (902, 'c2', '2026-10-07', -22.35, 'SNCF'), (902, 'c3', '2026-10-13', -45.07, 'IKEA'),
  (902, 'c4', '2026-10-19', -18.99, 'FNAC'), (902, 'c5', '2026-10-25', -70.02, 'AUCHAN'),
  (902, 'c6', '2026-10-28', -33, 'ZARA'),                                    -- après l'arrêté : relevé suivant, pas encore débité
  (901, 'r1', '2026-10-30', -167.53, 'DEBIT DIFFERE OCTOBRE'), (901, 'x1', '2026-10-15', -20, 'CB LIDL 14/10/26');
SELECT categorize(TRUE);
DO $$ DECLARE v numeric; BEGIN
  SELECT sum(fixed + variable) INTO v FROM budget_monthly(NULL);
  ASSERT v = 167.53 + 33 + 20, 'achats datés du jour d''achat : attendu 220.53, vu ' || v;
  ASSERT (SELECT merchant FROM transactions WHERE external_id = 'x1') = 'LIDL', 'date en fin de libellé';
END $$;
UPDATE accounts SET card_of = NULL;
UPDATE transactions SET label = 'REGLEMENT MENSUEL 4242' WHERE external_id = 'r1';
SELECT categorize(TRUE);
DO $$ DECLARE v numeric; BEGIN
  SELECT sum(fixed + variable) INTO v FROM budget_monthly(NULL);
  ASSERT v = 167.53 + 33 + 20, 'relevé au libellé inconnu : attendu 220.53, vu ' || v;
END $$;
ROLLBACK;

-- 3. Un relevé d'abord inexpliqué, puis complété par la synchro suivante, doit rendre ses achats au budget.
BEGIN;
INSERT INTO accounts (id, external_id, name, type, card_mode) VALUES (901, 't:cc', 'Compte', 'courant', NULL), (902, 't:ca', 'Carte', 'courant', 'differe');
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (902, 'c1', '2026-11-02', -50, 'LIDL'), (901, 'r1', '2026-11-02', -150, 'RELEVE CARTE');
SELECT categorize(FALSE);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES (902, 'c2', '2026-11-02', -100, 'SNCF');
SELECT categorize(FALSE);
DO $$ BEGIN
  ASSERT (SELECT category FROM transactions WHERE external_id = 'c1') = 'courses', 'achat rendu au budget';
  ASSERT (SELECT category FROM transactions WHERE external_id = 'r1') = 'releve_carte', 'relevé désormais neutre';
  ASSERT (SELECT sum(fixed + variable) FROM budget_monthly(NULL)) = 150, 'total 150';
END $$;
ROLLBACK;

-- 4. Banque sans préfixe « VIR » : épargne reconnue par l'autre côté ; enseigne contenant « VIE » ; versement programmé prélevé.
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex');
INSERT INTO accounts (id, external_id, name, type) VALUES (901, 't:cc', 'Main', 'courant'), (902, 't:ep', 'Savings', 'livret'), (903, 't:c2', 'Autre banque', 'courant');
INSERT INTO account_holders VALUES (901, 901, 1), (902, 901, 1), (903, 901, 1);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (901, 'e-', '2026-11-05', -200, 'Objectif vacances'), (902, 'e+', '2026-11-05', 200, 'Depot'),
  (901, 't-', '2026-11-08', -90, 'To Autre banque'), (903, 't+', '2026-11-09', 90, 'Alex'),
  (901, 'p-', '2026-11-09', -15, 'CB LIDL'), (902, 'p+', '2026-11-09', 15, 'Depot'),
  (901, 'vie', '2026-11-10', -12, 'VIR LA VIE CLAIRE'), (901, 'av', '2026-11-11', -100, 'PRLV SEPA LINXEA SPIRICA'),
  (901, 'cnp', '2026-11-11', -100, 'VIR SEPA CNP VIE');
SELECT categorize(TRUE);
DO $$ DECLARE r record; s text; BEGIN
  FOR r IN SELECT * FROM (VALUES ('e-', 'epargne'), ('t-', 'virement_interne'), ('t+', 'virement_interne'), ('p-', 'courses'),
                                 ('av', 'epargne'), ('cnp', 'epargne')) v(ext, attendu) LOOP
    SELECT category INTO s FROM transactions WHERE external_id = r.ext;
    ASSERT s = r.attendu, r.ext || ' : attendu ' || r.attendu || ', vu ' || s;
  END LOOP;
  ASSERT (SELECT category FROM transactions WHERE external_id = 'vie') <> 'epargne', 'LA VIE CLAIRE n''est pas une épargne';
END $$;
ROLLBACK;
