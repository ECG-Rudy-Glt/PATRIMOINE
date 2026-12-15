-- Périmètre du budget : l'argent du quotidien. Seuls les comptes courants (et leurs cartes à débit différé) comptent ; les
-- opérations d'un livret ou d'un PEA relèvent du patrimoine. Un virement dont les deux côtés sont dans la vue s'annule :
-- il disparaît. Vu d'un seul côté (compte personnel -> commun), il reste.

CREATE OR REPLACE FUNCTION public.budget_tx(p_person integer)
RETURNS TABLE(id bigint, account_id integer, booked_on date, amount numeric, label text, merchant text, category text, kind text, w numeric)
LANGUAGE sql STABLE AS $$
  WITH s AS (SELECT w.account_id, w.w FROM account_weights(p_person) w JOIN accounts a ON a.id = w.account_id WHERE a.type = 'courant')
  SELECT t.id, t.account_id, t.booked_on, t.amount, t.label, t.merchant, t.category,
         -- argent versé par un membre depuis un compte non suivi : un revenu pour le foyer comme pour la vue d'ensemble
         CASE WHEN c.kind = 'internal' AND t.amount > 0 AND (p_person IS NULL OR p_person = -1) AND t.label ~* member_re()
              THEN 'income' ELSE c.kind END,
         s.w
  FROM transactions t JOIN s ON s.account_id = t.account_id JOIN categories c ON c.code = t.category
  WHERE c.kind <> 'neutral'
    AND NOT EXISTS (SELECT 1 FROM transactions o JOIN s s2 ON s2.account_id = o.account_id WHERE o.id = t.pair_id)
$$;

CREATE OR REPLACE FUNCTION public.budget_monthly(p_person integer)
RETURNS TABLE(cycle date, starts date, ends date, complete boolean, income numeric, fixed numeric, variable numeric, internal_net numeric, savings numeric, available numeric)
LANGUAGE sql STABLE AS $$
  WITH x AS (SELECT budget_cycle(t.booked_on) AS cycle, t.kind, t.amount * t.w AS amt FROM budget_tx(p_person) t),
  first AS (   -- les cartes suivent leur compte : leur historique plus court ne retarde pas le premier cycle complet
    SELECT max(f) AS day FROM (SELECT min(t.booked_on) AS f FROM transactions t JOIN account_weights(p_person) w USING (account_id)
                               JOIN accounts a ON a.id = t.account_id AND a.type = 'courant' AND a.card_mode IS NULL
                               GROUP BY t.account_id) y
  ),
  m AS (
    SELECT cycle,
      COALESCE(sum(amt) FILTER (WHERE kind = 'income'), 0) AS income,
      COALESCE(-sum(amt) FILTER (WHERE kind IN ('fixed', 'household')), 0) AS fixed,
      COALESCE(-sum(amt) FILTER (WHERE kind = 'variable'), 0) AS variable,
      COALESCE(sum(amt) FILTER (WHERE kind = 'internal'), 0) AS internal_net,
      COALESCE(-sum(amt) FILTER (WHERE kind = 'savings'), 0) AS savings
    FROM x GROUP BY cycle
  )
  SELECT m.cycle, b.starts, b.ends,
         b.ends < current_date AND b.starts >= first.day - 3,   -- cycle entièrement couvert par les données
         round(income, 2), round(fixed, 2), round(variable, 2), round(internal_net, 2), round(savings, 2),
         round(income + internal_net - fixed - variable, 2)
  FROM m, first, LATERAL cycle_bounds(m.cycle) b ORDER BY m.cycle
$$;

