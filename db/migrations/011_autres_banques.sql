-- Cartes et virements quelle que soit la banque : plusieurs cartes différées sur un compte, achats datés du jour d'achat
-- ou du jour de débit, relevé au libellé inconnu, virements sans le préfixe « VIR ».

CREATE OR REPLACE FUNCTION public.transfer_re() RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT '^(VIR|VRT|TRANSFER|VERSEMENT|SEPA (CREDIT )?TRANSFER|(TO|FROM|VERS|DEPUIS)\s)'
$$;
CREATE OR REPLACE FUNCTION public.payment_re() RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT '^(CARTE|AVOIR|CB|ACHAT|PAIEMENT|PRLV|PRELEVEMENT|PRÉLÈVEMENT|RETRAIT|CHQ|CHEQUE|CHÈQUE)\M'
$$;

-- Placements : « VIE » seul désigne un assureur (CNP VIE), pas une enseigne (LA VIE CLAIRE) ; versements programmés prélevés
UPDATE public.category_rules SET pattern =
  '^(VIR|VRT|TRANSFER|VERSEMENT).*(\mLIVRET|\mLDDS?\M|\mLEP\M|\mPEL\M|\mCEL\M|\mPEA\M|(?<!\m(LA|MA|SA|TA|UNE|DE)\s)\mVIE\M)|^(VIR|VRT|TRANSFER|VERSEMENT|PRLV|PRELEVEMENT).*(ASSURANCES?.VIE|LINXEA|SPIRICA|SURAVENIR)'
WHERE priority = 5 AND category = 'epargne' AND pattern LIKE '^VIR.*(\\mLIVRET%';

