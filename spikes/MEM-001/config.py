"""
Configuration for Milvus spike experiments.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Milvus connection settings
MILVUS_HOST = os.getenv("MILVUS_HOST", "localhost")
MILVUS_PORT = int(os.getenv("MILVUS_PORT", "19530"))

# Test configuration
VECTOR_DIMENSION = int(os.getenv("VECTOR_DIMENSION", "128"))
NUM_TENANTS = int(os.getenv("NUM_TENANTS", "3"))
VECTORS_PER_TENANT = int(os.getenv("VECTORS_PER_TENANT", "10000"))

# Index configuration
INDEX_TYPE = os.getenv("INDEX_TYPE", "IVF_FLAT")  # Options: IVF_FLAT, HNSW, FLAT
INDEX_PARAMS = {
    "IVF_FLAT": {"nlist": 1024},
    "HNSW": {"M": 16, "efConstruction": 200},
    "FLAT": {}
}

# Search parameters
SEARCH_PARAMS = {
    "IVF_FLAT": {"nprobe": 10},
    "HNSW": {"ef": 64},
    "FLAT": {}
}

# Collection naming
COLLECTION_PREFIX = "tenant_"
