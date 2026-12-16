
CREATE TABLE IF NOT EXISTS pec_receipt_metadata (
    document_id BIGINT PRIMARY KEY
        REFERENCES documents(id) ON DELETE CASCADE,

    pec_id TEXT NOT NULL,

    receipt_type TEXT NOT NULL
        CHECK (receipt_type IN (
            'acceptance_receipt',
            'delivery_receipt'
        )),

    original_message_id TEXT NOT NULL,

    original_sender TEXT,
    original_recipients JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    event_date TIMESTAMPTZ,

    source_sha256 CHAR(64) NOT NULL,

    parser_version TEXT NOT NULL,

    parsed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS
    idx_receipt_original_message
ON pec_receipt_metadata(original_message_id);


CREATE TABLE IF NOT EXISTS pec_document_links (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    source_document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    target_document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    relation_type TEXT NOT NULL
        CHECK (relation_type IN (
            'SAME_ORIGINAL_MESSAGE'
        )),

    original_message_id TEXT NOT NULL,

    evidence_json JSONB NOT NULL,

    validation_status TEXT NOT NULL
        DEFAULT 'verified'
        CHECK (validation_status IN (
            'proposed',
            'verified',
            'rejected'
        )),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_distinct_documents
        CHECK (source_document_id <> target_document_id),

    CONSTRAINT uq_document_link UNIQUE (
        source_document_id,
        target_document_id,
        relation_type
    )
);
