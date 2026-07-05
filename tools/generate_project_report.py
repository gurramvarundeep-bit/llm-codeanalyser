#!/usr/bin/env python3
"""Generate professional per-repo and consolidated analysis reports."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

REPORTS_DIR = PROJECT_ROOT / "reports"
ANALYZER_NAME = "codebase-llm-analyzer"
ASSIGNMENT_BLURB = (
    "This project is like a codebase translator. It reads a software repository, "
    "identifies the important parts, and turns complicated source code into structured "
    "documentation that engineers, reviewers, and systems can understand."
)

PIPELINE_STAGES = [
    ("repo_intake", "Resolve local path or clone GitHub URL into `.local_repos/`."),
    ("file_discovery", "Walk the tree; include source, config, and docs; exclude build artifacts."),
    ("static_analysis", "Parse Java sources for classes, methods, annotations, and REST mappings."),
    ("complexity_enrichment", "Approximate cyclomatic complexity per method."),
    ("chunk_planning", "Build token-bounded chunks for optional LLM calls."),
    ("llm_knowledge", "Summarize chunks, project, and architecture when LLM is enabled."),
    ("endpoint_normalization", "Deduplicate REST endpoints by HTTP method, path, and controller."),
    ("architecture_summary", "Merge static facts with optional LLM narrative."),
    ("validation", "Score quality; write validation gates, coverage, and improvement signals."),
    ("json_assembly", "Write Pydantic-validated `analysis.json`."),
    ("observability_report", "Persist stage timings, metrics, and run manifest."),
]

LANGGRAPH_NODES = (
    "repo_intake → file_discovery → static_analysis → complexity_enrichment → "
    "chunk_planning → llm_knowledge → endpoint_normalization → architecture_summary → "
    "validation → json_assembly → observability_report"
)

JAVA_IMPROVEMENTS = [
    "Add deeper AST parsing with JavaParser or tree-sitter for higher fidelity.",
    "Generate a call graph between controllers, services, and repositories.",
    "Add a dependency graph from Gradle/Maven manifests.",
    "Add CI validation with golden-file regression for Sakila output.",
    "Improve endpoint descriptions by comparing against OpenAPI/Swagger specs.",
]

NON_JAVA_IMPROVEMENTS = [
    "Add TypeScript/React parser for frontend route and component extraction.",
    "Add Python AST parser for FastAPI/Flask/Django route discovery.",
    "Add route extraction for Next.js, Express, and similar frameworks.",
    "Add framework detection heuristics (Next.js, Vite, Spring, FastAPI).",
    "Extend validation to score language-specific coverage separately from Java gates.",
]


def load_json_safe(path: Path) -> dict[str, Any] | None:
    """Load JSON from disk; return None on missing or invalid files."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def repo_latest_dir(repo_name: str, results_dir: Path) -> Path:
    from analyzer.result_manager import sanitize_repo_name

    return results_dir / sanitize_repo_name(repo_name) / "latest"


def repo_runs_dir(repo_name: str, results_dir: Path) -> Path:
    from analyzer.result_manager import sanitize_repo_name

    return results_dir / sanitize_repo_name(repo_name) / "runs"


def discover_repos(results_dir: Path) -> list[str]:
    """List repository names that have a results/<repo>/latest folder."""
    if not results_dir.exists():
        return []
    repos: list[str] = []
    for child in sorted(results_dir.iterdir()):
        if child.is_dir() and (child / "latest").is_dir():
            repos.append(child.name)
    return repos


def find_repo_runs(repo_name: str, results_dir: Path) -> list[Path]:
    """Return sorted run directories under results/<repo>/runs/."""
    runs_root = repo_runs_dir(repo_name, results_dir)
    if not runs_root.exists():
        return []
    runs = [p for p in runs_root.iterdir() if p.is_dir()]
    return sorted(runs, key=lambda p: p.name)


def _na(value: Any, default: str = "Not available") -> str:
    if value is None or value == "":
        return default
    return str(value)


