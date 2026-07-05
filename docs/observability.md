# Observability

## Local tracker

`analyzer/observability.py` provides `ObservabilityTracker` and `StageTimer`.

### Captured metrics

| Metric | Description |
|--------|-------------|
| `files_discovered` | Files passing the filter |
| `files_analyzed` | Java files parsed |
| `classes_discovered` | Classes extracted |
| `methods_discovered` | Methods extracted |
| `endpoints_discovered` | REST endpoints found |
| `chunks_created` | LLM-oriented chunks |
| `estimated_tokens` | Sum of chunk token estimates |
| `llm_calls` | LLM invocations attempted |
| `llm_failures` | LLM errors or fallbacks |
| `validation_errors` | Schema/stage validation issues |

### Stage durations

Each pipeline stage calls `start_stage(name)` and `end_stage(name)`. Durations are stored in seconds in `stage_durations`.

### Output

By default, `ObservabilityTracker.write_report(path)` writes to `results/<repo>/latest/observability_report.json`. Legacy runs with `--legacy-output` still use `outputs/observability_report.json`.

Example structure:

```json
{
  "start_time": "2026-06-29T12:00:00+00:00",
  "end_time": "2026-06-29T12:00:05+00:00",
  "mode": "no-llm",
  "stage_durations": {
    "repo_intake": 0.01,
    "file_discovery": 0.12
  },
  "metrics": {
    "files_discovered": 120,
    "classes_discovered": 45
  },
  "output_paths": ["results/spring-rest-sakila/latest/analysis.json"],
  "errors": []
}
```

## Validation report

`analyzer/validation.py` produces `validation_report.json` alongside observability output. It includes:

- **overall_score** (0–100) and **status** (`pass`, `warn`, `fail`)
- **quality_gates** — schema, overview, classes, endpoints, observability completeness
- **coverage_metrics** — file/class/endpoint/chunk coverage and LLM chunk selection
- **quality_metrics** — summary completeness, duplicates, boilerplate leakage, endpoint path quality
- **improvement_opportunities** — reviewer-facing action items

Non-Java repositories receive a parser-support warning instead of failing solely because classes/endpoints are zero.

## LangSmith (optional)

Configure via `.env`:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_key_here
LANGSMITH_PROJECT=codebase-llm-analyzer
```

When tracing is enabled and a key is present, `analyzer/llm_client.py` sets LangChain tracing environment variables before OpenAI calls.

LangSmith is **not required** for local runs or `no-llm` mode.

## Agent observability node

The final LangGraph node `observability_report` finalizes the tracker and writes the report. In `standard`/`no-llm` mode, `analyzer/pipeline.py` writes the same report after JSON assembly.

## Error records

`add_error(stage, error)` appends `{ "stage": "...", "error": "..." }` entries without exposing secrets.
