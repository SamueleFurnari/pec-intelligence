# Persistenza dei dati estratti dai file daticert.xml delle PEC
import argparse
from pathlib import Path

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.daticert_parser import reconcile
from app.pipeline_registry import (
    create_run,
    register_job,
    complete_job,
    finish_run,
)


PARSER_VERSION = "daticert-parser-v1"


def persist_daticert(document_id, archive_root):
    # La riconciliazione è in sola lettura.
    result = reconcile(document_id, archive_root)

    xml = result["xml"]
    sha256 = xml["source_sha256"]

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, validation_status
                FROM pec_daticert_extractions
                WHERE document_id = %s
                  AND source_sha256 = %s
                  AND parser_version = %s
            """, (
                document_id,
                sha256,
                PARSER_VERSION,
            ))
            existing = cur.fetchone()

    run_id = create_run()

    job_id, _ = register_job(
        run_id=run_id,
        stage="daticert",
        resource_type="document",
        resource_id=str(document_id),
        input_hash=sha256,
        processor_version=PARSER_VERSION,
    )

    if existing:
        print("Estrazione XML già presente")
        print("Extraction ID:", existing[0])
        print("Stato:", existing[1])

        complete_job(job_id, {
            "reused": True,
            "extraction_id": existing[0],
        })

        finish_run(run_id)
        return

    status = (
        "verified"
        if result["status"] == "ok"
        else "needs_review"
    )

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO pec_daticert_extractions (
                    document_id,
                    source_sha256,
                    parser_version,
                    parsed_json,
                    validation_status,
                    validation_errors
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    document_id,
                    source_sha256,
                    parser_version
                )
                DO NOTHING
                RETURNING id
            """, (
                document_id,
                sha256,
                PARSER_VERSION,
                Jsonb(xml),
                status,
                Jsonb(result["errors"]),
            ))

            row = cur.fetchone()

            if row:
                extraction_id = row[0]
            else:
                cur.execute("""
                    SELECT id
                    FROM pec_daticert_extractions
                    WHERE document_id = %s
                      AND source_sha256 = %s
                      AND parser_version = %s
                """, (
                    document_id,
                    sha256,
                    PARSER_VERSION,
                ))
                extraction_id = cur.fetchone()[0]

        conn.commit()

    complete_job(job_id, {
        "reused": False,
        "extraction_id": extraction_id,
        "validation_status": status,
    })

    run_status = finish_run(run_id)

    print("\n=== PERSISTENZA DATICERT ===")
    print("Documento:", document_id)
    print("Extraction ID:", extraction_id)
    print("SHA256:", sha256)
    print("Validazione:", status)
    print("Run:", run_status)
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--archive-root",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    persist_daticert(
        args.document_id,
        args.archive_root,
    )


if __name__ == "__main__":
    main()
