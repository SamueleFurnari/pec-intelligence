# Script per ispezionare il file daticert.xml associato a un documento PEC
import argparse
import json
from pathlib import Path

from defusedxml import ElementTree as ET

from app.search_exact import get_connection



def find_daticert(document_id, archive_root):
    archive_root = Path(archive_root).expanduser().resolve()

    if not archive_root.is_dir():
        raise FileNotFoundError(
            f"Archivio non trovato: {archive_root}"
        )

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    p.received_at_utc,
                    p.unique_message_id,
                    a.relative_path
                FROM documents d
                JOIN pec_messages p
                  ON p.id = d.pec_id
                JOIN pec_attachments a
                  ON a.pec_id = p.id
                WHERE d.id = %s
                  AND a.saved_filename = 'daticert.xml'
            """, (document_id,))

            row = cur.fetchone()

    if not row:
        raise ValueError(
            f"daticert.xml non registrato "
            f"per documento {document_id}"
        )

    received_at, pec_id, relative_path = row

    year = str(received_at.year)

    # La cartella della PEC mantiene
    # l'identificativo utilizzato dall'archiviatore.
    pec_folder = pec_id.replace("/", "_")

    path = (
        archive_root
        / year
        / pec_folder
        / relative_path
    ).resolve()

    # Protezione contro percorsi che escono
    # dalla directory archivio.
    if not path.is_relative_to(archive_root):
        raise ValueError(
            "Percorso allegato fuori dall'archivio"
        )

    if not path.is_file():
        raise FileNotFoundError(
            f"File non trovato: {path}"
        )

    return path



def inspect_xml(path):
    root = ET.parse(path).getroot()

    elements = []

    for element in root.iter():
        tag = element.tag.split("}")[-1]

        text = (
            element.text.strip()
            if element.text and element.text.strip()
            else None
        )

        elements.append({
            "tag": tag,
            "attributes": dict(element.attrib),
            "text": text,
        })

    return {
        "root_tag": root.tag,
        "elements": elements,
    }



def main():
    parser = argparse.ArgumentParser(
        description="Ispezione daticert.xml PEC"
    )

    parser.add_argument(
        "--document-id",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--archive-root",
        type=Path,
        required=True,
        help="Percorso della cartella archive",
    )

    args = parser.parse_args()

    path = find_daticert(
        args.document_id,
        args.archive_root,
    )

    result = inspect_xml(path)

    print("Documento:", args.document_id)
    print("File:", path)

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
    ))



if __name__ == "__main__":
    main()
