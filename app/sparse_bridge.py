# Ponte fra processo principale e processo con FastEmbed per generare embeddings sparsi
# Utilizza un ambiente virtuale dedicato per il worker sparse e comunica tramite stdin/stdout
import json
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SPARSE_PYTHON = (
    PROJECT_ROOT
    / ".venv-sparse"
    / "Scripts"
    / "python.exe"
)


def generate_sparse_embeddings(texts):
    if not SPARSE_PYTHON.is_file():
        raise FileNotFoundError(
            f"Ambiente sparse non trovato: {SPARSE_PYTHON}"
        )

    request = json.dumps(
        {"texts": texts},
        ensure_ascii=False,
    )

    result = subprocess.run(
        [
            str(SPARSE_PYTHON),
            "-m",
            "app.sparse_worker",
        ],
        input=request,
        text=True,
        encoding="utf-8",
        capture_output=True,
        cwd=PROJECT_ROOT,
        timeout=120,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Errore FastEmbed:\n"
            + result.stderr[-3000:]
        )

    response = json.loads(result.stdout)
    embeddings = response["embeddings"]

    if len(embeddings) != len(texts):
        raise ValueError(
            "Numero embeddings diverso dai testi"
        )

    return embeddings
