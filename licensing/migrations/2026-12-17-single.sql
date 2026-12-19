-- Abort before removing any active reservation or historical purchase.
CREATE TRIGGER IF NOT EXISTS protect_occupied_slot BEFORE DELETE ON release_slots
WHEN OLD.claim_hash IS NOT NULL OR OLD.session_id IS NOT NULL OR OLD.issued_at IS NOT NULL
     OR OLD.hold_expires_at IS NOT NULL OR OLD.customer IS NOT NULL
BEGIN
 SELECT RAISE(ABORT, 'Reconcile occupied founding inventory first');
END;
DELETE FROM release_slots WHERE slot > 1;
CREATE TRIGGER IF NOT EXISTS single_founder BEFORE INSERT ON release_slots
WHEN NEW.slot <> 1 BEGIN SELECT RAISE(IGNORE); END;
