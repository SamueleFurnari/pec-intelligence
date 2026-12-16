# Pipeline registry for managing pipeline runs and jobs
import argparse
import json

from psycopg.types.json import Jsonb

from app.search_exact import get_connection


def create_run():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO pipeline_runs (
                    trigger_type,
                    status
                )
                VALUES ('manual', 'running')
                RETURNING id
            """)

            run_id = cur.fetchone()[0]

        conn.commit()

    return run_id


def register_job(
    run_id,
    stage,
    resource_type,
    resource_id,
    input_hash,
    processor_version,
):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO pipeline_jobs (
                    run_id,
                    stage,
                    resource_type,
                    resource_id,
                    input_hash,
                    processor_version
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    run_id,
                    stage,
                    resource_type,
                    resource_id,
                    input_hash,
                    processor_version
                )
                DO NOTHING
                RETURNING id
            """, (
                run_id,
                stage,
                resource_type,
                resource_id,
                input_hash,
                processor_version,
            ))

            row = cur.fetchone()

            if row:
                job_id = row[0]
                created = True
            else:
                cur.execute("""
                    SELECT id
                    FROM pipeline_jobs
                    WHERE run_id = %s
                      AND stage = %s
                      AND resource_type = %s
                      AND resource_id = %s
                      AND input_hash = %s
                      AND processor_version = %s
                """, (
                    run_id,
                    stage,
                    resource_type,
                    resource_id,
                    input_hash,
                    processor_version,
                ))

                job_id = cur.fetchone()[0]
                created = False

        conn.commit()

    return job_id, created


def complete_job(job_id, result=None):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE pipeline_jobs
                SET status = 'completed',
                    finished_at = NOW(),
                    result_json = %s,
                    error_message = NULL
                WHERE id = %s
                  AND status IN ('pending', 'running')
            """, (
                Jsonb(result or {}),
                job_id,
            ))

            if cur.rowcount != 1:
                raise ValueError(
                    "Job inesistente o già terminato"
                )

        conn.commit()


def finish_run(run_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(*) FILTER (
                        WHERE status = 'completed'
                    ),
                    COUNT(*) FILTER (
                        WHERE status = 'failed'
                    ),
                    COUNT(*) FILTER (
                        WHERE status IN (
                            'pending', 'running', 'needs_review'
                        )
                    )
                FROM pipeline_jobs
                WHERE run_id = %s
            """, (run_id,))

            completed, failed, unresolved = cur.fetchone()

            if failed and completed:
                status = "partial"
            elif failed:
                status = "failed"
            elif unresolved:
                status = "partial"
            else:
                status = "completed"

            cur.execute("""
                UPDATE pipeline_runs
                SET status = %s,
                    finished_at = NOW(),
                    summary_json = %s
                WHERE id = %s
                  AND status = 'running'
            """, (
                status,
                Jsonb({
                    "completed": completed,
                    "failed": failed,
                    "unresolved": unresolved,
                }),
                run_id,
            ))

            if cur.rowcount != 1:
                raise ValueError(
                    "Run inesistente o già terminata"
                )

        conn.commit()

    return status


def main():
    parser = argparse.ArgumentParser(
        description="Test registro pipeline PEC"
    )

    parser.add_argument(
        "--test",
        action="store_true",
    )

    args = parser.parse_args()

    if not args.test:
        parser.error("Specificare --test")

    run_id = create_run()

    print("Run creata:", run_id)

    job_id, created = register_job(
        run_id=run_id,
        stage="test",
        resource_type="document",
        resource_id="7",
        input_hash="test-hash",
        processor_version="test-v1",
    )

    print("Job creato:", created)

    same_id, created_again = register_job(
        run_id=run_id,
        stage="test",
        resource_type="document",
        resource_id="7",
        input_hash="test-hash",
        processor_version="test-v1",
    )

    assert same_id == job_id
    assert created_again is False

    print("Idempotenza job: OK")

    complete_job(
        job_id,
        {"test": "success"},
    )

    status = finish_run(run_id)

    print("Run:", status)
    print("Test completato")


if __name__ == "__main__":
    main()
