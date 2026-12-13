# Esegue il confronto tra retrieval basato su dense, sparse e ibrido per PEC
# Utilizza Qdrant come motore di ricerca vettoriale e confronta i risultati tra collezioni diverse.
import argparse
import json

from qdrant_client import QdrantClient, models

from app.embeddings import get_embedding_model
from app.sparse_bridge import generate_sparse_embeddings


BASELINE = "pec_documents_v2"
HYBRID = "pec_documents_hybrid"


def get_text(payload):
    text = payload.get("text")

    if isinstance(text, str) and text.strip():
        return text

    raw = payload.get("_node_content")
    if not raw:
        return ""

    try:
        data = (
            json.loads(raw)
            if isinstance(raw, str)
            else raw
        )
        return data.get("text", "")
    except (ValueError, TypeError):
        return ""


def get_query_vectors(question):
    dense = get_embedding_model().get_query_embedding(
        question
    )

    if len(dense) != 1536:
        raise ValueError(
            f"Dimensione dense inattesa: {len(dense)}"
        )

    sparse_result = generate_sparse_embeddings(
        [question]
    )[0]

    sparse = models.SparseVector(
        indices=sparse_result["indices"],
        values=sparse_result["values"],
    )

    return dense, sparse


def run_searches(client, dense, sparse, top_k):
    candidate_limit = max(20, top_k * 3)

    common = {
        "with_payload": True,
        "with_vectors": False,
    }

    # Baseline originale: vettore senza nome.
    baseline = client.query_points(
        collection_name=BASELINE,
        query=dense,
        limit=top_k,
        **common,
    ).points

    # Dense nella nuova collezione.
    dense_results = client.query_points(
        collection_name=HYBRID,
        query=dense,
        using="dense",
        limit=top_k,
        **common,
    ).points

    # Sparse BM25.
    sparse_results = client.query_points(
        collection_name=HYBRID,
        query=sparse,
        using="sparse",
        limit=top_k,
        **common,
    ).points

    # Hybrid: Qdrant esegue entrambe le ricerche
    # e combina i risultati tramite RRF.
    hybrid_results = client.query_points(
        collection_name=HYBRID,
        prefetch=[
            models.Prefetch(
                query=dense,
                using="dense",
                limit=candidate_limit,
            ),
            models.Prefetch(
                query=sparse,
                using="sparse",
                limit=candidate_limit,
            ),
        ],
        query=models.FusionQuery(
            fusion=models.Fusion.RRF,
        ),
        limit=top_k,
        **common,
    ).points

    return {
        "BASELINE": baseline,
        "DENSE": dense_results,
        "SPARSE": sparse_results,
        "HYBRID": hybrid_results,
    }


def print_results(name, points):
    print("\n" + "=" * 70)
    print(name)
    print("=" * 70)

    if not points:
        print("Nessun risultato")
        return

    for position, point in enumerate(points, 1):
        payload = point.payload or {}

        print(f"\n{position}. Score: {point.score:.5f}")
        print(f"Chunk UUID: {point.id}")
        print(
            "Documento:",
            payload.get("ref_doc_id")
            or payload.get("document_id")
        )
        print("PEC:", payload.get("pec_id", "N/D"))
        print("Oggetto:", payload.get("subject", ""))
        print("Tipo:", payload.get("document_type", ""))

        filename = payload.get("filename")
        if filename:
            print("Allegato:", filename)

        text = get_text(payload)
        preview = " ".join(text.split())
        print("Estratto:", preview[:250])


def print_comparison(results):
    print("\n" + "=" * 70)
    print("CONFRONTO POSIZIONI")
    print("=" * 70)

    rankings = {
        name: {
            str(point.id): i + 1
            for i, point in enumerate(points)
        }
        for name, points in results.items()
    }

    all_ids = set()
    for ranking in rankings.values():
        all_ids.update(ranking.keys())

    for chunk_id in sorted(
        all_ids,
        key=lambda x: (
            rankings["HYBRID"].get(x, 999),
            rankings["BASELINE"].get(x, 999),
            x,
        ),
    ):
        positions = [
            f"{name}={rankings[name].get(chunk_id, '-')}"
            for name in (
                "BASELINE", "DENSE", "SPARSE", "HYBRID"
            )
        ]

        print(
            f"{chunk_id[:8]}... | "
            + " | ".join(positions)
        )


def main():
    parser = argparse.ArgumentParser(
        description="Confronto retrieval PEC"
    )

    parser.add_argument("question")
    parser.add_argument(
        "--top-k", type=int, default=5
    )

    args = parser.parse_args()

    if not 1 <= args.top_k <= 30:
        parser.error("--top-k deve essere tra 1 e 30")

    client = QdrantClient(
        url="http://localhost:6333",
        timeout=60,
    )

    for collection in (BASELINE, HYBRID):
        if not client.collection_exists(collection):
            raise RuntimeError(
                f"Collezione mancante: {collection}"
            )

    print("Domanda:", args.question)
    print("Generazione embedding dense e sparse...")

    dense, sparse = get_query_vectors(args.question)

    results = run_searches(
        client, dense, sparse, args.top_k
    )

    for name, points in results.items():
        print_results(name, points)

    print_comparison(results)

    baseline_ids = [
        str(p.id) for p in results["BASELINE"]
    ]
    dense_ids = [
        str(p.id) for p in results["DENSE"]
    ]

    print("\n=== VERIFICA BASELINE ===")
    print(
        "Ranking dense identico:",
        baseline_ids == dense_ids
    )


if __name__ == "__main__":
    main()
