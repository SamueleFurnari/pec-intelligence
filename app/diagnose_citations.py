# Programma diagnostico


from qdrant_client import QdrantClient

from app.search_documents import search_documents

COLLECTION = "pec_documents_v2"


def main():
    question = "Comunicazioni relative alla TARI"

    results = search_documents(
        question=question,
        top_k=1,
    )

    if not results:
        print("Nessun risultato recuperato")
        return

    node = results[0].node
    metadata = node.metadata or {}

    client = QdrantClient(
        url="http://localhost:6333"
    )

    points = client.retrieve(
        collection_name=COLLECTION,
        ids=[node.node_id],
        with_payload=True,
        with_vectors=False,
    )

    if not points:
        print("Chunk non trovato in Qdrant")
        return

    payload = points[0].payload or {}

    print("\n=== IDENTIFICATIVI ===")
    print("Node ID:", node.node_id)
    print("Qdrant point ID:", points[0].id)

    print("\n=== DOCUMENT ID ===")
    print(
        "LlamaIndex:",
        repr(metadata.get("document_id"))
    )
    print(
        "Qdrant:",
        repr(payload.get("document_id"))
    )

    print("\n=== TIPI ===")
    print(
        "Tipo LlamaIndex:",
        type(metadata.get("document_id")).__name__
    )
    print(
        "Tipo Qdrant:",
        type(payload.get("document_id")).__name__
    )

    print("\n=== STRUTTURA PAYLOAD ===")
    print("Chiavi disponibili:", list(payload.keys()))

    nested = payload.get("metadata")
    if isinstance(nested, dict):
        print(
            "Document ID annidato:",
            repr(nested.get("document_id"))
        )

    print("\n=== CONFRONTO ===")
    print(
        "Uguali:",
        str(metadata.get("document_id"))
        == str(payload.get("document_id"))
    )


if __name__ == "__main__":
    main()