def extract_metrics_from_analysis(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    meta = data.get("analysis_metadata", {})
    return {
        "project_name": meta.get("project_name", ""),
        "mode": meta.get("analysis_mode", ""),
        "llm_provider": meta.get("llm_provider", "none"),
        "model": meta.get("model", ""),
        "files_analyzed": meta.get("total_files_analyzed", 0),
        "classes": meta.get("total_classes", 0),
        "methods": meta.get("total_methods", 0),
        "endpoints": meta.get("total_endpoints", 0),
        "chunks": meta.get("total_chunks", 0),
        "errors": len(meta.get("errors", [])),
        "purpose": data.get("project_overview", {}).get("purpose", ""),
        "business_domain": data.get("project_overview", {}).get("business_domain", ""),
        "technology_stack": data.get("project_overview", {}).get("technology_stack", []),
        "primary_functionality": data.get("project_overview", {}).get("primary_functionality", []),
        "base_url": data.get("project_overview", {}).get("base_url", ""),
        "architecture": data.get("architecture", {}),
        "classes_list": data.get("classes", []),
        "endpoints_list": data.get("api_endpoints", []),
        "key_methods": data.get("key_methods", []),
        "complexity_summary": data.get("complexity_summary", {}),
        "dependencies": data.get("dependencies", []),
        "limitations": data.get("limitations", []),
        "assumptions": data.get("assumptions", []),
        "generated_at": meta.get("generated_at", ""),
        "repo_path": meta.get("repo_path", ""),
    }


def extract_metrics_from_observability(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    metrics = data.get("metrics", {})
    durations = data.get("stage_durations", {})
    total_runtime = sum(float(v) for v in durations.values()) if durations else 0.0
    slowest = max(durations.items(), key=lambda x: x[1]) if durations else ("", 0.0)
    return {
        "mode": data.get("mode", ""),
        "start_time": data.get("start_time", ""),
        "end_time": data.get("end_time", ""),
        "stage_durations": durations,
        "total_runtime_seconds": round(total_runtime, 4),
        "slowest_stage": slowest[0],
        "slowest_stage_seconds": round(float(slowest[1]), 4),
        "files_discovered": metrics.get("files_discovered", 0),
        "files_analyzed": metrics.get("files_analyzed", 0),
        "classes_discovered": metrics.get("classes_discovered", 0),
        "methods_discovered": metrics.get("methods_discovered", 0),
        "endpoints_discovered": metrics.get("endpoints_discovered", 0),
        "chunks_created": metrics.get("chunks_created", 0),
        "estimated_tokens": metrics.get("estimated_tokens", 0),
        "llm_chunks_selected": metrics.get("llm_chunks_selected", 0),
        "llm_calls": metrics.get("llm_calls", 0),
        "llm_failures": metrics.get("llm_failures", 0),
        "llm_skipped_reason": metrics.get("llm_skipped_reason", ""),
        "output_paths": data.get("output_paths", []),
        "errors": data.get("errors", []),
    }


def extract_metrics_from_validation(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    return {
        "overall_score": data.get("overall_score", 0),
        "status": data.get("status", ""),
        "summary": data.get("summary", ""),
        "quality_gates": data.get("quality_gates", {}),
        "coverage_metrics": data.get("coverage_metrics", {}),
        "quality_metrics": data.get("quality_metrics", {}),
        "complexity_metrics": data.get("complexity_metrics", {}),
        "llm_metrics": data.get("llm_metrics", {}),
        "warnings": data.get("warnings", []),
        "improvement_opportunities": data.get("improvement_opportunities", []),
        "errors": data.get("errors", []),
    }


@dataclass
class RunRecord:
    run_id: str
    mode: str = ""
    llm_provider: str = ""
    files_discovered: str = "—"
    files_analyzed: str = "—"
    classes: str = "—"
    key_methods: str = "—"
    endpoints: str = "—"
    chunks: str = "—"
    llm_calls: str = "—"
    llm_failures: str = "—"
    validation_score: str = "—"
    status: str = "—"


def build_run_comparison_table(repo_name: str, results_dir: Path) -> list[RunRecord]:
    """Build comparison rows from all runs under results/<repo>/runs/."""
    records: list[RunRecord] = []
    for run_dir in find_repo_runs(repo_name, results_dir):
        analysis = extract_metrics_from_analysis(load_json_safe(run_dir / "analysis.json"))
        obs = extract_metrics_from_observability(load_json_safe(run_dir / "observability_report.json"))
        validation = extract_metrics_from_validation(load_json_safe(run_dir / "validation_report.json"))
        manifest = load_json_safe(run_dir / "run_manifest.json") or {}
        run_id = manifest.get("run_id") or run_dir.name
        records.append(
            RunRecord(
                run_id=run_id,
                mode=_na(analysis.get("mode") or manifest.get("mode")),
                llm_provider=_na(analysis.get("llm_provider")),
                files_discovered=_na(obs.get("files_discovered")),
                files_analyzed=_na(analysis.get("files_analyzed") or obs.get("files_analyzed")),
                classes=_na(analysis.get("classes") or obs.get("classes_discovered")),
                key_methods=_na(len(analysis.get("key_methods", [])) if analysis else "—"),
                endpoints=_na(analysis.get("endpoints") or obs.get("endpoints_discovered")),
                chunks=_na(analysis.get("chunks") or obs.get("chunks_created")),
                llm_calls=_na(obs.get("llm_calls")),
                llm_failures=_na(obs.get("llm_failures")),
                validation_score=_na(validation.get("overall_score")),
                status=_na(validation.get("status")),
            )
        )
    return records


def _is_java_spring_repo(analysis: dict[str, Any], validation: dict[str, Any]) -> bool:
    classes = int(analysis.get("classes", 0) or 0)
    endpoints = int(analysis.get("endpoints", 0) or 0)
    if classes > 0 or endpoints > 0:
        return True
    stack = " ".join(analysis.get("technology_stack", [])).lower()
    if "java" in stack or "spring" in stack:
        return True
    warnings = validation.get("warnings", [])
    return not any("language-specific parser" in str(w).lower() for w in warnings)


def _mode_coverage(records: list[RunRecord]) -> str:
    modes = sorted({r.mode for r in records if r.mode and r.mode != "Not available"})
    if not modes:
        return "Not available"
    return " / ".join(modes)


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_No data available._"
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _dict_table(title: str, data: dict[str, Any]) -> str:
    if not data:
        return f"### {title}\n\n_Not available._\n"
    rows = [[str(k), str(v)] for k, v in data.items()]
    return f"### {title}\n\n{_markdown_table(['Metric', 'Value'], rows)}\n"


def _bullet_list(items: list[str], empty: str = "_None._") -> str:
    if not items:
        return empty
    return "\n".join(f"- {item}" for item in items)


def _top_controllers(classes: list[dict[str, Any]], limit: int = 5) -> list[str]:
    examples: list[str] = []
    for cls in classes:
        if str(cls.get("class_type", "")).lower() == "controller":
            name = cls.get("name", "")
            pkg = cls.get("package", "")
            examples.append(f"`{name}` ({pkg})" if pkg else f"`{name}`")
        if len(examples) >= limit:
            break
    return examples


def _top_services(classes: list[dict[str, Any]], limit: int = 5) -> list[str]:
    examples: list[str] = []
    for cls in classes:
        if str(cls.get("class_type", "")).lower() == "service":
            examples.append(f"`{cls.get('name', '')}`")
        if len(examples) >= limit:
            break
    return examples


def _top_key_methods(methods: list[dict[str, Any]], limit: int = 8) -> list[str]:
    lines: list[str] = []
    for m in methods[:limit]:
        lines.append(
            f"`{m.get('class_name', '')}.{m.get('method_name', '')}` — "
            f"{m.get('summary', '') or 'No summary'}"
        )
    return lines


def _top_endpoints(endpoints: list[dict[str, Any]], limit: int = 10) -> list[str]:
    lines: list[str] = []
    for ep in endpoints[:limit]:
        lines.append(
            f"{ep.get('http_method', 'GET')} `{ep.get('full_path', '')}` "
            f"({ep.get('controller', '')}.{ep.get('handler_method', '')})"
        )
    return lines


def _commands_section(repo_name: str, manifest: dict[str, Any] | None) -> str:
    examples = (manifest or {}).get("command_examples", [])
    repo_path = (manifest or {}).get("repo_path", "")
    repo_url = (manifest or {}).get("repo_url", "")
    source = f'--repo-path "{repo_path}"' if repo_path else (
        f'--repo-url "{repo_url}"' if repo_url else f"--repo-name {repo_name}"
    )
    defaults = [
        f"poetry run python run_analysis.py {source} --mode no-llm",
        f"poetry run python run_analysis.py {source} --mode standard",
        f"poetry run python run_analysis.py {source} --mode agentic",
        f"poetry run python tools/export_langgraph_visual.py --repo-name {repo_name}",
        f"poetry run python tools/generate_project_report.py --repo-name {repo_name}",
    ]
    merged = examples if examples else defaults
    return "\n".join(f"```bash\n{cmd}\n```" for cmd in merged)


def generate_markdown_report(repo_name: str, results_dir: Path) -> str:
    """Generate a full multi-section Markdown report for one repository."""
    latest = repo_latest_dir(repo_name, results_dir)
    analysis_raw = load_json_safe(latest / "analysis.json")
    obs_raw = load_json_safe(latest / "observability_report.json")
    validation_raw = load_json_safe(latest / "validation_report.json")
    manifest_raw = load_json_safe(latest / "run_manifest.json")
    graph_state = load_json_safe(latest / "langgraph_initial_state.json")

    analysis = extract_metrics_from_analysis(analysis_raw)
    obs = extract_metrics_from_observability(obs_raw)
    validation = extract_metrics_from_validation(validation_raw)
    run_records = build_run_comparison_table(repo_name, results_dir)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    mode_coverage = _mode_coverage(run_records)
    is_java = _is_java_spring_repo(analysis, validation)
    static_strength = (
        "Strong — Java/Spring classes, key methods, and REST endpoints were extracted."
        if is_java and int(analysis.get("classes", 0) or 0) > 0
        else "Limited — static parser is optimized for Java/Spring; LLM and chunking provide high-level context."
    )

    run_rows = [
        [
            r.run_id,
            r.mode,
            r.llm_provider,
            r.files_discovered,
            r.files_analyzed,
            r.classes,
            r.key_methods,
            r.endpoints,
            r.chunks,
            r.llm_calls,
            r.llm_failures,
            r.validation_score,
            r.status,
        ]
        for r in run_records
    ]

    class_dist = validation.get("quality_metrics", {}).get("class_type_distribution", {})
    if not class_dist and analysis.get("classes_list"):
        class_dist = {}
        for cls in analysis["classes_list"]:
            t = str(cls.get("class_type", "unknown"))
            class_dist[t] = class_dist.get(t, 0) + 1

    llm_metrics = validation.get("llm_metrics", {})
    llm_used = str(llm_metrics.get("llm_enabled", False)).lower() == "true" or (
        str(analysis.get("llm_provider", "none")).lower() not in {"", "none"}
    )
    improvements = list(validation.get("improvement_opportunities", []))
    improvements.extend(JAVA_IMPROVEMENTS if is_java else NON_JAVA_IMPROVEMENTS)

    graph_section = ""
    if (latest / "langgraph_workflow.png").exists():
        graph_section = f"""
## 9. LangGraph Agentic Workflow

The analyzer supports an **agentic mode** orchestrated by LangGraph. Each stage is a node that reads and updates shared `AnalysisState`.

**Node sequence:**

`{LANGGRAPH_NODES}`

![LangGraph workflow](langgraph_workflow.png)

_Export command: `poetry run python tools/export_langgraph_visual.py --repo-name {repo_name}`_
"""
    else:
        graph_section = f"""
## 9. LangGraph Agentic Workflow

Workflow diagram not found. Run:

```bash
poetry run python tools/export_langgraph_visual.py --repo-name {repo_name}
```
"""

    if graph_state:
        graph_section += f"""
**Initial state** (`langgraph_initial_state.json`): placeholder state before `repo_intake` runs.
Mode in sample state: `{graph_state.get('mode', 'agentic')}`.
"""

    stage_rows = [
        [stage, f"{duration:.4f}s"]
        for stage, duration in sorted(obs.get("stage_durations", {}).items(), key=lambda x: -x[1])
    ]

    pipeline_rows = [[name, desc] for name, desc in PIPELINE_STAGES]

    return f"""# Project Report: {repo_name}

---

## 1. Title Page

| Field | Value |
|-------|-------|
| **Report** | Project Report: {repo_name} |
| **Generated** | {generated} |
| **Analyzer** | {ANALYZER_NAME} |
| **Mode coverage** | {mode_coverage} |
| **Latest analysis mode** | {_na(analysis.get('mode'))} |
| **Validation status** | {_na(validation.get('status'))} ({_na(validation.get('overall_score'))}/100) |

---

## 2. Executive Summary

**{repo_name}** was analyzed by **{ANALYZER_NAME}**, a hybrid tool combining deterministic static analysis, token-aware chunking, optional LangChain/OpenAI enrichment, and a LangGraph agentic workflow.

The analyzer discovered **{_na(obs.get('files_discovered'))}** files, analyzed **{_na(analysis.get('files_analyzed'))}** at the static-parser level, extracted **{_na(analysis.get('classes'))}** classes, **{len(analysis.get('key_methods', []))}** key methods, and **{_na(analysis.get('endpoints'))}** REST endpoints.

**Static extraction:** {static_strength}

**Validation:** {_na(validation.get('summary'))}

---

## 3. Assignment Requirement in Plain English

{ASSIGNMENT_BLURB}

The assignment requires a program that accepts a codebase, analyzes it with static techniques and optional LLM calls, respects token limits, produces structured JSON, and demonstrates agentic workflow quality with observability.

---

## 4. Repository Overview

| Field | Value |
|-------|-------|
| Repository | {repo_name} |
| Local path | {_na(manifest_raw.get('repo_path') if manifest_raw else analysis.get('repo_path'))} |
| Remote URL | {_na(manifest_raw.get('repo_url') if manifest_raw else '')} |
| Purpose | {_na(analysis.get('purpose'))} |
| Business domain | {_na(analysis.get('business_domain'))} |
| Base URL | {_na(analysis.get('base_url'))} |

**Technology stack:** {', '.join(analysis.get('technology_stack', [])) or 'Not available'}

**Primary functionality:**

{_bullet_list(analysis.get('primary_functionality', []))}

**Architecture style:** {_na(analysis.get('architecture', {}).get('style'))}

---

## 5. Analysis Modes Tested

{_markdown_table(
    ['run_id', 'mode', 'LLM', 'files disc.', 'files anal.', 'classes', 'key methods', 'endpoints', 'chunks', 'LLM calls', 'LLM fail', 'score', 'status'],
    run_rows,
) if run_rows else '_No historical runs found under `results/' + repo_name + '/runs/`._'}

---

## 6. What the Analyzer Did

{_markdown_table(['Stage', 'Description'], pipeline_rows)}

Each stage records timing in the observability report. In **agentic** mode, these stages map 1:1 to LangGraph nodes.

---

## 7. Static Analysis Results

| Metric | Value |
|--------|-------|
| Classes discovered | {_na(analysis.get('classes'))} |
| Methods discovered | {_na(analysis.get('methods'))} |
| Key methods (prioritized) | {len(analysis.get('key_methods', []))} |
| REST endpoints | {_na(analysis.get('endpoints'))} |
| Dependencies sniffed | {len(analysis.get('dependencies', []))} |

### Class type distribution

{_markdown_table(['Type', 'Count'], [[k, str(v)] for k, v in sorted(class_dist.items())]) if class_dist else '_Not available for this repository._'}

### Example controllers

{_bullet_list(_top_controllers(analysis.get('classes_list', [])))}

### Example services

{_bullet_list(_top_services(analysis.get('classes_list', [])))}

### Example key methods

{_bullet_list(_top_key_methods(analysis.get('key_methods', [])))}

### Example endpoints

{_bullet_list(_top_endpoints(analysis.get('endpoints_list', [])))}

---

## 8. LLM Enrichment Results

| Metric | Value |
|--------|-------|
| LLM used | {'Yes' if llm_used else 'No'} |
| Provider | {_na(analysis.get('llm_provider'))} |
| Model | {_na(analysis.get('model'))} |
| Chunks created | {_na(obs.get('chunks_created') or analysis.get('chunks'))} |
| LLM chunks selected | {_na(obs.get('llm_chunks_selected'))} |
| LLM calls | {_na(obs.get('llm_calls'))} |
| LLM failures | {_na(obs.get('llm_failures'))} |
| Skipped reason | {_na(obs.get('llm_skipped_reason'))} |

**What the LLM adds:** narrative summaries for project purpose, architecture, and selected code chunks. **Static facts** (classes, endpoints, method lists) remain deterministic and are merged into `analysis.json` regardless of LLM availability.

When `ENABLE_LLM=false` or no API key is present, the pipeline completes with static fallbacks only.

---

{graph_section}

---

## 10. Observability

| Metric | Value |
|--------|-------|
| Run mode | {_na(obs.get('mode'))} |
| Start time | {_na(obs.get('start_time'))} |
| End time | {_na(obs.get('end_time'))} |
| Total runtime (sum of stages) | {_na(obs.get('total_runtime_seconds'))} s |
| Slowest stage | {_na(obs.get('slowest_stage'))} ({_na(obs.get('slowest_stage_seconds'))} s) |
| Estimated tokens | {_na(obs.get('estimated_tokens'))} |

### Stage durations

{_markdown_table(['Stage', 'Duration'], stage_rows) if stage_rows else '_Not available._'}

### Output paths

{_bullet_list(obs.get('output_paths', []))}

---

## 11. Validation Report

| Field | Value |
|-------|-------|
| Overall score | {_na(validation.get('overall_score'))}/100 |
| Status | {_na(validation.get('status'))} |
| Summary | {_na(validation.get('summary'))} |

### Quality gates

{_markdown_table(['Gate', 'Passed'], [[k, 'Yes' if v else 'No'] for k, v in validation.get('quality_gates', {}).items()]) if validation.get('quality_gates') else '_Not available._'}

### Coverage metrics

{_dict_table('Coverage', validation.get('coverage_metrics', {}))}

### Quality metrics

{_dict_table('Quality', {k: v for k, v in validation.get('quality_metrics', {}).items() if k != 'class_type_distribution'})}

### Complexity metrics

{_dict_table('Complexity', validation.get('complexity_metrics', {}))}

### LLM metrics

{_dict_table('LLM', validation.get('llm_metrics', {}))}

### Warnings

{_bullet_list(validation.get('warnings', []))}

---

## 12. Improvement Opportunities

{_bullet_list(improvements)}

---

## 13. Limitations

- Static analysis **does not execute** the application or connect to live databases.
- Complexity scores are **approximate** heuristics, not full AST analysis.
- **Java/Spring extraction is strongest**; other languages are discovered and chunked but not deeply parsed.
- Non-Java repositories may require **language-specific parsers** for classes, routes, and endpoints.
- LLM output is **supplementary** and should be reviewed alongside deterministic JSON facts.

{_bullet_list(analysis.get('limitations', []))}

---

## 14. Commands Used

{_commands_section(repo_name, manifest_raw)}

---

## 15. Final Deliverables

All artifacts for **{repo_name}** under `results/{repo_name}/latest/`:

| Artifact | Description |
|----------|-------------|
| `analysis.json` | Structured project analysis |
| `observability_report.json` | Stage timings and metrics |
| `validation_report.json` | Quality score and improvement signals |
| `run_manifest.json` | Run metadata and command examples |
| `project_report.md` | This report (Markdown) |
| `project_report.pdf` | This report (PDF) |
| `langgraph_workflow.png` | LangGraph workflow diagram |
| `langgraph_initial_state.json` | Sample initial graph state |

Historical runs are archived under `results/{repo_name}/runs/<run_id>/`.

---

_Report generated by `tools/generate_project_report.py`. No secrets or API keys are included._
"""


# ---------------------------------------------------------------------------
# PDF generation
# ---------------------------------------------------------------------------


def _pdf_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _try_reportlab():
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            Image,
            PageBreak,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        return True, {
            "colors": colors,
            "TA_CENTER": TA_CENTER,
            "letter": letter,
            "ParagraphStyle": ParagraphStyle,
            "getSampleStyleSheet": getSampleStyleSheet,
            "inch": inch,
            "Image": Image,
            "PageBreak": PageBreak,
            "Paragraph": Paragraph,
            "SimpleDocTemplate": SimpleDocTemplate,
            "Spacer": Spacer,
            "Table": Table,
            "TableStyle": TableStyle,
        }
    except ImportError:
        return False, {}


def _page_number(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColorRGB(0.4, 0.4, 0.4)
    canvas.drawRightString(doc.pagesize[0] - 48, 30, f"Page {doc.page}")
    canvas.drawString(48, 30, ANALYZER_NAME)
    canvas.restoreState()


def _pdf_table(
    data: list[list[str]],
    rl: dict[str, Any],
    *,
    col_widths: list[float] | None = None,
    font_size: int = 8,
) -> Any:
    colors = rl["colors"]
    Table = rl["Table"]
    TableStyle = rl["TableStyle"]
    inch = rl["inch"]
    wrapped = [[_pdf_escape(str(c)) for c in row] for row in data]
    if col_widths is None:
        col_widths = [6.5 * inch / max(len(data[0]), 1)] * len(data[0])
    tbl = Table(wrapped, repeatRows=1, colWidths=col_widths)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), font_size),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F8F8")]),
            ]
        )
    )
    return tbl


