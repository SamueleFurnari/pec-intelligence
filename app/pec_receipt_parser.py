# Parser deterministico per le ricevute PEC (accettazione e avvenuta consegna)
import argparse
import re
from datetime import datetime

from app.extract_entities import load_document


MESSAGE_ID_PATTERN = re.compile(
    r"(?im)^\s*Identificativo\s+"
    r"(?:del\s+)?messaggio\s*:\s*"
    r"([^\s<>]+)"
)



SENDER_PATTERN = re.compile(
    r'(?:proveniente|inviato)\s+da\s+"([^"]+)"',
    re.IGNORECASE,
)


DATE_PATTERN = re.compile(
    r"Il giorno\s+(\d{2}/\d{2}/\d{4})"
    r"\s+alle ore\s+(\d{2}:\d{2}:\d{2})"
    r"\s+\(([+-]\d{4})\)",
    re.IGNORECASE,
)


RECIPIENT_PATTERN = re.compile(
    r"(?im)(?:"
    r"^\s*-\s*"
    r"|"
    r"\bindirizzato\s+a\s+"
    r")"
    r'"?'
    r"([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})"
    r'"?',
    re.IGNORECASE,
)



def parse_receipt(document):
    text = document["text"]

    # Riconosciamo il tipo dalla struttura
    # della ricevuta, non soltanto dall'oggetto.
    lower = text.casefold()

    if "ricevuta di accettazione" in lower:
        receipt_type = "acceptance_receipt"
    elif "ricevuta di avvenuta consegna" in lower:
        receipt_type = "delivery_receipt"
    else:
        receipt_type = "unknown"

    message_match = MESSAGE_ID_PATTERN.search(text)

    original_message_id = (
        message_match.group(1).strip()
        if message_match else None
    )

    if original_message_id == document["pec_id"]:
        raise ValueError(
            "L'identificativo del messaggio originale "
            "coincide con quello della ricevuta: "
            "verificare il parsing"
        )

    sender_match = SENDER_PATTERN.search(text)

    date_match = DATE_PATTERN.search(text)

    event_date = None

    if date_match:
        date_value = " ".join(
            date_match.groups()
        )

        event_date = datetime.strptime(
            date_value,
            "%d/%m/%Y %H:%M:%S %z",
        ).isoformat()

    recipients = list(dict.fromkeys(
        RECIPIENT_PATTERN.findall(text)
    ))

    return {
        "document_id": document["document_id"],
        "pec_id": document["pec_id"],
        "receipt_type": receipt_type,
        "original_message_id": original_message_id,
        "original_sender": (
            sender_match.group(1).strip()
            if sender_match else None
        ),
        "original_recipients": recipients,
        "event_date": event_date,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Parser deterministico ricevute PEC"
    )

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    document = load_document(args.document_id)
    result = parse_receipt(document)

    import json

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
