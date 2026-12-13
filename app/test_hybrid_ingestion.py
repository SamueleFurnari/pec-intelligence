# Copia un numero limitato di chunk dalla collezione sorgente a quella ibrida
# Genera embeddings sparse per i chunk testuali e li combina con i vettori dense esistenti
import argparse

from qdrant_client import QdrantClient, models

from app.sparse_bridge import generate_sparse_embeddings

from llama_index.core.schema import TextNode


SOURCE = "pec_documents_v2"
TARGET = "pec_documents_hybrid"


import json


def extract_node_text(payload):
    """
    Recupera il testo di un chunk LlamaIndex
    dal payload Qdrant.
    """

    # Caso 1: testo direttamente nel payload.
    text = payload.get("text")

    if isinstance(text, str) and text.strip():
        return text

    # Caso 2: nodo LlamaIndex serializzato.
    raw_node = payload.get("_node_content")

    if not raw_node:
        raise ValueError(
            "Payload privo di testo e _node_content"
        )

    node_data = (
        json.loads(raw_node)
        if isinstance(raw_node, str)
        else raw_node
    )

    text = node_data.get("text")

    if isinstance(text, str) and text.strip():
        return text

    raise ValueError(
        "Testo del nodo LlamaIndex non trovato"
    )

def main():
    parser = argparse.ArgumentParser(
        description="Test inserimento chunk ibridi"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=5,
    )

    args = parser.parse_args()

    if not 1 <= args.limit <= 20:
        parser.error("--limit deve essere tra 1 e 20")

    client = QdrantClient(
        url="http://localhost:6333"
    )

    for collection in (SOURCE, TARGET):
        if not client.collection_exists(collection):
            raise RuntimeError(
                f"Collezione non trovata: {collection}"
            )

    # Recupera chunk, payload e dense embeddings.
    points, _ = client.scroll(
        collection_name=SOURCE,
        limit=args.limit,
        with_payload=True,
        with_vectors=True,
    )

    if not points:
        raise RuntimeError(
            "Nessun chunk nella collezione sorgente"
        )

    texts = []
    dense_vectors = []

    for point in points:
        payload = point.payload or {}
        text = extract_node_text(payload)

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Chunk senza testo: {point.id}"
            )

        vector = point.vector

        # La baseline usa un vettore dense
        # senza nome.
        if isinstance(vector, dict):
            raise ValueError(
                "Formato dense inatteso: vettore nominato"
            )

        if len(vector) != 1536:
            raise ValueError(
                f"Dimensione dense errata: {len(vector)}"
            )

        texts.append(text)
        dense_vectors.append(vector)

    print(f"Chunk recuperati: {len(points)}")

    # Genera i vettori sparse nel secondo ambiente.
    sparse_vectors = generate_sparse_embeddings(texts)

    hybrid_points = []

    for point, dense, sparse in zip(
        points,
        dense_vectors,
        sparse_vectors,
    ):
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

    # Inserisce i punti nella nuova collezione.
    client.upsert(
        collection_name=TARGET,
        points=hybrid_points,
        wait=True,
    )

    print("Inserimento completato")
    print(
        "Punti hybrid:",
        client.count(TARGET, exact=True).count,
    )
    print(
        "Punti baseline:",
        client.count(SOURCE, exact=True).count,
    )


if __name__ == "__main__":
    main()