def generate_pdf_report(
    repo_name: str,
    results_dir: Path,
    pdf_path: Path,
    markdown_text: str | None = None,
) -> bool:
    """Generate a multi-page professional PDF for one repository."""
    ok, rl = _try_reportlab()
    if not ok:
        print("PDF skipped: install reportlab with `poetry add reportlab`")
        return False

    latest = repo_latest_dir(repo_name, results_dir)
    analysis = extract_metrics_from_analysis(load_json_safe(latest / "analysis.json"))
    obs = extract_metrics_from_observability(load_json_safe(latest / "observability_report.json"))
    validation = extract_metrics_from_validation(load_json_safe(latest / "validation_report.json"))
    manifest = load_json_safe(latest / "run_manifest.json") or {}
    run_records = build_run_comparison_table(repo_name, results_dir)
    is_java = _is_java_spring_repo(analysis, validation)

    colors = rl["colors"]
    inch = rl["inch"]
    Paragraph = rl["Paragraph"]
    ParagraphStyle = rl["ParagraphStyle"]
    getSampleStyleSheet = rl["getSampleStyleSheet"]
    SimpleDocTemplate = rl["SimpleDocTemplate"]
    Spacer = rl["Spacer"]
    PageBreak = rl["PageBreak"]
    Image = rl["Image"]
    TA_CENTER = rl["TA_CENTER"]

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=rl["letter"],
        rightMargin=48,
        leftMargin=48,
        topMargin=48,
        bottomMargin=54,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle("Title", parent=styles["Title"], fontSize=22, alignment=TA_CENTER, spaceAfter=12)
    subtitle = ParagraphStyle("Subtitle", parent=styles["Normal"], fontSize=12, alignment=TA_CENTER, textColor=colors.grey)
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, spaceBefore=16, spaceAfter=8)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, spaceBefore=10, spaceAfter=6)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9, leading=13, spaceAfter=6)
    small = ParagraphStyle("Small", parent=body, fontSize=8, textColor=colors.grey)

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story: list[Any] = []

    # --- Title page ---
    story.append(Spacer(1, 1.6 * inch))
    story.append(Paragraph(f"Project Report", title))
    story.append(Paragraph(_pdf_escape(repo_name), title))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph(f"Generated: {generated}", subtitle))
    story.append(Paragraph(f"Analyzer: {ANALYZER_NAME}", subtitle))
    story.append(Paragraph(f"Mode coverage: {_pdf_escape(_mode_coverage(run_records))}", subtitle))
    story.append(Spacer(1, 0.4 * inch))
    story.append(Paragraph(_pdf_escape(ASSIGNMENT_BLURB), body))
    story.append(PageBreak())

    # --- Executive summary ---
    story.append(Paragraph("Executive Summary", h1))
    static_note = (
        "Static extraction is strong for this Java/Spring repository."
        if is_java and int(analysis.get("classes", 0) or 0) > 0
        else "Static extraction is limited; the analyzer is optimized for Java/Spring."
    )
    story.append(
        Paragraph(
            _pdf_escape(
                f"{repo_name}: {_na(analysis.get('classes'))} classes, "
                f"{len(analysis.get('key_methods', []))} key methods, "
                f"{_na(analysis.get('endpoints'))} endpoints. "
                f"Validation: {_na(validation.get('status'))} "
                f"({_na(validation.get('overall_score'))}/100). {static_note}"
            ),
            body,
        )
    )
    story.append(Paragraph(_pdf_escape(_na(validation.get("summary"))), body))

    # --- Repository overview ---
    story.append(Paragraph("Repository Overview", h1))
    overview_data = [
        ["Field", "Value"],
        ["Purpose", _na(analysis.get("purpose"))[:200]],
        ["Domain", _na(analysis.get("business_domain"))],
        ["Stack", ", ".join(analysis.get("technology_stack", []))[:120] or "Not available"],
        ["Repo path", _na(manifest.get("repo_path") or analysis.get("repo_path"))[:80]],
    ]
    story.append(_pdf_table(overview_data, rl, col_widths=[1.3 * inch, 5.2 * inch]))

    # --- Run comparison (split table for readability) ---
    story.append(Paragraph("Analysis Modes Tested", h1))
    if run_records:
        compact_header = ["run_id", "mode", "LLM", "classes", "endpoints", "chunks", "score", "status"]
        compact_rows = [compact_header]
        for r in run_records:
            compact_rows.append(
                [
                    r.run_id[:28],
                    r.mode[:10],
                    r.llm_provider[:8],
                    r.classes,
                    r.endpoints,
                    r.chunks,
                    r.validation_score,
                    r.status,
                ]
            )
        story.append(_pdf_table(compact_rows, rl, col_widths=[1.5 * inch, 0.65 * inch, 0.55 * inch, 0.5 * inch, 0.55 * inch, 0.5 * inch, 0.45 * inch, 0.45 * inch], font_size=7))
        story.append(Spacer(1, 0.1 * inch))
        story.append(Paragraph("Full run metrics (files, LLM calls)", h2))
        llm_header = ["run_id", "files disc.", "files anal.", "key meth.", "LLM calls", "LLM fail."]
        llm_rows = [llm_header]
        for r in run_records:
            llm_rows.append([r.run_id[:32], r.files_discovered, r.files_analyzed, r.key_methods, r.llm_calls, r.llm_failures])
        story.append(_pdf_table(llm_rows, rl, col_widths=[1.8 * inch, 0.7 * inch, 0.7 * inch, 0.7 * inch, 0.7 * inch, 0.7 * inch], font_size=7))
    else:
        story.append(Paragraph("No historical runs found.", body))

    story.append(PageBreak())

    # --- Pipeline ---
    story.append(Paragraph("Analysis Pipeline", h1))
    pipe_rows = [["Stage", "Description"]] + [[n, d[:90]] for n, d in PIPELINE_STAGES]
    story.append(_pdf_table(pipe_rows, rl, col_widths=[1.4 * inch, 5.1 * inch], font_size=8))

    # --- Static results ---
    story.append(Paragraph("Static Analysis Results", h1))
    static_rows = [
        ["Metric", "Value"],
        ["Classes", _na(analysis.get("classes"))],
        ["Key methods", str(len(analysis.get("key_methods", [])))],
        ["Endpoints", _na(analysis.get("endpoints"))],
        ["Files analyzed", _na(analysis.get("files_analyzed"))],
    ]
    story.append(_pdf_table(static_rows, rl, col_widths=[1.5 * inch, 2.0 * inch]))
    story.append(Spacer(1, 0.1 * inch))
    story.append(Paragraph("Example endpoints", h2))
    for line in _top_endpoints(analysis.get("endpoints_list", []), 6) or ["Not available"]:
        story.append(Paragraph(_pdf_escape(line), small))
    story.append(Paragraph("Example key methods", h2))
    for line in _top_key_methods(analysis.get("key_methods", []), 6) or ["Not available"]:
        story.append(Paragraph(_pdf_escape(line), small))

    # --- LLM ---
    story.append(Paragraph("LLM Enrichment", h1))
    llm_rows = [
        ["Metric", "Value"],
        ["Provider", _na(analysis.get("llm_provider"))],
        ["Model", _na(analysis.get("model"))],
        ["Chunks selected", _na(obs.get("llm_chunks_selected"))],
        ["LLM calls", _na(obs.get("llm_calls"))],
        ["LLM failures", _na(obs.get("llm_failures"))],
        ["Skipped reason", _na(obs.get("llm_skipped_reason"))[:60]],
    ]
    story.append(_pdf_table(llm_rows, rl, col_widths=[1.5 * inch, 4.5 * inch]))
    story.append(
        Paragraph(
            "Static facts remain deterministic; LLM summaries are supplementary.",
            body,
        )
    )

    story.append(PageBreak())

    # --- Observability ---
    story.append(Paragraph("Observability", h1))
    obs_rows = [
        ["Metric", "Value"],
        ["Total runtime", f"{_na(obs.get('total_runtime_seconds'))} s"],
        ["Slowest stage", f"{_na(obs.get('slowest_stage'))} ({_na(obs.get('slowest_stage_seconds'))} s)"],
        ["Estimated tokens", _na(obs.get("estimated_tokens"))],
        ["Files discovered", _na(obs.get("files_discovered"))],
    ]
    story.append(_pdf_table(obs_rows, rl, col_widths=[1.5 * inch, 4.5 * inch]))
    durations = obs.get("stage_durations", {})
    if durations:
        dur_rows = [["Stage", "Seconds"]] + [
            [k, f"{float(v):.4f}"] for k, v in sorted(durations.items(), key=lambda x: -x[1])
        ]
        story.append(Spacer(1, 0.1 * inch))
        story.append(Paragraph("Stage durations", h2))
        story.append(_pdf_table(dur_rows, rl, col_widths=[2.5 * inch, 1.2 * inch], font_size=8))

    # --- Validation ---
    story.append(Paragraph("Validation Report", h1))
    val_rows = [
        ["Field", "Value"],
        ["Score", f"{_na(validation.get('overall_score'))}/100"],
        ["Status", _na(validation.get("status"))],
    ]
    story.append(_pdf_table(val_rows, rl, col_widths=[1.2 * inch, 5.0 * inch]))
    gates = validation.get("quality_gates", {})
    if gates:
        gate_rows = [["Gate", "Pass"]] + [[k, "Yes" if v else "No"] for k, v in gates.items()]
        story.append(Spacer(1, 0.1 * inch))
        story.append(_pdf_table(gate_rows, rl, col_widths=[3.5 * inch, 0.8 * inch], font_size=7))
    cov = validation.get("coverage_metrics", {})
    if cov:
        cov_rows = [["Coverage", "Value"]] + [[str(k), str(v)] for k, v in list(cov.items())[:8]]
        story.append(Spacer(1, 0.1 * inch))
        story.append(_pdf_table(cov_rows, rl, col_widths=[2.8 * inch, 1.5 * inch], font_size=7))

    story.append(Paragraph("Warnings", h2))
    for w in validation.get("warnings", []) or ["None"]:
        story.append(Paragraph(_pdf_escape(f"• {w}"), small))

    story.append(Paragraph("Improvement opportunities", h2))
    improvements = list(validation.get("improvement_opportunities", []))
    improvements.extend((JAVA_IMPROVEMENTS if is_java else NON_JAVA_IMPROVEMENTS)[:4])
    for item in improvements[:8]:
        story.append(Paragraph(_pdf_escape(f"• {item}"), small))

    # --- Limitations & deliverables ---
    story.append(Paragraph("Limitations", h1))
    for lim in [
        "Static analysis does not execute the app.",
        "Complexity is approximate.",
        "Java/Spring extraction is strongest.",
        "Non-Java repos need language-specific parsers.",
        "LLM output is supplementary.",
    ]:
        story.append(Paragraph(_pdf_escape(f"• {lim}"), body))

    story.append(Paragraph("Final Deliverables", h1))
    for name in [
        "analysis.json",
        "observability_report.json",
        "validation_report.json",
        "run_manifest.json",
        "project_report.md / .pdf",
        "langgraph_workflow.png",
    ]:
        story.append(Paragraph(_pdf_escape(f"• results/{repo_name}/latest/{name}"), small))

    # --- Workflow diagram ---
    graph_png = latest / "langgraph_workflow.png"
    if graph_png.exists():
        story.append(PageBreak())
        story.append(Paragraph("LangGraph Workflow", h1))
        story.append(Paragraph(_pdf_escape(LANGGRAPH_NODES), small))
        story.append(Spacer(1, 0.15 * inch))
        img = Image(str(graph_png))
        max_w, max_h = 6.5 * inch, 4.0 * inch
        iw, ih = img.imageWidth, img.imageHeight
        if iw and ih:
            scale = min(max_w / iw, max_h / ih)
            img.drawWidth = iw * scale
            img.drawHeight = ih * scale
        img.hAlign = "CENTER"
        story.append(img)

    doc.build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return True


