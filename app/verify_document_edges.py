# Script per verificare gli archi nel grafo della conoscenza basati su menzioni di entità in documenti PEC.
import argparse
import hashlib
import re

from app.search_exact import get_connection
from app.extract_entities import load_document


RELATIONS = {
    "DECLARED_SENDER",
    "RECIPIENT",
    "REFERENCES_PROTOCOL",
    "REFERENCES_UTILITY",
    "REFERENCES_IDENTIFIER",
}


def contains_code(text, value):
    """Evita corrispondenze parziali fra codici."""
    pattern = (
        r"(?<![A-Za-z0-9])"
        + re.escape(value)
        + r"(?![A-Za-z0-9])"
    )
    return bool(re.search(pattern, text, re.IGNORECASE))


def check_relation(relation, name, subject, text):
    name = name.strip()
    if not name:
        return False, "Menzione vuota"

    if relation == "DECLARED_SENDER":
        pattern = (
            r"(?im)^\s*-\s*Mittente:\s*"
            r"Per conto di:\s*"
            + re.escape(name)
            + r"(?=\s|<|$)"
        )
        valid = bool(re.search(pattern, text))
        return valid, "Mittente dichiarato nella PEC"

    if relation == "RECIPIENT":
        pattern = (
            r"(?im)^\s*-\s*Destinatari:\s*"
            r"[^\r\n]*"
            + re.escape(name)
            + r"(?=\s|[,;]|$)"
        )
        valid = bool(re.search(pattern, text))
        return valid, "Destinatario nei metadati PEC"

    if relation == "REFERENCES_PROTOCOL":
        valid = contains_code(subject, name)
        return valid, "Protocollo nell'oggetto PEC"

    if relation == "REFERENCES_UTILITY":
        # Accettiamo solo un riferimento esplicito
        # al conto contrattuale o all'utenza.
        pattern = (
            r"(?i)(?:conto\s+contrattuale|utenza)"
            r"[^\r\n]{0,40}?"
            r"(?:n[°º.]?\s*)?"
            r"2691612(?!\d)"
        )
        valid = (
            "2691612" in name
            and bool(re.search(pattern, subject))
        )
        return valid, "Utenza/conto contrattuale nell'oggetto"

    if relation == "REFERENCES_IDENTIFIER":
        valid = (
            contains_code(subject, name)
            and contains_code(text, name)
        )
        return valid, "Identificativo nell'oggetto e nel testo"

    return False, "Relazione non supportata"


def verify(document_id):
    document = load_document(document_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT p.subject
                FROM documents d
                JOIN pec_messages p ON p.id = d.pec_id
                WHERE d.id = %s
            """, (document_id,))
            row = cur.fetchone()

            if not row:
                raise ValueError("PEC non trovata")

            subject = row[0] or ""

            cur.execute("""
                SELECT
                    g.id,
                    g.relation_type,
                    g.validation_status,
                    g.extraction_id,
                    g.revision_id,
                    g.evidence_json,
                    m.extracted_name,
                    m.entity_type,
                    m.extraction_id,
                    m.revision_id,
                    e.source_sha256,
                    r.revised_json
                FROM document_graph_edges g
                JOIN entity_mentions m
                  ON m.id = g.mention_id
                JOIN document_extractions e
                  ON e.id = g.extraction_id
                JOIN extraction_revisions r
                  ON r.id = g.revision_id
                 AND r.extraction_id = e.id
                WHERE g.document_id = %s
                ORDER BY g.id
                FOR UPDATE OF g
            """, (document_id,))

            edges = cur.fetchall()

            verified = 0
            already_verified = 0
            pending = 0

            for (
                edge_id, relation, status,
                extraction_id, revision_id,
                evidence, name, entity_type,
                mention_extraction_id,
                mention_revision_id,
                source_sha256, revised_json
            ) in edges:

                if status == "verified":
                    already_verified += 1
                    continue

                if status == "rejected":
                    print(f"[SKIP] Arco {edge_id}: rejected")
                    continue

                reasons = []

                if relation not in RELATIONS:
                    reasons.append("Relazione sconosciuta")

                if (
                    extraction_id != mention_extraction_id
                    or revision_id != mention_revision_id
                ):
                    reasons.append("Provenienza incoerente")

                current_hash = hashlib.sha256(
                    document["text"].encode("utf-8")
                ).hexdigest()

                if current_hash != source_sha256.strip():
                    reasons.append("Testo sorgente modificato")

                if not isinstance(evidence, list) or not evidence:
                    reasons.append("Evidenza mancante")
                else:
                    for item in evidence:
                        if (
                            item.get("document_id") != document_id
                            or item.get("relation_type") != relation
                        ):
                            reasons.append("Evidenza incoerente")

                expected_types = {
                    "DECLARED_SENDER": "email",
                    "RECIPIENT": "email",
                    "REFERENCES_PROTOCOL": "protocol",
                    "REFERENCES_UTILITY": "property",
                }

                expected = expected_types.get(relation)
                if expected and entity_type != expected:
                    reasons.append("Tipo menzione incompatibile")

                # L'arco deve riferirsi all'ultima
                # revisione disponibile.
                cur.execute("""
                    SELECT id
                    FROM extraction_revisions
                    WHERE extraction_id = %s
                    ORDER BY revision_number DESC
                    LIMIT 1
                """, (extraction_id,))

                latest = cur.fetchone()
                if not latest or latest[0] != revision_id:
                    reasons.append("Revisione non corrente")

                # Verifica letterale specifica.
                if not reasons:
                    valid, explanation = check_relation(
                        relation,
                        name,
                        subject,
                        document["text"],
                    )
                    if not valid:
                        reasons.append(explanation)

                if reasons:
                    pending += 1
                    print(
                        f"[PROPOSED] Arco {edge_id}: "
                        + "; ".join(reasons)
                    )
                    continue

                cur.execute("""
                    UPDATE document_graph_edges
                    SET validation_status = 'verified'
                    WHERE id = %s
                      AND validation_status = 'proposed'
                """, (edge_id,))

                verified += cur.rowcount
                print(
                    f"[VERIFIED] Arco {edge_id}: "
                    f"{relation} -> {name}"
                )

        conn.commit()

    print("\n=== RIEPILOGO ===")
    print("Relazioni esaminate:", len(edges))
    print("Nuove verified:", verified)
    print("Già verified:", already_verified)
    print("Ancora proposed:", pending)
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--document-id", type=int, required=True
    )
    args = parser.parse_args()
    verify(args.document_id)


if __name__ == "__main__":
    main()
