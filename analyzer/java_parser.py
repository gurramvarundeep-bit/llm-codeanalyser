"""Pragmatic Java/Spring source parser using regex and line scanning."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from analyzer.complexity import analyze_method_complexity
from analyzer.file_filter import file_to_relative_path

_CLASS_RE = re.compile(
    r"(?:public\s+|protected\s+|private\s+)?(?:abstract\s+|final\s+)?"
    r"(?P<kind>class|interface|enum)\s+(?P<name>\w+)"
)
_PACKAGE_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
_IMPORT_RE = re.compile(r"^\s*import\s+([\w.*]+)\s*;", re.MULTILINE)
_REQUEST_MAPPING_RE = re.compile(
    r'@RequestMapping\s*\([^)]*(?:path|value)\s*=\s*["\']([^"\']*)["\']'
)
_MAPPING_ANNOTATIONS = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "PatchMapping": "PATCH",
    "DeleteMapping": "DELETE",
    "RequestMapping": "REQUEST",
}
_PATH_VALUE_RE = re.compile(r'(?:path\s*=\s*|value\s*=\s*)?["\']([^"\']*)["\']')
_SECURED_RE = re.compile(r'@Secured\s*\(\s*(?:\{)?([^)}]+)(?:\})?\s*\)')

@dataclass
class _MethodMatch:
    """Wrapper preserving absolute offsets for a parsed Java method."""

    visibility: str
    return_type: str
    name: str
    params: str
    tail: str
    start_pos: int
    end_pos: int

    def group(self, name: str | None = None) -> str:
        mapping = {
            "visibility": self.visibility,
            "return_type": self.return_type,
            "name": self.name,
            "params": self.params,
            "tail": self.tail,
        }
        if name is None:
            return ""
        return mapping.get(name, "")

    def start(self) -> int:
        return self.start_pos

    def end(self) -> int:
        return self.end_pos


SKIP_METHOD_NAMES = frozenset({
    "equals",
    "hashCode",
    "toString",
    "canEqual",
    "builder",
    "getClass",
    "wait",
    "notify",
    "notifyAll",
    "$jacocoInit",
})

JAVA_KEYWORDS = frozenset({
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
    "throw",
    "case",
    "else",
    "try",
    "do",
    "import",
    "package",
    "class",
    "interface",
    "enum",
    "public",
    "private",
    "protected",
    "static",
    "final",
    "void",
    "boolean",
    "int",
    "long",
    "float",
    "double",
    "char",
    "byte",
    "short",
})

BOILERPLATE_CLASS_TYPES = frozenset({"dto", "entity", "enum", "constant"})


@dataclass
class ParsedMethod:
    name: str
    signature: str
    return_type: str
    parameters: list[str]
    visibility: str
    annotations: list[str]
    body: str
    complexity_score: int
    complexity_level: str
    http_method: str | None = None
    path: str | None = None
    full_path: str | None = None
    security_roles: list[str] = field(default_factory=list)


@dataclass
class ParsedClass:
    name: str
    package: str
    class_type: str
    file_path: str
    annotations: list[str]
    imports: list[str]
    methods: list[ParsedMethod]
    class_level_mapping: str | None = None
    is_enum: bool = False


def parse_java_file(file_path: Path, repo_root: Path) -> list[dict[str, Any]]:
    """Parse a Java source file and return Pydantic-compatible class dicts."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    relative_path = file_to_relative_path(file_path, repo_root)
    package = _extract_package(source)
    imports = _IMPORT_RE.findall(source)
    classes = _extract_classes(source, package, imports, relative_path)
    return [_class_to_dict(cls) for cls in classes]


def is_boilerplate_method_name(name: str) -> bool:
    """Return True for common generated or object boilerplate methods."""
    return name in SKIP_METHOD_NAMES or name.startswith("$")


def is_enum_constant_name(name: str) -> bool:
    """Heuristic: ALL_CAPS identifiers are usually enum constants."""
    return name.isupper() and name.isidentifier()


def _extract_package(source: str) -> str:
    match = _PACKAGE_RE.search(source)
    return match.group(1) if match else ""


def _extract_classes(
    source: str,
    package: str,
    imports: list[str],
    file_path: str,
) -> list[ParsedClass]:
    results: list[ParsedClass] = []
    class_matches = list(_CLASS_RE.finditer(source))

    for idx, match in enumerate(class_matches):
        class_name = match.group("name")
        kind = match.group("kind")
        start = match.start()
        end = class_matches[idx + 1].start() if idx + 1 < len(class_matches) else len(source)
        class_block = source[start:end]
        is_enum = kind == "enum"

        annotations = _sanitize_annotations(_extract_annotations_before(source, start))
        class_type = _infer_class_type(
            class_name, annotations, imports, class_block, package, is_enum
        )
        class_mapping = _extract_class_mapping(annotations, class_block)

        methods = _extract_methods(class_block, class_mapping, class_name, class_type, is_enum)
        results.append(
            ParsedClass(
                name=class_name,
                package=package,
                class_type=class_type,
                file_path=file_path,
                annotations=annotations,
                imports=imports,
                methods=methods,
                class_level_mapping=class_mapping,
                is_enum=is_enum,
            )
        )

    return results


