CREATE TABLE IF NOT EXISTS patients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_system VARCHAR(32) NOT NULL,
    source_record_id VARCHAR(128) NOT NULL,
    mbi VARCHAR(32),
    full_name VARCHAR(255),
    gender VARCHAR(32),
    birth_date DATE,
    deceased_date TIMESTAMPTZ,
    state_code VARCHAR(16),
    postal_code VARCHAR(16),
    is_synthetic BOOLEAN DEFAULT TRUE,
    data_quality_flags JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (source_system, source_record_id)
);

CREATE TABLE IF NOT EXISTS coverages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    source_system VARCHAR(32) NOT NULL,
    source_record_id VARCHAR(128) NOT NULL,
    part_type VARCHAR(16),
    status VARCHAR(32),
    start_date DATE,
    contract_id VARCHAR(64),
    terminated BOOLEAN DEFAULT FALSE,
    UNIQUE (source_system, source_record_id)
);

CREATE TABLE IF NOT EXISTS claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    source_system VARCHAR(32) NOT NULL,
    source_record_id VARCHAR(128) NOT NULL,
    claim_type VARCHAR(32),
    service_date DATE,
    pharmacy_type VARCHAR(128),
    total_cost NUMERIC(12, 2),
    plan_paid NUMERIC(12, 2),
    patient_paid NUMERIC(12, 2),
    data_quality_flags JSONB DEFAULT '[]'::jsonb,
    UNIQUE (source_system, source_record_id)
);

CREATE TABLE IF NOT EXISTS claim_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    ndc_code VARCHAR(32),
    rxnorm_code VARCHAR(32),
    medication_name VARCHAR(255),
    quantity NUMERIC(10, 2),
    days_supply INTEGER
);

CREATE TABLE IF NOT EXISTS raw_ingest_errors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_system VARCHAR(32) NOT NULL,
    file_name VARCHAR(255),
    resource_id VARCHAR(128),
    error_message TEXT,
    raw_payload JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
