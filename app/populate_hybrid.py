
import argparse
import json

from qdrant_client import QdrantClient, models

from app.sparse_bridge import generate_sparse_embeddings

SOURCE = "pec_documents_v2"
TARGET = "pec_documents_hybrid"
DENSE_DIMENSIONS = 1536


def extract_node_text(payload):
    """Recupera il testo dal payload LlamaIndex."""
    text = payload.get("text")

    if isinstance(text, str) and text.strip():
        return text

    raw = payload.get("_node_content")

    if not raw:
        raise ValueError("Nodo senza _node_content")

    data = json.loads(raw) if isinstance(raw, str) else raw
    text = data.get("text")

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Testo del nodo assente")

    return text


def prepare_points(points):
    texts = []
    dense_vectors = []

    for point in points:
        payload = point.payload or {}
        text = extract_node_text(payload)
        vector = point.vector

        if not isinstance(vector, list):
            raise ValueError(
                f"Vettore dense inatteso: {point.id}"
            )

        if len(vector) != DENSE_DIMENSIONS:
            raise ValueError(
                f"Dimensione errata per {point.id}: "
                f"{len(vector)}"
            )

        texts.append(text)
        dense_vectors.append(vector)

    sparse_vectors = generate_sparse_embeddings(texts)

    hybrid_points = []

    for point, dense, sparse in zip(
        points, dense_vectors, sparse_vectors
    ):
        if len(sparse["indices"]) != len(sparse["values"]):
            raise ValueError(
                f"Sparse non valido: {point.id}"
            )

        hybrid_points.append(
            models.PointStruct(
                id=point.id,
                vector={
                    "dense": dense,
                    "sparse": models.SparseVector(
                        indices=sparse["indices"],
                        values=sparse["values"],
                    ),
                },
                payload=point.payload,
            )
        )

    return hybrid_points


def main():
    parser = argparse.ArgumentParser(
        description="Popolamento completo indice ibrido PEC"
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
    )

    args = parser.parse_args()

    if not 1 <= args.batch_size <= 100:
        parser.error("--batch-size deve essere tra 1 e 100")

    client = QdrantClient(
        url="http://localhost:6333",
        timeout=60,
    )

    for collection in (SOURCE, TARGET):
        if not client.collection_exists(collection):
            raise RuntimeError(
                f"Collezione non trovata: {collection}"
            )

    source_count = client.count(
        SOURCE, exact=True
    ).count

    print(f"Chunk sorgente: {source_count}")

    processed = 0
    offset = None

    while True:
        points, offset = client.scroll(
            collection_name=SOURCE,
            limit=args.batch_size,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )

        if not points:
            break

        hybrid_points = prepare_points(points)

        client.upsert(
            collection_name=TARGET,
            points=hybrid_points,
            wait=True,
        )

        processed += len(points)

        print(
            f"[OK] {processed}/{source_count} "
            f"chunk elaborati"
        )

        if offset is None:
            break

    target_count = client.count(
        TARGET, exact=True
    ).count

    print("\n=== RISULTATO ===")
    print(f"Chunk sorgente: {source_count}")
    print(f"Chunk elaborati: {processed}")
    print(f"Chunk hybrid: {target_count}")

    if target_count != source_count:
        raise RuntimeError(
            "Conteggi differenti tra baseline e hybrid"
        )

    print("Popolamento completato")


if __name__ == "__main__":
    main()
