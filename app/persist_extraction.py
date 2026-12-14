# Persistenza delle estrazioni di entità ed eventi da documenti PEC italiani
import argparse
import hashlib
import json
import os

from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    extract_document,
)

load_dotenv()

SCHEMA_VERSION = "entities-events-v1"
EXTRACTOR_VERSION = "pec-extractor-v1"


def source_hash(document):
    text = document["text"]
    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def find_existing(conn, document_id, sha256, model):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, validation_status
            FROM document_extractions
            WHERE document_id = %s
              AND source_sha256 = %s
              AND schema_version = %s
              AND extractor_version = %s
              AND model_deployment = %s
            """,
            (
                document_id,
                sha256,
                SCHEMA_VERSION,
                EXTRACTOR_VERSION,
                model,
            ),
        )
        return cur.fetchone()


def save_extraction(
    conn, document, extraction, errors, sha256, model
):
    status = (
        "verified" if not errors
        else "needs_review"
    )

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO document_extractions (
                document_id,
                source_sha256,
                schema_version,
                extractor_version,
                model_deployment,
                extraction_json,
                validation_status,
                validation_errors
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (
                document_id,
                source_sha256,
                schema_version,
                extractor_version,
                model_deployment
            )
            DO NOTHING
            RETURNING id
            """,
            (
                document["document_id"],
                sha256,
                SCHEMA_VERSION,
                EXTRACTOR_VERSION,
                model,
                Jsonb(extraction.model_dump(mode="json")),
                status,
                Jsonb(errors),
            ),
        )

        row = cur.fetchone()

    return row[0] if row else None


def persist(document_id):
    document = load_document(document_id)

    sha256 = source_hash(document)
    model = os.environ[
        "AZURE_OPENAI_CHAT_DEPLOYMENT"
    ]

    with get_connection() as conn:
        existing = find_existing(
            conn, document_id, sha256, model
        )

        if existing:
            print("Estrazione già presente")
            print("ID:", existing[0])
            print("Stato:", existing[1])
            print("Chiamate Azure: 0")
            return

    print("Nuova estrazione richiesta")

    extraction, errors = extract_document(document)

    with get_connection() as conn:
        extraction_id = save_extraction(
            conn,
            document,
            extraction,
            errors,
            sha256,
            model,
        )
        conn.commit()

    print("\n=== PERSISTENZA ===")

    if extraction_id is None:
        print("Estrazione già inserita da un altro processo")
    else:
        print("ID estrazione:", extraction_id)

    print("Documento:", document_id)
    print("Schema:", SCHEMA_VERSION)
    print("Modello:", model)
    print("Entità:", len(extraction.entities))
    print("Eventi:", len(extraction.events))
    print(
        "Validazione:",
        "verified" if not errors else "needs_review"
    )

    if errors:
        print("Problemi:", len(errors))
        for error in errors:
            print("-", error)


def main():
    parser = argparse.ArgumentParser(
        description="Persistenza estrazioni PEC"
    )

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    persist(args.document_id)


if __name__ == "__main__":
    main()
