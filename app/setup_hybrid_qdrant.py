# Setup della collezione ibrida in Qdrant con vettori densi e sparsi
from qdrant_client import QdrantClient, models

COLLECTION = "pec_documents_hybrid"

DENSE_DIMENSIONS = 1536


def main():
    client = QdrantClient(
        url="http://localhost:6333"
    )

    if client.collection_exists(COLLECTION):
        print(
            f"Collezione già esistente: {COLLECTION}"
        )
        return

    client.create_collection(
        collection_name=COLLECTION,

        vectors_config={
            "dense": models.VectorParams(
                size=DENSE_DIMENSIONS,
                distance=models.Distance.COSINE,
            ),
        },

        sparse_vectors_config={
            "sparse": models.SparseVectorParams(
                modifier=models.Modifier.IDF,   # Necessario perché con Qdrant gestiremo l'IDF dei vettori sparsi
                                                # Questo permette di aggiornare le statistiche dei termini quando
                                                # vengono aggiunti o rimossi documenti.
                                                # La configurazione del modello sparse e del server dovrà essere coerente
                                                # durante l'indicizzazione e le query.
            ),
        },
    )

    print("Collezione ibrida creata")
    print(f"Nome: {COLLECTION}")
    print(f"Dense dimensions: {DENSE_DIMENSIONS}")
    print("Sparse: BM25 con IDF gestito da Qdrant")


if __name__ == "__main__":
    main()
