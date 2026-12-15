-- Détail d'un placement tel que la banque l'affiche (lignes, espèces, plus ou moins-value latente), un relevé par jour.
-- Rien n'est recalculé ici : une plus-value que la banque ne donne pas reste absente.
CREATE TABLE public.bank_readings (
  account_id integer NOT NULL REFERENCES public.accounts(id) ON DELETE CASCADE,
  day        date NOT NULL,
  cash       numeric(14,2),
  lines      jsonb NOT NULL DEFAULT '[]',
  PRIMARY KEY (account_id, day)
);
COMMENT ON TABLE public.bank_readings IS 'relevé de placement lu sur le site de la banque ; lines : [{label, isin, quantity, buying_price, price, value, gain}]';

-- Libellés d'intérêts réellement versés (même motif que INTEREST dans services/ledger/app/savings.py)
CREATE FUNCTION public.is_interest(p_label text) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
  SELECT COALESCE(p_label ~* '\mINT[EÉé]R[EÉê]TS?\M|\mPRIME D.[EÉé]TAT\M', false)
$$;
