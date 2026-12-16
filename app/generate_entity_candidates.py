# Script per generare candidati alla risoluzione delle entità basati su menzioni di entità.
import argparse
import re
import unicodedata
from itertools import combinations

from app.search_exact import get_connection


def normalize_name(value):
    """Normalizzazione conservativa dei nomi."""
    value = unicodedata.normalize("NFKC", value or "")
    value = value.casefold()
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_identifier(value):
    return unicodedata.normalize(
        "NFKC", str(value)
    ).strip().casefold()


def identifiers_for(entity):
    values = entity["identifiers"] or []

    # Per ora usiamo solo identificativi espliciti.
    return {
        normalize_identifier(value)
        for value in values
        if isinstance(value, str) and value.strip()
    }


def compare_mentions(a, b):
    if a["entity_type"] != b["entity_type"]:
        return None

    # Tipi per i quali possiamo valutare
    # l'equivalenza di identità.
    supported = {
        "person",
        "organization",
        "office",
        "email",
        "property",
        "utility",
        "contract",
        "protocol",
        "order",
    }

    if a["entity_type"] not in supported:
        return None

    name_a = normalize_name(
        a["normalized_name"] or a["extracted_name"]
    )
    name_b = normalize_name(
        b["normalized_name"] or b["extracted_name"]
    )

    ids_a = identifiers_for(a)
    ids_b = identifiers_for(b)

    shared_ids = ids_a & ids_b

    if shared_ids:
        return {
            "reason": (
                "Identificativo esplicito condiviso: "
                + ", ".join(sorted(shared_ids))
            ),
            "confidence": 0.95,
        }

    if name_a and name_a == name_b:
        return {
            "reason": "Nome normalizzato identico",
            "confidence": 0.85,
        }

    return None


def load_mentions(conn, extraction_id=None):
    query = """
        SELECT
            id,
            extraction_id,
            revision_id,
            entity_type,
            extracted_name,
            normalized_name,
            identifiers,
            resolution_status
        FROM entity_mentions
        WHERE resolution_status = 'unresolved'
          AND canonical_entity_id IS NULL
    """

    params = []

    if extraction_id is not None:
        query += " AND extraction_id = %s"
        params.append(extraction_id)

    query += " ORDER BY id"

    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    return [
        {
            "id": row[0],
            "extraction_id": row[1],
            "revision_id": row[2],
            "entity_type": row[3],
            "extracted_name": row[4],
            "normalized_name": row[5],
            "identifiers": row[6],
            "resolution_status": row[7],
        }
        for row in rows
    ]


def generate_candidates(extraction_id=None):
    with get_connection() as conn:
        mentions = load_mentions(
            conn, extraction_id
        )

        print("Menzioni esaminate:", len(mentions))

        candidates = 0
        inserted = 0

        with conn.cursor() as cur:
            for a, b in combinations(mentions, 2):
                result = compare_mentions(a, b)

                if result is None:
                    continue

                candidates += 1

                mention_a = min(a["id"], b["id"])
                mention_b = max(a["id"], b["id"])

                cur.execute(
                    """
                    INSERT INTO entity_resolution_candidates (
                        mention_a_id,
                        mention_b_id,
                        reason,
                        confidence,
                        review_status
                    )
                    VALUES (%s, %s, %s, %s, 'pending')
                    ON CONFLICT (
                        mention_a_id,
                        mention_b_id
                    )
                    DO NOTHING
                    RETURNING id
                    """,
                    (
                        mention_a,
                        mention_b,
                        result["reason"],
                        result["confidence"],
                    ),
                )

                if cur.fetchone():
                    inserted += 1

        conn.commit()

    print("\n=== RISULTATO ===")
    print("Candidati individuati:", candidates)
    print("Nuovi candidati:", inserted)
    print("Candidati già presenti:", candidates - inserted)
    print("Fusioni automatiche: 0")
    print("Chiamate Azure: 0")


def main():
    parser = argparse.ArgumentParser(
        description="Generazione candidati equivalenza"
    )

    parser.add_argument(
        "--extraction-id",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    generate_candidates(args.extraction_id)


if __name__ == "__main__":
    main()
