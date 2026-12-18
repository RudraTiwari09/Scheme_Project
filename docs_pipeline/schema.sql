-- SQLite schema for scheme documents. Safe to re-run (IF NOT EXISTS / OR IGNORE).
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
  doc_id            INTEGER PRIMARY KEY AUTOINCREMENT,
  canonical_name    TEXT NOT NULL UNIQUE,
  category          TEXT NOT NULL CHECK (category IN
                    ('identity','income','caste','residence','bank','medical','education','land','photo','other')),
  issuing_authority TEXT,
  how_to_get        TEXT
);

CREATE TABLE IF NOT EXISTS document_aliases (
  alias  TEXT PRIMARY KEY,
  doc_id INTEGER NOT NULL REFERENCES documents(doc_id)
);

CREATE TABLE IF NOT EXISTS scheme_documents (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  scheme_id        INTEGER NOT NULL,
  state            TEXT NOT NULL DEFAULT 'national',
  item_type        TEXT NOT NULL CHECK (item_type IN ('document','form','identifier')),
  doc_id           INTEGER REFERENCES documents(doc_id),
  raw_name         TEXT NOT NULL,
  requirement_type TEXT NOT NULL CHECK (requirement_type IN ('required','optional','conditional')),
  condition_note   TEXT,
  source_url       TEXT NOT NULL,
  source_type      TEXT,
  evidence_snippet TEXT,
  confidence       TEXT CHECK (confidence IN ('high','medium','low')),
  needs_review     INTEGER NOT NULL DEFAULT 0,
  last_verified    TEXT,
  UNIQUE (scheme_id, state, raw_name)
);

CREATE TABLE IF NOT EXISTS scheme_doc_status (
  scheme_id          INTEGER NOT NULL,
  state              TEXT NOT NULL DEFAULT 'national',
  status             TEXT NOT NULL CHECK (status IN
                     ('documents_found','not_published','pending_ocr','needs_source')),
  official_url       TEXT,
  department_contact TEXT,
  notes              TEXT,
  applicant_level    TEXT,
  needs_review       INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (scheme_id, state)
);

CREATE INDEX IF NOT EXISTS idx_sd_scheme ON scheme_documents(scheme_id, state);
CREATE INDEX IF NOT EXISTS idx_sd_doc    ON scheme_documents(doc_id);

INSERT OR IGNORE INTO documents (canonical_name, category, issuing_authority, how_to_get) VALUES
 ('Aadhaar Card','identity','UIDAI','Enrol at an Aadhaar centre or download from uidai.gov.in'),
 ('Ration Card','identity','State Food & Civil Supplies Dept',NULL),
 ('BPL Certificate','income','State/District administration',NULL),
 ('Income Certificate','income','Tehsildar / Revenue Dept',NULL),
 ('Caste Certificate (SC/ST/OBC)','caste','Tehsildar / SDM',NULL),
 ('Domicile / Residence Certificate','residence','Tehsildar / SDM',NULL),
 ('Bank Passbook / Account Details','bank','Your bank','Copy of first page showing account number and IFSC'),
 ('Passport-size Photograph','photo',NULL,NULL),
 ('Voter ID','identity','Election Commission of India',NULL),
 ('PAN Card','identity','Income Tax Dept',NULL),
 ('Land Ownership Records','land','Revenue Dept',NULL),
 ('Disability Certificate','medical','Medical Board / CMO',NULL),
 ('Birth Certificate','identity','Municipality / Panchayat',NULL),
 ('Age Proof','identity',NULL,NULL),
 ('Mobile Number','other',NULL,NULL),
 ('JSY Card','medical','ANM / Health worker',NULL),
 ('Mother and Child Protection (MCP) Card','medical','ANM / ASHA / Anganwadi Centre',NULL);

INSERT OR IGNORE INTO document_aliases (alias, doc_id)
SELECT a.alias, d.doc_id FROM (
  SELECT 'aadhar card' alias,'Aadhaar Card' n UNION ALL SELECT 'aadhaar card','Aadhaar Card'
  UNION ALL SELECT 'aadhar','Aadhaar Card' UNION ALL SELECT 'aadhaar','Aadhaar Card'
  UNION ALL SELECT 'uid card','Aadhaar Card'
  UNION ALL SELECT 'ration card','Ration Card' UNION ALL SELECT 'ration card (bpl)','Ration Card'
  UNION ALL SELECT 'bpl card','BPL Certificate' UNION ALL SELECT 'bpl proof','BPL Certificate'
  UNION ALL SELECT 'bpl certificate','BPL Certificate'
  UNION ALL SELECT 'bpl certificate / bpl card','BPL Certificate'
  UNION ALL SELECT 'income certificate','Income Certificate'
  UNION ALL SELECT 'caste certificate','Caste Certificate (SC/ST/OBC)'
  UNION ALL SELECT 'caste details','Caste Certificate (SC/ST/OBC)'
  UNION ALL SELECT 'caste details / certificate','Caste Certificate (SC/ST/OBC)'
  UNION ALL SELECT 'residence proof','Domicile / Residence Certificate'
  UNION ALL SELECT 'domicile certificate','Domicile / Residence Certificate'
  UNION ALL SELECT 'bank passbook','Bank Passbook / Account Details'
  UNION ALL SELECT 'bank account details','Bank Passbook / Account Details'
  UNION ALL SELECT 'bank details','Bank Passbook / Account Details'
  UNION ALL SELECT 'photograph','Passport-size Photograph'
  UNION ALL SELECT 'passport size photo','Passport-size Photograph'
  UNION ALL SELECT 'age proof','Age Proof'
  UNION ALL SELECT 'jsy card','JSY Card'
  UNION ALL SELECT 'jachcha-bachcha card / mother and child protection card','Mother and Child Protection (MCP) Card'
  UNION ALL SELECT 'mother and child protection card','Mother and Child Protection (MCP) Card'
) a JOIN documents d ON d.canonical_name = a.n;
