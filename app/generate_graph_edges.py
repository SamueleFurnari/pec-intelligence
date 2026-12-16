# Script per generare archi nel grafo della conoscenza basati su menzioni di entità in documenti PEC.
import argparse

from psycopg.types.json import Jsonb

from app.search_exact import get_connection


RELATION = "CO_REFERENCED_IN_SUBJECT"

PROTOCOL = "U240100002489"
USER_CODE = "0011986406"


def generate_edges(extraction_id):
    with get_connection() as conn:
        with conn.cursor() as cur:

            # Recupera l'ultima revisione.
            cur.execute("""
                SELECT r.id, e.document_id
                FROM extraction_revisions r
                JOIN document_extractions e
                    ON e.id = r.extraction_id
                WHERE r.extraction_id = %s
                ORDER BY r.revision_number DESC
                LIMIT 1
            """, (extraction_id,))

            revision = cur.fetchone()

            if not revision:
                raise ValueError(
                    "Revisione non trovata"
                )

            revision_id, document_id = revision

            # Recupera l'oggetto PEC originale.
            cur.execute("""
                SELECT p.subject
                FROM documents d
                JOIN pec_messages p
                    ON p.id = d.pec_id
                WHERE d.id = %s
            """, (document_id,))

            row = cur.fetchone()

            if not row:
                raise ValueError(
                    "Documento sorgente non trovato"
                )

            subject = row[0] or ""

            # La relazione è ammessa solo se
            # entrambi i codici compaiono
            # letteralmente nell'oggetto.
            if (
                PROTOCOL not in subject
                or USER_CODE not in subject
            ):
                raise ValueError(
                    "Identificativi non presenti "
                    "nell'oggetto PEC"
                )

            # Recupera le menzioni della revisione.
            cur.execute("""
                SELECT id, entity_type, extracted_name
                FROM entity_mentions
                WHERE extraction_id = %s
                  AND revision_id = %s
                  AND resolution_status = 'unresolved'
                  AND canonical_entity_id IS NULL
            """, (extraction_id, revision_id))

            mentions = cur.fetchall()

            protocols = [
                m for m in mentions
                if m[1] == "protocol"
                and m[2] == PROTOCOL
            ]

            codes = [
                m for m in mentions
                if m[2] == USER_CODE
            ]

            if len(protocols) != 1 or len(codes) != 1:
                raise ValueError(
                    "Menzioni assenti o ambigue"
                )

            protocol_id = protocols[0][0]
            code_id = codes[0][0]

            # Ordine stabile per questa relazione
            # di co-occorrenza, semanticamente
            # simmetrica.
            source_id = min(protocol_id, code_id)
            target_id = max(protocol_id, code_id)

            evidence = [{
                "document_id": document_id,
                "source_field": "subject",
                "quote": subject,
                "matched_identifiers": [
                    PROTOCOL,
                    USER_CODE,
                ],
            }]

            cur.execute("""
                INSERT INTO graph_edges (
                    source_mention_id,
                    target_mention_id,
                    relation_type,
                    extraction_id,
                    revision_id,
                    evidence_json,
                    confidence,
                    validation_status
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, NULL, 'proposed'
                )
                ON CONFLICT (
                    source_mention_id,
                    target_mention_id,
                    relation_type,
                    extraction_id,
                    revision_id
                )
                DO NOTHING
                RETURNING id
            """, (
                source_id,
                target_id,
                RELATION,
                extraction_id,
                revision_id,
                Jsonb(evidence),
            ))

            inserted = cur.fetchone()

        conn.commit()

    print("\n=== KNOWLEDGE GRAPH ===")
    print("Documento:", document_id)
    print("Revisione:", revision_id)
    print("Relazione:", RELATION)
    print("Menzioni:", source_id, target_id)
    print(
        "Risultato:",
        "Nuova relazione creata"
        if inserted
        else "Relazione già presente"
    )
    print("Stato: proposed")
    print("Fusioni automatiche: 0")
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    generate_edges(args.extraction_id)


if __name__ == "__main__":
    main()
