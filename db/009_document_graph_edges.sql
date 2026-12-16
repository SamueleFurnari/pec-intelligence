
CREATE TABLE IF NOT EXISTS document_graph_edges (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    document_id BIGINT NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,

    mention_id BIGINT NOT NULL
        REFERENCES entity_mentions(id) ON DELETE CASCADE,

    relation_type TEXT NOT NULL
        CHECK (relation_type IN (
            'DECLARED_SENDER',
            'RECIPIENT',
            'REFERENCES_PROTOCOL',
            'REFERENCES_UTILITY',
            'REFERENCES_IDENTIFIER'
        )),

    extraction_id BIGINT NOT NULL
        REFERENCES document_extractions(id),

    revision_id BIGINT NOT NULL
        REFERENCES extraction_revisions(id),

    evidence_json JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    validation_status TEXT NOT NULL
        DEFAULT 'proposed'
        CHECK (validation_status IN (
            'proposed',
            'verified',
            'rejected'
        )),

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT uq_document_graph_edge UNIQUE (
        document_id,
        mention_id,
        relation_type,
        revision_id
    )
);

CREATE INDEX IF NOT EXISTS
    idx_document_graph_edges_document
ON document_graph_edges(document_id);

CREATE INDEX IF NOT EXISTS
    idx_document_graph_edges_mention
ON document_graph_edges(mention_id);
