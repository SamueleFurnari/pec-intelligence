
import argparse
import re

from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    normalize_whitespace,
)
from app.extraction_schema import DocumentExtraction


def main():
    parser = argparse.ArgumentParser(
        description="Diagnostica evidenze estrazione PEC"
    )

    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT document_id, extraction_json
                FROM document_extractions
                WHERE id = %s
                """,
                (args.extraction_id,),
            )
            row = cur.fetchone()

    if not row:
        raise ValueError("Estrazione non trovata")

    document_id, data = row

    document = load_document(document_id)
    extraction = DocumentExtraction.model_validate(data)

    source = normalize_whitespace(document["text"])

    print("=== DIAGNOSTICA EVIDENZE ===")
    print("Estrazione:", args.extraction_id)
    print("Documento:", document_id)

    valid_count = 0
    invalid_count = 0

    items = (
        [("entity", x) for x in extraction.entities]
        + [("event", x) for x in extraction.events]
    )

    for kind, item in items:
        name = (
            item.name
            if kind == "entity"
            else item.description
        )

        for evidence in item.evidence:
            quote = normalize_whitespace(
                evidence.quote
            )

            valid = (
                evidence.document_id == document_id
                and bool(quote)
                and quote in source
            )

            if valid:
                valid_count += 1
                continue

            invalid_count += 1

            print("\n--- EVIDENZA NON VALIDA ---")
            print("Tipo:", kind)
            print("Elemento:", name)
            print("Document ID:", evidence.document_id)
            print("Citazione:", repr(evidence.quote))

    print("\n=== RIEPILOGO ===")
    print("Evidenze valide:", valid_count)
    print("Evidenze non valide:", invalid_count)


if __name__ == "__main__":
    main()
