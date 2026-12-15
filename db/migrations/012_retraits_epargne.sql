-- Livret vers le compte commun : pour le foyer, c'est un versement (revenu) ; vu tous comptes confondus, c'est de l'épargne
-- reprise, pas un revenu.
CREATE OR REPLACE FUNCTION public.budget_tx(p_person integer)
RETURNS TABLE(id bigint, account_id integer, booked_on date, amount numeric, label text, merchant text, category text, kind text, w numeric)
LANGUAGE sql STABLE AS $$
  WITH s AS (SELECT w.account_id, w.w FROM account_weights(p_person) w JOIN accounts a ON a.id = w.account_id WHERE a.type = 'courant')
  SELECT t.id, t.account_id, t.booked_on, t.amount, t.label, t.merchant, t.category,
         CASE WHEN c.kind = 'internal' AND p_person IS NULL AND (
                     EXISTS (SELECT 1 FROM transactions o JOIN accounts oa ON oa.id = o.account_id WHERE o.id = t.pair_id AND oa.type <> 'courant')
                     OR (t.pair_id IS NULL AND t.amount > 0 AND EXISTS (
                           SELECT 1 FROM category_rules r WHERE r.category = 'epargne' AND r.direction = 'any' AND t.label ~* r.pattern)))
              THEN 'savings'
              -- argent versé par un membre depuis un compte non suivi : un revenu pour le foyer comme pour la vue d'ensemble
              WHEN c.kind = 'internal' AND t.amount > 0 AND (p_person IS NULL OR p_person = -1) AND t.label ~* member_re()
              THEN 'income' ELSE c.kind END,
         s.w
  FROM transactions t JOIN s ON s.account_id = t.account_id JOIN categories c ON c.code = t.category
  WHERE c.kind <> 'neutral'
    AND NOT EXISTS (SELECT 1 FROM transactions o JOIN s s2 ON s2.account_id = o.account_id WHERE o.id = t.pair_id)
$$;
