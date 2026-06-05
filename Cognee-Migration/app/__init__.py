"""Cognee-Migration — SDK-coupled sidecar.

This service is the **only** module in the IH stack allowed to
``import cognee``. It exists so that:

* ``Cognee-Service`` can stay a pure HTTP proxy with zero SDK
  imports (its architectural contract).
* Operations that require the cognee Python API — currently
  relational-DB → graph migration and raw graph-data introspection
  for visualisation — still have a clean HTTP home.

See ``README.md`` for the scope boundary diagram and launch order.
"""
