-- Non inseriamo foreign key verso documents in modo da poter gestire la cancellazione
-- dei documenti vecchi da qdrant
CREATE TABLE IF NOT EXISTS qdrant_sync (
    document_id BIGINT PRIMARY KEY,
    collection_name TEXT NOT NULL,
    fingerprint CHAR(64),
    sync_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (sync_status IN (
            'pending', 'completed', 'failed'
        )),
    indexed_at TIMESTAMPTZ,
    last_error TEXT
);

CREATE INDEX IF NOT EXISTS idx_qdrant_sync_status
ON qdrant_sync(sync_status);
