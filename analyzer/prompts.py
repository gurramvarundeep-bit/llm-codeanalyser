"""Prompt templates for LLM enrichment."""

PROJECT_OVERVIEW_PROMPT = """You are analyzing a software codebase. Use ONLY the provided static analysis context.
Do not invent classes, endpoints, or dependencies that are not present in the context.

Return concise JSON with keys:
- purpose (string)
- business_domain (string)
- primary_functionality (list of strings)
- technology_stack (list of strings)

Static context:
{context}
"""

CLASS_SUMMARY_PROMPT = """Summarize the responsibility of this class based ONLY on the provided facts.
Do not hallucinate behavior not supported by the code excerpt.

Return JSON with keys:
- summary (string)
- responsibilities (list of strings)

Class: {class_name}
Type: {class_type}
File: {file_path}
Annotations: {annotations}
Methods: {methods}

Code excerpt:
{content}
"""

METHOD_SUMMARY_PROMPT = """Summarize this method's behavior based ONLY on the provided signature and body.
Do not invent side effects or integrations not visible in the code.

Return JSON with key:
- summary (string)

Class: {class_name}
Method: {method_name}
Signature: {signature}
Complexity: {complexity_level}

Body:
{body}
"""

ARCHITECTURE_SUMMARY_PROMPT = """Summarize the architecture of this project using ONLY the static analysis context.
Do not invent components that are not evidenced in the context.

Return JSON with keys:
- style (string)
- layers (list of strings)
- patterns (list of strings)
- security_model (list of strings)
- data_access_patterns (list of strings)
- observability (list of strings)
- noteworthy_aspects (list of strings)
- limitations (list of strings)

Static context:
{context}
"""

CHUNK_KNOWLEDGE_PROMPT = """Extract concise structured knowledge from this code chunk.
Use ONLY facts visible in the chunk. If uncertain, omit the item.

Return JSON with keys:
- classes (list of class names)
- methods (list of method names)
- endpoints (list of objects with http_method, path)
- notes (list of strings)

Chunk metadata:
- file_path: {file_path}
- language: {language}

Content:
{content}
"""
