
CREATE TABLE IF NOT EXISTS document_extractions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    source_sha256 CHAR(64) NOT NULL,

    schema_version TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    model_deployment TEXT NOT NULL,

    extraction_json JSONB NOT NULL,

    validation_status TEXT NOT NULL
        CHECK (validation_status IN (
            'verified',
            'needs_review'
        )),

    validation_errors JSONB NOT NULL DEFAULT '[]'::jsonb,

    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_document_extraction UNIQUE (
        document_id,
        source_sha256,
        schema_version,
        extractor_version,
        model_deployment
    )
);

CREATE INDEX IF NOT EXISTS
    idx_document_extractions_document
ON document_extractions(document_id);

CREATE INDEX IF NOT EXISTS
    idx_document_extractions_status
ON document_extractions(validation_status);
