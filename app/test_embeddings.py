
import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

endpoint = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")

client = OpenAI(
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
    base_url=f"{endpoint}/openai/v1/",
    timeout=30.0,
    max_retries=1,
)

deployment = os.environ[
    "AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
]

print("=== TEST AZURE OPENAI EMBEDDINGS ===")
print(f"Endpoint: {endpoint}")
print(f"Deployment: {deployment}")

response = client.embeddings.create(
    model=deployment,
    input=(
        "Richiesta di allaccio del contatore "
        "per una nuova fornitura elettrica."
    ),
)

vector = response.data[0].embedding

print("\nEmbedding generato correttamente!")
print(f"Dimensione vettore: {len(vector)}")
print(f"Primi 5 valori: {vector[:5]}")

print("\nTest embeddings: OK")
