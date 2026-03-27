"""Configuration for the SA ingestion pipeline."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from this spike directory
_spike_env = Path(__file__).parent / ".env"
if _spike_env.exists():
    load_dotenv(_spike_env)

# --- Paths ---
# Data lives in the method1 spike root, several levels up from this spike location
# MEM-2543/ → spikes/ → 312826_Enterprise-Memory/ → repos/ → method1/
_METHOD1_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
SA_JSON_DIR = _METHOD1_ROOT / "data" / "raw" / "standard_approaches" / "jsons"
METHOD_JSON_DIR = _METHOD1_ROOT / "data" / "raw" / "methods"
OUTPUT_DIR = Path(__file__).parent / "output"
SUMMARIES_DIR = OUTPUT_DIR / "summaries"
DISCRIMINATIVE_SUMMARIES_DIR = OUTPUT_DIR / "summaries-discriminative"
PLANS_DIR = OUTPUT_DIR / "plans"

# --- LLM (OpenAI-compatible API, routed via LiteLLM in production) ---
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_API_URL = os.getenv("LLM_API_URL", "https://api.openai.com")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o")

# --- Enterprise Memory ---
EM_BASE_URL = os.getenv(
    "EM_BASE_URL", "https://devops11.riai-le.accenture.com/riai/enterprise-memory"
)
EM_TENANT_ID = os.getenv("EM_TENANT_ID", "em_methodone")
EM_CLASSIFICATION_CONTEXT = os.getenv("EM_CLASSIFICATION_CONTEXT", "guidelines")
EM_LANGUAGE = os.getenv("EM_LANGUAGE", "en")
EM_ACCESS_TOKEN = os.getenv("EM_ACCESS_TOKEN", "")
