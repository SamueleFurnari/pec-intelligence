# Script per importare le menzioni di entità da una revisione di estrazione documentale.
import argparse
import hashlib

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    validate_evidence,
)
from app.extraction_schema import DocumentExtraction


def import_mentions(extraction_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Recuperiamo l'estrazione sorgente.
            cur.execute(
                """
                SELECT document_id,
                       source_sha256,
                       validation_status
                FROM document_extractions
                WHERE id = %s
                """,
                (extraction_id,),
            )

            source = cur.fetchone()

            if not source:
                raise ValueError(
                    "Estrazione non trovata"
                )

            document_id, source_hash, status = source

            if status != "verified":
                raise ValueError(
                    "Estrazione non verificata"
                )

            # Recuperiamo l'ultima revisione.
            cur.execute(
                """
                SELECT id, revision_number, revised_json
                FROM extraction_revisions
                WHERE extraction_id = %s
                ORDER BY revision_number DESC
                LIMIT 1
                """,
                (extraction_id,),
            )

            revision = cur.fetchone()

            if not revision:
                raise ValueError(
                    "Nessuna revisione disponibile"
                )

            revision_id, revision_number, data = revision

            document = load_document(document_id)

            # Verifica che il testo sorgente
            # sia ancora quello dell'estrazione.
            current_hash = hashlib.sha256(
                document["text"].encode("utf-8")
            ).hexdigest()

            if current_hash != source_hash.strip():
                raise ValueError(
                    "Il documento sorgente è cambiato: "
                    "rieseguire la pipeline di estrazione"
                )

            extraction = DocumentExtraction.model_validate(
                data
            )

            errors = validate_evidence(
                extraction,
                document,
            )

            if errors:
                raise ValueError(
                    "Revisione con evidenze non valide: "
                    + "; ".join(errors)
                )

            # Importazione atomica e idempotente.
            # Il vincolo UNIQUE protegge la coppia
            # extraction_id, revision_id, entity_index.
            imported = 0
            existing = 0

            for index, entity in enumerate(
                extraction.entities
            ):
                cur.execute(
                    """
                    INSERT INTO entity_mentions (
                        extraction_id,
                        revision_id,
                        entity_index,
                        entity_type,
                        extracted_name,
                        normalized_name,
                        identifiers,
                        evidence_json,
                        resolution_status
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        'unresolved'
                    )
                    ON CONFLICT (
                        extraction_id,
                        revision_id,
                        entity_index
                    )
                    DO NOTHING
                    RETURNING id
                    """,
                    (
                        extraction_id,
                        revision_id,
                        index,
                        entity.type.value,
                        entity.name,
                        entity.normalized_name,
                        Jsonb(entity.identifiers),
                        Jsonb([
                            evidence.model_dump(
                                mode="json"
                            )
                            for evidence in entity.evidence
                        ]),
                    ),
                )

                row = cur.fetchone()

                if row:
                    imported += 1
                else:
                    existing += 1

        conn.commit()

    print("\n=== IMPORTAZIONE MENZIONI ===")
    print("Estrazione:", extraction_id)
    print("Documento:", document_id)
    print("Revisione:", revision_number)
    print("Revision ID:", revision_id)
    print("Entità nella revisione:", len(extraction.entities))
    print("Nuove menzioni:", imported)
    print("Menzioni già presenti:", existing)
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser(
        description="Importazione menzioni PEC"
    )

    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    import_mentions(args.extraction_id)


if __name__ == "__main__":
    main()
