# Cognee-GraphViz

Force-directed graph visualization for Cognee-CodeGraph datasets using **D3.js d3-force**.

## Features

- **D3 Force Simulation** — Barnes-Hut approximation (`θ=0.9`) for O(n log n) repulsive force calculation
- **Canvas 2D rendering** — handles hundreds of nodes at 60fps (no DOM overhead)
- **Live force tuning** — adjust charge strength and link distance with sliders
- **Interactive** — drag nodes, zoom/pan, click to inspect, search to filter
- **Minimap** — overview of the full graph with viewport indicator
- **Node detail panel** — shows type, file path, incoming/outgoing connections
- **Arrow edges** — directed graph with edge types labeled on hover

## Usage

1. Start Cognee-CodeGraph service (default `http://localhost:8000`)
2. Open `index.html` in any browser
3. Enter dataset name, optionally a seed symbol/file, click **Load Graph**

## Architecture

Single-file HTML application. No build step.

- **D3 v7** from CDN for force simulation + zoom/drag behaviors
- **Canvas 2D** for rendering (faster than SVG for large graphs)
- Connects to Cognee-CodeGraph API endpoints:
  - `POST /api/v1/code/impact` — focused subgraph from a seed
  - `GET /api/v1/code/graph/json` — full dataset graph

## Force Layout Parameters

| Parameter | Default | Effect |
|-----------|---------|--------|
| Charge strength | -200 | Repulsive force between nodes |
| Link distance | 60 | Target distance for connected nodes |
| Alpha decay | 0.02 | Simulation cooldown rate |
| Velocity decay | 0.3 | Node movement damping |
| Collision radius | nodeRadius + 2 | Prevents node overlap |
| Barnes-Hut theta | 0.9 | Force approximation accuracy/speed |

## References

- [d3-force](https://d3js.org/d3-force) — Velocity Verlet integrator with Barnes-Hut
- [d3-force-reuse](https://github.com/twosixlabs/d3-force-reuse) — Reuses quadtree approximations for 10-90% speedup
