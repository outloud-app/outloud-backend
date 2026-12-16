-- Independent cohort. Never recycle a paid number, including on revocation.
CREATE TABLE IF NOT EXISTS release_slots(
 slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 10),
 claim_hash TEXT UNIQUE, session_id TEXT UNIQUE, hold_expires_at INTEGER,
 issued_at TEXT, price_id TEXT, terms TEXT, accepted_at TEXT, customer TEXT
);
INSERT OR IGNORE INTO release_slots(slot) VALUES(1),(2),(3),(4),(5),(6),(7),(8),(9),(10);
CREATE TABLE IF NOT EXISTS payment_review(
 session_id TEXT PRIMARY KEY, reason TEXT NOT NULL, created TEXT NOT NULL, resolved TEXT
);
CREATE TRIGGER IF NOT EXISTS release_paid AFTER INSERT ON licenses
BEGIN
 UPDATE release_slots SET issued_at=NEW.created_at,hold_expires_at=NULL WHERE session_id=NEW.session_id;
END;
CREATE TABLE IF NOT EXISTS payment_inbox(
 event TEXT PRIMARY KEY, kind TEXT NOT NULL, object_id TEXT, received TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_subjects(
 subject TEXT PRIMARY KEY, session_id TEXT UNIQUE NOT NULL REFERENCES licenses(session_id)
);
CREATE TABLE IF NOT EXISTS delivery_claims(
 session_id TEXT PRIMARY KEY REFERENCES licenses(session_id), proof TEXT UNIQUE NOT NULL, consumed TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS billing_orders(
 id TEXT PRIMARY KEY, owner_session TEXT REFERENCES licenses(session_id), plan TEXT NOT NULL,
 price TEXT NOT NULL, pence INTEGER NOT NULL CHECK(pence>0), terms TEXT NOT NULL,
 accepted INTEGER NOT NULL, customer TEXT, session TEXT UNIQUE, payment TEXT UNIQUE,
 subscription TEXT UNIQUE, state TEXT NOT NULL DEFAULT 'pending',
 cancelled INTEGER NOT NULL DEFAULT 0, environment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS billing_periods(
 subscription TEXT NOT NULL, invoice TEXT UNIQUE NOT NULL, starts INTEGER NOT NULL, ends INTEGER NOT NULL,
 CHECK(ends>starts), PRIMARY KEY(subscription,starts)
);
CREATE INDEX IF NOT EXISTS customer_purchases ON billing_orders(owner_session,state);
CREATE TABLE IF NOT EXISTS support_reconciliation(
 id TEXT PRIMARY KEY, ticket TEXT NOT NULL, session TEXT NOT NULL, started TEXT NOT NULL, finished TEXT
);
-- A converted founder retains the original device, project and wallet subject.
CREATE UNIQUE INDEX IF NOT EXISTS one_founder_subscription ON billing_orders(owner_session)
 WHERE owner_session IS NOT NULL AND plan!='topup' AND state NOT IN ('expired','canceled','incomplete_expired');
CREATE TABLE IF NOT EXISTS plan_transitions(
 owner_session TEXT PRIMARY KEY REFERENCES licenses(session_id), billing_order TEXT UNIQUE NOT NULL REFERENCES billing_orders(id),
 original_start TEXT NOT NULL,original_end TEXT NOT NULL, recorded TEXT NOT NULL
);
