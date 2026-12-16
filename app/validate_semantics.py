# Validazione semantica delle estrazioni PEC
import re
import argparse
import json
from datetime import datetime, timezone

from app.search_exact import get_connection
from app.extract_entities import load_document
from app.extraction_schema import DocumentExtraction


def add_issue(issues, code, severity, message, index=None):
    issues.append({
        "code": code,
        "severity": severity,
        "event_index": index,
        "message": message,
    })


def detect_reference_date_conflicts(event):
    """
    Rileva date potenzialmente attribuite
    all'evento anziché a una richiesta precedente.

    Non modifica i dati.
    """
    issues = []

    if event.event_date is None:
        return issues

    description = event.description.casefold()

    # Cerca date esplicitamente associate
    # a richieste precedenti.
    pattern = (
        r"(?:richiest[oa]|protocollo)"
        r".{0,80}?"
        r"(\d{2}/\d{2}/\d{4})"
    )

    matches = re.findall(
        pattern,
        description,
        flags=re.IGNORECASE,
    )

    for date_string in matches:
        from datetime import datetime

        reference_date = datetime.strptime(
            date_string,
            "%d/%m/%Y"
        ).date()

        if event.event_date.date() == reference_date:
            issues.append({
                "code": "REFERENCE_DATE_AS_EVENT_DATE",
                "severity": "review",
                "message": (
                    f"La data {date_string} potrebbe "
                    "riferirsi alla richiesta precedente "
                    "e non all'evento descritto."
                ),
            })

    return issues



def validate_semantics(extraction, document):
    issues = []

    # 1. Coerenza temporale
    for i, event in enumerate(extraction.events):
        dt = event.event_date
        precision = event.date_precision

        if dt is None and precision != "unknown":
            add_issue(
                issues, "DATE_PRECISION",
                "warning",
                "Precisione dichiarata senza data",
                i,
            )

        if dt is not None and precision == "unknown":
            add_issue(
                issues, "DATE_UNKNOWN",
                "warning",
                "Data presente con precisione unknown",
                i,
            )

        if dt is not None and precision == "datetime":
            if dt.tzinfo is None:
                add_issue(
                    issues, "TIMEZONE_MISSING",
                    "warning",
                    "Data/ora senza fuso orario",
                    i,
                )

        # Le date senza ora sono rappresentate
        # dal nostro schema come datetime.
        # Non consideriamo mezzanotte un errore:
        # controlliamo invece la precisione dichiarata.

        # 2. Eventi pianificati
        if event.status.value == "planned":
            if event.type.value == "payment_confirmed":
                add_issue(
                    issues, "PLANNED_PAYMENT",
                    "warning",
                    "Pagamento confermato ma pianificato",
                    i,
                )

        # 3. Eventi di risposta
        # Controllo degli eventi di risposta.
        # La revisione è richiesta anche quando
        # la data dell'evento non è disponibile.

        if event.type.value == "response":
            if dt is None:
                add_issue(
                    issues,
                    "RESPONSE_DATE_REVIEW",
                    "review",
                    "Risposta senza data esplicita: "
                    "verificare la data della comunicazione "
                    "e distinguere eventuali date di protocollo",
                    i,
                )
            else:
                add_issue(
                    issues,
                    "RESPONSE_DATE_REVIEW",
                    "review",
                    "Verificare che la data "
                    f"{dt.isoformat()} sia effettivamente "
                    "quella della risposta e non "
                    "di un riferimento amministrativo",
                    i,
                )


        # 4. Pagamenti confermati
        if event.type.value == "payment_confirmed":
            add_issue(
                issues, "PAYMENT_EVIDENCE_REVIEW",
                "review",
                "Verificare la presenza di una prova "
                "effettiva del pagamento",
                i,
            )

        # 5. Richieste
        if event.type.value == "request":
            add_issue(
                issues, "REQUEST_CLASSIFICATION",
                "review",
                "Distinguere richiesta formale, "
                "invito e raccomandazione",
                i,
            )
        
        # Controllo delle date amministrative
        # potenzialmente attribuite all'evento.

        for conflict in detect_reference_date_conflicts(event):
            add_issue(
                issues,
                conflict["code"],
                conflict["severity"],
                conflict["message"],
                i,
            )


    # 6. Possibili organizzazioni duplicate
    organizations = [
        entity for entity in extraction.entities
        if entity.type.value == "organization"
    ]

    for i, first in enumerate(organizations):
        for second in organizations[i + 1:]:
            first_name = (
                first.normalized_name or first.name
            ).casefold()

            second_name = (
                second.normalized_name or second.name
            ).casefold()

            # Rileva soltanto nomi identici.
            # Alias differenti richiedono revisione
            # e non vengono uniti automaticamente.
            if first_name == second_name:
                add_issue(
                    issues, "DUPLICATE_ORGANIZATION",
                    "review",
                    f"Possibile duplicato: "
                    f"{first.name} / {second.name}",
                )

    return issues


def main():
    parser = argparse.ArgumentParser(
        description="Validazione semantica PEC"
    )

    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT document_id,
                       extraction_json,
                       validation_status
                FROM document_extractions
                WHERE id = %s
                """,
                (args.extraction_id,),
            )
            row = cur.fetchone()

    if not row:
        raise ValueError("Estrazione non trovata")

    document_id, data, status = row

    document = load_document(document_id)
    extraction = DocumentExtraction.model_validate(data)

    issues = validate_semantics(extraction, document)

    print("\n=== VALIDAZIONE SEMANTICA ===")
    print("Estrazione:", args.extraction_id)
    print("Documento:", document_id)
    print("Stato evidenze:", status)
    print("Entità:", len(extraction.entities))
    print("Eventi:", len(extraction.events))

    print("\n=== ANOMALIE ===")

    for issue in issues:
        print(
            f"[{issue['severity'].upper()}] "
            f"{issue['code']}: {issue['message']}"
        )

    print("\n=== RIEPILOGO ===")
    print("Anomalie rilevate:", len(issues))
    print(
        "Elementi da revisionare:",
        sum(
            1 for issue in issues
            if issue["severity"] == "review"
        ),
    )

    # Rapporto JSON locale, senza modificare
    # i dati dell'estrazione PostgreSQL.
    output = {
        "extraction_id": args.extraction_id,
        "document_id": document_id,
        "issues": issues,
    }

    from pathlib import Path

    path = Path(
        f"semantic_review_{args.extraction_id}.json"
    )

    path.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("Rapporto:", path)


if __name__ == "__main__":
    main()
