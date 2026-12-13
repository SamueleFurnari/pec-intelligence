
import os

from dotenv import load_dotenv
from llama_index.embeddings.azure_openai import AzureOpenAIEmbedding

load_dotenv()

# Function to get the Azure OpenAI embedding model instance
def get_embedding_model():
    return AzureOpenAIEmbedding(
        model="text-embedding-3-small",
        deployment_name=os.environ[
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
        ],
        azure_endpoint=os.environ[
            "AZURE_OPENAI_ENDPOINT"
        ],
        api_key=os.environ[
            "AZURE_OPENAI_API_KEY"
        ],
        api_version=os.environ[
            "AZURE_OPENAI_API_VERSION"
        ],
    )
