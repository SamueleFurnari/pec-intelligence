
ALTER TABLE documents
ADD COLUMN IF NOT EXISTS normalized_text TEXT;

ALTER TABLE documents
ADD COLUMN IF NOT EXISTS normalization_version TEXT;