-- Achats réglés par un débit de p_total le p_day. Selon la banque, ils sont datés du jour du débit, ou du jour d'achat : dans
-- ce cas, une suite de jours dont la somme est exactement celle du relevé (la date d'arrêté varie). NULL = détail incomplet.
-- p_strict : rien d'autre que le montant ne dit que ce débit est un relevé, on exige davantage.
CREATE OR REPLACE FUNCTION public.card_detail(p_cards integer[], p_day date, p_total numeric, p_used bigint[], p_strict boolean DEFAULT false)
RETURNS bigint[] LANGUAGE plpgsql STABLE AS $$
DECLARE v_ids bigint[]; v_from date; v_to date;
BEGIN
  SELECT array_agg(t.id) INTO v_ids FROM transactions t
  WHERE t.account_id = ANY(p_cards) AND t.id <> ALL(p_used) AND abs(t.booked_on - p_day) <= 3
  GROUP BY t.booked_on
  HAVING CASE WHEN p_strict THEN sum(t.amount) = p_total AND count(*) >= 2
              ELSE abs(sum(t.amount) - p_total) <= GREATEST(5, 0.02 * abs(p_total)) END
  ORDER BY abs(sum(t.amount) - p_total), abs(t.booked_on - p_day) LIMIT 1;
  IF v_ids IS NOT NULL THEN RETURN v_ids; END IF;

  WITH d AS (
    SELECT t.booked_on AS day, sum(sum(t.amount)) OVER w AS cum, sum(count(*)) OVER w AS n, sum(t.amount) AS amt, count(*) AS k
    FROM transactions t
    WHERE t.account_id = ANY(p_cards) AND t.id <> ALL(p_used) AND t.booked_on BETWEEN p_day - 75 AND p_day
    GROUP BY t.booked_on WINDOW w AS (ORDER BY t.booked_on)
  )
  SELECT a.day, b.day INTO v_from, v_to FROM d a JOIN d b ON b.day >= a.day AND b.day - a.day <= 35
  WHERE b.cum - a.cum + a.amt = p_total
    AND b.n - a.n + a.k >= CASE WHEN p_strict THEN 5 ELSE 2 END AND (NOT p_strict OR b.day - a.day >= 15)
  ORDER BY b.day - a.day DESC, b.day DESC LIMIT 1;
  IF v_from IS NULL THEN RETURN NULL; END IF;
  RETURN (SELECT array_agg(id) FROM transactions WHERE account_id = ANY(p_cards) AND id <> ALL(p_used) AND booked_on BETWEEN v_from AND v_to);
END $$;

CREATE OR REPLACE FUNCTION public.link_cards() RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE k RECORD; s RECORD; l RECORD; v_parent integer; n integer := 0; v_cards integer[]; v_ids bigint[];
        v_used bigint[] := '{}'; v_stmt bigint[] := '{}'; v_partial bigint[] := '{}'; v_left integer[]; v_open bigint[];
BEGIN
  -- 1. Compte débité par chaque carte
  FOR k IN SELECT id, card_mode FROM accounts WHERE card_mode IS NOT NULL AND NOT card_locked LOOP
    v_parent := NULL;
    IF k.card_mode = 'immediat' THEN        -- le compte qui répète au moins la moitié de ses achats
      SELECT t.account_id INTO v_parent
      FROM transactions ct
      JOIN transactions t ON t.amount = ct.amount AND t.account_id <> ct.account_id AND abs(t.booked_on - ct.booked_on) <= 4
      JOIN accounts a ON a.id = t.account_id AND a.card_mode IS NULL AND a.type = 'courant'
      WHERE ct.account_id = k.id
      GROUP BY t.account_id
      HAVING count(DISTINCT ct.id) * 2 >= (SELECT count(*) FROM transactions WHERE account_id = k.id)
      ORDER BY count(DISTINCT ct.id) DESC, t.account_id LIMIT 1;
    ELSE                                    -- le compte qui porte les relevés, aux dates de débit de la carte
      SELECT t.account_id INTO v_parent
      FROM transactions t JOIN accounts a ON a.id = t.account_id AND a.card_mode IS NULL AND a.type = 'courant'
      WHERE t.amount < 0 AND t.label ~* card_statement_re()
        AND EXISTS (SELECT 1 FROM transactions ct WHERE ct.account_id = k.id AND ct.booked_on BETWEEN t.booked_on - 45 AND t.booked_on + 3)
        -- plusieurs comptes portent des relevés : celui dont le montant correspond à cette carte, sinon ses titulaires
      GROUP BY t.account_id
      ORDER BY count(*) FILTER (WHERE card_detail(ARRAY[k.id], t.booked_on, t.amount, '{}') IS NOT NULL) DESC,
               (SELECT count(*) FROM account_holders h JOIN account_holders c ON c.person_id = h.person_id
                WHERE h.account_id = t.account_id AND c.account_id = k.id) DESC,
               count(*) DESC, t.account_id LIMIT 1;
      IF v_parent IS NULL THEN              -- libellé de relevé inconnu : le montant des achats suffit s'il est exact
        SELECT t.account_id INTO v_parent
        FROM transactions t JOIN accounts a ON a.id = t.account_id AND a.card_mode IS NULL AND a.type = 'courant'
        WHERE t.amount < 0 AND card_detail(ARRAY[k.id], t.booked_on, t.amount, '{}', true) IS NOT NULL
        GROUP BY t.account_id ORDER BY count(*) DESC, t.account_id LIMIT 1;
      END IF;
    END IF;
    IF v_parent IS NOT NULL THEN
      UPDATE accounts SET card_of = v_parent WHERE id = k.id AND card_of IS DISTINCT FROM v_parent;
    END IF;
  END LOOP;

  -- 2. La carte a les titulaires de son compte : celle d'un compte joint reste dans le foyer, quel que soit le nom dessus
  DELETE FROM account_holders h USING accounts a
   WHERE a.id = h.account_id AND a.card_of IS NOT NULL
     AND EXISTS (SELECT 1 FROM account_holders p WHERE p.account_id = a.card_of)
     AND NOT EXISTS (SELECT 1 FROM account_holders p WHERE p.account_id = a.card_of AND p.person_id = h.person_id);
  INSERT INTO account_holders (account_id, person_id, share)
  SELECT a.id, p.person_id, p.share FROM accounts a JOIN account_holders p ON p.account_id = a.card_of
  ON CONFLICT (account_id, person_id) DO UPDATE SET share = EXCLUDED.share WHERE account_holders.share <> EXCLUDED.share;

  -- 3. Relevés des cartes différées : neutres si le détail des achats est complet. Sinon (historique de la carte tronqué
  --    par la banque), le relevé reste la dépense et c'est le détail partiel qui devient neutre.
  CREATE TEMP TABLE IF NOT EXISTS _open_stmt (account_id integer, day date, cards integer[]) ON COMMIT DROP;
  TRUNCATE _open_stmt;
  FOR s IN
    SELECT t.account_id, t.booked_on AS day, sum(t.amount) AS total, array_agg(t.id ORDER BY t.amount) AS ids, c.cards
    FROM transactions t JOIN (SELECT card_of, array_agg(id ORDER BY id) AS cards FROM accounts
                              WHERE card_mode = 'differe' AND card_of IS NOT NULL GROUP BY 1) c ON c.card_of = t.account_id
    WHERE t.label ~* card_statement_re() GROUP BY 1, 2, 5 ORDER BY 2
  LOOP
    v_ids := card_detail(s.cards, s.day, s.total, v_used);       -- un relevé pour toutes les cartes, ou plusieurs lignes
    IF v_ids IS NOT NULL THEN
      v_used := v_used || v_ids; v_stmt := v_stmt || s.ids; CONTINUE;
    END IF;
    v_left := s.cards; v_open := s.ids;
    FOREACH v_parent IN ARRAY s.cards LOOP                        -- un relevé par carte
      FOR l IN SELECT id, amount FROM transactions WHERE id = ANY(v_open) AND amount < 0 ORDER BY amount LOOP
        v_ids := card_detail(ARRAY[v_parent], s.day, l.amount, v_used);
        IF v_ids IS NOT NULL THEN
          v_used := v_used || v_ids; v_stmt := v_stmt || l.id;
          v_open := array_remove(v_open, l.id); v_left := array_remove(v_left, v_parent);
          EXIT;
        END IF;
      END LOOP;
    END LOOP;
    IF cardinality(v_left) > 0 AND cardinality(v_open) > 0 THEN
      INSERT INTO _open_stmt VALUES (s.account_id, s.day, v_left);
    END IF;
  END LOOP;

  -- Compte sans aucun relevé reconnu au libellé : reconnu au montant exact
  FOR s IN
    SELECT t.id, t.booked_on AS day, t.amount, c.cards
    FROM transactions t JOIN (SELECT card_of, array_agg(id ORDER BY id) AS cards FROM accounts
                              WHERE card_mode = 'differe' AND card_of IS NOT NULL GROUP BY 1) c ON c.card_of = t.account_id
    WHERE t.amount < 0 AND NOT EXISTS (SELECT 1 FROM transactions x WHERE x.account_id = t.account_id AND x.label ~* card_statement_re())
    ORDER BY t.booked_on, t.id
  LOOP
    v_ids := card_detail(s.cards, s.day, s.amount, v_used, true);
    FOREACH v_parent IN ARRAY s.cards LOOP
      EXIT WHEN v_ids IS NOT NULL;
      v_ids := card_detail(ARRAY[v_parent], s.day, s.amount, v_used, true);
    END LOOP;
    IF v_ids IS NOT NULL THEN v_used := v_used || v_ids; v_stmt := v_stmt || s.id; END IF;
  END LOOP;

  -- Relevés sans détail complet : les achats antérieurs qu'aucun autre relevé n'explique y sont déjà comptés
  SELECT COALESCE(array_agg(DISTINCT t.id), '{}') INTO v_partial
  FROM _open_stmt o JOIN transactions t ON t.account_id = ANY(o.cards) AND t.id <> ALL(v_used)
   AND (t.booked_on BETWEEN o.day - 45 AND o.day
        OR t.booked_on = (SELECT x.booked_on FROM transactions x WHERE x.account_id = t.account_id AND x.booked_on BETWEEN o.day AND o.day + 3
                          GROUP BY 1 HAVING count(*) >= 3 ORDER BY 1 LIMIT 1));

  UPDATE transactions t SET category = 'releve_carte', category_source = 'rule'
  WHERE t.id = ANY(v_stmt || v_partial) AND t.category_source IS DISTINCT FROM 'manual' AND t.category IS DISTINCT FROM 'releve_carte';
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

CREATE OR REPLACE FUNCTION public.pair_transfers(p_days integer DEFAULT 3) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE d RECORD; v_in bigint; n integer := 0; m integer;
BEGIN
  -- 1. Débit et crédit de même montant sur deux comptes suivis (hors cartes) ; chaque crédit ne sert qu'une fois
  FOR d IN
    SELECT t.id, t.account_id, t.booked_on, t.amount, COALESCE(t.label, '') ~* transfer_re() OR a.type <> 'courant' AS vir
    FROM transactions t JOIN accounts a ON a.id = t.account_id AND a.card_mode IS NULL
    WHERE t.amount < 0 AND t.pair_id IS NULL AND COALESCE(t.label, '') !~* payment_re()
    ORDER BY t.booked_on, t.id
  LOOP
    SELECT i.id INTO v_in
    FROM transactions i JOIN accounts a ON a.id = i.account_id AND a.card_mode IS NULL
    WHERE i.amount = -d.amount AND i.account_id <> d.account_id AND i.pair_id IS NULL
      AND i.booked_on BETWEEN d.booked_on - 1 AND d.booked_on + p_days
      AND (d.vir OR a.type <> 'courant' OR COALESCE(i.label, '') ~* transfer_re())
      AND COALESCE(i.label, '') !~* payment_re()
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

CREATE OR REPLACE FUNCTION public.categorize(p_force boolean DEFAULT false) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  -- relevés et détails de cartes réévalués à chaque fois : un nouveau relevé peut compléter un détail jusque-là partiel
  UPDATE transactions SET category = NULL, category_source = NULL WHERE category = 'releve_carte' AND category_source = 'rule';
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

-- Marchand lisible : date d'achat en tête ou en fin, « ACHAT CB », « PAIEMENT PAR CARTE »
CREATE OR REPLACE FUNCTION public.merchant_of(label text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT NULLIF(trim(regexp_replace(regexp_replace(regexp_replace(
           regexp_replace(COALESCE(label, ''), '^(CARTE|AVOIR|ACHAT( CB)?|CB|PAIEMENT( PAR)? (CARTE|CB))\s+(X?\d{4}\s+)?(DU\s+)?\d{2}[/.]\d{2}([/.]\d{2,4})?\s+', '', 'i'),
             '^(\*COM CB INT|\*COM RT INT|ACHAT CB|PAIEMENT PAR CARTE|PAIEMENT(\s+(PSC|CB))?(\s+\d{4})?|CB|PRLV SEPA|PRLV|VIR SEPA|VIR INST|VIR|\*)\s+', '', 'i'),
           '\s+FACT\s.*|\s+CARTE\s+\d+.*|\s+CB\*\d+.*|\s\d{6,}.*|\s\d{2}-\d{2}-.*|\s\d{2}[/.]\d{2}([/.]\d{2,4})?(\s.*)?$|\s\d{5}\s.*', '', 'i'),
           '\s+\d{1,5}$', '')), '')
$$;
UPDATE public.transactions SET label = label WHERE merchant IS DISTINCT FROM public.merchant_of(label);   -- recalcule la colonne

SELECT public.categorize(TRUE);
