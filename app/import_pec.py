
import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from app.normalize_markdown import normalize_markdown

NORMALIZATION_VERSION = "markdown-html-v1"

load_dotenv()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def safe_attachment_path(pec_dir: Path, relative_path: str) -> Path:
    """Impedisce percorsi esterni alla directory PEC."""
    root = pec_dir.resolve()
    target = (root / relative_path).resolve()

    if not target.is_relative_to(root):
        raise ValueError(
            f"Percorso allegato non consentito: {relative_path}"
        )

    return target


def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "pec_intelligence"),
        user=os.getenv("POSTGRES_USER", "pec_user"),
        password=os.environ["POSTGRES_PASSWORD"],
    )


def import_message(conn, pec_dir: Path):
    metadata_file = pec_dir / "metadata.json"
    markdown_file = pec_dir / "message.md"

    if not markdown_file.is_file():
        raise FileNotFoundError(
            f"message.md mancante in {pec_dir}"
        )

    metadata = json.loads(
        metadata_file.read_text(encoding="utf-8-sig")
    )

    unique_id = metadata.get("uniqueMessageId")
    if not isinstance(unique_id, str) or not unique_id.strip():
        raise ValueError(
            f"uniqueMessageId mancante in {metadata_file}"
        )

    unique_id = unique_id.strip()

    recipients = []
    for field in ("from", "to", "cc"):
        for person in metadata.get(field, []):
            address = person.get("address", "").strip()
            if not address:
                continue

            recipients.append((
                field,
                person.get("name", ""),
                address,
            ))

    attachments = []
    for item in metadata.get("attachments", []):
        relative_path = item["relativePath"]
        path = safe_attachment_path(pec_dir, relative_path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Allegato mancante: {path}"
            )

        attachments.append({
            "original_name": item["originalFileName"],
            "saved_name": item["savedFileName"],
            "content_type": item.get("contentType"),
            "relative_path": relative_path,
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        })

    markdown_text = markdown_file.read_text(
        encoding="utf-8-sig"
    )
    markdown_hash = sha256_file(markdown_file)

    normalized_text = normalize_markdown(markdown_text)

    # Una transazione per ogni PEC.
    with conn.transaction():
        with conn.cursor() as cur:

            # 1. Inserimento o aggiornamento PEC.
            cur.execute(
                """
                INSERT INTO pec_messages (
                    unique_message_id,
                    subject,
                    received_at_utc,
                    archive_path,
                    markdown_path,
                    metadata_path,
                    markdown_sha256
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (unique_message_id)
                DO UPDATE SET
                    subject = EXCLUDED.subject,
                    received_at_utc = EXCLUDED.received_at_utc,
                    archive_path = EXCLUDED.archive_path,
                    markdown_path = EXCLUDED.markdown_path,
                    metadata_path = EXCLUDED.metadata_path,
                    markdown_sha256 = EXCLUDED.markdown_sha256,
                    updated_at = NOW()
                RETURNING id
                """,
                (
                    unique_id,
                    metadata.get("subject"),
                    metadata.get("receivedAtUtc"),
                    str(pec_dir.resolve()),
                    str(markdown_file.resolve()),
                    str(metadata_file.resolve()),
                    markdown_hash,
                ),
            )

            pec_id = cur.fetchone()[0]

            # 2. Aggiornamento destinatari.
            cur.execute(
                "DELETE FROM pec_recipients WHERE pec_id = %s",
                (pec_id,),
            )

            for recipient_type, name, address in recipients:
                cur.execute(
                    """
                    INSERT INTO pec_recipients (
                        pec_id,
                        recipient_type,
                        display_name,
                        email_address
                    )
                    VALUES (%s, %s, %s, %s)
                    """,
                    (pec_id, recipient_type, name, address),
                )

            # 3. Inserimento o aggiornamento allegati.
            imported_paths = []

            for item in attachments:
                cur.execute(
                    """
                    INSERT INTO pec_attachments (
                        pec_id,
                        original_filename,
                        saved_filename,
                        content_type,
                        file_size,
                        relative_path,
                        file_sha256
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (pec_id, relative_path)
                    DO UPDATE SET
                        original_filename = EXCLUDED.original_filename,
                        saved_filename = EXCLUDED.saved_filename,
                        content_type = EXCLUDED.content_type,
                        file_size = EXCLUDED.file_size,
                        file_sha256 = EXCLUDED.file_sha256,
                        processing_status =
                            CASE
                                WHEN pec_attachments.file_sha256
                                    IS DISTINCT FROM EXCLUDED.file_sha256
                                THEN 'pending'
                                ELSE pec_attachments.processing_status
                            END
                    RETURNING id
                    """,
                    (
                        pec_id,
                        item["original_name"],
                        item["saved_name"],
                        item["content_type"],
                        item["size"],
                        item["relative_path"],
                        item["sha256"],
                    ),
                )

                attachment_id = cur.fetchone()[0]

                # Se il file è cambiato, invalidiamo l'estrazione.
                cur.execute(
                    """
                    UPDATE documents
                    SET
                        extracted_text = NULL,
                        extraction_status = 'pending',
                        extraction_engine = NULL,
                        extraction_version = NULL,
                        source_sha256 = NULL
                    WHERE attachment_id = %s
                    AND source_sha256 IS DISTINCT FROM %s
                    """,
                    (attachment_id, item["sha256"]),
                )

                imported_paths.append(item["relative_path"])

                # Documento logico dell'allegato.
                cur.execute(
                    """
                    INSERT INTO documents (
                        pec_id,
                        attachment_id,
                        document_type
                    )
                    VALUES (%s, %s, 'attachment')
                    ON CONFLICT (attachment_id)
                    WHERE attachment_id IS NOT NULL
                    DO NOTHING
                    """,
                    (pec_id, attachment_id),
                )


            # 4. Documento logico del corpo PEC.
            cur.execute(
                """
                INSERT INTO documents (
                    pec_id,
                    document_type,
                    extracted_text,
                    normalized_text,
                    normalization_version,
                    extraction_status,
                    extraction_engine
                )
                VALUES (
                    %s,
                    'message',
                    %s,
                    %s,
                    %s,
                    'completed',
                    'markdown'
                )
                ON CONFLICT (pec_id)
                WHERE document_type = 'message'
                DO UPDATE SET
                    extracted_text = EXCLUDED.extracted_text,
                    normalized_text = EXCLUDED.normalized_text,
                    normalization_version =
                        EXCLUDED.normalization_version,
                    extraction_status = 'completed',
                    extraction_engine = 'markdown'
                """,
                (
                    pec_id,
                    markdown_text,
                    normalized_text,
                    NORMALIZATION_VERSION,
                ),
            )


            # 5. Rimozione allegati non più presenti.
            # Il vincolo ON DELETE CASCADE elimina anche
            # i documenti logici collegati.
            if imported_paths:
                cur.execute(
                    """
                    DELETE FROM pec_attachments
                    WHERE pec_id = %s
                      AND NOT (relative_path = ANY(%s))
                    """,
                    (pec_id, imported_paths),
                )
            else:
                cur.execute(
                    "DELETE FROM pec_attachments WHERE pec_id = %s",
                    (pec_id,),
                )

    return unique_id, len(attachments)


