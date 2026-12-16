# Script per collegare le ricevute PEC di accettazione e consegna basate sullo stesso messaggio originale
import argparse
import hashlib

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import load_document
from app.pec_receipt_parser import parse_receipt


PARSER_VERSION = "pec-receipt-parser-v1"


def prepare(document_id):
    document = load_document(document_id)
    receipt = parse_receipt(document)

    if not receipt["original_message_id"]:
        raise ValueError(
            f"Documento {document_id}: "
            "identificativo originale mancante"
        )

    receipt["source_sha256"] = hashlib.sha256(
        document["text"].encode("utf-8")
    ).hexdigest()

    return receipt


def normalize_email(value):
    return value.strip().casefold()


def link_receipts(acceptance_id, delivery_id):
    if acceptance_id == delivery_id:
        raise ValueError("Documenti identici")

    acceptance = prepare(acceptance_id)
    delivery = prepare(delivery_id)

    if acceptance["receipt_type"] != "acceptance_receipt":
        raise ValueError("Prima PEC non è accettazione")

    if delivery["receipt_type"] != "delivery_receipt":
        raise ValueError("Seconda PEC non è consegna")

    if (
        acceptance["original_message_id"]
        != delivery["original_message_id"]
    ):
        raise ValueError(
            "Identificativi originali differenti"
        )

    if not acceptance["original_sender"] or not delivery["original_sender"]:
        raise ValueError("Mittente originale mancante")

    if normalize_email(acceptance["original_sender"]) != normalize_email(
        delivery["original_sender"]
    ):
        raise ValueError("Mittenti originali differenti")

    recipients_a = {
        normalize_email(value)
        for value in acceptance["original_recipients"]
    }

    recipients_b = {
        normalize_email(value)
        for value in delivery["original_recipients"]
    }

    if not recipients_a or recipients_a != recipients_b:
        raise ValueError(
            "Destinatari originali mancanti o differenti"
        )

    evidence = {
        "original_message_id": acceptance[
            "original_message_id"
        ],
        "acceptance_document_id": acceptance_id,
        "delivery_document_id": delivery_id,
        "acceptance_pec_id": acceptance["pec_id"],
        "delivery_pec_id": delivery["pec_id"],
        "original_sender": acceptance["original_sender"],
        "original_recipients": sorted(recipients_a),
        "acceptance_source_sha256": acceptance["source_sha256"],
        "delivery_source_sha256": delivery["source_sha256"],
        "parser_version": PARSER_VERSION,
    }

    with get_connection() as conn:
        with conn.cursor() as cur:
            for receipt in (acceptance, delivery):
                cur.execute(
                    """
                    INSERT INTO pec_receipt_metadata (
                        document_id,
                        pec_id,
                        receipt_type,
                        original_message_id,
                        original_sender,
                        original_recipients,
                        event_date,
                        source_sha256,
                        parser_version
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s
                    )
                    ON CONFLICT (document_id)
                    DO NOTHING
                    """,
                    (
                        receipt["document_id"],
                        receipt["pec_id"],
                        receipt["receipt_type"],
                        receipt["original_message_id"],
                        receipt["original_sender"],
                        Jsonb(receipt["original_recipients"]),
                        receipt["event_date"],
                        receipt["source_sha256"],
                        PARSER_VERSION,
                    ),
                )

            cur.execute(
                """
                INSERT INTO pec_document_links (
                    source_document_id,
                    target_document_id,
                    relation_type,
                    original_message_id,
                    evidence_json,
                    validation_status
                )
                VALUES (
                    %s, %s, 'SAME_ORIGINAL_MESSAGE',
                    %s, %s, 'verified'
                )
                ON CONFLICT (
                    source_document_id,
                    target_document_id,
                    relation_type
                )
                DO NOTHING
                RETURNING id
                """,
                (
                    acceptance_id,
                    delivery_id,
                    acceptance["original_message_id"],
                    Jsonb(evidence),
                ),
            )

            inserted = cur.fetchone()

        conn.commit()

    print("\n=== COLLEGAMENTO RICEVUTE PEC ===")
    print("Accettazione:", acceptance_id)
    print("Consegna:", delivery_id)
    print(
        "Messaggio originale:",
        acceptance["original_message_id"]
    )
    print(
        "Risultato:",
        "Nuovo collegamento creato"
        if inserted else "Collegamento già presente"
    )
    print("Fusioni automatiche: 0")
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser()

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

    args = parser.parse_args()

    link_receipts(
        args.acceptance_id,
        args.delivery_id,
    )


if __name__ == "__main__":
    main()
