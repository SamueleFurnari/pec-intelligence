# Recupera gli eventi amministrativi associati a una pratica PEC e costruisce la cronologia integrata.
import hashlib
import argparse
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from app.query_case import load_case, local_datetime
from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    validate_evidence,
)
from app.extraction_schema import DocumentExtraction


TECHNICAL_TYPES = {
    "acceptance_receipt",
    "delivery_receipt",
}

ROME = ZoneInfo("Europe/Rome")



def load_latest_extraction(document_id):
    """
    Recupera l'estrazione corrente del documento.

    Requisiti:
    - hash del testo corrispondente;
    - validazione delle evidenze;
    - preferenza per l'ultima revisione;
    - nessuna chiamata Azure.
    """

    document = load_document(document_id)

    current_hash = hashlib.sha256(
        document["text"].encode("utf-8")
    ).hexdigest()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    e.id,
                    e.extraction_json,
                    e.validation_status,
                    r.id,
                    r.revision_number,
                    r.revised_json
                FROM document_extractions e
                LEFT JOIN LATERAL (
                    SELECT
                        id,
                        revision_number,
                        revised_json
                    FROM extraction_revisions
                    WHERE extraction_id = e.id
                    ORDER BY revision_number DESC
                    LIMIT 1
                ) r ON TRUE
                WHERE e.document_id = %s
                  AND e.source_sha256 = %s
                ORDER BY
                    e.extracted_at DESC,
                    e.id DESC
                LIMIT 1
                """,
                (document_id, current_hash),
            )

            row = cur.fetchone()

    if not row:
        return None

    (
        extraction_id,
        original_json,
        validation_status,
        revision_id,
        revision_number,
        revised_json,
    ) = row

    if validation_status != "verified":
        return None

    data = (
        revised_json
        if revised_json is not None
        else original_json
    )

    extraction = DocumentExtraction.model_validate(data)

    errors = validate_evidence(
        extraction,
        document,
    )

    if errors:
        raise ValueError(
            f"Documento {document_id}: "
            + "; ".join(errors)
        )

    return {
        "extraction_id": extraction_id,
        "revision_id": revision_id,
        "revision_number": revision_number,
        "extraction": extraction,
    }



def administrative_events(case):
    results = []

    for document_event in case["events"]:
        document_id = document_event["document_id"]

        extracted = load_latest_extraction(document_id)

        if extracted is None:
            continue

        extraction = extracted["extraction"]

        for index, event in enumerate(extraction.events):
            if event.type.value in TECHNICAL_TYPES:
                continue

            # Escludiamo dalla cronologia amministrativa
            # le comunicazioni che descrivono soltanto
            # il trasporto tecnico PEC.

            if event.type.value == "communication":
                description = event.description.casefold()

                technical_phrases = (
                    "messaggio pec inviato",
                    "ricevuta di accettazione",
                    "ricevuta di avvenuta consegna",
                    "messaggio originale è incluso in allegato",
                    "accettato dal sistema",
                    "correttamente consegnato",
                )

                if (
                    document_event["event_type"]
                    in TECHNICAL_TYPES
                    or any(
                        phrase in description
                        for phrase in technical_phrases
                    )
                ):
                    continue

            event_date = (
                local_datetime(event.event_date)
                if event.event_date else None
            )

            results.append({
                "category": "administrative",
                "document_id": document_id,
                "event_index": index,
                "event_type": event.type.value,
                "event_status": event.status.value,
                "event_date": event_date,
                "date_precision": event.date_precision,
                "description": event.description,
                "actor": event.actor,
                "target": event.target,
                "related_identifiers": (
                    event.related_identifiers
                ),
                "membership_status": (
                    document_event["membership_status"]
                ),
                "extraction_id": extracted["extraction_id"],
                "revision_id": extracted["revision_id"],
                "evidence": [
                    item.model_dump(mode="json")
                    for item in event.evidence
                ],
            })

    return results


def build_integrated_timeline(case_id):
    case = load_case(case_id)

    timeline = []

    # Eventi documentali già verificati.
    for event in case["events"]:
        timeline.append({
            "category": "documentary",
            "document_id": event["document_id"],
            "event_type": event["event_type"],
            "event_date": event["event_date"],
            "event_status": "recorded",
            "membership_status": (
                event["membership_status"]
            ),
            "description": event["subject"],
            "pec_id": event["pec_id"],
        })

    # Eventi amministrativi estratti.
    timeline.extend(administrative_events(case))

    # Le date sconosciute vengono collocate
    # dopo gli eventi con data certa.
    timeline.sort(
        key=lambda item: (
            item["event_date"] is None,
            item["event_date"] or "",
            item["document_id"],
        )
    )

    return {
        "case_id": case["case_id"],
        "case_key": case["case_key"],
        "title": case["title"],
        "case_status": case["case_status"],
        "timeline": timeline,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Cronologia integrata PEC"
    )

    parser.add_argument(
        "--case-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    result = build_integrated_timeline(
        args.case_id
    )

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
