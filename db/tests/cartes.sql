-- Cartes : doublon de la carte à débit immédiat, relevé neutre de la carte à débit différé (données fictives).
BEGIN;
INSERT INTO persons (id, name) VALUES (901, 'Alex'), (902, 'Sam');
INSERT INTO accounts (id, external_id, name, type, card_mode) VALUES
  (901, 't:perso', 'Compte Alex', 'courant', NULL),
  (902, 't:joint', 'Compte joint', 'courant', NULL),
  (903, 't:carte-i', 'Carte débit immédiat', 'courant', 'immediat'),
  (904, 't:carte-d', 'Carte débit différé', 'courant', 'differe');
INSERT INTO account_holders (account_id, person_id, share) VALUES
  (901, 901, 1), (902, 901, 0.5), (902, 902, 0.5), (903, 901, 1), (904, 901, 1);
INSERT INTO transactions (account_id, external_id, booked_on, amount, label) VALUES
  (901, 'a1', '2026-10-05', -30, 'CARTE 04/10/26 LIDL CB*1111'),
  (901, 'a2', '2026-10-06', -12, 'CARTE 05/10/26 CINEMA CB*1111'),
  (903, 'i1', '2026-10-05', -30, 'CARTE 04/10/26 LIDL'),
  (903, 'i2', '2026-10-06', -12, 'CARTE 05/10/26 CINEMA'),
  (904, 'd0', '2026-10-01', -100, 'CARTE 20/09/26 IKEA'),              -- historique tronqué : relevé de 900
  (904, 'd1', '2026-11-02', -200, 'CARTE 10/10/26 CARREFOUR'),
  (904, 'd2', '2026-11-02', -50.50, 'CARTE 12/10/26 SNCF'),
  (902, 'j0', '2026-10-01', -900, 'Relevé différé Carte 4810********0000'),
  (902, 'j1', '2026-11-02', -252.60, 'Relevé différé Carte 4810********0000'),
  (902, 'j2', '2026-11-02', 2.10, 'Relevé différé Carte 4810********0000');   -- avoir du même relevé
SELECT categorize(TRUE);
DO $$
DECLARE v numeric; s text;
BEGIN
  ASSERT (SELECT card_of FROM accounts WHERE id = 903) = 901, 'carte immédiate non rattachée';
  ASSERT (SELECT card_of FROM accounts WHERE id = 904) = 902, 'carte différée non rattachée au compte du relevé';
  ASSERT NOT EXISTS (SELECT 1 FROM account_weights(NULL) WHERE account_id = 903), 'doublon de la carte immédiate compté';
  ASSERT EXISTS (SELECT 1 FROM account_weights(NULL) WHERE account_id = 904), 'carte différée absente';
  ASSERT (SELECT count(*) FROM account_holders WHERE account_id = 904) = 2, 'la carte doit avoir les titulaires du compte joint';
  SELECT category INTO s FROM transactions WHERE external_id = 'j1';
  ASSERT s = 'releve_carte', 'relevé avec détail complet : neutre, vu ' || s;
  SELECT category INTO s FROM transactions WHERE external_id = 'j2';
  ASSERT s = 'releve_carte', 'avoir du relevé : neutre, vu ' || s;
  SELECT category INTO s FROM transactions WHERE external_id = 'j0';
  ASSERT s <> 'releve_carte', 'relevé sans détail complet : reste une dépense';
  SELECT category INTO s FROM transactions WHERE external_id = 'd0';
  ASSERT s = 'releve_carte', 'détail partiel : neutre, vu ' || s;
  SELECT sum(fixed + variable) INTO v FROM budget_monthly(NULL);
  ASSERT v = 30 + 12 + 900 + 250.50, 'dépenses attendues 1192.50, vu ' || v;
END $$;
ROLLBACK;
