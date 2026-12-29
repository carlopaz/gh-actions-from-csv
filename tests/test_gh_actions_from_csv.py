"""Tests for the CSV to GitHub Actions workflow generator."""

import csv
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gh_actions_from_csv import (
    CsvWorkflowError,
    build_jobs,
    convert,
    read_rows,
    render_workflow,
)

EXAMPLE = ROOT / "examples" / "ci.csv"


def parse_generated(text: str) -> dict:
    data = yaml.safe_load(text)
    # PyYAML (YAML 1.1) reads bare 'on' as boolean True.
    if True in data and "on" not in data:
        data["on"] = data.pop(True)
    return data


def write_csv(tmp_path: Path, rows: list[list[str]]) -> Path:
    path = tmp_path / "workflow.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)
    return path


def test_example_generates_valid_yaml(tmp_path):
    out = tmp_path / "ci.yml"
    assert convert(EXAMPLE, out, "CI del estudio") == 0
    data = parse_generated(out.read_text(encoding="utf-8"))
    assert data["name"] == "CI del estudio"
    assert list(data["on"]) == ["push", "pull_request"]
    assert list(data["jobs"]) == ["build", "package"]
    assert data["jobs"]["package"]["needs"] == ["build"]
    assert data["jobs"]["build"]["steps"][1]["with"]["python-version"] == "3.12"


def test_multiline_command_and_quoting():
    jobs = build_jobs([
        {
            "job": "check",
            "step_name": 'Echo "hola"',
            "uses": "",
            "run": 'echo "uno"\necho "dos"',
            "with": "",
            "runs_on": "",
            "needs": "",
            "_line": "2",
        }
    ])
    data = parse_generated(render_workflow(jobs, "Prueba", ["workflow_dispatch"]))
    assert data["jobs"]["check"]["steps"][0]["name"] == 'Echo "hola"'
    assert data["jobs"]["check"]["steps"][0]["run"] == 'echo "uno"\necho "dos"\n'
    assert "workflow_dispatch" in data["on"]


def test_validation_errors(tmp_path):
    for rows, message in [
        ([["job", "step_name"], ["build", "Checkout"]], "needs 'uses' or 'run'"),
        ([["job"], ["build"]], "Missing required columns"),
        ([["job", "step_name", "uses", "run"], ["build", "Both", "actions/checkout@v4", "echo hi"]], "cannot have both"),
        ([["job", "step_name", "run", "needs"], ["a", "A", "echo a", "b"]], "unknown job"),
        ([["job", "step_name", "run", "needs"], ["a", "A", "echo a", "b"], ["b", "B", "echo b", "a"]], "Dependency cycle"),
    ]:
        path = write_csv(tmp_path, rows)
        try:
            read_rows(path) if "Missing required" in message else build_jobs(read_rows(path))
        except CsvWorkflowError as exc:
            assert message in str(exc), str(exc)
        else:
            raise AssertionError(f"Expected error containing {message!r}")


def test_cli_success_and_failure(tmp_path):
    out = tmp_path / "out.yml"
    result = subprocess.run(
        [sys.executable, "gh_actions_from_csv.py", str(EXAMPLE), "-o", str(out), "--on", "push"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "OK: 2 jobs, 5 steps" in result.stdout
    assert list(parse_generated(out.read_text(encoding="utf-8"))["on"]) == ["push"]

    bad = write_csv(tmp_path, [["job", "step_name"], ["x", "y"]])
    failed = subprocess.run(
        [sys.executable, "gh_actions_from_csv.py", str(bad), "-o", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert failed.returncode == 1
    assert "needs 'uses' or 'run'" in failed.stderr
