
import argparse
import copy
import hashlib
import json

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    validate_evidence,
)
from app.extraction_schema import DocumentExtraction


TARGET_DOCUMENT_ID = 7

OLD_DATE = "2024-01-08T00:00:00+01:00"
NEW_DATE = "2024-01-22T17:02:03Z"


def revise(extraction_id):
    document = load_document(TARGET_DOCUMENT_ID)

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Serializza le revisioni concorrenti
            # della stessa estrazione.
            cur.execute(
                """
                SELECT document_id, extraction_json
                FROM document_extractions
                WHERE id = %s
                FOR UPDATE
                """,
                (extraction_id,),
            )
            row = cur.fetchone()

            if not row:
                raise ValueError("Estrazione non trovata")

            document_id, original = row

            if document_id != TARGET_DOCUMENT_ID:
                raise ValueError(
                    "Documento diverso da quello atteso"
                )

            # Se esiste già una revisione,
            # la usiamo come base.
            cur.execute(
                """
                SELECT revision_number, revised_json
                FROM extraction_revisions
                WHERE extraction_id = %s
                ORDER BY revision_number DESC
                LIMIT 1
                """,
                (extraction_id,),
            )
            previous = cur.fetchone()

            if previous:
                last_number, base = previous
            else:
                last_number, base = 0, original

            revised = copy.deepcopy(base)

            matches = []

            for index, event in enumerate(
                revised.get("events", [])
            ):
                if (
                    event.get("type") == "request"
                    and event.get("status") == "requested"
                    and event.get("event_date") == OLD_DATE
                ):
                    matches.append(index)

            if len(matches) != 1:
                raise ValueError(
                    "Atteso un solo evento da correggere, "
                    f"trovati: {len(matches)}"
                )

            index = matches[0]
            event = revised["events"][index]

            changes = []

            updates = {
                "type": "response",
                "status": "reported",
                "event_date": NEW_DATE,
                "date_precision": "datetime",
            }

            for field, new_value in updates.items():
                old_value = event.get(field)

                if old_value != new_value:
                    changes.append({
                        "event_index": index,
                        "field": field,
                        "old": old_value,
                        "new": new_value,
                    })
                    event[field] = new_value

            # Validazione dello schema e
            # delle citazioni testuali.
            validated = DocumentExtraction.model_validate(
                revised
            )

            errors = validate_evidence(
                validated,
                document,
            )

            if errors:
                raise ValueError(
                    "Validazione fallita: "
                    + "; ".join(errors)
                )

            revision_number = last_number + 1

            cur.execute(
                """
                INSERT INTO extraction_revisions (
                    extraction_id,
                    revision_number,
                    revised_json,
                    changes_json,
                    review_reason,
                    reviewer
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    extraction_id,
                    revision_number,
                    Jsonb(
                        validated.model_dump(mode="json")
                    ),
                    Jsonb(changes),
                    (
                        "Correzione classificazione e data "
                        "della risposta TARI: la data "
                        "08/01/2024 riguarda una richiesta "
                        "precedente, non la risposta PEC."
                    ),
                    "manual",
                ),
            )

            revision_id = cur.fetchone()[0]

        conn.commit()

    print("=== REVISIONE COMPLETATA ===")
    print("Revisione ID:", revision_id)
    print("Estrazione:", extraction_id)
    print("Versione:", revision_number)
    print("Evento corretto:", index)
    print("Campi modificati:", len(changes))
    print("Validazione evidenze: OK")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    revise(args.extraction_id)


if __name__ == "__main__":
    main()
