"""Local observability tracking for analysis runs."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class StageTimer:
    """Tracks elapsed time for a single pipeline stage."""

    name: str
    start_time: float = field(default_factory=time.perf_counter)
    end_time: float | None = None

    @property
    def duration_seconds(self) -> float:
        end = self.end_time or time.perf_counter()
        return round(end - self.start_time, 4)


class ObservabilityTracker:
    """Collects metrics and timing for an analysis run."""

    def __init__(self, mode: str = "no-llm") -> None:
        self.mode = mode
        self.start_time = datetime.now(timezone.utc).isoformat()
        self.end_time: str | None = None
        self._stage_timers: dict[str, StageTimer] = {}
        self.stage_durations: dict[str, float] = {}
        self.metrics: dict[str, int | float | str | list[str]] = {
            "files_discovered": 0,
            "files_analyzed": 0,
            "classes_discovered": 0,
            "methods_discovered": 0,
            "endpoints_discovered": 0,
            "chunks_created": 0,
            "estimated_tokens": 0,
            "llm_calls": 0,
            "llm_failures": 0,
            "validation_errors": 0,
        }
        self.output_paths: list[str] = []
        self.errors: list[dict[str, str]] = []

    def start_stage(self, name: str) -> None:
        self._stage_timers[name] = StageTimer(name=name)

    def end_stage(self, name: str) -> None:
        timer = self._stage_timers.get(name)
        if timer is None:
            timer = StageTimer(name=name)
            self._stage_timers[name] = timer
        timer.end_time = time.perf_counter()
        self.stage_durations[name] = timer.duration_seconds

    def increment(self, metric: str, amount: int = 1) -> None:
        current = self.metrics.get(metric, 0)
        if isinstance(current, (int, float)):
            self.metrics[metric] = int(current) + amount

    def set_metric(self, name: str, value: int | float | str) -> None:
        self.metrics[name] = value

    def add_error(self, stage: str, error: str) -> None:
        self.errors.append({"stage": stage, "error": error})
        self.increment("validation_errors")

    def add_output_path(self, path: Path | str) -> None:
        self.output_paths.append(str(path))

    def finalize(self) -> None:
        self.end_time = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_time": self.start_time,
            "end_time": self.end_time,
            "mode": self.mode,
            "stage_durations": self.stage_durations,
            "metrics": self.metrics,
            "output_paths": self.output_paths,
            "errors": self.errors,
        }

    def write_report(self, path: Path) -> Path:
        self.finalize()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        self.add_output_path(path)
        return path