CREATE OR REPLACE FUNCTION public.current_cycle(p_person integer)
RETURNS TABLE(cycle date, starts date, ends date, day_index integer, days integer, days_left integer, spent numeric, income numeric, typical_to_date numeric, typical_total numeric)
LANGUAGE sql STABLE AS $$
  WITH cur AS (SELECT budget_cycle(current_date) AS cycle),
  b AS (SELECT cur.cycle, (cycle_bounds(cur.cycle)).* FROM cur),
  x AS (
    SELECT budget_cycle(t.booked_on) AS cycle, t.booked_on - (cycle_bounds(budget_cycle(t.booked_on))).starts AS d,
           t.kind, t.amount * t.w AS amt
    FROM budget_tx(p_person) t
  ),
  spend AS (  -- dépenses réelles : fixes + variables + contribution au commun (vue personne ou commun non suivi)
    SELECT cycle, d, -amt AS amt FROM x WHERE kind IN ('fixed', 'variable', 'household')
  ),
  past AS (SELECT m.cycle FROM budget_monthly(p_person) m WHERE m.complete ORDER BY m.cycle DESC LIMIT 3)
  SELECT b.cycle, b.starts, b.ends, (current_date - b.starts + 1)::int, (b.ends - b.starts + 1)::int, (b.ends - current_date)::int,
         round(COALESCE((SELECT sum(amt) FROM spend WHERE spend.cycle = b.cycle), 0), 2),
         round(COALESCE((SELECT sum(amt) FROM x WHERE x.cycle = b.cycle AND kind = 'income'), 0), 2),
         round((SELECT sum(amt) FROM spend WHERE spend.cycle IN (SELECT cycle FROM past) AND d <= current_date - b.starts)
               / NULLIF((SELECT count(*) FROM past), 0), 2),
         round((SELECT sum(amt) FROM spend WHERE spend.cycle IN (SELECT cycle FROM past)) / NULLIF((SELECT count(*) FROM past), 0), 2)
  FROM b
$$;

