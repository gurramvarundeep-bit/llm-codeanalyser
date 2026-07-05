# Agent Architecture

## LangGraph workflow

Agentic mode (`--mode agentic`) runs a `StateGraph` over `AnalysisState` defined in `agents/state.py`.

```mermaid
flowchart LR
    A[repo_intake] --> B[file_discovery]
    B --> C[static_analysis]
    C --> D[complexity_enrichment]
    D --> E[chunk_planning]
    E --> F[llm_knowledge]
    F --> G[endpoint_normalization]
    G --> H[architecture_summary]
    H --> I[validation]
    I --> J[json_assembly]
    J --> K[observability_report]
```

Each node is a thin wrapper around analyzer modules. Nodes return partial state updates that are merged into the shared state.

## Shared state fields

- `config`, `repo_path`, `repo_url`, `force_clone`, `mode`, `output_path`
- `resolved_repo_path`, `files`, `parsed_classes`, `endpoints`, `chunks`
- `llm_results`, `project_analysis`, `observability`, `errors`

## Agent nodes

| Node | Module | Uses LLM |
|------|--------|----------|
| repo_intake | `repo_intake_agent.py` | No |
| file_discovery | `file_discovery_agent.py` | No |
| static_analysis | `static_analysis_agent.py` | No |
| complexity_enrichment | `complexity_agent.py` | No |
| chunk_planning | `chunk_planning_agent.py` | No |
| llm_knowledge | `llm_knowledge_agent.py` | Yes |
| endpoint_normalization | `endpoint_agent.py` | No |
| architecture_summary | `architecture_agent.py` | Yes |
| validation | `validation_agent.py` | No |
| json_assembly | `json_assembly_agent.py` | No |
| observability_report | `observability_agent.py` | No |

## A2A-inspired contracts

`agents/contracts.py` defines `AgentContract` dataclasses:

- `name`, `role`, `capability`
- `input_fields`, `output_fields`
- `uses_llm`, `observability_tags`, `failure_policy`

`get_agent_contracts()` returns a registry keyed by node name. Contracts document expectations for reviewers and future orchestration; they do not expose network endpoints.

### Failure policies

- `fail_fast` — repo intake and JSON assembly stop the run on hard failures.
- `continue_with_error` — non-fatal stages append errors and proceed.

## Standard vs agentic

`standard` and `no-llm` modes call `analyzer/pipeline.py` directly without LangGraph. Behavior is equivalent; agentic mode adds explicit node boundaries for demonstration and extension.

## DeepAgents integration

When `ENABLE_DEEP_AGENT=true`, `llm_knowledge_agent` attempts DeepAgents via guarded import. On failure, it falls back to `summarize_chunk()` from `analyzer/llm_client.py`.
