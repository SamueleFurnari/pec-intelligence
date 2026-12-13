
import argparse
import os

import psycopg
from dotenv import load_dotenv
from qdrant_client import QdrantClient, models

from app.embeddings import get_embedding_model

load_dotenv()

COLLECTION = "pec_documents_v2"


def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
    )


def find_document_ids(
    from_email=None,
    year=None,
    document_type=None,
):
    conditions = [
        "d.extraction_status = 'completed'",
        "d.extracted_text IS NOT NULL",
    ]
    params = []

    if from_email:
        conditions.append("""
            EXISTS (
                SELECT 1
                FROM pec_recipients r
                WHERE r.pec_id = p.id
                  AND r.recipient_type = 'from'
                  AND LOWER(r.email_address) = LOWER(%s)
            )
        """)
        params.append(from_email)

    if year is not None:
        conditions.append("""
            p.received_at_utc >= %s::date
            AND p.received_at_utc < %s::date
        """)
        params.extend([
            f"{year}-01-01",
            f"{year + 1}-01-01",
        ])

    if document_type:
        conditions.append("d.document_type = %s")
        params.append(document_type)

    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT d.id
        FROM documents d
        JOIN pec_messages p ON p.id = d.pec_id
        WHERE {where_clause}
        ORDER BY d.id
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return [row[0] for row in cur.fetchall()]


def search_filtered(
    question,
    top_k=5,
    from_email=None,
    year=None,
    document_type=None,
):
    document_ids = find_document_ids(
        from_email=from_email,
        year=year,
        document_type=document_type,
    )

    print(
        f"Documenti ammessi da PostgreSQL: "
        f"{len(document_ids)}"
    )

    if not document_ids:
        return []

    client = QdrantClient(
        url="http://localhost:6333"
    )

    if not client.collection_exists(COLLECTION):
        raise RuntimeError(
            f"Collezione non trovata: {COLLECTION}"
        )

    # Embedding della domanda tramite Azure OpenAI.
    embed_model = get_embedding_model()
    query_vector = embed_model.get_query_embedding(
        question
    )

    # Il filtro viene applicato da Qdrant
    # prima della ricerca vettoriale.
    qdrant_filter = models.Filter(
        must=[
            models.FieldCondition(
                key="document_id",
                match=models.MatchAny(
                    any=document_ids
                ),
            )
        ]
    )

    response = client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        query_filter=qdrant_filter,
        limit=top_k,
        with_payload=True,
        with_vectors=False,
    )

    return response.points


def main():
    parser = argparse.ArgumentParser(
        description="Ricerca PEC con filtri PostgreSQL"
    )

    parser.add_argument("question")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--from-email")
    parser.add_argument("--year", type=int)
    parser.add_argument(
        "--document-type",
        choices=["message", "attachment"],
    )

    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k deve essere positivo")

    if args.year is not None and not (
        1900 <= args.year <= 2100
    ):
        parser.error("Anno non valido")

    results = search_filtered(
        question=args.question,
        top_k=args.top_k,
        from_email=args.from_email,
        year=args.year,
        document_type=args.document_type,
    )

    print(f"\nChunk recuperati: {len(results)}")

    for i, point in enumerate(results, start=1):
        payload = point.payload or {}

        print("\n" + "=" * 60)
        print(f"RISULTATO {i}")
        print("=" * 60)

        print(f"Score: {point.score}")
        print(f"PEC: {payload.get('pec_id', 'N/D')}")
        print(
            f"Documento: "
            f"{payload.get('document_id', 'N/D')}"
        )
        print(f"Oggetto: {payload.get('subject', '')}")
        print(
            f"Data: {payload.get('received_at', '')}"
        )
        print(
            f"Tipo: {payload.get('document_type', '')}"
        )
        print(f"Allegato: {payload.get('filename', '')}")

        # Il testo viene normalmente salvato da
        # LlamaIndex nel campo "text".
        text = payload.get("text", "")

        print("\n--- ESTRATTO ---")
        print(text[:700])


if __name__ == "__main__":
    main()
