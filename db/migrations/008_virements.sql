-- Virements : reconnaître ceux qui restent chez soi. Un virement entre deux comptes suivis n'est ni une dépense ni un
-- revenu ; un placement (livret, PEA, assurance-vie, PER) est de l'épargne, et un retrait de livret de l'épargne en moins.

ALTER TABLE public.transactions ADD COLUMN IF NOT EXISTS pair_id bigint REFERENCES public.transactions(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS transactions_pair_id_idx ON public.transactions (pair_id) WHERE pair_id IS NOT NULL;
COMMENT ON COLUMN public.transactions.pair_id IS 'autre côté du virement, quand les deux comptes sont suivis (pair_transfers)';

-- Placements et retraits, dans les deux sens, avant la règle « virement entre membres » (priorité 10)
INSERT INTO public.category_rules (priority, direction, pattern, category)
SELECT 5, 'any', '^VIR.*(\mLIVRET|\mLDDS?\M|\mLEP\M|\mPEL\M|\mCEL\M|\mPEA\M|ASSURANCES?.VIE|\mVIE\M)', 'epargne'
WHERE NOT EXISTS (SELECT 1 FROM public.category_rules WHERE priority = 5 AND category = 'epargne');

-- Libellé d'un virement émis sans le motif automatique « Virement de <titulaire> » : il nomme celui qui paie, pas celui
-- qui reçoit, et faisait passer un virement à un ami pour un virement entre membres.
CREATE OR REPLACE FUNCTION public.transfer_target(p_label text) RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT COALESCE(
    (SELECT regexp_replace(p_label, '\mVIREMENT\s+DE\s+((M|MR|MME|MLLE)\.?\s+)?(\S+\s+)?' || name_re(p.name) || '\M(\s+\S+)?', ' ', 'i')
     FROM persons p WHERE p_label ~* ('\mVIREMENT\s+DE\s+((M|MR|MME|MLLE)\.?\s+)?(\S+\s+)?' || name_re(p.name) || '\M')
     ORDER BY p.id LIMIT 1), p_label)
$$;

CREATE OR REPLACE FUNCTION public.pair_transfers(p_days integer DEFAULT 3) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE d RECORD; v_in bigint; n integer := 0; m integer;
BEGIN
  -- 1. Débit et crédit de même montant sur deux comptes suivis (hors cartes) ; chaque crédit ne sert qu'une fois
  FOR d IN
    SELECT t.id, t.account_id, t.booked_on, t.amount, COALESCE(t.label, '') ~* '^VIR' AS vir
    FROM transactions t JOIN accounts a ON a.id = t.account_id AND a.card_mode IS NULL
    WHERE t.amount < 0 AND t.pair_id IS NULL AND COALESCE(t.label, '') !~* '^(CARTE|CB|PRLV|RETRAIT|CHQ|CHEQUE)\M'
    ORDER BY t.booked_on, t.id
  LOOP
    SELECT i.id INTO v_in
    FROM transactions i JOIN accounts a ON a.id = i.account_id AND a.card_mode IS NULL
    WHERE i.amount = -d.amount AND i.account_id <> d.account_id AND i.pair_id IS NULL
      AND i.booked_on BETWEEN d.booked_on - 1 AND d.booked_on + p_days
      AND (d.vir OR COALESCE(i.label, '') ~* '^VIR')
      AND COALESCE(i.label, '') !~* '^(CARTE|AVOIR|CB|PRLV)\M'
    ORDER BY abs(i.booked_on - d.booked_on), i.id LIMIT 1;
    IF v_in IS NOT NULL THEN
      UPDATE transactions SET pair_id = v_in WHERE id = d.id;
      UPDATE transactions SET pair_id = d.id WHERE id = v_in;
    END IF;
  END LOOP;

  -- 2. Nature de chaque côté, selon l'autre compte (recalculée : les titulaires ont pu changer)
  WITH acc AS (
    SELECT a.id, a.type <> 'courant' AS saving,
           (SELECT count(*) FROM account_holders h WHERE h.account_id = a.id) > 1 AS joint
    FROM accounts a
  ),
  k AS (
    SELECT t.id, CASE WHEN me.joint AND t.amount > 0 THEN 'virement_interne'     -- versement reçu par le compte commun
                      WHEN other.saving AND NOT me.saving THEN 'epargne'
                      WHEN other.joint AND NOT me.joint AND NOT me.saving THEN 'commun'
                      ELSE 'virement_interne' END AS category
    FROM transactions t JOIN transactions o ON o.id = t.pair_id
    JOIN acc me ON me.id = t.account_id JOIN acc other ON other.id = o.account_id
  )
  UPDATE transactions t SET category = k.category, category_source = 'rule'
  FROM k WHERE k.id = t.id AND t.category_source IS DISTINCT FROM 'manual' AND t.category IS DISTINCT FROM k.category;
  GET DIAGNOSTICS n = ROW_COUNT;

  -- 3. Virements émis dont l'autre côté n'est pas suivi, classés « entre nous » parce qu'un prénom y figure
  UPDATE transactions t SET category = x.category, category_source = 'rule'
  FROM (
    SELECT t2.id, CASE
        WHEN transfer_target(t2.label) !~* member_re() THEN 'virements_tiers'              -- le prénom n'était que celui de l'émetteur
        WHEN (SELECT count(*) FROM account_holders h WHERE h.account_id = t2.account_id) = 1
         AND EXISTS (SELECT 1 FROM account_holders h JOIN persons p ON p.id = h.person_id
                     WHERE h.account_id = t2.account_id AND transfer_target(t2.label) ~* ('\m' || name_re(p.name) || '\M'))
        THEN 'epargne'                                                                      -- vers un compte à son propre nom
        ELSE 'virement_interne' END AS category
    FROM transactions t2 JOIN category_rules r ON r.members AND t2.label ~* r.pattern
    WHERE t2.amount < 0 AND t2.pair_id IS NULL AND t2.category = 'virement_interne' AND t2.category_source = 'rule'
  ) x
  WHERE x.id = t.id AND t.category <> x.category;
  GET DIAGNOSTICS m = ROW_COUNT;
  n := n + m;

  -- 4. Livret vers le compte commun : pour le foyer, c'est le versement d'un membre
  UPDATE transactions t SET category = 'virement_interne', category_source = 'rule'
  WHERE t.amount > 0 AND t.pair_id IS NULL AND t.category = 'epargne' AND t.category_source = 'rule' AND t.label ~* member_re()
    AND (SELECT count(*) FROM account_holders h WHERE h.account_id = t.account_id) > 1;
  GET DIAGNOSTICS m = ROW_COUNT;
  RETURN n + m;
END $$;

-- Aller-retour sur un même compte : jamais avec un virement déjà apparié à un autre compte
CREATE OR REPLACE FUNCTION public.neutralize_roundtrips(p_days integer DEFAULT 3, p_min numeric DEFAULT 50) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  WITH cand AS (
    SELECT t.id, t.account_id, t.booked_on, t.amount
    FROM transactions t JOIN categories c ON c.code = t.category
    WHERE t.category_source IS DISTINCT FROM 'manual' AND t.pair_id IS NULL
      AND abs(t.amount) >= p_min AND c.kind IN ('income', 'variable')
      AND COALESCE(t.label, '') ~* '^(VIR|TRANSFERT)'
  ),
  best AS (   -- pour chaque débit, le crédit de même montant le plus proche dans le temps
    SELECT DISTINCT ON (o.id) o.id AS out_id, i.id AS in_id
    FROM cand o JOIN cand i ON i.account_id = o.account_id AND i.amount = -o.amount AND i.amount > 0
                           AND abs(i.booked_on - o.booked_on) <= p_days
    WHERE o.amount < 0
    ORDER BY o.id, abs(i.booked_on - o.booked_on), i.id
  ),
  uniq AS (   -- un crédit ne sert qu'une fois
    SELECT DISTINCT ON (in_id) out_id, in_id FROM best ORDER BY in_id, out_id
  )
  UPDATE transactions t SET category = 'virement_interne', category_source = 'rule'
  WHERE t.id IN (SELECT out_id FROM uniq UNION SELECT in_id FROM uniq)
    AND t.category IS DISTINCT FROM 'virement_interne';
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE OR REPLACE FUNCTION public.categorize(p_force boolean DEFAULT false) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  UPDATE transactions t SET category = m.category, category_source = 'rule'
  FROM (
    SELECT DISTINCT ON (t2.id) t2.id, r.category
    FROM transactions t2
    JOIN category_rules r ON COALESCE(t2.label,'') ~* r.pattern
     AND (r.direction = 'any' OR (r.direction = 'in') = (t2.amount > 0))
    WHERE t2.category_source IS DISTINCT FROM 'manual' AND (p_force OR t2.category IS NULL)
    ORDER BY t2.id, r.priority, r.id
  ) m
  WHERE t.id = m.id AND t.category IS DISTINCT FROM m.category;
  GET DIAGNOSTICS n = ROW_COUNT;
  n := n + link_cards();          -- d'abord les cartes : leurs titulaires, et elles ne s'apparient pas
  n := n + pair_transfers();
  n := n + neutralize_roundtrips();
  PERFORM refresh_cycle_start();
  RETURN n;
END $$;

SELECT public.categorize(TRUE);   -- reclasse l'historique (les catégories choisies à la main sont conservées)
