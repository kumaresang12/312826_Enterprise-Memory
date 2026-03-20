import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --- AI Provider ---
AI_PROVIDER = os.getenv("AI_PROVIDER", "openai")  # "openai" or "litellm"

# --- OpenAI (direct) ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_API_URL = os.getenv("OPENAI_API_URL", "https://api.openai.com")

# --- LiteLLM Proxy (for AWS Bedrock) ---
LITELLM_PROXY_URL = os.getenv("LITELLM_PROXY_URL", "http://localhost:4001")
LITELLM_MASTER_KEY = os.getenv("LITELLM_MASTER_KEY", "")

# --- Provider-resolved settings ---
if AI_PROVIDER == "openai":
    EMBEDDING_MODEL = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS = 1536
    LLM_MODEL = "gpt-4o-mini"
    API_BASE_URL = OPENAI_API_URL
    API_KEY = OPENAI_API_KEY
else:  # litellm
    EMBEDDING_MODEL = "cohere-embed-multilingual-v3"
    EMBEDDING_DIMENSIONS = 1024
    LLM_MODEL = "bedrock-claude"
    API_BASE_URL = LITELLM_PROXY_URL
    API_KEY = LITELLM_MASTER_KEY

EMBEDDING_BATCH_SIZE = 128
EMBEDDING_MAX_CHARS = 20_000

# --- Milvus ---
MILVUS_URL = os.getenv("MILVUS_URL", "http://localhost:19531")
MILVUS_TOKEN = os.getenv("MILVUS_TOKEN", "root:Milvus")
MILVUS_DB = os.getenv("MILVUS_DB", "default")

# HNSW index params
HNSW_M = 16
HNSW_EF_CONSTRUCTION = 256
HNSW_METRIC_TYPE = "IP"

# Collection names
COLLECTION_METHODS = "methods"
COLLECTION_STANDARD_APPROACHES = "standard_approaches"

# --- Data ---
_data_dir_env = os.getenv("DATA_DIR")
if _data_dir_env:
    DATA_DIR = Path(_data_dir_env)
else:
    # parents[4] = project root (method1/), only works outside Docker
    DATA_DIR = Path(__file__).resolve().parents[4] / "data"

# --- Staging ---
SPIKE_ROOT = Path(__file__).resolve().parents[2]
STAGING_DIR = Path(os.getenv("STAGING_DIR", str(SPIKE_ROOT / "staging")))

# --- Cross-cutting threshold ---
CROSS_CUTTING_SA_THRESHOLD = 20
