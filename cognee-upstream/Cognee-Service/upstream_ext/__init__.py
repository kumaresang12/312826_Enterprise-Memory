"""SDK-side wrapper endpoints mounted onto the upstream cognee app.

This package is the ONE place in the stack that imports the cognee SDK
for the structural code-graph. It is loaded by ``run_upstream_cognee.py``
*after* ``cognee.api.client`` is importable and mounted onto the running
FastAPI app, so siblings (Enterprise-Memory, etc.) can stay SDK-free and
reach these capabilities over plain HTTP.

Modules:

* ``code_entities`` — extra ``DataPoint`` subclasses (TestSymbol /
  ApiRoute / ConfigKey) layered on top of
  ``cognee.shared.CodeGraphEntities``.
* ``code_router`` — ``/api/v1/code/datapoints`` wrapper over
  ``cognee.tasks.storage.add_data_points`` (+ optional ``summarize_code``).
"""
