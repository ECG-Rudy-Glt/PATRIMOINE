-- Marchand lisible pour les libellés « CARTE 04/10/26 LIDL 3645 CB*1234 » : la date en tête rendait chaque achat unique,
-- donc aucun abonnement payé par carte n'était détecté.
CREATE OR REPLACE FUNCTION public.merchant_of(label text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT NULLIF(trim(regexp_replace(regexp_replace(regexp_replace(
           regexp_replace(COALESCE(label, ''), '^(CARTE|AVOIR)\s+\d{2}/\d{2}(/\d{2,4})?\s+', '', 'i'),
             '^(\*COM CB INT|\*COM RT INT|PAIEMENT(\s+(PSC|CB))?(\s+\d{4})?|CB|PRLV SEPA|PRLV|VIR SEPA|VIR INST|VIR|\*)\s+', '', 'i'),
           '\s+FACT\s.*|\s+CARTE\s+\d+.*|\s+CB\*\d+.*|\s\d{6,}.*|\s\d{2}-\d{2}-.*|\s\d{5}\s.*', '', 'i'),
           '\s+\d{1,5}$', '')), '')
$$;
UPDATE public.transactions SET label = label WHERE label ~* '^(CARTE|AVOIR)\s|\sCB\*\d|\s\d{1,5}$';   -- recalcule la colonne merchant

INSERT INTO public.category_rules (priority, direction, pattern, category)
SELECT v.* FROM (VALUES
  (28, 'any', 'UBER\W*EATS|FIVE GUYS|BOUILLON|ERIC KAYSER|MAC ?DONALD', 'restaurants'),
  (28, 'any', 'AUTOROUTE|NAVIGO|\mRATP\M|EFFIA|INDIGO PARK|\mPARKING\M|CARBU(RANT)?\M|STATION.?SERVICE|UBER\.COM', 'transport'),
  (28, 'any', 'PRIMEO ENERGIE|EKWATEUR|OCTOPUS ENERGY|\mILEK\M|VATTENFALL', 'energie'),
  (35, 'any', 'PLAYSTATION|\mSTEAM\M|NINTENDO|\mXBOX\M|\mFDJ\M|BOWLING|\mLOISIRS\M|TICKETLIVE|TICKETMASTER|SHOTGUN', 'loisirs'),
  (35, 'any', '\mCELIO\M|SPRINGFIELD|\mJULES\M|\mNIKE\M|\mKIABI\M', 'shopping'),
  (35, 'any', 'COCCI ?MARKET|\mPROXI\M|\mSPAR\M|\mVIVAL\M|\mNETTO\M', 'courses'),
  (35, 'any', 'TRUFFAUT|JARDILAND|GAMM VERT', 'maison')
) v(priority, direction, pattern, category)
WHERE NOT EXISTS (SELECT 1 FROM public.category_rules r WHERE r.pattern = v.pattern);

SELECT public.categorize(TRUE);
