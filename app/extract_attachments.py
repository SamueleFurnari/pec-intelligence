
import argparse
import hashlib
import importlib.metadata
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from docling.document_converter import DocumentConverter

load_dotenv()

SUPPORTED = {".pdf", ".docx"}


def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=True,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


# Limit non corrisponde ad un TOP ma indica il numero
# di documenti totali da elaborare: questo significa che
# se limit è 7, i primi 7 sono già stati lavorati, allora
# il sistema cercherà i successivi 7 documenti che necessitano di estrazione.
def get_pending_documents(conn, limit: int):
    """
    Recupera soltanto PDF/DOCX che richiedono
    una nuova estrazione.

    Considera:
    - documenti mai elaborati;
    - documenti con estrazione fallita;
    - documenti invalidati dall'importatore;
    - documenti elaborati con una versione
      precedente di Docling.
    """

    version = importlib.metadata.version("docling")

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                d.id,
                a.id,
                p.archive_path,
                a.relative_path,
                a.file_sha256
            FROM documents d
            JOIN pec_attachments a
                ON a.id = d.attachment_id
            JOIN pec_messages p
                ON p.id = d.pec_id
            WHERE (
                LOWER(a.saved_filename) LIKE '%%.pdf'
                OR LOWER(a.saved_filename) LIKE '%%.docx'
            )
            AND (
                d.extraction_status <> 'completed'
                OR d.extraction_engine IS DISTINCT FROM 'docling'
                OR d.extraction_version IS DISTINCT FROM %s
                OR d.source_sha256 IS DISTINCT FROM a.file_sha256
            )
            ORDER BY d.id
            LIMIT %s
            """,
            (version, limit),
        )

        return cur.fetchall()



def update_document(
    conn,
    document_id,
    attachment_id,
    text,
    source_hash,
    status,
    engine_version,
):
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE documents
                SET
                    extracted_text = %s,
                    extraction_status = %s,
                    extraction_engine = 'docling',
                    extraction_version = %s,
                    source_sha256 = %s
                WHERE id = %s
                  AND attachment_id = %s
                """,
                (
                    text,
                    status,
                    engine_version,
                    source_hash,
                    document_id,
                    attachment_id,
                ),
            )

            cur.execute(
                """
                UPDATE pec_attachments
                SET processing_status = %s
                WHERE id = %s
                """,
                (status, attachment_id),
            )


def main():
    parser = argparse.ArgumentParser(
        description="Estrazione allegati PEC con Docling"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Numero massimo di allegati da elaborare",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit deve essere maggiore di zero")

    converter = DocumentConverter()
    version = importlib.metadata.version("docling")

    completed = 0
    skipped = 0
    failed = 0

    with get_connection() as conn:
        documents = get_pending_documents(conn, args.limit)

        print(f"Allegati candidati: {len(documents)}")

        for (
            document_id,
            attachment_id,
            archive_path,
            relative_path,
            stored_hash,
        ) in documents:

            try:
                root = Path(archive_path).resolve()
                file_path = (root / relative_path).resolve()

                if not file_path.is_relative_to(root):
                    raise ValueError(
                        "Percorso allegato non consentito"
                    )

                if not file_path.is_file():
                    raise FileNotFoundError(file_path)

                current_hash = sha256_file(file_path)

                # Verifica se esiste già un'estrazione
                # valida per questo hash.
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            extraction_status,
                            source_sha256,
                            extraction_engine,
                            extraction_version
                        FROM documents
                        WHERE id = %s
                        """,
                        (document_id,),
                    )
                    status, old_hash, engine, old_version = (
                        cur.fetchone()
                    )

                if (
                    status == "completed"
                    and old_hash == current_hash
                    and engine == "docling"
                    and old_version == version
                ):
                    skipped += 1
                    print(f"[SKIP] {file_path.name}")
                    continue

                print(f"[EXTRACT] {file_path.name}")

                result = converter.convert(str(file_path))
                markdown = result.document.export_to_markdown()

                if not markdown.strip():
                    raise ValueError(
                        "Docling ha restituito testo vuoto"
                    )

                update_document(
                    conn=conn,
                    document_id=document_id,
                    attachment_id=attachment_id,
                    text=markdown,
                    source_hash=current_hash,
                    status="completed",
                    engine_version=version,
                )

                completed += 1
                print(
                    f"[OK] {file_path.name}: "
                    f"{len(markdown)} caratteri"
                )

            except Exception as exc:
                failed += 1
                print(
                    f"[ERRORE] {relative_path}: "
                    f"{type(exc).__name__}: {exc}"
                )

                # Conserviamo l'errore nello stato,
                # senza cancellare un'estrazione precedente.
                try:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            UPDATE pec_attachments
                            SET processing_status = 'failed'
                            WHERE id = %s
                            """,
                            (attachment_id,),
                        )
                except Exception as db_exc:
                    print(f"[ERRORE DB] {db_exc}")

    print("\n=== RIEPILOGO ===")
    print(f"Completati: {completed}")
    print(f"Saltati: {skipped}")
    print(f"Errori: {failed}")


if __name__ == "__main__":
    main()
