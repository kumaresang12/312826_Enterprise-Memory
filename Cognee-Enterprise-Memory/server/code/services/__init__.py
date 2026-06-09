"""Pure-Python code-repo helpers (no cognee SDK).

Two ingestion paths share these helpers, both SDK-free:

* :mod:`repo_loader` — clones a git repo and walks its source files.

* Text path (``/repos``) — uploads the walked files to the upstream
  cognee server through EM's existing ``/add`` + ``/cognify`` proxy.

* Structural path (``/codify``) — :mod:`language_adapters` (tree-sitter)
  parse each file into a ``ParsedFile``; :mod:`graph_builder` resolves
  symbols into JSON node/edge dicts; the dicts are POSTed to the upstream
  ``/api/v1/code/datapoints`` wrapper which rebuilds cognee DataPoints
  and calls ``add_data_points``. No cognee import happens in EM.
"""
