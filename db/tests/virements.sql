-- Virements entre ses comptes, vers l'épargne, vers le compte commun et vers un tiers (données fictives).
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex'), (902, 'Sam');
INSERT INTO accounts (id, external_id, name, type) VALUES
  (901, 't:perso', 'Compte Alex', 'courant'), (902, 't:joint', 'Compte joint', 'courant'), (903, 't:livret', 'Livret A', 'livret');
INSERT INTO account_holders VALUES (901, 901, 1), (902, 901, 0.5), (902, 902, 0.5), (903, 901, 1);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (901, 'commun-', '2026-11-05', -400, 'VIR Virement depuis MABANQUE M DURAND A OU MME MARTIN Ref 1'),
  (902, 'commun+', '2026-11-05', 400, 'VIR Virement depuis MABANQUE DURAND ALEX'),
  (902, 'retour-', '2026-11-12', -60, 'VIR Virement depuis MABANQUE M DURAND ALEX'),
  (901, 'retour+', '2026-11-12', 60, 'VIR Virement depuis MABANQUE (joint)'),
  (901, 'livret-', '2026-11-06', -150, 'VIR Virement depuis MABANQUE M DURAND ALEX'),
  (903, 'livret+', '2026-11-07', 150, 'Versement'),
  (901, 'pea-',    '2026-11-06', -500, 'VIR Virement depuis MABANQUE M DURAND ALEX Ref 2'),
  (901, 'av-',     '2026-11-06', -300, 'VIR SEPA ASSUREUR VIE DURAND ALEX'),
  (901, 'retrait', '2026-11-20', 80, 'VIR Virement depuis LIVRET A DURAND ALEX'),
  (901, 'ami-',    '2026-11-21', -35, 'VIR INST JEAN PETIT Virement de Alex DURAND Pizza'),
  (901, 'sam-',    '2026-11-22', -20, 'VIR INST MARTIN SAM Virement de Alex DURAND'),
  (901, 'achat',   '2026-11-23', -25, 'CARTE 22/11/26 LIDL'),
  (902, 'hasard',  '2026-11-23', 25, 'VIR INST MAMIE'),
  (902, 'sam+',    '2026-11-24', 700, 'VIR INST MARTIN SAM');
SELECT categorize(TRUE);
DO $$
DECLARE r record; s text;
BEGIN
  FOR r IN SELECT * FROM (VALUES ('commun-', 'commun'), ('commun+', 'virement_interne'), ('retour-', 'virement_interne'),
      ('retour+', 'commun'), ('livret-', 'epargne'), ('pea-', 'epargne'), ('av-', 'epargne'), ('retrait', 'epargne'),
      ('ami-', 'virements_tiers'), ('sam-', 'virement_interne'), ('achat', 'courses'), ('hasard', 'autres_revenus'),
      ('sam+', 'virement_interne')) v(ext, attendu) LOOP
    SELECT category INTO s FROM transactions WHERE external_id = r.ext;
    ASSERT s = r.attendu, r.ext || ' : attendu ' || r.attendu || ', vu ' || s;
  END LOOP;
  ASSERT (SELECT count(*) FROM transactions WHERE pair_id IS NOT NULL) = 6, 'trois virements appariés attendus';
END $$;
ROLLBACK;
