"""Spike-level pytest configuration.

Disables LLM evidence condensation during tests so the suite doesn't make
real LiteLLM proxy calls and stays fast.
"""

import os

os.environ.setdefault("EVIDENCE_CONDENSATION_ENABLED", "false")
