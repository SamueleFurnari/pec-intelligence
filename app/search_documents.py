
import argparse

from qdrant_client import QdrantClient

from llama_index.core import (
    Settings,
    VectorStoreIndex,
)
from llama_index.vector_stores.qdrant import (
    QdrantVectorStore,
)

from app.embeddings import get_embedding_model


COLLECTION = "pec_documents_v2"


def search_documents(question: str, top_k: int = 5):
    # Modello embeddings già verificato
    Settings.embed_model = get_embedding_model()

    # Connessione a Qdrant
    client = QdrantClient(
        url="http://localhost:6333"
    )

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            f"Collezione non trovata: {COLLECTION}"
        )

    # Vector store creato nello Step 5.2
    vector_store = QdrantVectorStore(
        client=client,
        collection_name=COLLECTION,
    )

    # Ricostruiamo l'indice dai vettori esistenti.
    # Non vengono rigenerati gli embeddings
    # dei documenti.
    index = VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=Settings.embed_model,
    )

    retriever = index.as_retriever(
        similarity_top_k=top_k
    )

    return retriever.retrieve(question)


def main():
    parser = argparse.ArgumentParser(
        description="Ricerca semantica PEC"
    )

    parser.add_argument(
        "question",
        type=str,
        help="Domanda da cercare nell'archivio",
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Numero massimo di chunk restituiti",
    )

    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k deve essere positivo")

    print("\n=== RICERCA SEMANTICA PEC ===")
    print(f"Domanda: {args.question}")
    print(f"Risultati richiesti: {args.top_k}")

    results = search_documents(
        args.question,
        args.top_k,
    )

    if not results:
        print("\nNessun documento trovato.")
        return

    print(f"\nChunk recuperati: {len(results)}")

    for i, result in enumerate(results, start=1):
        node = result.node
        metadata = node.metadata or {}

        pec_id = metadata.get("pec_id", "N/D")
        document_id = metadata.get("document_id", "N/D")
        subject = metadata.get("subject", "")
        received_at = metadata.get("received_at", "")
        document_type = metadata.get("document_type", "")
        filename = metadata.get("filename", "")

        print("\n" + "=" * 65)
        print(f"RISULTATO {i}")
        print("=" * 65)

        print(f"Score: {result.score}")
        print(f"PEC ID: {pec_id}")
        print(f"Documento PostgreSQL: {document_id}")
        print(f"Oggetto: {subject}")
        print(f"Data ricezione: {received_at}")
        print(f"Tipo documento: {document_type}")

        if filename:
            print(f"Allegato: {filename}")
        else:
            print("Origine: corpo PEC")

        print(f"Chunk ID: {node.node_id}")

        # Mostriamo il contenuto testuale senza
        # includere nuovamente i metadati.
        text = node.text.strip()

        print("\n--- ESTRATTO ---")
        print(text[:700])

        if len(text) > 700:
            print("...")

    print("\n=== FINE RICERCA ===")


if __name__ == "__main__":
    main()
