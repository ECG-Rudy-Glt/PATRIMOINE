-- Membres du foyer libres : plus de prénoms en dur. Les virements entre membres sont reconnus d'après les noms saisis.

-- Motif « virement d'un membre du foyer ». Sans personne, le motif ne reconnaît rien.
CREATE OR REPLACE FUNCTION public.name_re(p_name text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT regexp_replace(translate(upper(trim(p_name)), 'ÀÂÄÇÉÈÊËÎÏÔÖÙÛÜ', 'AAACEEEEIIOOUUU'),
                        '([.+*?^$()\[\]{}|\\])', '\\\1', 'g')
$$;

CREATE OR REPLACE FUNCTION public.member_re() RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT COALESCE('^VIR.*\m(' || string_agg(public.name_re(name), '|' ORDER BY id) || ')\M', 'a^') FROM public.persons
$$;

CREATE OR REPLACE FUNCTION public.expected_transfers_in(p_account integer)
RETURNS TABLE(who text, amount numeric, usual_day integer, next_date date)
LANGUAGE sql STABLE AS $$
  WITH t AS (
    SELECT (SELECT p.name FROM persons p WHERE t.label ~* ('\m' || name_re(p.name) || '\M') ORDER BY p.id LIMIT 1) AS who,
           t.booked_on, t.amount
    FROM transactions t JOIN categories c ON c.code = t.category
    WHERE t.account_id = p_account AND t.amount >= 50 AND c.kind = 'internal' AND t.label ~* member_re()
      AND t.booked_on > current_date - 190
  ),
  g AS (
    SELECT who, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(day FROM booked_on)))::int AS day,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY amount) AS amt
    FROM t WHERE who IS NOT NULL GROUP BY who
    HAVING count(DISTINCT date_trunc('month', booked_on)) >= 3
  )
  SELECT g.who, round(g.amt::numeric, 2), g.day, next_monthly_date(g.day, FALSE) FROM g
$$;

-- La règle de catégorisation « virement entre membres » suit la liste des personnes.
ALTER TABLE public.category_rules ADD COLUMN IF NOT EXISTS members boolean NOT NULL DEFAULT false;
DELETE FROM public.category_rules WHERE pattern = '^VIR.*(SAM|ALEX)';

CREATE OR REPLACE FUNCTION public.sync_member_rule() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM public.category_rules WHERE members;
  IF EXISTS (SELECT 1 FROM public.persons) THEN
    INSERT INTO public.category_rules (priority, direction, pattern, category, members)
    VALUES (10, 'any', public.member_re(), 'virement_interne', true);
  END IF;
  RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS persons_member_rule ON public.persons;
CREATE TRIGGER persons_member_rule AFTER INSERT OR UPDATE OF name OR DELETE ON public.persons
  FOR EACH STATEMENT EXECUTE FUNCTION public.sync_member_rule();

-- Installation existante : reconstruit la règle à partir des personnes actuelles.
UPDATE public.persons SET name = name;
