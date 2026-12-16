# Script per interrogare il Knowledge Graph basato su documenti PEC.
import argparse
import hashlib
import json

from app.search_exact import get_connection
from app.extract_entities import load_document


def query_document_graph(document_id):
    document = load_document(document_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    g.id,
                    g.relation_type,
                    g.validation_status,
                    g.extraction_id,
                    g.revision_id,
                    g.evidence_json,
                    m.id,
                    m.entity_type,
                    m.extracted_name,
                    m.extraction_id,
                    m.revision_id,
                    e.source_sha256
                FROM document_graph_edges g
                JOIN entity_mentions m
                  ON m.id = g.mention_id
                JOIN document_extractions e
                  ON e.id = g.extraction_id
                JOIN extraction_revisions r
                  ON r.id = g.revision_id
                 AND r.extraction_id = e.id
                WHERE g.document_id = %s
                  AND e.document_id = g.document_id
                  AND g.validation_status = 'verified'
                ORDER BY g.relation_type, g.id
                """,
                (document_id,),
            )
            document_edges = cur.fetchall()

            cur.execute(
                """
                SELECT
                    g.id,
                    g.relation_type,
                    g.validation_status,
                    a.extracted_name,
                    b.extracted_name,
                    g.evidence_json,
                    g.revision_id
                FROM graph_edges g
                JOIN entity_mentions a
                  ON a.id = g.source_mention_id
                JOIN entity_mentions b
                  ON b.id = g.target_mention_id
                JOIN document_extractions e
                  ON e.id = g.extraction_id
                WHERE e.document_id = %s
                ORDER BY g.id
                """,
                (document_id,),
            )
            mention_edges = cur.fetchall()

    current_hash = hashlib.sha256(
        document["text"].encode("utf-8")
    ).hexdigest()

    results = []
    errors = []

    for row in document_edges:
        (
            edge_id, relation, status,
            extraction_id, revision_id,
            evidence, mention_id, entity_type,
            name, mention_extraction_id,
            mention_revision_id, source_hash
        ) = row

        problems = []

        if (
            extraction_id != mention_extraction_id
            or revision_id != mention_revision_id
        ):
            problems.append("Provenienza incoerente")

        if current_hash != source_hash.strip():
            problems.append("Hash documento differente")

        if not isinstance(evidence, list) or not evidence:
            problems.append("Evidenza mancante")
        else:
            for item in evidence:
                if item.get("document_id") != document_id:
                    problems.append("Document ID evidenza errato")

                if item.get("relation_type") != relation:
                    problems.append("Tipo relazione incoerente")

                matched_value = item.get("matched_value")

                if (
                    not isinstance(matched_value, str)
                    or matched_value.casefold()
                    not in document["text"].casefold()
                ):
                    problems.append(
                        "Valore evidenza non trovato"
                    )

        if problems:
            errors.append({
                "edge_id": edge_id,
                "problems": problems,
            })

        results.append({
            "edge_id": edge_id,
            "relation_type": relation,
            "status": status,
            "mention_id": mention_id,
            "entity_type": entity_type,
            "name": name,
            "revision_id": revision_id,
            "evidence": evidence,
            "valid": not problems,
        })

    return results, mention_edges, errors


def main():
    parser = argparse.ArgumentParser(
        description="Interrogazione Knowledge Graph PEC"
    )

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    edges, mention_edges, errors = (
        query_document_graph(args.document_id)
    )

    print("\n=== KNOWLEDGE GRAPH ===")
    print("Documento:", args.document_id)

    print("\n=== RELAZIONI DOCUMENTALI ===")

    for edge in edges:
        print("\n" + "-" * 60)
        print("Arco:", edge["edge_id"])
        print("Relazione:", edge["relation_type"])
        print("Entità:", edge["name"])
        print("Tipo:", edge["entity_type"])
        print("Revisione:", edge["revision_id"])
        print("Stato:", edge["status"])
        print(
            "Provenienza:",
            "OK" if edge["valid"] else "ERRORE"
        )

        for evidence in edge["evidence"]:
            print("Evidenza:", evidence)

    print("\n=== RELAZIONI TRA MENZIONI ===")

    for row in mention_edges:
        (
            edge_id, relation, status,
            source, target, evidence, revision_id
        ) = row

        print(
            f"{source} --[{relation}]--> {target}"
            f" | stato={status}"
            f" | revisione={revision_id}"
        )

    print("\n=== RIEPILOGO ===")
    print("Relazioni documentali:", len(edges))
    print("Relazioni fra menzioni:", len(mention_edges))
    print("Errori provenienza:", len(errors))

    if errors:
        print(json.dumps(
            errors,
            indent=2,
            ensure_ascii=False,
        ))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
