
-- Identità canoniche: persone, organizzazioni,
-- uffici e altre entità del Knowledge Graph.

CREATE TABLE IF NOT EXISTS canonical_entities (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    entity_type TEXT NOT NULL,
    canonical_name TEXT NOT NULL,

    identifiers JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW()
);

-- Entità effettivamente estratte dai documenti.
-- Ogni occorrenza conserva la provenienza.

CREATE TABLE IF NOT EXISTS entity_mentions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    extraction_id BIGINT NOT NULL
        REFERENCES document_extractions(id)
        ON DELETE CASCADE,

    revision_id BIGINT
        REFERENCES extraction_revisions(id)
        ON DELETE CASCADE,

    entity_index INTEGER NOT NULL,

    entity_type TEXT NOT NULL,
    extracted_name TEXT NOT NULL,
    normalized_name TEXT,

    identifiers JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    evidence_json JSONB NOT NULL
        DEFAULT '[]'::jsonb,

    canonical_entity_id BIGINT
        REFERENCES canonical_entities(id),

    resolution_status TEXT NOT NULL
        DEFAULT 'unresolved'
        CHECK (resolution_status IN (
            'unresolved',
            'confirmed',
            'rejected'
        )),

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT uq_entity_mention
        UNIQUE (extraction_id, revision_id, entity_index)
);

-- Collegamenti candidati tra menzioni.
-- Non implicano ancora una fusione.

CREATE TABLE IF NOT EXISTS entity_resolution_candidates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    mention_a_id BIGINT NOT NULL
        REFERENCES entity_mentions(id)
        ON DELETE CASCADE,

    mention_b_id BIGINT NOT NULL
        REFERENCES entity_mentions(id)
        ON DELETE CASCADE,

    reason TEXT NOT NULL,

    confidence NUMERIC(5,4),

    review_status TEXT NOT NULL
        DEFAULT 'pending'
        CHECK (review_status IN (
            'pending',
            'confirmed',
            'rejected'
        )),

    reviewed_at TIMESTAMPTZ,

    CONSTRAINT ck_distinct_mentions
        CHECK (mention_a_id < mention_b_id),

    CONSTRAINT uq_resolution_pair
        UNIQUE (mention_a_id, mention_b_id)
);
