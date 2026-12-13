
-- ============================================
-- PEC INTELLIGENCE
-- Schema iniziale
-- ============================================

CREATE TABLE IF NOT EXISTS pec_messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    unique_message_id TEXT NOT NULL UNIQUE,

    subject TEXT,
    received_at_utc TIMESTAMPTZ,

    message_type TEXT NOT NULL DEFAULT 'unknown',

    archive_path TEXT NOT NULL,
    markdown_path TEXT NOT NULL,
    metadata_path TEXT NOT NULL,

    markdown_sha256 CHAR(64),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pec_received
ON pec_messages(received_at_utc);

CREATE INDEX IF NOT EXISTS idx_pec_message_type
ON pec_messages(message_type);


-- Mittenti, destinatari e CC
CREATE TABLE IF NOT EXISTS pec_recipients (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    pec_id BIGINT NOT NULL
        REFERENCES pec_messages(id) ON DELETE CASCADE,

    recipient_type TEXT NOT NULL
        CHECK (recipient_type IN ('from', 'to', 'cc')),

    display_name TEXT,
    email_address TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_recipients_pec
ON pec_recipients(pec_id);

CREATE INDEX IF NOT EXISTS idx_recipients_email
ON pec_recipients(email_address);


-- Allegati
CREATE TABLE IF NOT EXISTS pec_attachments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    pec_id BIGINT NOT NULL
        REFERENCES pec_messages(id) ON DELETE CASCADE,

    original_filename TEXT NOT NULL,
    saved_filename TEXT NOT NULL,

    content_type TEXT,
    file_size BIGINT,

    relative_path TEXT NOT NULL,
    file_sha256 CHAR(64),

    processing_status TEXT NOT NULL DEFAULT 'pending',

    UNIQUE (pec_id, relative_path)
);


-- Documenti logici indicizzabili
CREATE TABLE IF NOT EXISTS documents (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    pec_id BIGINT NOT NULL
        REFERENCES pec_messages(id) ON DELETE CASCADE,

    attachment_id BIGINT
        REFERENCES pec_attachments(id) ON DELETE CASCADE,

    document_type TEXT NOT NULL
        CHECK (document_type IN ('message', 'attachment')),

    extracted_text TEXT,

    extraction_status TEXT NOT NULL DEFAULT 'pending',

    extraction_engine TEXT,
    extraction_version TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT valid_document_origin CHECK (
        (document_type = 'message' AND attachment_id IS NULL)
        OR
        (document_type = 'attachment' AND attachment_id IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_message
ON documents(pec_id)
WHERE document_type = 'message';

CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_attachment
ON documents(attachment_id)
WHERE attachment_id IS NOT NULL;
