
CREATE TABLE IF NOT EXISTS graph_edges (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    source_mention_id BIGINT NOT NULL
        REFERENCES entity_mentions(id),

    target_mention_id BIGINT NOT NULL
        REFERENCES entity_mentions(id),

    relation_type TEXT NOT NULL,

    extraction_id BIGINT NOT NULL
        REFERENCES document_extractions(id),

    revision_id BIGINT
        REFERENCES extraction_revisions(id),

    evidence_json JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    confidence NUMERIC(5,4),

    validation_status TEXT NOT NULL
        DEFAULT 'proposed'
        CHECK (validation_status IN (
            'proposed',
            'verified',
            'rejected'
        )),

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT ck_graph_distinct_nodes
        CHECK (source_mention_id <> target_mention_id),

    CONSTRAINT uq_graph_edge UNIQUE NULLS NOT DISTINCT (
        source_mention_id,
        target_mention_id,
        relation_type,
        extraction_id,
        revision_id
    )
);

CREATE INDEX IF NOT EXISTS idx_graph_edges_source
    ON graph_edges(source_mention_id);

CREATE INDEX IF NOT EXISTS idx_graph_edges_target
    ON graph_edges(target_mention_id);

CREATE INDEX IF NOT EXISTS idx_graph_edges_extraction
    ON graph_edges(extraction_id);
