
import argparse
from pathlib import Path

from docling.document_converter import DocumentConverter


def main():
    parser = argparse.ArgumentParser(
        description="Test estrazione documenti con Docling"
    )

    parser.add_argument(
        "file",
        type=Path,
        help="Percorso del documento da convertire"
    )

    args = parser.parse_args()
    input_file = args.file

    if not input_file.is_file():
        raise FileNotFoundError(
            f"File non trovato: {input_file}"
        )

    supported = {".pdf", ".docx", ".xlsx", ".pptx"}

    if input_file.suffix.lower() not in supported:
        raise ValueError(
            f"Formato non supportato: {input_file.suffix}"
        )

    output_file = input_file.with_name(
        f"{input_file.name}_extracted.md"
    )

    print("=== TEST DOCLING ===")
    print(f"Documento: {input_file}")
    print(f"Formato: {input_file.suffix.lower()}")

    converter = DocumentConverter()

    result = converter.convert(str(input_file))

    markdown = result.document.export_to_markdown()

    output_file.write_text(
        markdown,
        encoding="utf-8"
    )

    print(f"\nEstrazione completata: {output_file}")
    print(f"Caratteri estratti: {len(markdown)}")

    print("\n=== ANTEPRIMA ===")
    print(markdown[:1000])


if __name__ == "__main__":
    main()
