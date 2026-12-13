# Sincronizzazione dei documenti PEC in Qdrant

import argparse
import hashlib
import json
import os

import psycopg
from dotenv import load_dotenv
from qdrant_client import QdrantClient, models

from llama_index.core import (
    Document,
    Settings,
    StorageContext,
    VectorStoreIndex,
)
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.qdrant import QdrantVectorStore

from app.embeddings import get_embedding_model

load_dotenv()

COLLECTION = "pec_documents_v2"
DIMENSIONS = 1536
CHUNK_SIZE = 512
CHUNK_OVERLAP = 64
INDEX_VERSION = "pec-index-v3-normalized"
EMBEDDING_MODEL = "text-embedding-3-small"


def connect_db():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=True,
    )


def load_documents(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                d.id,
                p.unique_message_id,
                p.subject,
                p.received_at_utc,
                d.document_type,
                a.saved_filename,
                CASE
                    WHEN d.document_type = 'message'
                    THEN COALESCE(d.normalized_text, d.extracted_text)
                    ELSE d.extracted_text
                END AS indexed_text
            FROM documents d
            JOIN pec_messages p ON p.id = d.pec_id
            LEFT JOIN pec_attachments a
                ON a.id = d.attachment_id
            WHERE d.extraction_status = 'completed'
              AND COALESCE(
                    NULLIF(TRIM(
                        CASE
                            WHEN d.document_type = 'message'
                            THEN COALESCE(d.normalized_text, d.extracted_text)
                            ELSE d.extracted_text
                        END
                    ), ''),
                    NULL
                ) IS NOT NULL
            ORDER BY d.id
        """)
        return cur.fetchall()


def build_document(row):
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
            received_at.isoformat() if received_at else ""
        ),
        "document_type": document_type,
        "filename": filename or "",
    }

    doc = Document(
        id_=f"postgres-document-{document_id}",
        text=text,
        metadata=metadata,
        excluded_embed_metadata_keys=[
            "document_id", "pec_id", "received_at"
        ],
    )

    return doc


def fingerprint(doc):
    payload = {
        "text": doc.text,
        "metadata": doc.metadata,
        "index_version": INDEX_VERSION,
        "embedding_model": EMBEDDING_MODEL,
        "dimensions": DIMENSIONS,
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
    }

    encoded = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def set_sync_state(
    conn, document_id, status,
    fp=None, error=None
):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO qdrant_sync (
                document_id, collection_name,
                fingerprint, sync_status,
                indexed_at, last_error
            )
            VALUES (
                %s, %s, %s, %s,
                CASE WHEN %s = 'completed'
                     THEN NOW() ELSE NULL END,
                %s
            )
            ON CONFLICT (document_id)
            DO UPDATE SET
                collection_name = EXCLUDED.collection_name,
                fingerprint = EXCLUDED.fingerprint,
                sync_status = EXCLUDED.sync_status,
                indexed_at = EXCLUDED.indexed_at,
                last_error = EXCLUDED.last_error
        """, (
            document_id, COLLECTION, fp, status,
            status, error,
        ))


def get_sync_state(conn, document_id):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT fingerprint, sync_status
            FROM qdrant_sync
            WHERE document_id = %s
              AND collection_name = %s
        """, (document_id, COLLECTION))
        return cur.fetchone()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit deve essere positivo")

    Settings.embed_model = get_embedding_model()
    Settings.node_parser = SentenceSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    client = QdrantClient(url="http://localhost:6333")

    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=models.VectorParams(
                size=DIMENSIONS,
                distance=models.Distance.COSINE,
            ),
        )
        print(f"Creata collezione: {COLLECTION}")

    vector_store = QdrantVectorStore(
        client=client,
        collection_name=COLLECTION,
    )

    storage = StorageContext.from_defaults(
        vector_store=vector_store
    )

    index = VectorStoreIndex(
        nodes=[],
        storage_context=storage,
    )

    completed = 0
    skipped = 0
    failed = 0

    with connect_db() as conn:
        rows = load_documents(conn)

        # Escludiamo i documenti invariati prima
        # di applicare il limite di elaborazione.
        pending = []

        for row in rows:
            doc = build_document(row)
            fp = fingerprint(doc)
            state = get_sync_state(conn, row[0])

            if state == (fp, "completed"):
                skipped += 1
            else:
                pending.append((row[0], doc, fp))

        print(f"Documenti disponibili: {len(rows)}")
        print(f"Documenti invariati: {skipped}")
        print(f"Documenti da sincronizzare: {len(pending)}")

        for document_id, doc, fp in pending[:args.limit]:
            try:
                # Lo stato pending viene registrato
                # prima di modificare Qdrant.
                set_sync_state(
                    conn, document_id, "pending"
                )

                # Elimina tutti i chunk associati
                # all'identificativo LlamaIndex.
                vector_store.delete(
                    ref_doc_id=doc.id_
                )

                # Genera nuovi chunk ed embeddings.
                index.insert(doc)

                # Registriamo il completamento soltanto
                # dopo il successo dell'inserimento.
                set_sync_state(
                    conn, document_id,
                    "completed", fp
                )

                completed += 1
                print(f"[OK] Documento {document_id}")

            except Exception as exc:
                failed += 1
                set_sync_state(
                    conn, document_id,
                    "failed", error=str(exc)[:1000]
                )
                print(
                    f"[ERRORE] Documento {document_id}: "
                    f"{type(exc).__name__}: {exc}"
                )

        # Pulizia dei documenti non più validi.
        # Eseguita separatamente dall'indicizzazione.
        valid_ids = {row[0] for row in rows}

        with conn.cursor() as cur:
            cur.execute("""
                SELECT document_id
                FROM qdrant_sync
                WHERE collection_name = %s
            """, (COLLECTION,))
            tracked_ids = {r[0] for r in cur.fetchall()}

        stale_ids = tracked_ids - valid_ids

        for document_id in sorted(stale_ids):
            try:
                vector_store.delete(
                    ref_doc_id=(
                        f"postgres-document-{document_id}"
                    )
                )

                with conn.cursor() as cur:
                    cur.execute("""
                        DELETE FROM qdrant_sync
                        WHERE document_id = %s
                          AND collection_name = %s
                    """, (document_id, COLLECTION))

                print(f"[DELETE] Documento {document_id}")

            except Exception as exc:
                failed += 1
                print(
                    f"[ERRORE DELETE] {document_id}: {exc}"
                )

    print("\n=== SINCRONIZZAZIONE ===")
    print(f"Indicizzati/aggiornati: {completed}")
    print(f"Invariati: {skipped}")
    print(f"Errori: {failed}")
    print(
        "Punti Qdrant:",
        client.count(COLLECTION, exact=True).count,
    )


if __name__ == "__main__":
    main()
