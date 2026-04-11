"""Centralized configuration for MEM-2120 ARC spike."""

import os
from pathlib import Path

from dotenv import load_dotenv

SPIKE_DIR = Path(__file__).resolve().parent
_env_file = SPIKE_DIR / ".env"
if _env_file.exists():
    load_dotenv(_env_file)

# --- Paths ---
DATA_DIR = SPIKE_DIR / "data"
OUTPUT_DIR = SPIKE_DIR / "output"
SOLUTION_DOCS_DIR = OUTPUT_DIR / "solution_documents"
ASSET_DOCS_DIR = OUTPUT_DIR / "asset_documents"
COMPANIONS_DIR = OUTPUT_DIR / "companions"
INDEXES_DIR = OUTPUT_DIR / "indexes"
ASSET_CATALOG_PATH = OUTPUT_DIR / "asset_catalog.json"
ASSET_FILES_DIR = OUTPUT_DIR / "assets"

# --- Source data files ---
PROD_READY_CSV = DATA_DIR / "Solutions" / "Prod_vw_ProdReadyST_20260302_1558.csv"
NARRATIVE_CSV = DATA_DIR / "Solutions" / "Prod_vw_STSolutionNarrative_20260302_1631.csv"
CSUITE_CSV = DATA_DIR / "Solutions" / "Prod_vw_STCSuite_20260302_1600.csv"
USP_CSV = DATA_DIR / "Solutions" / "Prod_vw_STUSP_20260302_1634.csv"
COMPONENTS_CSV = DATA_DIR / "Solutions" / "Prod_vw_STSolutionComponents_20260302_1638.csv"
ECOSYSTEM_CSV = DATA_DIR / "Solutions" / "Prod_vw_STEcoSystem_20260302_1624.csv"
SUSTAINABILITY_CSV = DATA_DIR / "Solutions" / "Prod_vw_STSustainability_20260302_1635.csv"
ST360_CSV = DATA_DIR / "Solutions" / "Prod_vw_vw_ST360_20260302_1626.csv"
CLIENT_STORIES_CSV = DATA_DIR / "Solutions" / "Prod_vw_STClientStoriesPresentations_20260302_1633.csv"
THOUGHT_LEADERSHIP_CSV = DATA_DIR / "Solutions" / "Prod_vw_STThoughtLeadership_20260302_1630.csv"
BPM_CSV = DATA_DIR / "Solutions" / "Prod_vw_STBPM_20260302_1602.csv"
CLIENT_JOURNEY_CSV = DATA_DIR / "Solutions" / "Prod_vw_STClientJouney_20260302_1638.csv"
CUSTOM_CSV = DATA_DIR / "Solutions" / "Prod_vw_STCustom_20260302_1642.csv"
EXPERTS_CSV = DATA_DIR / "Solutions" / "Prod_vw_STExperts_20260302_1642.csv"

SOLUTION_COMPONENT_CSV = DATA_DIR / "Asset Journey-Solution Mapping" / "SolutionComponent.csv"
ASSET_DETAILS_CSV = DATA_DIR / "Asset Journey-Solution Mapping" / "AssetDetails.csv"
ASSET_DESCRIPTION_CSV = DATA_DIR / "Asset Journey-Solution Mapping" / "Solutions Asset & Platform Element Description.csv"
MAPPING_XLSX = DATA_DIR / "Asset Journey-Solution Mapping" / "Asset Journey_Solution & Assets Mapping.xlsx"
FEATURED_XLSX = DATA_DIR / "Asset Journey-Solution Mapping" / "Featured_Asset_Extract.xlsx"
ASSET_EXTRACT_XLSX = DATA_DIR / "Assets Extract" / "Prod Asset Attribute Data 6March2026.xlsx"

# --- EM API ---
EM_BASE_URL = os.getenv("EM_BASE_URL", "http://localhost:8002")
EM_TENANT_ID = os.getenv("EM_TENANT_ID", "em_arc")
EM_CLASSIFICATION_CONTEXT = os.getenv("EM_CLASSIFICATION_CONTEXT", "arc")
EM_LANGUAGE = os.getenv("EM_LANGUAGE", "en")
EM_ACCESS_TOKEN = os.getenv("EM_ACCESS_TOKEN", "")

# --- LiteLLM proxy ---
LITELLM_PROXY_URL = os.getenv("LITELLM_PROXY_URL", "http://localhost:4000")
LITELLM_API_KEY = os.getenv("LITELLM_API_KEY", "")
LITELLM_LLM_MODEL = os.getenv("LITELLM_LLM_MODEL", "qwen.qwen3-next-80b-a3b")
LITELLM_TEAM_ID = os.getenv("LITELLM_TEAM_ID", "")
# Set to "false" to skip LLM condensation (e.g. in CI / unit tests)
EVIDENCE_CONDENSATION_ENABLED = os.getenv("EVIDENCE_CONDENSATION_ENABLED", "true").lower() == "true"

# --- Console ---
CONSOLE_BASE_URL = os.getenv("CONSOLE_BASE_URL", "https://reinventionconsole.accenture.com")

# --- Document generation ---
MAX_SECTION_CHARS = 3000
MAX_DISCOVERY_CHARS = 5000
MAX_ECOSYSTEM_CHARS = 15000
MAX_SUSTAINABILITY_CHARS = 15000
MAX_COMPONENTS_CHARS = 20000
MAX_ASSETS_SECTION_CHARS = 1500
EVIDENCE_TARGET_CHARS = 10000

# --- Companion data budget ---
COMPANION_BUDGET_CHARS = 40000
ASSETS_TRUNCATE_LIMIT = 15
