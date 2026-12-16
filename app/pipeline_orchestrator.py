# Orchestratore dei job della pipeline
# Gestisce l'esecuzione dei job, il locking, il tracciamento degli stati e il riutilizzo dei risultati già disponibili.
import argparse
import hashlib
import json
import time
from dataclasses import dataclass

from psycopg.types.json import Jsonb

from app.search_exact import get_connection


@dataclass(frozen=True)
class JobSpec:
    stage: str
    resource_type: str
    resource_id: str
    input_hash: str
    processor_version: str


class NeedsReview(Exception):
    pass


class TransientError(Exception):
    pass


def job_key(spec):
    return "|".join([
        spec.stage,
        spec.resource_type,
        spec.resource_id,
        spec.input_hash,
        spec.processor_version,
    ])


def lock_id(spec):
    digest = hashlib.sha256(
        job_key(spec).encode("utf-8")
    ).digest()

    return int.from_bytes(
        digest[:8],
        byteorder="big",
        signed=True,
    )


def demo_processor(attempt):
    """
    Simula un errore temporaneo al primo
    tentativo e completa al secondo.
    """
    if attempt == 1:
        raise TransientError(
            "Errore temporaneo simulato"
        )

    return {
        "demo": True,
        "message": "Elaborazione completata",
    }


def run_job(spec, processor, dry_run=False, max_attempts=3):
    if max_attempts < 1:
        raise ValueError("max_attempts deve essere >= 1")

    if dry_run:
        print("=== DRY RUN ===")
        print("Job:", job_key(spec))
        print("Nessuna scrittura PostgreSQL")
        print("Processore non eseguito")
        return "dry_run"

    # Connessione dedicata: il lock rimane attivo
    # durante tutta l'esecuzione.
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_try_advisory_lock(%s)",
                (lock_id(spec),),
            )

            acquired = cur.fetchone()[0]

            if not acquired:
                print("Job già in esecuzione")
                return "busy"

            try:
                # Il lock è di sessione.
                # I commit non lo rilasciano.
                cur.execute("""
                    SELECT id, result_json
                    FROM pipeline_jobs
                    WHERE stage = %s
                      AND resource_type = %s
                      AND resource_id = %s
                      AND input_hash = %s
                      AND processor_version = %s
                      AND status = 'completed'
                    ORDER BY id DESC
                    LIMIT 1
                """, (
                    spec.stage,
                    spec.resource_type,
                    spec.resource_id,
                    spec.input_hash,
                    spec.processor_version,
                ))

                existing = cur.fetchone()

                if existing:
                    print(
                        "Risultato già disponibile:",
                        existing[0]
                    )
                    return "reused"

                cur.execute("""
                    INSERT INTO pipeline_runs (
                        trigger_type, status
                    )
                    VALUES ('manual', 'running')
                    RETURNING id
                """)

                run_id = cur.fetchone()[0]

                cur.execute("""
                    INSERT INTO pipeline_jobs (
                        run_id,
                        stage,
                        resource_type,
                        resource_id,
                        input_hash,
                        processor_version,
                        status,
                        started_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        'running', NOW()
                    )
                    RETURNING id
                """, (
                    run_id,
                    spec.stage,
                    spec.resource_type,
                    spec.resource_id,
                    spec.input_hash,
                    spec.processor_version,
                ))

                job_id = cur.fetchone()[0]
                conn.commit()

                final_status = "failed"
                result = {}
                error_message = None

                for attempt in range(1, max_attempts + 1):
                    cur.execute("""
                        UPDATE pipeline_jobs
                        SET attempts = %s
                        WHERE id = %s
                    """, (attempt, job_id))
                    conn.commit()

                    try:
                        result = processor(attempt)
                        final_status = "completed"
                        error_message = None
                        break

                    except NeedsReview as exc:
                        final_status = "needs_review"
                        error_message = str(exc)
                        break

                    except TransientError as exc:
                        error_message = str(exc)

                        if attempt < max_attempts:
                            time.sleep(
                                min(2 ** (attempt - 1), 8)
                            )
                        else:
                            final_status = "failed"

                    except Exception as exc:
                        final_status = "failed"
                        error_message = (
                            f"{type(exc).__name__}: {exc}"
                        )
                        break

                cur.execute("""
                    UPDATE pipeline_jobs
                    SET status = %s,
                        finished_at = NOW(),
                        error_message = %s,
                        result_json = %s
                    WHERE id = %s
                """, (
                    final_status,
                    error_message,
                    Jsonb(result),
                    job_id,
                ))

                run_status = (
                    "completed"
                    if final_status == "completed"
                    else "failed"
                    if final_status == "failed"
                    else "partial"
                )

                cur.execute("""
                    UPDATE pipeline_runs
                    SET status = %s,
                        finished_at = NOW(),
                        summary_json = %s
                    WHERE id = %s
                """, (
                    run_status,
                    Jsonb({
                        "job_id": job_id,
                        "job_status": final_status,
                    }),
                    run_id,
                ))

                conn.commit()

                print("\n=== RISULTATO ===")
                print("Run:", run_id)
                print("Job:", job_id)
                print("Stato:", final_status)
                print("Tentativi:", attempt)

                if error_message:
                    print("Errore:", error_message)

                return final_status

            finally:
                # Rilascia il lock di sessione.
                cur.execute(
                    "SELECT pg_advisory_unlock(%s)",
                    (lock_id(spec),),
                )
                conn.commit()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--demo",
        action="store_true",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    parser.add_argument(
        "--max-attempts",
        type=int,
        default=3,
    )

    args = parser.parse_args()

    if not args.demo:
        parser.error("Per ora utilizzare --demo")

    spec = JobSpec(
        stage="demo",
        resource_type="test",
        resource_id="demo-1",
        input_hash="demo-input-v1",
        processor_version="orchestrator-v1",
    )

    run_job(
        spec,
        demo_processor,
        dry_run=args.dry_run,
        max_attempts=args.max_attempts,
    )


if __name__ == "__main__":
    main()
