
import json
import sys

from fastembed import SparseTextEmbedding


def main():
    request = json.load(sys.stdin)
    texts = request["texts"]

    if not isinstance(texts, list):
        raise ValueError("'texts' deve essere una lista")

    model = SparseTextEmbedding(
        model_name="Qdrant/bm25"
    )

    embeddings = []

    for embedding in model.embed(texts):
        embeddings.append({
            "indices": [
                int(value) for value in embedding.indices
            ],
            "values": [
                float(value) for value in embedding.values
            ],
        })

    json.dump(
        {"embeddings": embeddings},
        sys.stdout,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    main()
