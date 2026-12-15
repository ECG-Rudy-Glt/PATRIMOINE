BEGIN;
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT * FROM (VALUES
      ('CARTE 04/10/26 LIDL 3645 CB*1111', 'LIDL'), ('CARTE 11/10/26 UBER * EATS PEN CB*1111', 'UBER * EATS PEN'),
      ('AVOIR 03/11/26 CARREFOUR.FR', 'CARREFOUR.FR'), ('CB AMAZON PAYMENTS FACT 150926 874076******9', 'AMAZON PAYMENTS'),
      ('PRLV SEPA SPOTIFY 12345678', 'SPOTIFY')) v(label, attendu) LOOP
    ASSERT merchant_of(r.label) = r.attendu, format('%s : attendu %s, vu %s', r.label, r.attendu, merchant_of(r.label));
  END LOOP;
END $$;
ROLLBACK;
