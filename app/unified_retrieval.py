# Unified retrieval module for PEC documents.
# Combines exact PostgreSQL search with hybrid Qdrant search.
import argparse
import re
import json

from qdrant_client import QdrantClient, models

from app.search_exact import search_exact
from app.compare_retrieval import get_query_vectors

COLLECTION = "pec_documents_hybrid"

# Regole iniziali per identificativi PEC.
# Le perfezioneremo con i dati reali.
IDENTIFIER_PATTERN = re.compile(
    r"(?<![\w])(?:"
    r"[A-Za-z]\d{6,}"
    r"|"
    r"\d{7,}"
    r")(?![\w])"
)


def extract_identifiers(question):
    identifiers = IDENTIFIER_PATTERN.findall(question)
    return list(dict.fromkeys(
        value.upper() for value in identifiers
    ))


def extract_text(payload):
    text = payload.get("text")

    if isinstance(text, str) and text.strip():
        return text

    raw = payload.get("_node_content")

    if not raw:
        return ""

    data = (
        json.loads(raw)
        if isinstance(raw, str)
        else raw
    )

    return data.get("text", "")


def postgres_results(identifiers):
    evidence = {}

    for identifier in identifiers:
        rows = search_exact(identifier, limit=100)

        for row in rows:
            (
                document_id,
                pec_id,
                subject,
                received_at,
                document_type,
                filename,
                text,
            ) = row

            if document_id not in evidence:
                evidence[document_id] = {
                    "document_id": document_id,
                    "pec_id": pec_id,
                    "subject": subject,
                    "received_at": (
                        received_at.isoformat()
                        if received_at else ""
                    ),
                    "document_type": document_type,
                    "filename": filename or "",
                    "text": text or "",
                    "chunk_id": None,
                    "match_type": "exact",
                    "matched_identifiers": [],
                    "score": None,
                }

            evidence[document_id][
                "matched_identifiers"
            ].append(identifier)

    return list(evidence.values())


def hybrid_results(question, limit=20):
    client = QdrantClient(
        url="http://localhost:6333"
    )

    dense, sparse = get_query_vectors(question)

    response = client.query_points(
        collection_name=COLLECTION,
        prefetch=[
            models.Prefetch(
                query=dense,
                using="dense",
                limit=max(30, limit * 3),
            ),
            models.Prefetch(
                query=sparse,
                using="sparse",
                limit=max(30, limit * 3),
            ),
        ],
        query=models.FusionQuery(
            fusion=models.Fusion.RRF,
        ),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )

    evidence = []

    for point in response.points:
        payload = point.payload or {}

        # LlamaIndex salva l'identificativo
        # sorgente come postgres-document-{id}.
        ref_doc_id = (
            payload.get("ref_doc_id")
            or payload.get("document_id")
        )

        if not isinstance(ref_doc_id, str):
            raise ValueError(
                f"ref_doc_id mancante: {point.id}"
            )

        prefix = "postgres-document-"

        if not ref_doc_id.startswith(prefix):
            raise ValueError(
                f"Identificativo inatteso: {ref_doc_id}"
            )

        document_id = int(
            ref_doc_id[len(prefix):]
        )

        evidence.append({
            "document_id": document_id,
            "pec_id": payload.get("pec_id", ""),
            "subject": payload.get("subject", ""),
            "received_at": payload.get(
                "received_at", ""
            ),
            "document_type": payload.get(
                "document_type", ""
            ),
            "filename": payload.get("filename", ""),
            "text": extract_text(payload),
            "chunk_id": str(point.id),
            "match_type": "hybrid",
            "matched_identifiers": [],
            "score": point.score,
        })

    return evidence


def retrieve(question, top_k=10):
    identifiers = extract_identifiers(question)

    print("Identificativi rilevati:", identifiers)

    exact = postgres_results(identifiers)

    hybrid = hybrid_results(
        question,
        limit=max(top_k * 3, 20),
    )

    # Prima le corrispondenze esatte.
    # Poi i risultati hybrid, nell'ordine RRF.
    # Un solo risultato per documento.
    merged = []
    seen_documents = set()

    for item in exact + hybrid:
        document_id = item["document_id"]

        if document_id in seen_documents:
            continue

        seen_documents.add(document_id)
        merged.append(item)

        if len(merged) >= top_k:
            break

    return merged


def main():
    parser = argparse.ArgumentParser(
        description="Retrieval unificato PEC"
    )

    parser.add_argument("question")
    parser.add_argument(
        "--top-k",
        type=int,
        default=10,
    )

    args = parser.parse_args()

    if not 1 <= args.top_k <= 30:
        parser.error("--top-k deve essere tra 1 e 30")

    results = retrieve(
        args.question,
        args.top_k,
    )

    print("\n=== EVIDENZE UNIFICATE ===")
    print("Risultati:", len(results))

    for index, item in enumerate(results, 1):
        print("\n" + "=" * 65)
        print(f"RISULTATO {index}")
        print("=" * 65)

        print("Tipo:", item["match_type"])
        print("Documento:", item["document_id"])
        print("PEC:", item["pec_id"])
        print("Oggetto:", item["subject"])
        print("Data:", item["received_at"])
        print("Allegato:", item["filename"])

        if item["chunk_id"]:
            print("Chunk:", item["chunk_id"])

        if item["matched_identifiers"]:
            print(
                "Identificativi:",
                item["matched_identifiers"]
            )

        print("\n--- ESTRATTO ---")
        print(
            " ".join(item["text"].split())[:500]
        )


if __name__ == "__main__":
    main()
