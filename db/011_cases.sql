
CREATE TABLE IF NOT EXISTS cases (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    case_key TEXT NOT NULL UNIQUE,

    title TEXT NOT NULL,

    case_type TEXT NOT NULL,

    case_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (case_status IN (
            'unknown',
            'open',
            'waiting',
            'closed'
        )),

    description TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS case_documents (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    case_id BIGINT NOT NULL
        REFERENCES cases(id) ON DELETE CASCADE,

    document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    membership_status TEXT NOT NULL
        CHECK (membership_status IN (
            'verified',
            'candidate',
            'rejected'
        )),

    membership_reason TEXT NOT NULL,

    evidence_json JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_case_document
        UNIQUE (case_id, document_id)
);

CREATE INDEX IF NOT EXISTS idx_case_documents_document
    ON case_documents(document_id);

CREATE INDEX IF NOT EXISTS idx_case_documents_case
    ON case_documents(case_id);
