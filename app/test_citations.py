
import argparse

from app.ask_pec import ask
from app.citations import verify_citations


def main():
    parser = argparse.ArgumentParser(
        description="Test citazioni RAG PEC"
    )

    parser.add_argument("question")
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
    )

    args = parser.parse_args()

    answer, sources = ask(
        args.question,
        args.top_k,
    )

    print("\n=== RISPOSTA ===")
    print(answer)

    print("\n=== VERIFICA CITAZIONI ===")

    results = verify_citations(
        answer,
        sources,
    )

    if not results:
        print("Nessuna citazione presente nella risposta")

    for result in results:
        citation = result["citation"]

        if result["valid"]:
            print(f"\n[{citation}] VERIFICATA")
            print(f"PEC: {result['pec_id']}")
            print(
                f"Originale: "
                f"{result['original_path']}"
            )
            print(
                f"Chunk: {result['chunk_id']}"
            )
            print(
                f"Estratto: {result['excerpt']}"
            )
        else:
            print(f"\n[{citation}] NON VALIDA")
            print(f"Motivo: {result['reason']}")

    invalid = [
        r for r in results
        if not r["valid"]
    ]

    print("\n=== RIEPILOGO ===")
    print(f"Citazioni presenti: {len(results)}")
    print(f"Citazioni non valide: {len(invalid)}")


if __name__ == "__main__":
    main()
