"""Code-repo ingestion helpers for Enterprise Memory (HTTP-proxy model).

EM stays a thin HTTP proxy to the upstream cognee server. The code
path does NOT import the cognee SDK: EM clones a git repo
(``services/repo_loader.py``, GitPython only) and uploads the walked
source files through the SAME upstream ``/add`` + ``/cognify`` proxy
that documents use, into the dataset named after the collection.

So documents and code share one collection/dataset and one cognify,
and EM needs neither the cognee venv nor the LiteLLM patches.
"""
