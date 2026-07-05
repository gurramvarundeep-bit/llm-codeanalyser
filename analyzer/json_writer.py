"""Write analysis output as pretty-printed JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from analyzer.schemas import ProjectAnalysis


def write_json(data: ProjectAnalysis | dict[str, Any], output_path: Path) -> Path:
    """Write analysis data to a JSON file with indentation."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(data, ProjectAnalysis):
        payload = data.model_dump(mode="json")
    else:
        payload = data

    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path
