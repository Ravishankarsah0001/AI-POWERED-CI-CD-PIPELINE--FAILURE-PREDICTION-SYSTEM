"""GitHub Actions history ingestion helpers."""

import csv
import os
import sys
from datetime import datetime, timezone, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.database import init_db, insert_workflow_run
from src.github_integration import (
    fetch_workflow_runs,
    get_workflow_logs,
    extract_log_text,
    parse_logs
)


def _parse_iso8601(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _duration_ms(started_at, completed_at):
    start = _parse_iso8601(started_at)
    end = _parse_iso8601(completed_at)
    if not start or not end:
        return None
    return int(max((end - start).total_seconds() * 1000, 0))


def _test_summary_from_log(log_text):
    if not log_text:
        return None, None

    passed = failed = 0
    for line in log_text.splitlines():
        lower = line.lower()
        if "passed" in lower and any(char.isdigit() for char in line):
            passed += 1
        if "failed" in lower and any(char.isdigit() for char in line):
            failed += 1
    return passed or None, failed or None


def collect_github_history(repo, token=None, days=None, per_page=100, max_pages=5, log_sample_limit=10):
    runs = fetch_workflow_runs(repo, token=token, per_page=per_page, max_pages=max_pages)
    if isinstance(runs, dict) and "error" in runs:
        return runs

    cutoff = None
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(days))

    collected = []
    repo_url = f"https://github.com/{repo}"

    for index, run in enumerate(runs):
        created_at = run.get("created_at")
        created_dt = _parse_iso8601(created_at)
        if cutoff and created_dt and created_dt < cutoff:
            continue

        conclusion = run.get("conclusion") or run.get("status") or "unknown"
        log_text = ""
        if conclusion in {"failure", "timed_out", "cancelled"} or index < log_sample_limit:
            log_zip = get_workflow_logs(repo, run.get("id"), token)
            log_text = extract_log_text(log_zip) if log_zip else ""

        parsed = parse_logs(log_text) if log_text else None
        root_cause = (parsed or {}).get("root_cause") or "Unknown"
        test_passed, test_failed = _test_summary_from_log(log_text)

        completed_at = run.get("updated_at") or run.get("run_started_at")
        collected.append({
            "repo_url": repo_url,
            "workflow_name": run.get("name") or run.get("path") or "Workflow Run",
            "run_id": run.get("id"),
            "status": run.get("status"),
            "conclusion": run.get("conclusion"),
            "created_at": created_at,
            "completed_at": completed_at,
            "duration_ms": _duration_ms(run.get("run_started_at"), completed_at),
            "commit_sha": run.get("head_sha"),
            "changed_files": None,
            "lines_added": None,
            "lines_deleted": None,
            "job_count": None,
            "step_count": None,
            "failure_reason": root_cause,
            "test_count": test_passed if test_passed is not None else None,
            "test_failures": test_failed if test_failed is not None else None,
            "log_summary": (log_text[:4000] if log_text else None),
        })

    return collected


def ingest_github_history(repo, token=None, days=None, per_page=100, max_pages=5, output_csv=None):
    init_db()
    runs = collect_github_history(
        repo,
        token=token,
        days=days,
        per_page=per_page,
        max_pages=max_pages,
    )

    if isinstance(runs, dict) and "error" in runs:
        return runs

    for run in runs:
        insert_workflow_run(run)

    if output_csv:
        _write_csv(output_csv, runs)

    return {
        "source": "github",
        "repo": repo,
        "runs_collected": len(runs),
        "csv_output": output_csv,
    }


def _write_csv(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if not rows:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            handle.write("")
        return

    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)