def generate_all_repos_summary(results_dir: Path) -> str:
    """Build consolidated Markdown summary across all repos."""
    repos = discover_repos(results_dir)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sections: list[str] = [
        f"# Consolidated Report: All Repositories\n\n_Generated: {generated}_\n",
        f"## Overview\n\n{ASSIGNMENT_BLURB}\n",
        f"Repositories analyzed: **{', '.join(repos) if repos else 'None'}**\n",
    ]

    summary_rows = [["Repository", "Latest mode", "Classes", "Endpoints", "Score", "Status", "Runs"]]
    for repo in repos:
        latest = repo_latest_dir(repo, results_dir)
        analysis = extract_metrics_from_analysis(load_json_safe(latest / "analysis.json"))
        validation = extract_metrics_from_validation(load_json_safe(latest / "validation_report.json"))
        runs = find_repo_runs(repo, results_dir)
        summary_rows.append(
            [
                repo,
                _na(analysis.get("mode")),
                _na(analysis.get("classes")),
                _na(analysis.get("endpoints")),
                _na(validation.get("overall_score")),
                _na(validation.get("status")),
                str(len(runs)),
            ]
        )
    sections.append("## Cross-Repository Summary\n")
    sections.append(_markdown_table(summary_rows[0], summary_rows[1:]))

    for repo in repos:
        latest = repo_latest_dir(repo, results_dir)
        analysis = extract_metrics_from_analysis(load_json_safe(latest / "analysis.json"))
        validation = extract_metrics_from_validation(load_json_safe(latest / "validation_report.json"))
        is_java = _is_java_spring_repo(analysis, validation)
        note = (
            "Strong Java/Spring static extraction."
            if is_java
            else "Limited static extraction; parser optimized for Java/Spring."
        )
        sections.append(f"\n## {repo}\n")
        sections.append(f"**Purpose:** {_na(analysis.get('purpose'))[:200]}\n")
        sections.append(f"**Stack:** {', '.join(analysis.get('technology_stack', [])) or 'Not available'}\n")
        sections.append(
            f"**Validation:** {_na(validation.get('status'))} ({_na(validation.get('overall_score'))}/100). {note}\n"
        )
        run_records = build_run_comparison_table(repo, results_dir)
        if run_records:
            sections.append(
                _markdown_table(
                    ["run_id", "mode", "score", "status"],
                    [[r.run_id, r.mode, r.validation_score, r.status] for r in run_records],
                )
            )
        sections.append(
            f"\nPer-repo report: `results/{repo}/latest/project_report.pdf`\n"
        )

    sections.append("\n---\n_Generated by `tools/generate_project_report.py --all`._\n")
    return "\n".join(sections)


