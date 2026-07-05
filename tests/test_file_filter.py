"""Tests for file discovery and filtering."""

from pathlib import Path

from analyzer.config import get_config
from analyzer.file_filter import discover_files, is_allowed_file


def test_allowed_java_python_markdown_files(tmp_path: Path) -> None:
    config = get_config()
    java_file = tmp_path / "src" / "Main.java"
    py_file = tmp_path / "analyzer" / "main.py"
    md_file = tmp_path / "README.md"
    java_file.parent.mkdir(parents=True)
    py_file.parent.mkdir(parents=True)
    for path in (java_file, py_file, md_file):
        path.write_text("sample", encoding="utf-8")
        assert is_allowed_file(path, config)


def test_ignored_directories_are_excluded(tmp_path: Path) -> None:
    config = get_config()
    ignored = tmp_path / "build" / "Generated.java"
    allowed = tmp_path / "src" / "Service.java"
    ignored.parent.mkdir(parents=True)
    allowed.parent.mkdir(parents=True)
    ignored.write_text("class X {}", encoding="utf-8")
    allowed.write_text("class Y {}", encoding="utf-8")

    assert not is_allowed_file(ignored, config)
    assert is_allowed_file(allowed, config)

    discovered = discover_files(tmp_path, config)
    assert allowed.resolve() in discovered
    assert ignored.resolve() not in discovered
