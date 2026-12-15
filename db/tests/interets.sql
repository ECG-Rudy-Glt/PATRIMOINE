-- is_interest : seuls les intérêts réellement versés (données fictives)
DO $$
BEGIN
  ASSERT (SELECT bool_and(is_interest(l)) FROM unnest(ARRAY['INTERETS 2026', 'Intérêts annuels', 'INTÉRÊT CREDITEUR', 'PRIME D''ETAT']) l), 'intérêts reconnus';
  ASSERT (SELECT NOT bool_or(is_interest(l)) FROM unnest(ARRAY['VIR LIVRET A', 'SANS INTERETSEUR', NULL]) l), 'autres opérations';
END $$;
