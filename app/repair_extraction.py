
import argparse
import re

from psycopg.types.json import Jsonb

from app.search_exact import get_connection
from app.extract_entities import (
    load_document,
    validate_evidence,
)
from app.extraction_schema import DocumentExtraction


OLD_QUOTE = (
    "Le comunichiamo che l‘avviso di pagamento "
    "relativo al secondo semestre 2023 ... "
    "le sara' inviato a breve con il prossimo "
    "ciclo di bollettazione utile."
)




def find_original_quote(text):
    """
    Recupera la frase completa direttamente
    dal documento normalizzato.

    Non ricostruisce né inventa testo.
    """

    start_marker = "Le comunichiamo che l‘avviso"
    end_marker = "bollettazione utile."

    start = text.find(start_marker)

    if start == -1:
        raise ValueError(
            "Inizio della frase originale non trovato"
        )

    # Evita di selezionare un'occorrenza ambigua.
    if text.find(start_marker, start + 1) != -1:
        raise ValueError(
            "Più occorrenze della frase iniziale"
        )

    end = text.find(end_marker, start)

    if end == -1:
        raise ValueError(
            "Fine della frase originale non trovata"
        )

    end += len(end_marker)

    quote = text[start:end]

    if len(quote) > 1000:
        raise ValueError(
            "Citazione troppo lunga: verificare"
        )

    return quote



def repair(extraction_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT document_id, extraction_json,
                       validation_status
                FROM document_extractions
                WHERE id = %s
                """,
                (extraction_id,),
            )
            row = cur.fetchone()

    if not row:
        raise ValueError("Estrazione non trovata")

    document_id, data, status = row

    if status != "needs_review":
        raise ValueError(
            "La correzione è consentita soltanto "
            "per estrazioni needs_review"
        )

    document = load_document(document_id)

    extraction = DocumentExtraction.model_validate(data)

    original_quote = find_original_quote(
        document["text"]
    )

    replacements = 0

    for event in extraction.events:
        for evidence in event.evidence:
            if evidence.quote == OLD_QUOTE:
                evidence.quote = original_quote
                replacements += 1

    if replacements != 1:
        raise ValueError(
            "Attesa una sola evidenza da correggere, "
            f"trovate: {replacements}"
        )

    errors = validate_evidence(
        extraction,
        document,
    )

    if errors:
        print("Validazione ancora non superata:")
        for error in errors:
            print("-", error)
        return

    print("\n=== CORREZIONE ===")
    print("Estrazione:", extraction_id)
    print("Documento:", document_id)
    print("Evidenze corrette:", replacements)
    print("Nuova citazione:", original_quote)
    print("Validazione: OK")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE document_extractions
                SET extraction_json = %s,
                    validation_status = 'verified',
                    validation_errors = '[]'::jsonb,
                    updated_at = NOW()
                WHERE id = %s
                  AND validation_status = 'needs_review'
                """,
                (
                    Jsonb(extraction.model_dump(mode="json")),
                    extraction_id,
                ),
            )

            if cur.rowcount != 1:
                raise RuntimeError(
                    "Il record è stato modificato "
                    "da un altro processo"
                )

        conn.commit()

    print("Persistenza aggiornata correttamente")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--extraction-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()
    repair(args.extraction_id)


if __name__ == "__main__":
    main()
