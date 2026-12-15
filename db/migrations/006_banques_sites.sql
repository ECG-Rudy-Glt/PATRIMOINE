-- Plus de banques lues sur leur site (Banque Populaire, BNP Paribas, Hello bank!, La Banque Postale, CIC, BoursoBank,
-- Fortuneo, Bourse Direct) : la liste des banques n'est plus figée en base (elle vit dans le code de bank-api).
ALTER TABLE bank_web_sessions DROP CONSTRAINT IF EXISTS bank_web_sessions_bank_check;
ALTER TABLE bank_web_sessions ADD CONSTRAINT bank_web_sessions_bank_check CHECK (bank ~ '^[a-z][a-z0-9_]{1,40}$');
