"""Render an impact subgraph as a self-contained vis-network HTML page.

This is the "evidence panel" UI: a small focused visualization
covering only the nodes the BFS traversal touched (≤ ``max_nodes``).
Cognee's native ``visualize_graph()`` renders the ENTIRE dataset —
useful for the overview iframe — but for the fix-plan evidence we
want just the traversed slice, with the seed clearly highlighted.

Design choices
--------------

* Self-contained HTML — pulls vis-network from a CDN, no
  build step, no static-files mount. Works inside an iframe.
* No physics tuning fancy stuff — at this size (≤ 50 nodes) the
  defaults converge in ≈ 1s.
* Seed nodes use a distinct shape (``star``); impacted nodes use
  ``box`` shapes coloured by edge-distance from the closest seed.
* Edges are labelled with their type (``calls``, ``imports``, …)
  so a reviewer can see the dependency type at a glance.
* Hover shows the file path + the source snippet preview (first ~6
  lines stored on the SubgraphNode).
"""

from __future__ import annotations

import html
import json
from typing import Iterable

from app.models.responses import Subgraph, SubgraphEdge, SubgraphNode


def render_subgraph_html(
    title: str,
    subgraph: Subgraph,
    highlight_path: Iterable[str] | None = None,
) -> str:
    """Build a complete HTML page that renders ``subgraph``.

    ``highlight_path`` lets the fix-plan UI emphasise one particular
    chain from seed -> impacted node when the user clicks a step.
    Pass the chain of node IDs; matching edges are drawn thicker.
    """
    path_set = set(highlight_path or [])
    vis_nodes = [_vis_node(n, path_set) for n in subgraph.nodes]
    vis_edges = [_vis_edge(e, path_set) for e in subgraph.edges]

    nodes_json = json.dumps(vis_nodes, ensure_ascii=False)
    edges_json = json.dumps(vis_edges, ensure_ascii=False)
    safe_title = html.escape(title or "Impact subgraph")

    return _HTML_TEMPLATE.replace("__TITLE__", safe_title) \
        .replace("__NODES__", nodes_json) \
        .replace("__EDGES__", edges_json)


# ── Helpers ────────────────────────────────────────────────────────


_SHAPE_BY_TYPE: dict[str, str] = {
    "FunctionDefinition": "box",
    "ClassDefinition": "ellipse",
    "CodeFile": "database",
    "ImportStatement": "triangle",
    "Repository": "diamond",
}

# Edge type -> vis-network arrow + colour-hint. We deliberately don't
# fix colors; vis-network's defaults read well in light AND dark mode.
_EDGE_DASHES: dict[str, bool] = {
    "imports": True,
    "defines": True,
    "part_of": True,
}


def _vis_node(node: SubgraphNode, path_set: set[str]) -> dict:
    shape = _SHAPE_BY_TYPE.get(node.type, "box")
    if node.role == "seed":
        shape = "star"

    label = node.name
    if node.type == "FunctionDefinition" and node.file_path:
        label = f"{node.name}()"

    tooltip_lines = [
        f"<b>{html.escape(node.type)}</b>: {html.escape(node.name)}",
    ]
    if node.file_path:
        tooltip_lines.append(
            f"<i>{html.escape(node.file_path)}</i>"
        )
    if node.language:
        tooltip_lines.append(
            f"language: {html.escape(node.language)}"
        )
    tooltip_lines.append(f"distance: {node.distance}")
    if node.source_preview:
        tooltip_lines.append("<pre style='white-space: pre-wrap;'>"
                             f"{html.escape(node.source_preview)}</pre>")

    return {
        "id": node.id,
        "label": label,
        "shape": shape,
        "title": "<div style='max-width: 480px;'>"
                 + "<br/>".join(tooltip_lines)
                 + "</div>",
        "group": node.role,
        "level": node.distance,
        "borderWidth": 3 if node.id in path_set else 1,
        "font": {
            "size": 16 if node.role == "seed" else 14,
            "bold": node.role == "seed",
        },
    }


def _vis_edge(edge: SubgraphEdge, path_set: set[str]) -> dict:
    in_path = edge.source in path_set and edge.target in path_set
    return {
        "from": edge.source,
        "to": edge.target,
        "label": edge.type,
        "arrows": "to",
        "dashes": _EDGE_DASHES.get(edge.type, False),
        "width": 3 if in_path else 1,
        "font": {"align": "middle", "size": 11},
        "smooth": {"enabled": True, "type": "dynamic"},
    }


_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>__TITLE__</title>
  <script type="text/javascript"
          src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
  <style>
    html, body { margin: 0; padding: 0; height: 100%; font-family:
      -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    #graph { width: 100%; height: 100vh; }
    #title { position: absolute; top: 8px; left: 12px; z-index: 10;
             font-size: 14px; font-weight: 600; padding: 4px 10px;
             border-radius: 6px; background: rgba(255, 255, 255, 0.75); }
    @media (prefers-color-scheme: dark) {
      #title { background: rgba(0, 0, 0, 0.55); color: #f4f4f4; }
    }
    #legend { position: absolute; bottom: 8px; left: 12px; z-index: 10;
              font-size: 11px; line-height: 1.5; padding: 6px 10px;
              border-radius: 6px; background: rgba(255, 255, 255, 0.75); }
    @media (prefers-color-scheme: dark) {
      #legend { background: rgba(0, 0, 0, 0.55); color: #f4f4f4; }
    }
  </style>
</head>
<body>
  <div id="title">__TITLE__</div>
  <div id="graph"></div>
  <div id="legend">
    <div><b>shapes</b>: star = seed &middot; box = function &middot;
      ellipse = class &middot; database = file</div>
    <div><b>edges</b>: solid = call &middot; dashed = import / defines</div>
    <div>thick border / line = highlighted evidence path</div>
  </div>
  <script>
    const nodes = new vis.DataSet(__NODES__);
    const edges = new vis.DataSet(__EDGES__);
    const container = document.getElementById("graph");
    const data = { nodes: nodes, edges: edges };
    const options = {
      nodes: {
        shadow: false,
      },
      edges: {
        shadow: false,
        color: { inherit: "from" },
      },
      groups: {
        seed: { color: { border: "#d97706", background: "#fbbf24" } },
        impacted: { },
      },
      physics: {
        solver: "forceAtlas2Based",
        stabilization: { iterations: 250 },
      },
      interaction: {
        hover: true,
        tooltipDelay: 120,
        navigationButtons: true,
        keyboard: true,
      },
    };
    new vis.Network(container, data, options);
  </script>
</body>
</html>
"""
