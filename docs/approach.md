# Technical Approach

## Overview

The analyzer combines deterministic static extraction with optional LLM enrichment. The design prioritizes reliability: `no-llm` mode must always produce valid JSON quickly, without network dependencies beyond optional cloning.

## Pipeline stages

1. **Repository intake** — Resolve `--repo-path` or clone `--repo-url` into `.local_repos/<name>`.
2. **File discovery** — Walk the tree, include source/config/docs extensions, exclude build artifacts and binaries.
3. **Static analysis** — Parse `.java` files for packages, classes, annotations, methods, and Spring mappings.
4. **Complexity enrichment** — Approximate cyclomatic complexity per method body.
5. **Chunk planning** — Build token-bounded chunks for optional LLM calls.
6. **LLM knowledge enrichment** — Summarize chunks/project/architecture when enabled.
7. **Endpoint normalization** — Deduplicate REST endpoints by HTTP method, path, and controller.
8. **Architecture summary** — Merge static facts with optional LLM narrative.
9. **Validation** — Score analysis quality, write `validation_report.json` (gates, coverage, improvement signals).
10. **JSON assembly** — Write pretty-printed output to `results/<repo>/latest/analysis.json`.
11. **Observability report** — Persist timing and counters; write `run_manifest.json`.

## Static Java parsing

`analyzer/java_parser.py` uses regex and line scanning rather than a full AST:

- Class detection via `class|interface|enum` patterns.
- Annotation capture above class and method declarations.
- Class typing from Spring stereotypes (`@RestController`, `@Service`, `@Entity`, etc.).
- Endpoint extraction from `@RequestMapping`, `@GetMapping`, etc.
- Security roles from `@Secured`.

This is intentionally pragmatic: good enough for Spring Boot controllers and services, easy to test, and fast.

## Token management

`tiktoken` estimates tokens per file/chunk. Files exceeding `MAX_CHUNK_TOKENS` are split on line boundaries. LLM prompts include only chunk content and compact static context, not the full repository.

## Merge strategy

`analyzer/merger.py` deduplicates:

- Classes by `file_path + class_name`
- Endpoints by `http_method + full_path + controller`
- Key methods by `class + method_name + signature`

Sakila-specific defaults (base URL, layers, patterns) are applied when the repo name or package structure matches heuristics.

## Execution modes

| Mode | LangGraph | LLM | Use case |
|------|-----------|-----|----------|
| `no-llm` | No | No | CI, offline, fast static output |
| `standard` | No | Optional | Direct pipeline with LLM when key present |
| `agentic` | Yes | Optional | Demonstrates node-based orchestration |

## Error handling

Stages catch exceptions, append to `errors`, and continue when safe. LLM failures increment `llm_failures` and fall back to static summaries.

## Security

- Never log or print API keys.
- `.env` is gitignored.
- Clone/read-only access to target repositories.
