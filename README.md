# Codebase LLM Analyzer

Production-oriented coding assignment that analyzes a GitHub codebase, extracts structured knowledge with static analysis, optionally enriches it with an LLM, and writes machine-readable JSON output.

## Business requirement

Build a program that inspects a real-world repository, understands its structure and APIs, respects token limits, and produces a JSON artifact suitable for downstream tooling or review.

## Key features

- **Static-first analysis** — parses Java/Spring source (classes, annotations, methods, REST endpoints, security roles) with no external dependencies or API keys required.
- **Optional LLM enrichment** — adds narrative summaries and architecture insight via LangChain/OpenAI, with temperature 0, retries, and chunk-bounded prompts to control cost and token usage.
- **Three run modes** — `no-llm` (pure static), `standard` (direct pipeline with optional LLM), and `agentic` (LangGraph multi-stage workflow with explicit state transitions).
- **Structured, validated output** — every run emits a Pydantic-validated `analysis.json`, an `observability_report.json` (timings/metrics), a `validation_report.json` (0–100 quality score with pass/warn/fail gates), and a `run_manifest.json`.
- **Per-repo results layout** — outputs are isolated under `results/<repo_name>/latest/` plus timestamped history under `results/<repo_name>/runs/<run_id>/`.
- **Reporting & visualization tools** — generate a hiring-panel-style Markdown/PDF project report and export a LangGraph pipeline diagram per repo.
- **Optional observability** — local metrics always recorded; LangSmith tracing supported via environment variables.

## Tech stack

