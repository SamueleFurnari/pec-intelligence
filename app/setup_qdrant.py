
from qdrant_client import QdrantClient, models

COLLECTION = "pec_documents"
DIMENSIONS = 1536

# Script per configurare la collezione Qdrant per i documenti PEC
def main():
    client = QdrantClient(
        url="http://localhost:6333"
    )

    if client.collection_exists(COLLECTION):
        print(f"Collezione già esistente: {COLLECTION}")

        info = client.get_collection(COLLECTION)
        print(f"Punti presenti: {info.points_count}")
        return

    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(
            size=DIMENSIONS,
            distance=models.Distance.COSINE,
        ),
    )

    print(f"Collezione creata: {COLLECTION}")
    print(f"Dimensione vettori: {DIMENSIONS}")


if __name__ == "__main__":
    main()