def _sanitize_annotations(annotations: list[str]) -> list[str]:
    """Keep only valid annotation lines; drop bare '@' fragments."""
    cleaned: list[str] = []
    for ann in annotations:
        stripped = ann.strip()
        if not stripped or stripped == "@":
            continue
        if stripped.startswith("@"):
            cleaned.append(stripped)
    return cleaned


def _extract_annotations_before(source: str, position: int) -> list[str]:
    preceding = source[:position]
    lines = preceding.splitlines()
    annotations: list[str] = []
    for line in reversed(lines[-20:]):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("@"):
            annotations.insert(0, stripped)
            continue
        if annotations:
            break
        if stripped in {"}", "{", "};"}:
            continue
        if stripped.startswith("//"):
            continue
        break
    return annotations


def _infer_class_type(
    class_name: str,
    annotations: list[str],
    imports: list[str],
    class_block: str,
    package: str,
    is_enum: bool,
) -> str:
    annotation_text = " ".join(annotations)
    package_lower = package.lower()

    if is_enum:
        return "enum"
    if ".constant" in package_lower:
        return "constant"
    if "RestController" in annotation_text or class_name.endswith("Controller"):
        return "controller"
    if "Service" in annotation_text or class_name.endswith("Service") or class_name.endswith(
        "ServiceImpl"
    ):
        return "service"
    if (
        "Repository" in annotation_text
        or class_name.endswith("Repository")
        or "JpaRepository" in class_block
    ):
        return "repository"
    if "Entity" in annotation_text or ".entity" in package_lower:
        return "entity"
    if (
        ".dto" in package_lower
        or any(token in class_name for token in ("Dto", "DTO", "Request", "Response", "Model"))
    ):
        return "dto"
    if "Mapper" in annotation_text or class_name.endswith("Mapper"):
        return "mapper"
    if "Configuration" in annotation_text or ".config" in package_lower:
        return "config"
    if "SpringBootApplication" in annotation_text:
        return "application"
    if any("JpaRepository" in imp for imp in imports) and "interface" in class_block[:200]:
        return "repository"
    return "unknown"


def _extract_class_mapping(annotations: list[str], class_block: str) -> str | None:
    for ann in annotations:
        if ann.startswith("@RequestMapping"):
            match = _PATH_VALUE_RE.search(ann)
            if match:
                return match.group(1)
    match = _REQUEST_MAPPING_RE.search(class_block[:500])
    return match.group(1) if match else None


