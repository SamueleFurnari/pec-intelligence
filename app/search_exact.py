# Ricerca esatta nei documenti PEC senza usare embeddings o Azure, solo PostgreSQL
import argparse
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
    )


def search_exact(term, limit=20):
    """
    Ricerca letterale case-insensitive.
    Non usa embeddings e non chiama Azure.
    """
    if not term or not term.strip():
        raise ValueError("Termine di ricerca vuoto")

    # Escaping dei caratteri speciali LIKE.
    escaped = (
        term.strip()
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )

    pattern = f"%{escaped}%"

    query = """
        SELECT
            d.id,
            p.unique_message_id,
            p.subject,
            p.received_at_utc,
            d.document_type,
            a.saved_filename,
            CASE
                WHEN d.document_type = 'message'
                THEN COALESCE(
                    d.normalized_text,
                    d.extracted_text
                )
                ELSE d.extracted_text
            END AS document_text
        FROM documents d
        JOIN pec_messages p
            ON p.id = d.pec_id
        LEFT JOIN pec_attachments a
            ON a.id = d.attachment_id
        WHERE d.extraction_status = 'completed'
          AND (
              p.subject ILIKE %s ESCAPE '\\'
              OR (
                  CASE
                      WHEN d.document_type = 'message'
                      THEN COALESCE(
                          d.normalized_text,
                          d.extracted_text
                      )
                      ELSE d.extracted_text
                  END
              ) ILIKE %s ESCAPE '\\'
          )
        ORDER BY p.received_at_utc DESC, d.id
        LIMIT %s
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (pattern, pattern, limit),
            )
            return cur.fetchall()


def main():
    parser = argparse.ArgumentParser(
        description="Ricerca esatta nei documenti PEC"
    )

    parser.add_argument("term")
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
    )

    args = parser.parse_args()

    if not 1 <= args.limit <= 100:
        parser.error("--limit deve essere tra 1 e 100")

    results = search_exact(
        args.term,
        args.limit,
    )

    print(f"\nTermine: {args.term}")
    print(f"Documenti trovati: {len(results)}")

    for row in results:
        (
            document_id,
            pec_id,
            subject,
            received_at,
            document_type,
            filename,
            text,
        ) = row

        print("\n" + "=" * 65)
        print(f"Documento PostgreSQL: {document_id}")
        print(f"PEC: {pec_id}")
        print(f"Data: {received_at}")
        print(f"Oggetto: {subject}")
        print(f"Tipo: {document_type}")

        if filename:
            print(f"Allegato: {filename}")

        # Mostriamo soltanto il frammento vicino
        # alla prima occorrenza del termine.
        lower_text = (text or "").casefold()
        position = lower_text.find(
            args.term.casefold()
        )

        if position >= 0:
            start = max(0, position - 150)
            end = min(len(text), position + 350)

            print("\n--- ESTRATTO ---")
            print(text[start:end])


if __name__ == "__main__":
    main()
