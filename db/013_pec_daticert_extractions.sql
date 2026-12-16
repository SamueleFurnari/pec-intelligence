
CREATE TABLE IF NOT EXISTS pec_daticert_extractions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    source_sha256 CHAR(64) NOT NULL,

    parser_version TEXT NOT NULL,

    parsed_json JSONB NOT NULL,

    validation_status TEXT NOT NULL
        CHECK (validation_status IN (
            'verified',
            'needs_review'
        )),

    validation_errors JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    parsed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_daticert_extraction UNIQUE (
        document_id,
        source_sha256,
        parser_version
    )
);

CREATE INDEX IF NOT EXISTS
    idx_daticert_document
ON pec_daticert_extractions(document_id);

CREATE INDEX IF NOT EXISTS
    idx_daticert_status
ON pec_daticert_extractions(validation_status);
