
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,

    status TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN (
            'running',
            'completed',
            'failed',
            'partial'
        )),

    trigger_type TEXT NOT NULL DEFAULT 'manual',

    summary_json JSONB NOT NULL
        DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS pipeline_jobs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    run_id BIGINT NOT NULL
        REFERENCES pipeline_runs(id) ON DELETE CASCADE,

    stage TEXT NOT NULL,

    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,

    input_hash TEXT NOT NULL,
    processor_version TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending',
            'running',
            'completed',
            'failed',
            'skipped',
            'needs_review'
        )),

    attempts INTEGER NOT NULL DEFAULT 0,

    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,

    error_message TEXT,

    result_json JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    CONSTRAINT uq_pipeline_job UNIQUE (
        run_id,
        stage,
        resource_type,
        resource_id,
        input_hash,
        processor_version
    )
);

CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_status
    ON pipeline_jobs(status);

CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_resource
    ON pipeline_jobs(
        stage,
        resource_type,
        resource_id
    );

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status
    ON pipeline_runs(status);
