import json
from pathlib import Path
from urllib.request import urlopen


def md_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def main() -> None:
    base = "http://localhost:8000"
    out = Path("reports")
    out.mkdir(parents=True, exist_ok=True)

    with urlopen(f"{base}/analysis", timeout=30.0) as response:
        data = json.loads(response.read().decode("utf-8"))

    (out / "analysis.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    lines: list[str] = []
    lines.append("# MEM-3078 Latency Report")
    lines.append("")

    for scenario, report in data.items():
        p = report["stage_percentiles"]
        lines.append(f"## Scenario: {scenario}")
        lines.append("")
        lines.append(md_row(["Stage", "p50", "p95", "p99"]))
        lines.append(md_row(["---", "---", "---", "---"]))
        lines.append(md_row(["Project Context", str(p["project_context_ms"]["p50"]), str(p["project_context_ms"]["p95"]), str(p["project_context_ms"]["p99"])]))
        lines.append(md_row(["RAG Query", str(p["rag_ms"]["p50"]), str(p["rag_ms"]["p95"]), str(p["rag_ms"]["p99"])]))
        lines.append(md_row(["Neo4j Lookup", str(p["neo4j_ms"]["p50"]), str(p["neo4j_ms"]["p95"]), str(p["neo4j_ms"]["p99"])]))
        lines.append(md_row(["Merge", str(p["merge_ms"]["p50"]), str(p["merge_ms"]["p95"]), str(p["merge_ms"]["p99"])]))
        lines.append(md_row(["TOTAL", str(p["total_ms"]["p50"]), str(p["total_ms"]["p95"]), str(p["total_ms"]["p99"])]))
        lines.append("")
        lines.append(f"Cache hit ratio: {report['cache_hit_ratio']}%")
        lines.append("")

    (out / "analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print("Wrote reports/analysis.json and reports/analysis.md")


if __name__ == "__main__":
    main()
