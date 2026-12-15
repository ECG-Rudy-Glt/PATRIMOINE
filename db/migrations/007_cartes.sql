-- Cartes bancaires : une carte n'est pas un compte à part, c'est un moyen de paiement rattaché à un compte courant.
--   débit immédiat : la banque répète chaque achat sur le compte courant ; la carte est un doublon, ignorée dans les vues.
--   débit différé  : les achats (avec leur détail) ne sont que sur la carte ; le « relevé différé » qui les règle sur le
--                    compte courant est neutre, sinon chaque achat serait compté deux fois.

ALTER TABLE public.accounts ADD COLUMN IF NOT EXISTS card_mode text
  CONSTRAINT accounts_card_mode_check CHECK (card_mode IN ('immediat', 'differe'));
ALTER TABLE public.accounts ADD COLUMN IF NOT EXISTS card_of integer REFERENCES public.accounts(id) ON DELETE SET NULL;
ALTER TABLE public.accounts ADD COLUMN IF NOT EXISTS card_locked boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN public.accounts.card_mode IS 'carte bancaire : débit immédiat ou différé ; NULL = pas une carte';
COMMENT ON COLUMN public.accounts.card_of IS 'compte courant débité par la carte (link_cards, sauf si card_locked)';

ALTER TABLE public.categories DROP CONSTRAINT IF EXISTS categories_kind_check;
ALTER TABLE public.categories ADD CONSTRAINT categories_kind_check
  CHECK (kind IN ('income', 'fixed', 'variable', 'household', 'internal', 'savings', 'neutral'));
INSERT INTO public.categories (code, label, kind) VALUES ('releve_carte', 'Relevé de carte à débit différé', 'neutral')
  ON CONFLICT (code) DO NOTHING;

-- Libellés d'un relevé de carte différée selon les banques
CREATE OR REPLACE FUNCTION public.card_statement_re() RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT 'RELEV\S*\s+(DIFF|(DE\s+)?CARTE)|FACTURES?\s+CARTE|D.BIT\s+DIFF|CARTE\s.{0,25}DIFF'
$$;

-- Une carte à débit immédiat rattachée à son compte est un doublon : elle sort de toutes les vues.
CREATE OR REPLACE FUNCTION public.account_weights(p_person integer) RETURNS TABLE(account_id integer, w numeric)
LANGUAGE sql STABLE AS $$
  WITH a AS (SELECT id FROM accounts WHERE active AND NOT (card_mode IS NOT DISTINCT FROM 'immediat' AND card_of IS NOT NULL))
  SELECT a.id, 1::numeric FROM a WHERE p_person IS NULL
  UNION ALL
  SELECT a.id, 1::numeric FROM a
   WHERE p_person = -1 AND (SELECT count(*) FROM account_holders h WHERE h.account_id = a.id) > 1
  UNION ALL
  SELECT h.account_id, 1::numeric FROM account_holders h JOIN a ON a.id = h.account_id
   WHERE p_person > 0 AND h.person_id = p_person
     AND (SELECT count(*) FROM account_holders h2 WHERE h2.account_id = h.account_id) = 1
$$;

CREATE OR REPLACE FUNCTION public.link_cards() RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE k RECORD; v_parent integer; n integer := 0;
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
        AND EXISTS (SELECT 1 FROM transactions ct WHERE ct.account_id = k.id AND abs(ct.booked_on - t.booked_on) <= 3)
      GROUP BY t.account_id ORDER BY count(*) DESC, t.account_id LIMIT 1;
    END IF;
    IF v_parent IS NOT NULL THEN
      UPDATE accounts SET card_of = v_parent WHERE id = k.id AND card_of IS DISTINCT FROM v_parent;
    END IF;
  END LOOP;

  -- 2. La carte a les titulaires de son compte : celle d'un compte joint reste dans le foyer, quel que soit le nom dessus
  DELETE FROM account_holders h USING accounts a
   WHERE a.id = h.account_id AND a.card_of IS NOT NULL
     AND NOT EXISTS (SELECT 1 FROM account_holders p WHERE p.account_id = a.card_of AND p.person_id = h.person_id);
  INSERT INTO account_holders (account_id, person_id, share)
  SELECT a.id, p.person_id, p.share FROM accounts a JOIN account_holders p ON p.account_id = a.card_of
  ON CONFLICT (account_id, person_id) DO UPDATE SET share = EXCLUDED.share WHERE account_holders.share <> EXCLUDED.share;

  -- 3. Relevés des cartes différées : neutres si le détail des achats est complet. Sinon (historique de la carte tronqué
  --    par la banque), le relevé reste la dépense et c'est le détail partiel qui devient neutre.
  WITH batch AS (
    SELECT a.card_of, t.account_id AS card, t.booked_on AS day, sum(t.amount) AS total
    FROM accounts a JOIN transactions t ON t.account_id = a.id
    WHERE a.card_mode = 'differe' AND a.card_of IS NOT NULL GROUP BY 1, 2, 3
  ),
  stmt AS (   -- un relevé peut tenir en plusieurs lignes le même jour (débit, et avoir en positif)
    SELECT account_id, booked_on, sum(amount) AS total, array_agg(id) AS ids
    FROM transactions WHERE label ~* card_statement_re() GROUP BY 1, 2
  ),
  st AS (
    SELECT DISTINCT ON (s.account_id, s.booked_on) s.ids, b.card, b.day,
           abs(s.total - b.total) <= GREATEST(5, 0.02 * abs(s.total)) AS full_detail
    FROM stmt s JOIN batch b ON b.card_of = s.account_id AND abs(s.booked_on - b.day) <= 3
    ORDER BY s.account_id, s.booked_on, abs(s.total - b.total)
  )
  UPDATE transactions t SET category = 'releve_carte', category_source = 'rule'
  FROM st
  WHERE t.category_source IS DISTINCT FROM 'manual' AND t.category IS DISTINCT FROM 'releve_carte'
    AND ((st.full_detail AND t.id = ANY(st.ids))
      OR (NOT st.full_detail AND t.account_id = st.card AND t.booked_on = st.day));
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;

-- La catégorisation se termine par le rattachement des cartes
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
  n := n + neutralize_roundtrips();
  n := n + link_cards();
  PERFORM refresh_cycle_start();
  RETURN n;
END $$;
