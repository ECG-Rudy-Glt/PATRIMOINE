-- L11 lot 2 : livrets, PEL, LEP, PER et assurance-vie lus sur le site de la banque (la DSP2 ne donne que les
-- comptes courants), par les conteneurs de connexion de Picsou (images non modifiées, version épinglée).
-- Une connexion par banque : la session du site (cookies) est chiffrée par bank-api (clé BANK_WEB_KEY, hors base).
-- Jamais de mot de passe ni de code en base : ils ne transitent que le temps de la connexion.
CREATE TABLE bank_web_sessions (
  bank          TEXT PRIMARY KEY CHECK (bank IN ('caisse_epargne', 'credit_mutuel')),
  session_enc   TEXT,                                 -- état de session chiffré (Fernet) ; NULL = à reconnecter
  holders       JSONB NOT NULL DEFAULT '{}',          -- {person_id: quote-part} des comptes importés
  accounts      JSONB NOT NULL DEFAULT '[]',          -- [{external_id, name, kind}] vus à la dernière synchro
  unsupported   INT NOT NULL DEFAULT 0,               -- contrats ignorés par le connecteur (PEA, assurance habitation…)
  connected_at  TIMESTAMPTZ,
  last_sync_at  TIMESTAMPTZ,
  last_error    TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Comptes lus sur le site de la banque (source « site ») : synchro à la demande, avec une connexion validée
-- sur le téléphone ; ils ne sont signalés qu'après 40 jours sans relevé (au lieu de 48 h).
CREATE OR REPLACE VIEW stale_accounts AS
SELECT id, name, institution, last_sync_at FROM accounts
WHERE active AND source IS DISTINCT FROM 'manuel'
  AND (last_sync_at IS NULL
       OR last_sync_at < now() - CASE WHEN source = 'site' THEN interval '40 days' ELSE interval '48 hours' END);
