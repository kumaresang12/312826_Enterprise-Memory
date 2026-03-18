"""
Configuration settings for Memory Spikes API
"""
import os

# Database Configuration
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://memory_user:memory_pass@localhost:5432/memory_db")

# API Configuration
API_TITLE = "Memory Spikes - Prompt Versioning API"
API_VERSION = "1.0.0"
API_DESCRIPTION = "Production-ready prompt library versioning with semantic versioning, instant rollbacks, and per-tenant pinning"

# CORS Configuration
CORS_ORIGINS = ["*"]
CORS_CREDENTIALS = True
CORS_METHODS = ["*"]
CORS_HEADERS = ["*"]

# Semantic Versioning Pattern
SEMVER_REGEX = r'^\d+\.\d+\.\d+$'
