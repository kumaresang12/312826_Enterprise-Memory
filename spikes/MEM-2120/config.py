"""Configuration for the MEM-2544 Solution & Asset Enrichment spike."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from this spike directory
_spike_env = Path(__file__).parent / ".env"
if _spike_env.exists():
    load_dotenv(_spike_env)

# --- Paths ---
SPIKE_DIR = Path(__file__).resolve().parent
DATA_DIR = SPIKE_DIR / "data"

# Solution satellite CSVs
SOLUTIONS_CSV_DIR = DATA_DIR / "Solutions"
PROD_READY_CSV = SOLUTIONS_CSV_DIR / "Prod_vw_ProdReadyST_20260302_1558.csv"
NARRATIVE_CSV = SOLUTIONS_CSV_DIR / "Prod_vw_STSolutionNarrative_20260302_1631.csv"
CSUITE_CSV = SOLUTIONS_CSV_DIR / "Prod_vw_STCSuite_20260302_1600.csv"
USP_CSV = SOLUTIONS_CSV_DIR / "Prod_vw_STUSP_20260302_1634.csv"
COMPONENTS_CSV = SOLUTIONS_CSV_DIR / "Prod_vw_STSolutionComponents_20260302_1638.csv"

# Asset mapping CSVs
ASSET_MAPPING_DIR = DATA_DIR / "Asset Journey-Solution Mapping"
SOLUTION_COMPONENT_CSV = ASSET_MAPPING_DIR / "SolutionComponent.csv"
ASSET_DETAILS_CSV = ASSET_MAPPING_DIR / "AssetDetails.csv"
ASSET_DESCRIPTION_CSV = ASSET_MAPPING_DIR / "Solutions Asset & Platform Element Description.csv"

# SA summaries (from Method One, used for LLM prompt context)
SA_SUMMARIES_DIR = (
    SPIKE_DIR.parent.parent
    / "src"
    / "reinvention_ai_enterprise_memory"
    / "data"
    / "method_one_summaries"
)

# Output directories
OUTPUT_DIR = SPIKE_DIR / "output"
SUMMARIES_DIR = OUTPUT_DIR / "summaries"
SOLUTION_RESPONSES_DIR = OUTPUT_DIR / "solution_responses"

# --- LLM (OpenAI-compatible API) ---
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_API_URL = os.getenv("LLM_API_URL", "https://api.openai.com")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o")

# --- Enterprise Memory ---
EM_BASE_URL = os.getenv(
    "EM_BASE_URL", "https://devops11.riai-le.accenture.com/riai/enterprise-memory"
)
EM_TENANT_ID = os.getenv("EM_TENANT_ID", "em_solutions")
EM_CLASSIFICATION_CONTEXT = os.getenv("EM_CLASSIFICATION_CONTEXT", "solutions")
EM_LANGUAGE = os.getenv("EM_LANGUAGE", "en")
EM_ACCESS_TOKEN = os.getenv("EM_ACCESS_TOKEN", "")

# --- Reinvention Console base URL (for DeepLink expansion) ---
CONSOLE_BASE_URL = os.getenv(
    "CONSOLE_BASE_URL", "https://reinventionconsole.accenture.com"
)