-- Prévision de solde : une carte n'est pas un compte qui peut être à découvert. Son encours est annoncé sur le compte
-- qu'elle débite, et compté dans la prévision si le relevé tombe avant la paie.
DROP FUNCTION public.balance_forecast(integer);
CREATE FUNCTION public.balance_forecast(p_person integer)
RETURNS TABLE(account_id integer, name text, balance numeric, upcoming numeric, daily_rate numeric, days_left integer, projected numeric, ends date, incoming numeric, joint boolean, next_pay date, card_due numeric, card_date date)
LANGUAGE sql STABLE AS $$
  WITH b AS (SELECT (cycle_bounds(budget_cycle(current_date))).*),
  acc AS (
    SELECT a.id, a.name, w.w,
           (SELECT balance FROM valuations v WHERE v.account_id = a.id AND NOT v.estimated ORDER BY day DESC LIMIT 1) AS bal,
           (SELECT count(*) FROM account_holders h WHERE h.account_id = a.id) > 1 AS joint
    FROM account_weights(p_person) w JOIN accounts a ON a.id = w.account_id
    WHERE a.type = 'courant' AND NOT (a.card_mode IS NOT NULL AND a.card_of IS NOT NULL)
  ),
  pp AS (SELECT * FROM pay_profile()),
  hz AS (
    SELECT acc.id AS account_id,
           (SELECT max(pp.next_date) FROM pp JOIN account_holders h ON h.person_id = pp.person_id
            WHERE h.account_id = acc.id) AS pay
    FROM acc
  ),
  lim AS (SELECT acc.id AS account_id, COALESCE(hz.pay - 1, (SELECT ends FROM b)) AS ends, hz.pay AS next_pay
          FROM acc JOIN hz ON hz.account_id = acc.id),
  rec AS (SELECT * FROM recurring(p_person)),
  daily AS (
    SELECT acc.id AS account_id, d::date AS day, COALESCE(sum(-t.amount) FILTER (WHERE t.id IS NOT NULL), 0) AS spent
    FROM acc CROSS JOIN LATERAL generate_series(
           GREATEST(current_date - 90, (SELECT min(x.booked_on) FROM transactions x WHERE x.account_id = acc.id)),
           current_date - 1, '1 day') d
    LEFT JOIN transactions t ON t.account_id = acc.id AND t.booked_on = d::date AND t.amount < 0
         AND t.category IN (SELECT code FROM categories WHERE kind = 'variable')
         AND COALESCE(t.label, '') !~* card_statement_re()      -- un relevé n'est pas une dépense quotidienne
         AND merchant_group(t.label) NOT IN (SELECT grp FROM rec WHERE rec.account_id = acc.id)
    GROUP BY acc.id, d
  ),
  rate AS (SELECT acc.id, avg(daily.spent) AS r FROM acc LEFT JOIN daily ON daily.account_id = acc.id GROUP BY acc.id),
  inc AS (
    SELECT acc.id AS account_id,
           COALESCE((SELECT sum(e.amount) FROM expected_transfers_in(acc.id) e
                     WHERE e.next_date <= (SELECT l.ends FROM lim l WHERE l.account_id = acc.id)), 0) AS v
    FROM acc WHERE acc.joint
  ),
  due AS (
    SELECT acc.id AS account_id,
           COALESCE((SELECT sum(r.last_amount) FROM rec r
                     WHERE r.account_id = acc.id AND r.next_date > current_date
                       AND r.next_date <= (SELECT l.ends FROM lim l WHERE l.account_id = acc.id)), 0) AS v
    FROM acc
  ),
  card AS (
    SELECT a.card_of AS account_id,
           sum((SELECT -LEAST(v.balance, 0) FROM valuations v WHERE v.account_id = a.id AND NOT v.estimated
                ORDER BY v.day DESC LIMIT 1)) AS v,
           min((SELECT next_monthly_date(round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(day FROM t.booked_on)))::int)
                FROM transactions t WHERE t.account_id = a.card_of AND t.label ~* card_statement_re())) AS day
    FROM accounts a WHERE a.active AND a.card_mode = 'differe' AND a.card_of IS NOT NULL GROUP BY a.card_of
  )
  SELECT acc.id, acc.name, round(acc.bal * acc.w, 2), round(due.v, 2), round(COALESCE(rate.r, 0) * acc.w, 2),
         (lim.ends - current_date)::int,
         round(acc.bal * acc.w + COALESCE(inc.v, 0) * acc.w - due.v
               - CASE WHEN card.day IS NULL OR card.day <= lim.ends THEN COALESCE(card.v, 0) ELSE 0 END
               - COALESCE(rate.r, 0) * acc.w * GREATEST(lim.ends - current_date, 0), 2),
         lim.ends, round(COALESCE(inc.v, 0) * acc.w, 2), acc.joint, lim.next_pay,
         NULLIF(round(COALESCE(card.v, 0), 2), 0), card.day
  FROM acc JOIN lim ON lim.account_id = acc.id LEFT JOIN rate ON rate.id = acc.id
       LEFT JOIN inc ON inc.account_id = acc.id LEFT JOIN due ON due.account_id = acc.id
       LEFT JOIN card ON card.account_id = acc.id
$$;

-- « Suivi » = au moins un compte courant personnel : être co-titulaire du compte commun ne dit rien de ses revenus
CREATE OR REPLACE FUNCTION public.household_split() RETURNS TABLE(person_id integer, name text, tracked boolean, income numeric, contribution numeric)
LANGUAGE sql STABLE AS $$
  WITH cyc AS (SELECT cycle FROM budget_monthly(NULL) WHERE complete ORDER BY cycle DESC LIMIT 3),
  n AS (SELECT GREATEST(count(*), 1) AS n FROM cyc)
  SELECT p.id, p.name,
         EXISTS (SELECT 1 FROM account_weights(p.id) w JOIN accounts a ON a.id = w.account_id WHERE a.type = 'courant'),
         round(COALESCE(sum(t.amount * t.w) FILTER (WHERE t.kind = 'income'), 0) / (SELECT n FROM n), 2),
         round(COALESCE(-sum(t.amount * t.w) FILTER (WHERE t.kind = 'household'), 0) / (SELECT n FROM n), 2)
  FROM persons p LEFT JOIN LATERAL budget_tx(p.id) t ON budget_cycle(t.booked_on) IN (SELECT cycle FROM cyc)
  GROUP BY p.id ORDER BY p.id
$$;
