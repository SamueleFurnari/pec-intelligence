# Script per generare archi nel grafo della conoscenza basati su menzioni di entità in documenti PEC.
import argparse
import re

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import load_document


def generate(document_id):
    document = load_document(document_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.id, r.extraction_id
                FROM extraction_revisions r
                JOIN document_extractions e
                  ON e.id = r.extraction_id
                WHERE e.document_id = %s
                ORDER BY r.revision_number DESC
                LIMIT 1
            """, (document_id,))

            revision = cur.fetchone()

            if not revision:
                raise ValueError("Revisione non trovata")

            revision_id, extraction_id = revision

            cur.execute("""
                SELECT id, entity_type, extracted_name
                FROM entity_mentions
                WHERE extraction_id = %s
                  AND revision_id = %s
            """, (extraction_id, revision_id))

            mentions = cur.fetchall()

            # Recuperiamo i campi della PEC.
            cur.execute("""
                SELECT p.subject, p.unique_message_id
                FROM documents d
                JOIN pec_messages p ON p.id = d.pec_id
                WHERE d.id = %s
            """, (document_id,))

            subject, pec_id = cur.fetchone()

            # Regole conservative per il documento 7.
            rules = {
                "tari@pec.amaroma.it": "DECLARED_SENDER",
                "samuele.furnari@pec.it": "RECIPIENT",
                "U240100002489": "REFERENCES_PROTOCOL",
                "2691612": "REFERENCES_UTILITY",
                "0011986406": "REFERENCES_IDENTIFIER",
            }

            text = document["text"]

            created = 0
            existing = 0

            for mention_id, entity_type, name in mentions:
                relation = None
                matched_value = None

                for value, relation_type in rules.items():
                    if (
                        value.casefold() in name.casefold()
                        or (
                            value == "2691612"
                            and value in name
                        )
                    ):
                        relation = relation_type
                        matched_value = value
                        break

                if relation is None:
                    continue

                # Verifica letterale nel documento.
                if matched_value.casefold() not in text.casefold():
                    continue

                # Per i recapiti, controlliamo il ruolo
                # nei metadati testuali della PEC.
                if relation == "RECIPIENT":
                    expected = (
                        f"Destinatari: {matched_value}"
                    )
                    if expected.casefold() not in text.casefold():
                        continue

                if relation == "DECLARED_SENDER":
                    # Il mittente originale compare
                    # nella busta PEC come "Per conto di".
                    expected = (
                        f"Per conto di: {matched_value}"
                    )
                    if expected.casefold() not in text.casefold():
                        continue

                evidence = [{
                    "document_id": document_id,
                    "source_field": (
                        "normalized_text"
                    ),
                    "matched_value": matched_value,
                    "relation_type": relation,
                }]

                cur.execute("""
                    INSERT INTO document_graph_edges (
                        document_id,
                        mention_id,
                        relation_type,
                        extraction_id,
                        revision_id,
                        evidence_json,
                        validation_status
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, 'proposed'
                    )
                    ON CONFLICT (
                        document_id,
                        mention_id,
                        relation_type,
                        revision_id
                    )
                    DO NOTHING
                    RETURNING id
                """, (
                    document_id,
                    mention_id,
                    relation,
                    extraction_id,
                    revision_id,
                    Jsonb(evidence),
                ))

                if cur.fetchone():
                    created += 1
                else:
                    existing += 1

        conn.commit()

    print("\n=== RELAZIONI DOCUMENTALI ===")
    print("Documento:", document_id)
    print("Revisione:", revision_id)
    print("Nuove relazioni:", created)
    print("Già presenti:", existing)
    print("Fusioni automatiche: 0")
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    generate(args.document_id)


if __name__ == "__main__":
    main()
