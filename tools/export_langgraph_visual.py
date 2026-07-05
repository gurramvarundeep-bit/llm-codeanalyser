from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

LEGACY_OUTPUT_DIR = PROJECT_ROOT / "outputs"
DEFAULT_REPO_NAME = "spring-rest-sakila"


def _resolve_repo_dirs(repo_name: str, results_dir: Path) -> tuple[Path, Path]:
    from analyzer.result_manager import sanitize_repo_name

    safe_name = sanitize_repo_name(repo_name)
    latest_dir = results_dir / safe_name / "latest"
    latest_dir.mkdir(parents=True, exist_ok=True)
    return results_dir / safe_name, latest_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Export LangGraph workflow visualization.")
    parser.add_argument(
        "--repo-name",
        default=DEFAULT_REPO_NAME,
        help=f"Repository name for results/<repo>/latest/ output (default: {DEFAULT_REPO_NAME})",
    )
    parser.add_argument(
        "--results-dir",
        default="results",
        help="Root results directory (default: results)",
    )
    parser.add_argument(
        "--copy-legacy",
        action="store_true",
        help="Also copy graph files to outputs/ for backwards compatibility",
    )
    args = parser.parse_args()

    from agents.graph import build_graph

    app = build_graph()
    graph = app.get_graph(xray=True)

    mermaid_text = graph.draw_mermaid()
    png_bytes = graph.draw_mermaid_png()

    _, latest_dir = _resolve_repo_dirs(args.repo_name, Path(args.results_dir))

    mermaid_path = latest_dir / "langgraph_workflow.mmd"
    mermaid_path.write_text(mermaid_text, encoding="utf-8")

    png_path = latest_dir / "langgraph_workflow.png"
    png_path.write_bytes(png_bytes)

    initial_state = {
        "repo_path": f"../{args.repo_name}",
        "repo_url": None,
        "force_clone": False,
        "mode": "agentic",
        "output_path": str(latest_dir / "analysis.json"),
        "resolved_repo_path": None,
        "files": [],
        "parsed_classes": [],
        "endpoints": [],
        "chunks": [],
        "llm_results": [],
        "project_analysis": None,
        "observability": {},
        "errors": [],
        "description": "Initial LangGraph workflow state before repo_intake node execution.",
    }

    state_path = latest_dir / "langgraph_initial_state.json"
    state_path.write_text(json.dumps(initial_state, indent=2), encoding="utf-8")

    if args.copy_legacy:
        LEGACY_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (LEGACY_OUTPUT_DIR / "langgraph_workflow.mmd").write_text(mermaid_text, encoding="utf-8")
        (LEGACY_OUTPUT_DIR / "langgraph_workflow.png").write_bytes(png_bytes)
        (LEGACY_OUTPUT_DIR / "langgraph_initial_state.json").write_text(
            json.dumps(initial_state, indent=2),
            encoding="utf-8",
        )

    print(f"Graph PNG created: {png_path}")
    print(f"Mermaid graph created: {mermaid_path}")
    print(f"Initial state JSON created: {state_path}")


if __name__ == "__main__":
    main()
