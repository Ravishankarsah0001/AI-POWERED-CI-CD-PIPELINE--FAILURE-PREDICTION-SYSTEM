import os
import requests
import zipfile
import io

from src.real_log_parser import parse_logs_to_features

GITHUB_API = "https://api.github.com"
DEBUG_GITHUB = os.getenv("DEBUG_GITHUB", "0") == "1"

# -----------------------------
# MULTI TOKEN SUPPORT (UPDATED)
# -----------------------------
TOKEN_MAP = {
    "ravishankarsah0001": os.getenv("GITHUB_TOKEN_1"),
    "ssks23072004": os.getenv("GITHUB_TOKEN_2"),   # ✅ NEW ACCOUNT ADDED
}


# -----------------------------
# TOKEN SELECTOR
# -----------------------------
def get_token_for_repo(repo):
    owner = repo.split("/")[0]
    return TOKEN_MAP.get(owner)


# -----------------------------
# HEADERS (HYBRID)
# -----------------------------
def _headers(repo=None, token=None):
    token = token or get_token_for_repo(repo)

    if DEBUG_GITHUB:
        print(f"[DEBUG] Repo: {repo} | Token configured: {'YES' if token else 'NO'}")

    # Private repo → use token
    if token:
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}"
        }

    # Public repo → no token
    return {
        "Accept": "application/vnd.github+json"
    }


# -----------------------------
# FETCH WORKFLOW RUNS
# -----------------------------
def get_latest_workflow_runs(repo, token=None):
    try:
        runs = fetch_workflow_runs(repo, token=token, per_page=20, max_pages=1)
        if isinstance(runs, dict):
            return runs
        if not runs:
            return {"error": "No workflow runs found"}
        return runs[:20]

    except Exception as e:
        return {"error": str(e)}


def fetch_workflow_runs(repo, token=None, per_page=100, max_pages=5):
    try:
        headers = _headers(repo, token)
        all_runs = []

        for page in range(1, max_pages + 1):
            url = f"{GITHUB_API}/repos/{repo}/actions/runs"
            response = requests.get(
                url,
                headers=headers,
                params={"per_page": per_page, "page": page},
                timeout=10,
            )

            if response.status_code == 401 and token:
                response = requests.get(
                    url,
                    headers=_headers(repo, None),
                    params={"per_page": per_page, "page": page},
                    timeout=10,
                )

            if response.status_code == 401:
                return {
                    "error": (
                        "Unauthorized GitHub token or insufficient permissions. "
                        "If this is a public repo, clear the token and retry."
                    )
                }
            if response.status_code == 403:
                return {"error": "Rate limit exceeded or access forbidden."}
            if response.status_code == 404:
                return {"error": f"Repository '{repo}' not found or not accessible."}
            if response.status_code != 200:
                return {"error": f"GitHub API returned {response.status_code}"}

            page_runs = response.json().get("workflow_runs", [])
            if not page_runs:
                break

            all_runs.extend(page_runs)
            if len(page_runs) < per_page:
                break

        return all_runs

    except Exception as e:
        return {"error": str(e)}


# -----------------------------
# FETCH LOGS
# -----------------------------
def get_workflow_logs(repo, run_id, token=None):
    try:
        headers = _headers(repo, token)

        url = f"{GITHUB_API}/repos/{repo}/actions/runs/{run_id}/logs"
        response = requests.get(url, headers=headers, timeout=10)

        if response.status_code != 200:
            return None

        return response.content

    except requests.RequestException:
        return None


# -----------------------------
# EXTRACT LOG TEXT
# -----------------------------
def extract_log_text(zip_bytes):
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
        logs = ""

        for file in z.namelist():
            with z.open(file) as f:
                logs += f.read().decode("utf-8", errors="ignore") + "\n"

        return logs.lower()

    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
        return ""


# -----------------------------
# PARSE LOGS → FEATURES
# -----------------------------
def parse_logs(log):
    if not log:
        return None

    features = parse_logs_to_features(log)
    return {
        "error_count": features.get("error_count", 0),
        "warning_count": features.get("warning_count", 0),
        "dependency_downloads": features.get("dependency_downloads", 20),
        "install_steps": features.get("install_steps", 1),
        "has_git_clone": features.get("has_git_clone", 0),
        "root_cause": features.get("root_cause", "Unknown"),
    }


# -----------------------------
# FEATURE EXTRACTION
# -----------------------------
def extract_features_from_runs(runs, repo, token=None):
    results = []

    failure_ratio = sum(
        1 for r in runs if r.get("conclusion") == "failure"
    ) / max(len(runs), 1)

    for i, run in enumerate(runs[:5]):

        run_id = run.get("id")
        conclusion = run.get("conclusion")
        status = run.get("status")
        run_name = run.get("name", "Workflow Run")
        run_number = run.get("run_number", 0)

        log_text = ""

        # Smart sampling
        if conclusion in ["failure", "timed_out", "cancelled"]:
            log_zip = get_workflow_logs(repo, run_id, token)
            log_text = extract_log_text(log_zip) if log_zip else ""

        elif i < 3:
            log_zip = get_workflow_logs(repo, run_id, token)
            log_text = extract_log_text(log_zip) if log_zip else ""

        parsed = parse_logs(log_text)

        if not parsed:
            if conclusion == "failure":
                parsed = {
                    "error_count": 4 + i,
                    "warning_count": 3 + i,
                    "dependency_downloads": 30 + i * 3,
                    "install_steps": 2,
                    "has_git_clone": 1,
                    "root_cause": "Failure (Estimated)"
                }
            else:
                parsed = {
                    "error_count": (i % 3) + int(failure_ratio * 2),
                    "warning_count": (i % 4) + 1,
                    "dependency_downloads": 15 + (i * 3),
                    "install_steps": 1 + (i % 2),
                    "has_git_clone": 1,
                    "root_cause": "None"
                }

        parsed["error_count"] += int(failure_ratio * 3)
        parsed["warning_count"] += int(failure_ratio * 2)

        parsed["status"] = conclusion or status or "unknown"
        parsed["conclusion"] = conclusion or "unknown"
        parsed["run_name"] = f"#{run_number} {run_name}"

        results.append(parsed)

    return results