def _find_balanced_paren_end(text: str, open_index: int) -> int:
    depth = 0
    for i in range(open_index, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _iter_method_matches(class_block: str) -> list[_MethodMatch]:
    """Find method declarations, supporting nested parentheses in parameters."""
    matches: list[_MethodMatch] = []
    pattern = re.compile(
        r"(?P<visibility>public|protected|private)[ \t]+"
        r"(?P<return_type>[\w<>,\[\].]+)[ \t]+"
        r"(?P<name>\w+)[ \t]*\(",
    )
    for match in pattern.finditer(class_block):
        params_start = match.end() - 1
        params_end = _find_balanced_paren_end(class_block, params_start)
        if params_end == -1:
            continue
        tail_index = params_end + 1
        tail = class_block[tail_index : tail_index + 40]
        tail_match = re.match(r"[ \t]*(?:throws[ \t]+[\w., \t]+)?[ \t]*([{;])", tail)
        if not tail_match:
            continue
        full_end = tail_index + tail_match.end()
        matches.append(
            _MethodMatch(
                visibility=match.group("visibility"),
                return_type=match.group("return_type"),
                name=match.group("name"),
                params=class_block[params_start + 1 : params_end],
                tail=tail_match.group(1),
                start_pos=match.start(),
                end_pos=full_end,
            )
        )
    return matches


def _normalize_class_block(class_block: str) -> str:
    """Collapse common multi-line Java method signatures for regex matching."""
    block = class_block
    block = re.sub(
        r"(public|protected|private)\s+([^\n;{]+)\n\s*(\w+\s*\()",
        r"\1 \2 \3",
        block,
    )
    block = re.sub(r"(\w+)\s*\n\s*\(", r"\1(", block)
    return block


def _extract_methods(
    class_block: str,
    class_mapping: str | None,
    class_name: str,
    class_type: str,
    is_enum: bool,
) -> list[ParsedMethod]:
    methods: list[ParsedMethod] = []
    normalized_block = _normalize_class_block(class_block)
    enum_constants_end = _find_enum_constants_end(normalized_block) if is_enum else -1

    for match in _iter_method_matches(normalized_block):
        method_start = match.start()
        method_end = match.end()
        if not _should_accept_method(
            match,
            normalized_block,
            class_name,
            class_type,
            is_enum,
            enum_constants_end,
            method_start,
            method_end,
        ):
            continue

        name = match.group("name")
        visibility = (match.group("visibility") or "package").strip()
        return_type = (match.group("return_type") or "void").strip()
        params_raw = match.group("params") or ""
        parameters = [p.strip() for p in params_raw.split(",") if p.strip()]
        signature = f"{return_type} {name}({params_raw.strip()})"

        annotations = _sanitize_annotations(
            _extract_annotations_before(normalized_block, method_start)
        )
        body = _extract_method_body(normalized_block, method_end)
        complexity = analyze_method_complexity(body)

        http_method, path = _extract_endpoint_metadata(annotations)
        full_path = _join_paths(class_mapping, path)
        security_roles = _extract_secured_roles(annotations)

        methods.append(
            ParsedMethod(
                name=name,
                signature=signature,
                return_type=return_type,
                parameters=parameters,
                visibility=visibility,
                annotations=annotations,
                body=body,
                complexity_score=int(complexity["score"]),
                complexity_level=str(complexity["level"]),
                http_method=http_method,
                path=path or "",
                full_path=full_path,
                security_roles=security_roles,
            )
        )

    return methods


def _find_enum_constants_end(class_block: str) -> int:
    """Return index after enum constant declarations (before first real method)."""
    brace = class_block.find("{")
    if brace == -1:
        return -1
    semi = class_block.find(";", brace)
    return semi + 1 if semi != -1 else brace + 1


def _should_accept_method(
    match: _MethodMatch,
    class_block: str,
    class_name: str,
    class_type: str,
    is_enum: bool,
    enum_constants_end: int,
    start: int,
    end: int,
) -> bool:
    name = match.group("name")
    return_type = (match.group("return_type") or "").strip()

    if name in JAVA_KEYWORDS or return_type in JAVA_KEYWORDS:
        return False
    if is_boilerplate_method_name(name):
        return False
    if is_enum_constant_name(name):
        return False
    if name == class_name:
        return False

    if is_enum and start < enum_constants_end:
        return False

    line_start = class_block.rfind("\n", 0, start) + 1
    line_end = class_block.find("\n", start)
    if line_end == -1:
        line_end = len(class_block)
    line = class_block[line_start:line_end].strip()

    if line.endswith(",") and "{" not in line:
        return False

    after_match = class_block[end : end + 30].lstrip()
    if after_match.startswith(";") and "{" not in line:
        return False

    if "@" in return_type:
        return False

    tail = match.group("tail")
    if tail != "{" and tail != ";":
        return False

    return True


def _extract_method_body(class_block: str, start_pos: int) -> str:
    brace_start = class_block.find("{", start_pos)
    if brace_start == -1:
        return ""

    depth = 0
    for i in range(brace_start, len(class_block)):
        char = class_block[i]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return class_block[brace_start : i + 1]
    return class_block[brace_start:]


def _extract_endpoint_metadata(annotations: list[str]) -> tuple[str | None, str | None]:
    for ann in annotations:
        for mapping_name, http_method in _MAPPING_ANNOTATIONS.items():
            if ann.startswith(f"@{mapping_name}"):
                path_match = _PATH_VALUE_RE.search(ann)
                path = path_match.group(1) if path_match else ""
                if mapping_name == "RequestMapping":
                    method_match = re.search(r"RequestMethod\.(\w+)", ann)
                    http = method_match.group(1).upper() if method_match else "GET"
                    return http, path
                return http_method, path
    return None, None


def _extract_secured_roles(annotations: list[str]) -> list[str]:
    roles: list[str] = []
    for ann in annotations:
        if ann.startswith("@Secured"):
            match = _SECURED_RE.search(ann + ")")
            if match:
                raw = match.group(1)
                roles.extend(
                    r.strip().strip('"').strip("'")
                    for r in raw.split(",")
                    if r.strip()
                )
    return roles


def _join_paths(base: str | None, sub: str | None) -> str | None:
    if not base and not sub:
        return None
    if not base:
        return sub
    if not sub:
        return base.rstrip("/") or base
    return f"{base.rstrip('/')}/{sub.lstrip('/')}"


def _class_to_dict(cls: ParsedClass) -> dict[str, Any]:
    return {
        "name": cls.name,
        "package": cls.package,
        "class_type": cls.class_type,
        "file_path": cls.file_path,
        "annotations": cls.annotations,
        "imports": cls.imports,
        "class_level_mapping": cls.class_level_mapping,
        "methods": [
            {
                "name": m.name,
                "signature": m.signature,
                "return_type": m.return_type,
                "parameters": m.parameters,
                "visibility": m.visibility,
                "annotations": m.annotations,
                "body": m.body,
                "complexity_score": m.complexity_score,
                "complexity_level": m.complexity_level,
                "http_method": m.http_method,
                "path": m.path,
                "full_path": m.full_path,
                "security_roles": m.security_roles,
            }
            for m in cls.methods
        ],
    }
