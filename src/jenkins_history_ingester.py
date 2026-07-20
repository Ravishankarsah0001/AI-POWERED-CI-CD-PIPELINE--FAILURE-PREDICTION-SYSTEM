"""Jenkins build history ingestion helpers."""

import csv
import os
import re
import sys
from datetime import datetime, timezone, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.database import init_db, insert_jenkins_build
from src.jenkins_integration import get_job_builds, get_console_output


TEST_PASS_RE = re.compile(r"(\d+)\s+passed", re.IGNORECASE)
TEST_FAIL_RE = re.compile(r"(\d+)\s+failed", re.IGNORECASE)
TEST_SKIP_RE = re.compile(r"(\d+)\s+skipped", re.IGNORECASE)


def _started_at(timestamp_ms):
    if timestamp_ms is None:
        return None
    try:
        return datetime.fromtimestamp(int(timestamp_ms) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _completed_at(timestamp_ms, duration_ms):
    if timestamp_ms is None:
        return None
    try:
        completed = datetime.fromtimestamp((int(timestamp_ms) + int(duration_ms)) / 1000, tz=timezone.utc)
        return completed.isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _test_summary(log_text):
    if not log_text:
        return None, None, None

    passed = failed = skipped = None
    pass_match = TEST_PASS_RE.search(log_text)
    fail_match = TEST_FAIL_RE.search(log_text)
    skip_match = TEST_SKIP_RE.search(log_text)

    if pass_match:
        passed = int(pass_match.group(1))
    if fail_match:
        failed = int(fail_match.group(1))
    if skip_match:
        skipped = int(skip_match.group(1))

    return passed, failed, skipped


def collect_jenkins_history(jenkins_url, job_name, user=None, token=None, max_builds=25):
    builds = get_job_builds(jenkins_url, job_name, user=user, token=token, max_builds=max_builds)
    collected = []

    for build in builds:
        build_url = build.get("url")
        log_text = get_console_output(build_url, user=user, token=token) if build_url else ""
        test_passed, test_failed, test_skipped = _test_summary(log_text)
        started_at = _started_at(build.get("timestamp"))
        completed_at = _completed_at(build.get("timestamp"), build.get("duration", 0))

        collected.append({
            "job_name": job_name,
            "build_number": build.get("number"),
            "result": build.get("result") or ("BUILDING" if build.get("building") else "UNKNOWN"),
            "duration_ms": build.get("duration"),
            "started_at": started_at,
            "completed_at": completed_at,
            "cause": build.get("description") or "unknown",
            "changed_files": None,
            "test_passed": test_passed,
            "test_failed": test_failed,
            "test_skipped": test_skipped,
            "log_text": log_text[:10000] if log_text else None,
            "external_run_id": build_url,
        })

    return collected


def ingest_jenkins_history(jenkins_url, job_name, user=None, token=None, max_builds=25, output_csv=None):
    init_db()
    builds = collect_jenkins_history(jenkins_url, job_name, user=user, token=token, max_builds=max_builds)

    for build in builds:
        insert_jenkins_build(build)

    if output_csv:
        _write_csv(output_csv, builds)

    return {
        "source": "jenkins",
        "job_name": job_name,
        "builds_collected": len(builds),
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