def main():
    parser = argparse.ArgumentParser(
        description="Importazione archivio PEC in PostgreSQL"
    )
    parser.add_argument(
        "archive",
        type=Path,
        help="Directory radice dell'archivio PEC",
    )
    args = parser.parse_args()

    archive = args.archive.resolve()

    if not archive.is_dir():
        raise FileNotFoundError(
            f"Archivio non trovato: {archive}"
        )

    files = sorted(archive.rglob("metadata.json"))

    print(f"PEC individuate: {len(files)}")

    imported = 0
    failed = 0

    # autocommit=True consente di gestire
    # esplicitamente una transazione per PEC.
    with get_connection() as conn:
        conn.autocommit = True

        for metadata_file in files:
            try:
                unique_id, attachment_count = import_message(
                    conn,
                    metadata_file.parent,
                )

                imported += 1
                print(
                    f"[OK] {unique_id} "
                    f"({attachment_count} allegati)"
                )

            except Exception as exc:
                failed += 1
                print(
                    f"[ERRORE] {metadata_file.parent}: "
                    f"{type(exc).__name__}: {exc}"
                )

    print("\n=== RISULTATO IMPORTAZIONE ===")
    print(f"Importate/aggiornate: {imported}")
    print(f"Errori: {failed}")


if __name__ == "__main__":
    main()