def generate_all_repos_summary_pdf(markdown_text: str, pdf_path: Path, results_dir: Path) -> bool:
    ok, rl = _try_reportlab()
    if not ok:
        print("PDF skipped: install reportlab with `poetry add reportlab`")
        return False

    repos = discover_repos(results_dir)
    Paragraph = rl["Paragraph"]
    ParagraphStyle = rl["ParagraphStyle"]
    getSampleStyleSheet = rl["getSampleStyleSheet"]
    SimpleDocTemplate = rl["SimpleDocTemplate"]
    Spacer = rl["Spacer"]
    PageBreak = rl["PageBreak"]
    colors = rl["colors"]
    inch = rl["inch"]

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(pdf_path), pagesize=rl["letter"], rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=54)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, spaceBefore=12, spaceAfter=8)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9, leading=13)

    story: list[Any] = []
    story.append(Paragraph("All Repositories — Summary Report", h1))
    story.append(Paragraph(_pdf_escape(ASSIGNMENT_BLURB), body))
    story.append(Spacer(1, 0.2 * inch))

    summary_rows = [["Repo", "Mode", "Classes", "Endpoints", "Score", "Status"]]
    for repo in repos:
        latest = repo_latest_dir(repo, results_dir)
        analysis = extract_metrics_from_analysis(load_json_safe(latest / "analysis.json"))
        validation = extract_metrics_from_validation(load_json_safe(latest / "validation_report.json"))
        summary_rows.append(
            [
                repo[:20],
                _na(analysis.get("mode"))[:10],
                _na(analysis.get("classes")),
                _na(analysis.get("endpoints")),
                _na(validation.get("overall_score")),
                _na(validation.get("status")),
            ]
        )
    story.append(_pdf_table(summary_rows, rl, col_widths=[1.3 * inch, 0.8 * inch, 0.6 * inch, 0.7 * inch, 0.5 * inch, 0.6 * inch], font_size=8))

    for repo in repos:
        story.append(PageBreak())
        latest = repo_latest_dir(repo, results_dir)
        analysis = extract_metrics_from_analysis(load_json_safe(latest / "analysis.json"))
        validation = extract_metrics_from_validation(load_json_safe(latest / "validation_report.json"))
        is_java = _is_java_spring_repo(analysis, validation)
        story.append(Paragraph(_pdf_escape(repo), h1))
        story.append(Paragraph(_pdf_escape(_na(analysis.get("purpose"))[:300]), body))
        story.append(
            Paragraph(
                _pdf_escape(
                    f"Validation: {_na(validation.get('status'))} ({_na(validation.get('overall_score'))}/100). "
                    + ("Java/Spring static extraction." if is_java else "Non-Java; limited static parser.")
                ),
                body,
            )
        )
        run_records = build_run_comparison_table(repo, results_dir)
        if run_records:
            rows = [["run_id", "mode", "score", "status"]] + [
                [r.run_id[:36], r.mode, r.validation_score, r.status] for r in run_records
            ]
            story.append(_pdf_table(rows, rl, col_widths=[2.2 * inch, 0.8 * inch, 0.6 * inch, 0.6 * inch], font_size=8))

    doc.build(story, onFirstPage=_page_number, onLaterPages=_page_number)
    return True


