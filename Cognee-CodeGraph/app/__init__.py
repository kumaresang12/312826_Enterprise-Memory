"""Cognee-CodeGraph — SDK-coupled sidecar for code-aware graphs.

Sister service to Cognee-Migration. Same architectural rule applies:
this service is one of the very few modules in the IH stack allowed
to ``import cognee``, because it builds the graph in-process. The
HTTP-only Cognee-Service proxy must NOT acquire SDK imports.

Scope:

* Ingest a GitHub repository (or local checkout) of source code.
* Parse Python / JavaScript / TypeScript / Java with tree-sitter,
  extracting functions, classes, imports, and within-repo call
  references.
* Persist the result as a knowledge graph in cognee, reusing
  ``cognee.shared.CodeGraphEntities`` so the rest of cognee's
  retrieval stack (CodeSummary vectors, ``visualize_graph``, …) works
  out of the box.
* Answer impact-analysis queries via reverse-edge BFS over the graph.
* Synthesise fix plans by feeding the impacted subgraph into an LLM
  and labelling each step with the edge path that justified it.

See ``README.md`` for the launch order and demo script.
"""
