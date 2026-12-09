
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

deployment = os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT"]

print("=== TEST AZURE OPENAI ===")
print(f"Endpoint: {endpoint}")
print(f"Deployment: {deployment}")

response = client.responses.create(
    model=deployment,
    input="Spiega in una frase che cosa significa PEC.",
    max_output_tokens=300,
)

print("\nRisposta:")
print(response.output_text)

print("\nConnessione Azure OpenAI: OK")
