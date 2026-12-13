
import argparse
import re
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag


def html_to_text(html: str) -> str:
    """
    Converte frammenti HTML in testo leggibile,
    preservando per quanto possibile le tabelle.
    """
    soup = BeautifulSoup(html, "html.parser")

    # Elimina elementi non utili al retrieval.
    for element in soup.find_all([
        "script", "style", "noscript", "iframe"
    ]):
        element.decompose()

    # Gestione delle immagini.
    for image in soup.find_all("img"):
        alt = image.get("alt", "").strip()
        image.replace_with(
            NavigableString(f" {alt} " if alt else " ")
        )

    # Gestione delle tabelle.
    for table in soup.find_all("table"):
        lines = []

        for row in table.find_all("tr"):
            cells = row.find_all(
                ["th", "td"],
                recursive=False
            )

            values = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            if any(values):
                lines.append(" | ".join(values))

        table.replace_with(
            NavigableString(
                "\n" + "\n".join(lines) + "\n"
            )
        )

    # Conserva i collegamenti HTTP/HTTPS.
    for link in soup.find_all("a"):
        label = link.get_text(" ", strip=True)
        href = link.get("href", "")

        if href.startswith(("http://", "https://")):
            value = (
                f"{label} ({href})"
                if label and label != href
                else href
            )
        else:
            value = label

        link.replace_with(NavigableString(value))

    # Interruzioni di riga.
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))

    for tag in list(soup.find_all([
        "p", "div", "section", "article",
        "h1", "h2", "h3", "h4", "li"
    ])):
        if tag.parent is not None:
            tag.insert_before(NavigableString("\n"))
            tag.insert_after(NavigableString("\n"))

    return soup.get_text(separator="", strip=False)


def normalize_markdown(content: str) -> str:
    """
    Normalizza Markdown con HTML incorporato.

    Non modifica il file originale.
    """

    # Rimuove BOM e normalizza i fine riga.
    text = content.lstrip("\ufeff")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Converte il markup HTML.
    text = html_to_text(text)

    # Elimina spazi e tabulazioni superflui,
    # preservando le interruzioni di riga.
    lines = [
        re.sub(r"[ \t]+", " ", line).strip()
        for line in text.splitlines()
    ]

    text = "\n".join(lines)

    # Riduce le righe vuote consecutive.
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def main():
    parser = argparse.ArgumentParser(
        description="Normalizzazione Markdown PEC"
    )

    parser.add_argument(
        "file",
        type=Path,
        help="Percorso del file message.md"
    )

    args = parser.parse_args()

    source = args.file.resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if source.name.lower() != "message.md":
        parser.error(
            "Il file deve essere un message.md"
        )

    content = source.read_text(encoding="utf-8-sig")

    normalized = normalize_markdown(content)

    # Scriviamo un file di test separato.
    output = source.with_name("message_normalized.md")

    if output.exists():
        raise FileExistsError(
            f"Il file di output esiste già: {output}"
        )

    output.write_text(
        normalized,
        encoding="utf-8"
    )

    print("=== NORMALIZZAZIONE PEC ===")
    print(f"Originale: {source}")
    print(f"Normalizzato: {output}")
    print(f"Caratteri originali: {len(content)}")
    print(f"Caratteri normalizzati: {len(normalized)}")

    print("\n=== ANTEPRIMA ===")
    print(normalized[:1500])


if __name__ == "__main__":
    main()
