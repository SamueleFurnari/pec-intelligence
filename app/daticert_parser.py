# Parser per i file daticert.xml delle PEC
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from defusedxml import ElementTree as ET

from app.inspect_daticert import find_daticert
from app.extract_entities import load_document
from app.pec_receipt_parser import parse_receipt


TYPE_MAP = {
    "accettazione": "acceptance_receipt",
    "avvenuta-consegna": "delivery_receipt",
}


def local_tag(tag):
    return tag.rsplit("}", 1)[-1]


def child(parent, name):
    if parent is None:
        return None

    matches = [
        item for item in parent
        if local_tag(item.tag) == name
    ]

    if len(matches) > 1:
        raise ValueError(
            f"Elemento XML ambiguo: {name}"
        )

    return matches[0] if matches else None


def value(parent, name):
    element = child(parent, name)

    if element is None or element.text is None:
        return None

    return element.text.strip() or None


def parse_daticert(path):
    path = Path(path)

    raw = path.read_bytes()

    if len(raw) > 2_000_000:
        raise ValueError("XML troppo grande")

    root = ET.fromstring(raw)

    if local_tag(root.tag) != "postacert":
        raise ValueError("Root XML inattesa")

    header = child(root, "intestazione")
    data = child(root, "dati")

    if header is None or data is None:
        raise ValueError(
            "Struttura daticert.xml incompleta"
        )

    xml_type = root.attrib.get("tipo")

    date_element = child(data, "data")

    event_date = None

    if date_element is not None:
        day = value(date_element, "giorno")
        hour = value(date_element, "ora")
        zone = date_element.attrib.get("zona")

        if day and hour and zone:
            parsed = datetime.strptime(
                f"{day} {hour} {zone}",
                "%d/%m/%Y %H:%M:%S %z",
            )
            event_date = parsed.isoformat()

    recipients = []

    for element in header:
        if local_tag(element.tag) == "destinatari":
            address = (element.text or "").strip()

            if address:
                recipients.append({
                    "address": address,
                    "type": element.attrib.get("tipo"),
                })

    receipt_element = child(data, "ricevuta")

    return {
        "xml_type": xml_type,
        "receipt_type": TYPE_MAP.get(
            xml_type, "unknown"
        ),
        "error": root.attrib.get("errore"),
        "original_sender": value(header, "mittente"),
        "original_recipients": recipients,
        "subject": value(header, "oggetto"),
        "issuer": value(data, "gestore-emittente"),
        "original_message_id": value(
            data, "identificativo"
        ),
        "rfc_message_id": value(data, "msgid"),
        "event_date": event_date,
        "delivery_address": value(data, "consegna"),
        "delivery_receipt_type": (
            receipt_element.attrib.get("tipo")
            if receipt_element is not None
            else None
        ),
        "source_sha256": hashlib.sha256(
            raw
        ).hexdigest(),
    }


def reconcile(document_id, archive_root):
    path = find_daticert(
        document_id, archive_root
    )

    xml = parse_daticert(path)

    document = load_document(document_id)
    markdown = parse_receipt(document)

    errors = []
    warnings = []

    def compare(field, xml_value, markdown_value):
        if xml_value != markdown_value:
            errors.append({
                "field": field,
                "xml": xml_value,
                "markdown": markdown_value,
            })

    compare(
        "receipt_type",
        xml["receipt_type"],
        markdown["receipt_type"],
    )

    compare(
        "original_message_id",
        xml["original_message_id"],
        markdown["original_message_id"],
    )

    compare(
        "original_sender",
        xml["original_sender"],
        markdown["original_sender"],
    )

    xml_recipients = sorted({
        item["address"].casefold()
        for item in xml["original_recipients"]
    })

    markdown_recipients = sorted({
        item.casefold()
        for item in markdown["original_recipients"]
    })

    compare(
        "original_recipients",
        xml_recipients,
        markdown_recipients,
    )

    compare(
        "event_date",
        xml["event_date"],
        markdown["event_date"],
    )

    if xml["error"] != "nessuno":
        warnings.append(
            "Il campo errore XML non indica 'nessuno'"
        )

    if xml["receipt_type"] == "unknown":
        errors.append({
            "field": "receipt_type",
            "message": "Tipo XML non riconosciuto",
        })

    if not xml["original_message_id"]:
        errors.append({
            "field": "original_message_id",
            "message": "Identificativo XML mancante",
        })

    if not xml["rfc_message_id"]:
        warnings.append(
            "Message-ID RFC originale non presente"
        )

    return {
        "document_id": document_id,
        "xml_path": str(path),
        "xml": xml,
        "markdown": markdown,
        "errors": errors,
        "warnings": warnings,
        "status": (
            "ok" if not errors else "needs_review"
        ),
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--archive-root",
        required=True,
    )

    args = parser.parse_args()

    result = reconcile(
        args.document_id,
        args.archive_root,
    )

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))

    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
