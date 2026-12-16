# Recupera i dettagli di una pratica PEC e costruisce la cronologia degli eventi associati.
import argparse
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from app.search_exact import get_connection


ROME = ZoneInfo("Europe/Rome")


def local_datetime(value):
    if value is None:
        return None

    if isinstance(value, str):
        value = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    if value.tzinfo is None:
        raise ValueError(
            "Timestamp senza timezone"
        )

    return value.astimezone(ROME).isoformat()


def load_case(case_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    id, case_key, title,
                    case_type, case_status, description
                FROM cases
                WHERE id = %s
            """, (case_id,))

            row = cur.fetchone()

            if not row:
                raise ValueError(
                    f"Pratica non trovata: {case_id}"
                )

            case = {
                "case_id": row[0],
                "case_key": row[1],
                "title": row[2],
                "case_type": row[3],
                "case_status": row[4],
                "description": row[5],
            }

            cur.execute("""
                SELECT
                    cd.document_id,
                    cd.membership_status,
                    cd.membership_reason,
                    cd.evidence_json,
                    p.subject,
                    p.received_at_utc,
                    p.unique_message_id,
                    prm.receipt_type,
                    prm.original_message_id,
                    prm.event_date,
                    prm.original_sender,
                    prm.original_recipients
                FROM case_documents cd
                JOIN documents d
                  ON d.id = cd.document_id
                JOIN pec_messages p
                  ON p.id = d.pec_id
                LEFT JOIN pec_receipt_metadata prm
                  ON prm.document_id = cd.document_id
                WHERE cd.case_id = %s
                ORDER BY cd.document_id
            """, (case_id,))

            rows = cur.fetchall()

            # Recupera i collegamenti verificati
            # tra i documenti della pratica.
            cur.execute("""
                SELECT
                    source_document_id,
                    target_document_id,
                    relation_type,
                    original_message_id
                FROM pec_document_links
                WHERE validation_status = 'verified'
                  AND source_document_id IN (
                      SELECT document_id
                      FROM case_documents
                      WHERE case_id = %s
                  )
                  AND target_document_id IN (
                      SELECT document_id
                      FROM case_documents
                      WHERE case_id = %s
                  )
            """, (case_id, case_id))

            links = cur.fetchall()

    verified_pairs = {
        (source, target, original_id)
        for source, target, relation, original_id in links
        if relation == "SAME_ORIGINAL_MESSAGE"
    }

    events = []

    for row in rows:
        (
            document_id,
            membership_status,
            membership_reason,
            evidence,
            subject,
            received_at,
            pec_id,
            receipt_type,
            original_message_id,
            receipt_date,
            original_sender,
            original_recipients,
        ) = row

        event_type = receipt_type or "communication"
        event_date = receipt_date or received_at

        event = {
            "document_id": document_id,
            "event_type": event_type,
            "event_date": local_datetime(event_date),
            "subject": subject,
            "pec_id": pec_id,
            "membership_status": membership_status,
            "membership_reason": membership_reason,
            "original_message_id": original_message_id,
            "original_sender": original_sender,
            "original_recipients": original_recipients or [],
            "evidence": evidence,
        }

        events.append(event)

    # Controllo di coerenza delle ricevute.
    receipts = [
        event for event in events
        if event["event_type"] in (
            "acceptance_receipt",
            "delivery_receipt",
        )
        and event["membership_status"] == "verified"
    ]

    for acceptance in receipts:
        if acceptance["event_type"] != "acceptance_receipt":
            continue

        matching_delivery = any(
            delivery["event_type"] == "delivery_receipt"
            and (
                acceptance["document_id"],
                delivery["document_id"],
                acceptance["original_message_id"],
            ) in verified_pairs
            for delivery in receipts
        )

        if not matching_delivery:
            raise ValueError(
                "Ricevuta di accettazione senza "
                "collegamento verificato alla consegna"
            )

    events.sort(
        key=lambda item: (
            item["event_date"] or "",
            item["document_id"],
        )
    )

    case["events"] = events
    case["verified_document_links"] = [
        {
            "source_document_id": source,
            "target_document_id": target,
            "original_message_id": original_id,
        }
        for source, target, original_id in sorted(
            verified_pairs
        )
    ]

    return case


def main():
    parser = argparse.ArgumentParser(
        description="Interrogazione pratica PEC"
    )

    parser.add_argument(
        "--case-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    case = load_case(args.case_id)

    print(json.dumps(
        case,
        indent=2,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
