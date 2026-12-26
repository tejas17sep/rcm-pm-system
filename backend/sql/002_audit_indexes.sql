CREATE INDEX IF NOT EXISTS idx_coverages_patient_id
    ON rcm_pm.coverages (patient_id);

CREATE INDEX IF NOT EXISTS idx_claims_patient_id
    ON rcm_pm.claims (patient_id);

CREATE INDEX IF NOT EXISTS idx_claim_items_claim_id
    ON rcm_pm.claim_items (claim_id);
