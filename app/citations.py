
import hashlib
import re
from pathlib import Path

import psycopg
from qdrant_client import QdrantClient

from app.import_pec import get_connection

COLLECTION = "pec_documents_v2"

CITATION_PATTERN = re.compile(r"\[F(\d+)\]")


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for block in iter(
            lambda: stream.read(1024 * 1024),
            b""
        ):
            digest.update(block)

    return digest.hexdigest()


def extract_citations(answer):
    return list(dict.fromkeys(
        f"F{number}"
        for number in CITATION_PATTERN.findall(answer)
    ))


def verify_source(conn, qdrant, source):
    document_id = source["document_id"]
    chunk_id = source["chunk_id"]

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                d.id,
                d.extracted_text,
                d.extraction_status,
                d.source_sha256,
                p.unique_message_id,
                p.archive_path,
                p.markdown_path,
                p.markdown_sha256,
                a.relative_path,
                a.file_sha256
            FROM documents d
            JOIN pec_messages p
                ON p.id = d.pec_id
            LEFT JOIN pec_attachments a
                ON a.id = d.attachment_id
            WHERE d.id = %s
            """,
            (document_id,),
        )
        row = cur.fetchone()

    if row is None:
        return {
            "valid": False,
            "reason": "Documento PostgreSQL inesistente",
        }

    (
        db_document_id,
        extracted_text,
        extraction_status,
        source_hash,
        pec_id,
        archive_path,
        markdown_path,
        markdown_hash,
        attachment_path,
        attachment_hash,
    ) = row

    if extraction_status != "completed":
        return {
            "valid": False,
            "reason": "Documento non elaborato",
        }

    if pec_id != source["pec_id"]:
        return {
            "valid": False,
            "reason": "Identificativo PEC non corrispondente",
        }

    points = qdrant.retrieve(
        collection_name=COLLECTION,
        ids=[chunk_id],
        with_payload=True,
        with_vectors=False,
    )

    if not points:
        return {
            "valid": False,
            "reason": "Chunk Qdrant inesistente",
        }

    point = points[0]
    payload = point.payload or {}
    
    # LlamaIndex usa "document_id" nel payload Qdrant
    # come identificativo del documento sorgente.
    # Il nostro ID PostgreSQL è incorporato nel valore:
    # postgres-document-{id}
    expected_ref_doc_id = (
        f"postgres-document-{db_document_id}"
    )

    actual_ref_doc_id = payload.get("ref_doc_id")

    # Compatibilità con i payload che espongono
    # soltanto il campo tecnico "document_id".
    if actual_ref_doc_id is None:
        actual_ref_doc_id = payload.get("document_id")

    if actual_ref_doc_id != expected_ref_doc_id:
        return {
            "valid": False,
            "reason": (
                "Documento Qdrant non corrispondente: "
                f"atteso={expected_ref_doc_id}, "
                f"trovato={actual_ref_doc_id}"
            ),
        }
    
    # Verifica che il punto recuperato corrisponda
    # esattamente al chunk citato.
    if str(point.id) != str(chunk_id):
        return {
            "valid": False,
            "reason": "Identificativo chunk non corrispondente",
        }

    if payload.get("pec_id") != pec_id:
        return {
            "valid": False,
            "reason": "PEC Qdrant non corrispondente",
        }

    if attachment_path:
        root = Path(archive_path).resolve()
        original = (root / attachment_path).resolve()

        if not original.is_relative_to(root):
            return {
                "valid": False,
                "reason": "Percorso allegato non consentito",
            }

        expected_hash = attachment_hash
    else:
        original = Path(markdown_path).resolve()
        expected_hash = markdown_hash

    if not original.is_file():
        return {
            "valid": False,
            "reason": "Documento originale non trovato",
        }

    if expected_hash:
        current_hash = sha256_file(original)

        if current_hash != expected_hash:
            return {
                "valid": False,
                "reason": "Hash del documento non corrispondente",
            }

    if attachment_path and source_hash != attachment_hash:
        return {
            "valid": False,
            "reason": "Estrazione non allineata al file",
        }

    return {
        "valid": True,
        "document_id": db_document_id,
        "pec_id": pec_id,
        "original_path": str(original),
        "chunk_id": chunk_id,
        "excerpt": payload.get("text", "")[:500],
    }


def verify_citations(answer, sources):
    cited_ids = extract_citations(answer)

    source_map = {
        source["source_id"]: source
        for source in sources
    }

    qdrant = QdrantClient(
        url="http://localhost:6333"
    )

    results = []

    with get_connection() as conn:
        for citation_id in cited_ids:
            source = source_map.get(citation_id)

            if source is None:
                results.append({
                    "citation": citation_id,
                    "valid": False,
                    "reason": "Citazione non presente nelle fonti",
                })
                continue

            verification = verify_source(
                conn,
                qdrant,
                source,
            )

            results.append({
                "citation": citation_id,
                **verification,
            })

    return results
