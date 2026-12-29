"""Generate a GitHub Actions workflow YAML file from a CSV definition."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = {"job", "step_name"}
JOB_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
DEFAULT_TRIGGERS = ("push", "pull_request")


class CsvWorkflowError(ValueError):
    """Raised when the CSV definition is invalid."""


def yaml_scalar(value: str) -> str:
    """Quote a string as a JSON-compatible YAML double-quoted scalar."""
    return json.dumps(value, ensure_ascii=False)


def parse_with(value: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in value.split(";"):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise CsvWorkflowError(f"Invalid 'with' entry (expected key=value): {item!r}")
        key, val = item.split("=", 1)
        key = key.strip()
        if not key:
            raise CsvWorkflowError(f"Empty key in 'with': {item!r}")
        result[key] = val.strip()
    return result


def parse_ids(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def read_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise CsvWorkflowError("The CSV file is empty or has no header.")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise CsvWorkflowError(f"Missing required columns: {', '.join(sorted(missing))}")
        rows = []
        for number, row in enumerate(reader, start=2):
            cleaned: dict[str, str] = {}
            for key, value in row.items():
                if key is None:
                    if value and any(str(item).strip() for item in value):
                        raise CsvWorkflowError(f"Line {number}: too many columns")
                    continue
                cleaned[key.strip()] = (value or "").strip()
            if not any(cleaned.values()):
                continue
            cleaned["_line"] = str(number)
            rows.append(cleaned)
    if not rows:
        raise CsvWorkflowError("The CSV file contains no steps.")
    return rows


def build_jobs(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    jobs: dict[str, dict[str, Any]] = {}
    for row in rows:
        line = row["_line"]
        job_id = row.get("job", "")
        step_name = row.get("step_name", "")
        uses = row.get("uses", "")
        run = row.get("run", "")

        if not JOB_ID.match(job_id):
            raise CsvWorkflowError(f"Line {line}: invalid job id {job_id!r}")
        if not step_name:
            raise CsvWorkflowError(f"Line {line}: 'step_name' is required")
        if not uses and not run:
            raise CsvWorkflowError(f"Line {line}: step '{step_name}' needs 'uses' or 'run'")
        if uses and run:
            raise CsvWorkflowError(f"Line {line}: step '{step_name}' cannot have both 'uses' and 'run'")

        step: dict[str, Any] = {"name": step_name}
        if uses:
            step["uses"] = uses
            with_map = parse_with(row.get("with", ""))
            if with_map:
                step["with"] = with_map
        else:
            step["run"] = run

        job = jobs.setdefault(job_id, {"steps": [], "runs_on": "", "needs": []})
        if not job["runs_on"] and row.get("runs_on"):
            job["runs_on"] = row["runs_on"]
        if not job["needs"] and row.get("needs"):
            job["needs"] = parse_ids(row["needs"])
        job["steps"].append(step)

    for job_id, job in jobs.items():
        for dep in job["needs"]:
            if dep == job_id:
                raise CsvWorkflowError(f"Job '{job_id}' cannot depend on itself")
            if dep not in jobs:
                raise CsvWorkflowError(f"Job '{job_id}' depends on unknown job '{dep}'")
    check_cycles(jobs)
    return jobs


def check_cycles(jobs: dict[str, dict[str, Any]]) -> None:
    state: dict[str, int] = {}

    def visit(job_id: str) -> None:
        state[job_id] = 1
        for dep in jobs[job_id]["needs"]:
            if state.get(dep) == 1:
                raise CsvWorkflowError(f"Dependency cycle detected involving '{dep}'")
            if state.get(dep, 0) == 0:
                visit(dep)
        state[job_id] = 2

    for job_id in jobs:
        if state.get(job_id, 0) == 0:
            visit(job_id)


def render_step(step: dict[str, Any], indent: str = "      ") -> list[str]:
    lines = [f"{indent}- name: {yaml_scalar(step['name'])}"]
    if "uses" in step:
        lines.append(f"{indent}  uses: {yaml_scalar(step['uses'])}")
        if "with" in step:
            lines.append(f"{indent}  with:")
            for key, value in step["with"].items():
                lines.append(f"{indent}    {yaml_scalar(key)}: {yaml_scalar(value)}")
    else:
        command = step["run"]
        if "\n" in command:
            lines.append(f"{indent}  run: |")
            for cmd_line in command.splitlines():
                lines.append(f"{indent}    {cmd_line}")
        else:
            lines.append(f"{indent}  run: {yaml_scalar(command)}")
    return lines


def render_workflow(
    jobs: dict[str, dict[str, Any]],
    name: str = "CI desde CSV",
    triggers: list[str] | None = None,
) -> str:
    triggers = triggers or list(DEFAULT_TRIGGERS)
    lines = [
        "# Generado por gh-actions-from-csv · Carlo Peace Studio",
        f"name: {yaml_scalar(name)}",
        "",
        "on:",
    ]
    for trigger in triggers:
        lines.append(f"  {trigger}:")
    lines.extend(["", "permissions:", "  contents: read", "", "jobs:"])

    for job_id, job in jobs.items():
        lines.append(f"  {job_id}:")
        lines.append(f"    runs-on: {yaml_scalar(job['runs_on'] or 'ubuntu-latest')}")
        if job["needs"]:
            needs_list = ", ".join(yaml_scalar(dep) for dep in job["needs"])
            lines.append(f"    needs: [{needs_list}]")
        lines.append("    steps:")
        for step in job["steps"]:
            lines.extend(render_step(step))
    return "\n".join(lines) + "\n"


def convert(
    csv_path: Path,
    output: Path,
    name: str = "CI desde CSV",
    triggers: list[str] | None = None,
) -> int:
    rows = read_rows(csv_path)
    jobs = build_jobs(rows)
    workflow = render_workflow(jobs, name, triggers)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(workflow, encoding="utf-8")
    print(f"OK: {len(jobs)} jobs, {sum(len(j['steps']) for j in jobs.values())} steps -> {output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a GitHub Actions workflow YAML from a CSV definition."
    )
    parser.add_argument("csv", type=Path, help="Path to the CSV file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path(".github/workflows/ci.yml"),
        help="Output workflow file (default: .github/workflows/ci.yml)",
    )
    parser.add_argument("--name", default="CI desde CSV", help="Workflow name")
    parser.add_argument(
        "--on",
        dest="triggers",
        default=",".join(DEFAULT_TRIGGERS),
        help="Comma-separated events (default: push,pull_request)",
    )
    args = parser.parse_args(argv)
    try:
        triggers = parse_ids(args.triggers)
        if not triggers:
            raise CsvWorkflowError("At least one trigger is required")
        return convert(args.csv, args.output, args.name, triggers)
    except (OSError, CsvWorkflowError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
