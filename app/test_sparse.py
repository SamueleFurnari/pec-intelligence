
from fastembed import SparseTextEmbedding

MODEL = "Qdrant/bm25"


def main():
    print("=== TEST SPARSE EMBEDDINGS ===")

    model = SparseTextEmbedding(
        model_name=MODEL
    )

    documents = [
        "Richiesta di copia conforme del bollettino TARI.",
        "Comunicazione relativa al protocollo U240100002489.",
        "Richiesta di allaccio del contatore elettrico."
    ]

    embeddings = list(model.embed(documents))

    for text, embedding in zip(documents, embeddings):
        print(f"\nDocumento: {text}")
        print(f"Termini indicizzati: {len(embedding.indices)}")
        print(f"Indici: {embedding.indices[:10]}")
        print(f"Pesi: {embedding.values[:10]}")

    print("\nSparse embeddings: OK")


if __name__ == "__main__":
    main()
