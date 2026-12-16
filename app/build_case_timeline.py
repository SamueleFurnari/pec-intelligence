# Costruisce la cronologia degli eventi per una pratica PEC
import argparse
import json
from datetime import timezone
from zoneinfo import ZoneInfo

from app.search_exact import get_connection


ROME = ZoneInfo("Europe/Rome")


def local_date(value):
    if value is None:
        return None

    return value.astimezone(ROME).isoformat()


def build_timeline(acceptance_id, delivery_id, response_id):
    with get_connection() as conn:
        with conn.cursor() as cur:

            # Collegamento tecnico verificato.
            cur.execute("""
                SELECT
                    l.original_message_id,
                    a.event_date,
                    b.event_date,
                    a.original_sender,
                    a.original_recipients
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
                    "Collegamento fra ricevute non verificato"
                )

            (
                original_message_id,
                acceptance_date,
                delivery_date,
                sender,
                recipients,
            ) = link

            # Comunicazione successiva:
            # non assumiamo che sia una risposta
            # diretta al messaggio originale.
            cur.execute("""
                SELECT
                    p.received_at_utc,
                    p.subject,
                    p.unique_message_id
                FROM documents d
                JOIN pec_messages p
                  ON p.id = d.pec_id
                WHERE d.id = %s
                  AND d.document_type = 'message'
            """, (response_id,))

            response = cur.fetchone()

            if not response:
                raise ValueError(
                    "Documento successivo non trovato"
                )

            response_date, response_subject, response_pec_id = response

    events = [
        {
            "document_id": acceptance_id,
            "event_type": "acceptance_receipt",
            "event_date": local_date(acceptance_date),
            "description": (
                "Accettazione del messaggio PEC "
                "da parte del sistema"
            ),
            "link_status": "verified",
            "original_message_id": original_message_id,
        },
        {
            "document_id": delivery_id,
            "event_type": "delivery_receipt",
            "event_date": local_date(delivery_date),
            "description": (
                "Consegna del messaggio PEC "
                "alla casella destinataria"
            ),
            "link_status": "verified",
            "original_message_id": original_message_id,
        },
        {
            "document_id": response_id,
            "event_type": "communication",
            "event_date": local_date(response_date),
            "description": response_subject,
            "link_status": "candidate",
            "pec_id": response_pec_id,
            "reason": (
                "Comunicazione successiva sul tema TARI. "
                "Non è ancora dimostrato un riferimento "
                "diretto al messaggio del 05/01/2024."
            ),
        },
    ]

    events.sort(
        key=lambda item: item["event_date"] or ""
    )

    return {
        "original_message_id": original_message_id,
        "original_sender": sender,
        "original_recipients": recipients,
        "events": events,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Cronologia pratica PEC"
    )

    parser.add_argument(
        "--acceptance-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--delivery-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--response-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    timeline = build_timeline(
        args.acceptance_id,
        args.delivery_id,
        args.response_id,
    )

    print(json.dumps(
        timeline,
        indent=2,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
