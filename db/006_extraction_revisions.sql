
CREATE TABLE IF NOT EXISTS extraction_revisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    extraction_id BIGINT NOT NULL
        REFERENCES document_extractions(id)
        ON DELETE CASCADE,

    revision_number INTEGER NOT NULL,

    revised_json JSONB NOT NULL,

    changes_json JSONB NOT NULL,

    review_reason TEXT NOT NULL,

    reviewer TEXT NOT NULL DEFAULT 'manual',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_extraction_revision
        UNIQUE (extraction_id, revision_number)
);