def generate_repo_report(repo_name: str, results_dir: Path, *, copy_to_reports: bool = False) -> None:
    """Generate MD + PDF for a single repository."""
    latest = repo_latest_dir(repo_name, results_dir)
    if not latest.exists():
        raise SystemExit(f"Results not found: {latest}")

    markdown = generate_markdown_report(repo_name, results_dir)
    md_path = latest / "project_report.md"
    pdf_path = latest / "project_report.pdf"
    md_path.write_text(markdown, encoding="utf-8")
    print(f"Markdown report: {md_path.resolve()}")

    if generate_pdf_report(repo_name, results_dir, pdf_path, markdown):
        print(f"PDF report: {pdf_path.resolve()} ({pdf_path.stat().st_size // 1024} KB)")

    if copy_to_reports:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        legacy_md = REPORTS_DIR / f"{repo_name}_project_report.md"
        legacy_pdf = REPORTS_DIR / f"{repo_name}_project_report.pdf"
        legacy_md.write_text(markdown, encoding="utf-8")
        if pdf_path.exists():
            legacy_pdf.write_bytes(pdf_path.read_bytes())
        print(f"Copied to: {legacy_md.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate professional codebase analysis reports.")
    parser.add_argument("--repo-name", help="Generate report for one repository")
    parser.add_argument("--all", action="store_true", help="Generate reports for all repos + consolidated summary")
    parser.add_argument("--results-dir", default="results", help="Root results directory")
    parser.add_argument("--copy-to-reports", action="store_true", help="Copy per-repo reports to reports/")
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    if not results_dir.is_absolute():
        results_dir = PROJECT_ROOT / results_dir

    if args.all:
        repos = discover_repos(results_dir)
        if not repos:
            raise SystemExit(f"No repositories found under {results_dir}")
        for repo in repos:
            print(f"\n--- Generating report for {repo} ---")
            generate_repo_report(repo, results_dir, copy_to_reports=args.copy_to_reports)
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        summary_md = generate_all_repos_summary(results_dir)
        summary_md_path = REPORTS_DIR / "all_repos_summary_report.md"
        summary_pdf_path = REPORTS_DIR / "all_repos_summary_report.pdf"
        summary_md_path.write_text(summary_md, encoding="utf-8")
        print(f"\nConsolidated Markdown: {summary_md_path.resolve()}")
        if generate_all_repos_summary_pdf(summary_md, summary_pdf_path, results_dir):
            print(f"Consolidated PDF: {summary_pdf_path.resolve()}")
        return

    if args.repo_name:
        generate_repo_report(args.repo_name, results_dir, copy_to_reports=args.copy_to_reports)
        return

    parser.print_help()
    raise SystemExit("Provide --repo-name <name> or --all")


if __name__ == "__main__":
    main()
