#!/usr/bin/env python3
import requests

TOKEN = open("/Users/nitin.joseph/312826_Enterprise-Memory/.token").read().strip()
BASE = "http://localhost:8000/v1/retrieval"
HEADERS = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
    "tenant-id": "emtenant1",
    "classification-context": "method1",
    "language": "en",
}

queries = [
    ("SAP ERP modernization", "SAP ERP modernization"),
    ("cloud security identity management enterprise", "Identity & Security"),
    ("What are the steps to implement SAP Core?", "SAP Core plan steps"),
    ("generative AI agent delivery implementation steps", "GenAI plan steps"),
    ("cloud data platform modernization lakehouse migration", "Data Platform"),
]

for q, label in queries:
    resp = requests.post(BASE, headers=HEADERS, json={
        "search_query": q, "chunk_limit": 3, "method_one_retrieval": True
    })
    d = resp.json()
    if "detail" in d:
        print(f"AUTH ERROR: {d['detail']}")
        break
    print(f"\n=== {label} ===")
    print(f"Query: \"{q}\"")
    for c in d["chunks"]:
        print(f"  [{c['source_id']}] {c['similarity_percentage']:.1f}%  {c['chunk_text'][:130]}")
