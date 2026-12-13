
import argparse
import os

import psycopg
from dotenv import load_dotenv

from qdrant_client import QdrantClient

from llama_index.core import (
    Document,
    Settings,
    StorageContext,
    VectorStoreIndex,
)

from llama_index.core.node_parser import (
    SentenceSplitter,
)

from llama_index.vector_stores.qdrant import (
    QdrantVectorStore,
)

from app.embeddings import get_embedding_model

load_dotenv()

COLLECTION = "pec_documents"

# Funzioni per il caricamento e l'indicizzazione dei documenti PEC in Qdrant

def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
    )


def load_documents(limit):
    query = """
        SELECT
            d.id,
            p.unique_message_id,
            p.subject,
            p.received_at_utc,
            d.document_type,
            a.saved_filename,
            d.extracted_text
        FROM documents d
        JOIN pec_messages p
            ON p.id = d.pec_id
        LEFT JOIN pec_attachments a
            ON a.id = d.attachment_id
        WHERE d.extraction_status = 'completed'
          AND d.extracted_text IS NOT NULL
          AND LENGTH(TRIM(d.extracted_text)) > 0
        ORDER BY d.id
        LIMIT %s
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (limit,))
            rows = cur.fetchall()

    documents = []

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

        metadata = {
            "document_id": document_id,
            "pec_id": pec_id,
            "subject": subject or "",
            "received_at": (
                received_at.isoformat()
                if received_at else ""
            ),
            "document_type": document_type,
            "filename": filename or "",
        }

        document = Document(
            text=text,
            metadata=metadata,
            id_=f"postgres-document-{document_id}",
            excluded_embed_metadata_keys=[
                "pec_id",
                "document_id",
                "received_at",
            ],
        )

        documents.append(document)

    return documents


def main():
    parser = argparse.ArgumentParser(
        description="Indicizzazione PEC in Qdrant"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=5,
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit deve essere maggiore di zero")

    Settings.embed_model = get_embedding_model()

    Settings.node_parser = SentenceSplitter(
        chunk_size=512, # Dimensione massima dei chunk di testo
        chunk_overlap=64, # Sovrapposizione tra chunk consecutivi
    )

    documents = load_documents(args.limit)

    print(f"Documenti da indicizzare: {len(documents)}")

    if not documents:
        print("Nessun documento disponibile")
        return

    client = QdrantClient(
        url="http://localhost:6333"
    )

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            "Collezione Qdrant non trovata. "
            "Esegui prima app.setup_qdrant."
        )

    vector_store = QdrantVectorStore(
        client=client,
        collection_name=COLLECTION,
    )

    storage_context = StorageContext.from_defaults(
        vector_store=vector_store
    )

    VectorStoreIndex.from_documents(
        documents,
        storage_context=storage_context,
        show_progress=True,
    )

    print("\nIndicizzazione completata")
    print(f"Documenti elaborati: {len(documents)}")

    print(
        f"Punti Qdrant: "
        f"{client.count(COLLECTION, exact=True).count}"
    )


if __name__ == "__main__":
    main()