- **Language / runtime:** Python 3.11–3.14
- **Dependency management:** [Poetry](https://python-poetry.org/)
- **LLM orchestration:** LangChain, LangChain-OpenAI, LangGraph, optional DeepAgents
- **Validation:** Pydantic
- **Tokenization:** tiktoken
- **Repo access:** GitPython (clone/inspect target repositories)
- **CLI/UX:** Rich (console output), argparse
- **Reporting:** ReportLab (PDF generation)
- **Testing/tooling:** pytest, ruff, mypy

## Project structure

```
codebase-llm-analyzer/
├── run_analysis.py        # CLI entry point (argparse) — orchestrates a single analysis run
├── analyzer/               # Static analysis + pipeline core
│   ├── config.py               # Environment-driven configuration (AnalyzerConfig)
│   ├── repo_loader.py           # Resolve local path or clone a --repo-url
│   ├── file_filter.py           # File discovery, include/exclude rules
│   ├── java_parser.py           # Regex/line-based Java & Spring parsing
│   ├── complexity.py            # Approximate cyclomatic complexity
│   ├── chunker.py                # Token-bounded chunk planning (tiktoken)
│   ├── llm_client.py             # LLM calls (temperature 0, retries via tenacity)
│   ├── prompts.py                 # LLM prompt templates
│   ├── merger.py                   # Merge static facts with LLM output, dedupe endpoints
│   ├── validation.py                # Scoring, quality gates, validation_report.json
│   ├── observability.py             # Stage timings, run metrics
│   ├── result_manager.py             # Per-repo results/ layout and run manifests
│   ├── json_writer.py                 # Pretty-printed JSON output
│   ├── schemas.py                      # Pydantic schema for analysis.json
│   └── pipeline.py                      # Direct (non-agentic) pipeline orchestration
├── agents/                 # LangGraph agentic workflow (--mode agentic)
│   ├── graph.py                 # LangGraph state graph wiring
│   ├── state.py                  # Shared agent state
│   ├── contracts.py               # A2A-inspired lightweight agent contracts
│   └── *_agent.py                  # One node per pipeline stage (intake, discovery,
│                                     # static analysis, complexity, chunk planning,
│                                     # LLM knowledge, endpoints, JSON assembly,
│                                     # observability, validation)
├── tools/                  # Standalone utilities
│   ├── generate_project_report.py  # Hiring-panel Markdown/PDF report per repo
│   └── export_langgraph_visual.py   # Export the LangGraph pipeline diagram
├── tests/                  # pytest unit tests for analyzer modules
├── docs/                   # Technical approach, agent architecture, observability notes
├── results/                # Generated per-repo analysis output (git-ignored)
├── outputs/                # Legacy explicit --output artifacts (git-ignored)
└── .local_repos/           # Cloned target repositories (git-ignored)
```

## Assignment objective

Analyze the target Spring Boot project [`spring-rest-sakila`](https://github.com/codejsha/spring-rest-sakila) without modifying it. This analyzer reads the repo as input only and emits per-repo artifacts under `results/<repo_name>/latest/`:

- `analysis.json`
- `observability_report.json`
- `validation_report.json`
- `run_manifest.json`
- `project_report.md` / `project_report.pdf` (via report tool)

Legacy explicit `--output` paths under `outputs/` remain supported.

## Target repository

`spring-rest-sakila` is a Spring Boot 3 REST API over the MySQL Sakila DVD rental sample database. It exposes CRUD and query APIs for actors, films, customers, rentals, payments, stores, staff, locations, reports, and authentication.

## Architecture

Hybrid **static analysis + optional LLM + LangGraph orchestration**:

| Layer | Responsibility |
|-------|----------------|
| Static analyzer | Repo loading, file discovery, Java/Spring parsing, complexity, chunking, JSON merge |
| LLM layer | Optional summaries with temperature 0, retries, chunk-bounded prompts |
| LangGraph | Agentic workflow (`--mode agentic`) with shared state and stage nodes |

### Why hybrid static + LLM

Static parsing is deterministic, fast, and works without API keys. The LLM adds narrative context and architecture insight without sending the entire repository blindly.

### Why LangGraph

Agentic mode decomposes the pipeline into small, testable nodes (intake, discovery, analysis, chunking, enrichment, validation, output) with explicit state transitions.

### Optional DeepAgents

When `ENABLE_DEEP_AGENT=true`, the project attempts DeepAgents behind a guarded import and falls back to standard LangChain summarization if unavailable.

### A2A-inspired contracts

`agents/contracts.py` defines lightweight internal agent contracts (name, role, capability, I/O fields, failure policy). This is not an external A2A server.

### Observability

Local metrics and stage timings are written to `results/<repo>/latest/observability_report.json`. LangSmith is supported via environment variables but is not required.

### Validation

Each run produces `validation_report.json` with an overall score (0–100), status (`pass` / `warn` / `fail`), quality gates, coverage metrics, LLM metrics, and improvement opportunities. Java/Spring repos are scored against class/endpoint expectations; non-Java repos receive a parser-support warning instead of a hard fail.

### Per-repo results layout

```
results/
├── spring-rest-sakila/
│   ├── latest/          # always points to the most recent run
│   └── runs/
│       └── 2026-06-29_17-51-41_no-llm/
└── FluidVoice/
    ├── latest/
    └── runs/
```

Use `outputs/` only when passing an explicit `--output` path (legacy). Default runs isolate each repository under `results/`.

### Token limit strategy

Files are chunked per `MAX_CHUNK_TOKENS` using tiktoken (with a character fallback). Large files are split by line boundaries before LLM calls.

## Setup

```bash
git clone https://github.com/gurramvarundeep-bit/llm-codeanalyser.git
cd llm-codeanalyser
poetry install
cp .env.example .env
```

Edit `.env` only if you plan to use LLM or LangSmith features. `no-llm` mode does not require an OpenAI key.

> **Note:** `.env` is git-ignored — never commit real API keys. Use `.env.example` as a template.

## Commands

```bash
# Config smoke test
poetry run python -c "from analyzer.config import get_config; print(get_config().openai_model)"

# No-LLM mode (local repo) — writes to results/spring-rest-sakila/latest/
poetry run python run_analysis.py --repo-path ../spring-rest-sakila --mode no-llm

# Analyze this analyzer project itself
poetry run python run_analysis.py --repo-path . --mode no-llm

# Standard mode (LLM when API key is configured)
poetry run python run_analysis.py --repo-path ../spring-rest-sakila --mode standard

# Agentic LangGraph mode
poetry run python run_analysis.py --repo-path ../spring-rest-sakila --mode agentic

# Clone from GitHub
poetry run python run_analysis.py --repo-url https://github.com/codejsha/spring-rest-sakila.git --mode no-llm

# Legacy explicit output path (also writes per-repo results unless --legacy-output)
poetry run python run_analysis.py --repo-path ../spring-rest-sakila --mode no-llm --output outputs/spring_rest_sakila_analysis.json

# Legacy-only layout (no results/ folder)
poetry run python run_analysis.py --repo-path ../spring-rest-sakila --mode no-llm --output outputs/spring_rest_sakila_analysis.json --legacy-output

# Per-repo LangGraph diagram
poetry run python tools/export_langgraph_visual.py --repo-name spring-rest-sakila

# Per-repo hiring-panel report (Markdown + PDF)
poetry run python tools/generate_project_report.py --repo-name spring-rest-sakila

# Force fresh clone
poetry run python run_analysis.py --repo-url https://github.com/codejsha/spring-rest-sakila.git --mode no-llm --force-clone

# Tests
poetry run pytest
```

## Expected outputs

### Per-repo (`results/<repo>/latest/`)

| File | Description |
|------|-------------|
| `analysis.json` | Structured project analysis (Pydantic schema) |
| `observability_report.json` | Stage timings, metrics, output paths |
| `validation_report.json` | Score, quality gates, improvement signals |
| `run_manifest.json` | Run metadata and command examples |
| `project_report.pdf` | Hiring-panel report (after report tool) |

Timestamped copies of analysis/observability/validation/manifest are kept under `results/<repo>/runs/<run_id>/`.

### Analysis JSON

Includes `analysis_metadata`, `project_overview`, `architecture`, `modules`, `classes`, `api_endpoints`, `key_methods`, `complexity_summary`, `dependencies`, `noteworthy_aspects`, `assumptions`, and `limitations`.

### Observability report

Includes start/end time, per-stage durations, file/class/method/endpoint counts, chunk and token estimates, LLM call counters, validation errors, and output paths.

### Validation report

- **Score:** 0–100 (starts at 100, deductions for schema errors, missing sections, duplicates, empty summaries, LLM failures, low coverage)
- **Status:** `pass` (≥85, no critical errors), `warn` (60–84 or non-critical limitations), `fail` (<60 or critical failures)
- **Quality gates:** schema valid, project overview, classes/endpoints (Java repos), observability present, no runtime errors
- **Improvement opportunities:** actionable items for reviewers (duplicates, boilerplate, parser gaps)

## Assumptions

- Java/Spring structure is parsed with pragmatic regex heuristics, not a full AST.
- Endpoint paths are inferred from mapping annotations.
- Sakila-specific defaults are applied when the target repo is detected.

## Limitations

- No runtime or database inspection.
- Complexity scores are approximate.
- LLM output may be absent or partial in `no-llm` mode.
- Non-Java languages are included in chunking but not deeply parsed.

## Future improvements

- Full Java AST parsing (e.g., tree-sitter).
- OpenAPI spec ingestion for endpoint validation.
- Parallel chunk LLM calls with rate limiting.
- CI workflow and golden-file regression tests for Sakila output.

## Documentation

- [Technical approach](docs/approach.md)
- [Agent architecture](docs/agent_architecture.md)
- [Observability](docs/observability.md)
