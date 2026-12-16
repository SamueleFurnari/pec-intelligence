# 
import argparse

from psycopg.types.json import Jsonb

from app.search_exact import get_connection


def create_case(acceptance_id, delivery_id, candidate_id):
    with get_connection() as conn:
        with conn.cursor() as cur:

            # Verifica il collegamento delle ricevute.
            cur.execute("""
                SELECT
                    l.id,
                    l.original_message_id,
                    l.evidence_json
                FROM pec_document_links l
                JOIN pec_receipt_metadata a
                  ON a.document_id = l.source_document_id
                JOIN pec_receipt_metadata b
                  ON b.document_id = l.target_document_id
                WHERE l.source_document_id = %s
                  AND l.target_document_id = %s
                  AND l.relation_type = 'SAME_ORIGINAL_MESSAGE'
                  AND l.validation_status = 'verified'
                  AND a.receipt_type = 'acceptance_receipt'
                  AND b.receipt_type = 'delivery_receipt'
                  AND a.original_message_id = b.original_message_id
                  AND a.original_message_id = l.original_message_id
            """, (acceptance_id, delivery_id))

            link = cur.fetchone()

            if not link:
                raise ValueError(
                    "Collegamento ricevute non verificato"
                )

            link_id, original_message_id, link_evidence = link

            case_key = f"pec-message:{original_message_id}"

            # Verifica che il candidato esista,
            # ma non lo considera confermato.
            cur.execute("""
                SELECT d.id, p.subject, p.received_at_utc
                FROM documents d
                JOIN pec_messages p ON p.id = d.pec_id
                WHERE d.id = %s
                  AND d.document_type = 'message'
            """, (candidate_id,))

            candidate = cur.fetchone()

            if not candidate:
                raise ValueError(
                    "Documento candidato non trovato"
                )

            candidate_doc_id, subject, received_at = candidate

            cur.execute("""
                INSERT INTO cases (
                    case_key,
                    title,
                    case_type,
                    case_status,
                    description
                )
                VALUES (%s, %s, %s, 'unknown', %s)
                ON CONFLICT (case_key)
                DO NOTHING
                RETURNING id
            """, (
                case_key,
                "Richiesta copia conforme bollettino TARI 2023",
                "tari",
                (
                    "Gruppo documentale relativo alla "
                    "richiesta del bollettino TARI. "
                    "Stato amministrativo da determinare."
                ),
            ))

            inserted_case = cur.fetchone()

            if inserted_case:
                case_id = inserted_case[0]
                print("Nuova pratica creata")
            else:
                cur.execute(
                    "SELECT id FROM cases WHERE case_key = %s",
                    (case_key,),
                )
                case_id = cur.fetchone()[0]
                print("Pratica già presente")

            documents = [
                (
                    acceptance_id,
                    "verified",
                    "Ricevuta di accettazione del messaggio originale",
                    {
                        "link_id": link_id,
                        "original_message_id": original_message_id,
                        "technical_evidence": link_evidence,
                    },
                ),
                (
                    delivery_id,
                    "verified",
                    "Ricevuta di consegna dello stesso messaggio originale",
                    {
                        "link_id": link_id,
                        "original_message_id": original_message_id,
                        "technical_evidence": link_evidence,
                    },
                ),
                (
                    candidate_doc_id,
                    "candidate",
                    (
                        "Comunicazione successiva sul tema TARI. "
                        "Collegamento diretto non dimostrato."
                    ),
                    {
                        "subject": subject,
                        "received_at": (
                            received_at.isoformat()
                            if received_at else None
                        ),
                        "note": (
                            "Il documento fa riferimento "
                            "a una richiesta dell'08/01/2024."
                        ),
                    },
                ),
            ]

            created = 0

            for doc_id, status, reason, evidence in documents:
                cur.execute("""
                    INSERT INTO case_documents (
                        case_id,
                        document_id,
                        membership_status,
                        membership_reason,
                        evidence_json
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (case_id, document_id)
                    DO NOTHING
                    RETURNING id
                """, (
                    case_id,
                    doc_id,
                    status,
                    reason,
                    Jsonb(evidence),
                ))

                if cur.fetchone():
                    created += 1

        conn.commit()

    print("\n=== PRATICA ===")
    print("Case ID:", case_id)
    print("Case Key:", case_key)
    print("Nuovi documenti associati:", created)
    print("Documenti verified: 2")
    print("Documenti candidate: 1")
    print("Stato pratica: unknown")
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--acceptance-id", type=int, required=True)
    parser.add_argument("--delivery-id", type=int, required=True)
    parser.add_argument("--candidate-id", type=int, required=True)

    args = parser.parse_args()

    create_case(
        args.acceptance_id,
        args.delivery_id,
        args.candidate_id,
    )


if __name__ == "__main__":
    main()
