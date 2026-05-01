"""
src/real_log_parser.py
─────────────────────
Parses actual CI/CD log text (from GitHub Actions or Jenkins) and extracts
quantitative features that feed directly into the ML model.

Replaces the naive log.count("error") approach with:
  - Regex-based error / warning classification
  - Stack trace detection
  - Dependency failure fingerprinting
  - Test result extraction
  - Step timing analysis
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional


# ─────────────────────────────────────────────
# REGEX PATTERNS
# ─────────────────────────────────────────────

# Errors — ordered most-specific → least-specific
ERROR_PATTERNS = [
    # Python
    re.compile(r'\b(SyntaxError|ImportError|ModuleNotFoundError|AttributeError|'
               r'TypeError|ValueError|RuntimeError|OSError|FileNotFoundError|'
               r'PermissionError|IndentationError|NameError|KeyError|'
               r'IndexError|ZeroDivisionError|RecursionError)\b', re.IGNORECASE),
    # JavaScript / Node
    re.compile(r'\b(ReferenceError|RangeError|TypeError|URIError|EvalError|'
               r'ENOENT|EACCES|ECONNREFUSED|ENOTFOUND)\b'),
    # Java / Maven / Gradle
    re.compile(r'\b(NullPointerException|ClassNotFoundException|'
               r'IllegalArgumentException|ArrayIndexOutOfBoundsException|'
               r'BUILD FAILURE|COMPILATION ERROR)\b', re.IGNORECASE),
    # Generic
    re.compile(r'\b(error|failed|failure|fatal|critical|exception|crash|abort)\b',
               re.IGNORECASE),
    # Exit codes
    re.compile(r'(exit code [1-9]\d*|exited with [1-9]|returned [1-9]\d*)',
               re.IGNORECASE),
    # Docker
    re.compile(r'(docker.*error|container.*failed|image.*not found)',
               re.IGNORECASE),
]

WARNING_PATTERNS = [
    re.compile(r'\b(DeprecationWarning|PendingDeprecationWarning|UserWarning|'
               r'FutureWarning|RuntimeWarning|ResourceWarning)\b', re.IGNORECASE),
    re.compile(r'\b(warning|warn|deprecated|caution|notice)\b', re.IGNORECASE),
    re.compile(r'\b(npm warn|pip warning|gradle warning|maven warning)\b',
               re.IGNORECASE),
]

DEP_FAILURE_PATTERNS = [
    re.compile(r'(npm err|npm error|yarn error|pip error|pip install.*error|'
               r'poetry install.*error|composer install.*error|'
               r'gem install.*error|go get.*error|cargo.*error|'
               r'apt-get.*error|yum.*error|brew.*error)',
               re.IGNORECASE),
    re.compile(r'(failed to install|installation failed|dependency.*not found|'
               r'package.*not found|could not resolve|resolution failed|'
               r'network.*error.*download|timeout.*download)',
               re.IGNORECASE),
]

TEST_FAIL_PATTERNS = [
    re.compile(r'(tests? failed|test.*FAIL|FAILED.*test|assertion.*error|'
               r'assert.*failed|pytest.*failed|jest.*fail|mocha.*fail|'
               r'junit.*failure|test suite.*failed)',
               re.IGNORECASE),
]

TEST_PASS_PATTERNS = [
    re.compile(r'(tests? passed|all tests.*ok|test.*passed|pytest.*passed|'
               r'jest.*passed|tests.*successful)',
               re.IGNORECASE),
]

GIT_CLONE_PATTERN = re.compile(
    r'(cloning into|git clone|checkout.*@|fetching.*repo)', re.IGNORECASE
)

INSTALL_STEP_PATTERNS = [
    re.compile(r'(npm install|npm ci|yarn install|yarn add|pip install|'
               r'pip3 install|poetry install|composer install|bundle install|'
               r'go mod download|cargo build|mvn install|gradle build|'
               r'apt-get install|yum install)',
               re.IGNORECASE),
]

TIMEOUT_PATTERN = re.compile(
    r'(timed? out|timeout|exceeded.*time|time.*limit|SIGTERM)', re.IGNORECASE
)

PERMISSION_PATTERN = re.compile(
    r'(permission denied|access denied|EACCES|unauthorized|403 Forbidden)',
    re.IGNORECASE
)

STACK_TRACE_PATTERN = re.compile(
    r'(Traceback \(most recent|at .+\(.+:\d+\)|File ".+", line \d+|'
               r'\s+at \w+\.\w+\()',
    re.IGNORECASE
)

# Extract test counts: "5 passed, 2 failed" or "2 failures, 3 errors"
TEST_COUNT_PATTERN = re.compile(
    r'(\d+)\s+(passed|failed|errors?|skipped|warnings?)', re.IGNORECASE
)

# Extract dependency count from package manager output
DEP_COUNT_PATTERN = re.compile(
    r'(added|installing|downloaded|resolved)\s+(\d+)\s+(packages?|modules?|deps?)',
    re.IGNORECASE
)


# ─────────────────────────────────────────────
# RESULT DATACLASS
# ─────────────────────────────────────────────

@dataclass
class ParsedLogFeatures:
    error_count: int = 0
    warning_count: int = 0
    dependency_downloads: int = 20
    install_steps: int = 1
    has_git_clone: int = 0

    # Extra rich fields (not fed to model but useful for display)
    has_test_failure: bool = False
    has_dep_failure: bool = False
    has_stack_trace: bool = False
    has_timeout: bool = False
    has_permission_error: bool = False
    test_passed: int = 0
    test_failed: int = 0
    root_cause: str = "Unknown"
    raw_error_lines: List[str] = field(default_factory=list)

    def to_model_dict(self) -> dict:
        """Return only the features the ML model expects."""
        return {
            "error_count":          min(self.error_count, 10),
            "warning_count":        min(self.warning_count, 10),
            "dependency_downloads": min(self.dependency_downloads, 100),
            "install_steps":        min(self.install_steps, 5),
            "has_git_clone":        self.has_git_clone,
        }


# ─────────────────────────────────────────────
# MAIN PARSER
# ─────────────────────────────────────────────

def parse_log(log_text: str, max_errors: int = 10, max_warnings: int = 10) -> ParsedLogFeatures:
    """
    Parse a raw CI/CD log string and return structured features.
    Works on GitHub Actions zip-extracted text and Jenkins console output.
    """
    if not log_text or not log_text.strip():
        return ParsedLogFeatures()

    result = ParsedLogFeatures()
    lines = log_text.splitlines()

    # ── Counters (track unique lines to avoid inflating counts)
    seen_error_lines = set()
    seen_warning_lines = set()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        lower = stripped.lower()

        # ── Errors
        for pat in ERROR_PATTERNS:
            if pat.search(stripped):
                key = stripped[:120]  # deduplicate by first 120 chars
                if key not in seen_error_lines:
                    seen_error_lines.add(key)
                    result.error_count += 1
                    if len(result.raw_error_lines) < 5:
                        result.raw_error_lines.append(stripped[:200])
                break  # one match per line is enough

        # ── Warnings
        for pat in WARNING_PATTERNS:
            if pat.search(stripped):
                key = stripped[:120]
                if key not in seen_warning_lines:
                    seen_warning_lines.add(key)
                    result.warning_count += 1
                break

        # ── Install steps
        for pat in INSTALL_STEP_PATTERNS:
            if pat.search(stripped):
                result.install_steps = min(result.install_steps + 1, 5)
                break

        # ── Git clone
        if GIT_CLONE_PATTERN.search(stripped):
            result.has_git_clone = 1

        # ── Dep failures
        for pat in DEP_FAILURE_PATTERNS:
            if pat.search(stripped):
                result.has_dep_failure = True
                result.error_count = min(result.error_count + 1, max_errors)
                break

        # ── Test failures
        for pat in TEST_FAIL_PATTERNS:
            if pat.search(stripped):
                result.has_test_failure = True
                break

        # ── Stack traces
        if STACK_TRACE_PATTERN.search(stripped):
            result.has_stack_trace = True

        # ── Timeout
        if TIMEOUT_PATTERN.search(stripped):
            result.has_timeout = True

        # ── Permission errors
        if PERMISSION_PATTERN.search(stripped):
            result.has_permission_error = True

    # ── Dependency count from package manager output
    for match in DEP_COUNT_PATTERN.finditer(log_text[:10000]):  # only first 10k chars
        try:
            count = int(match.group(2))
            if count > result.dependency_downloads:
                result.dependency_downloads = min(count, 100)
        except (ValueError, IndexError):
            pass

    # ── Test counts
    test_counts = {"passed": 0, "failed": 0}
    for match in TEST_COUNT_PATTERN.finditer(log_text):
        try:
            n = int(match.group(1))
            category = match.group(2).lower()
            if "pass" in category:
                test_counts["passed"] += n
            elif "fail" in category or "error" in category:
                test_counts["failed"] += n
        except (ValueError, IndexError):
            pass

    result.test_passed = test_counts["passed"]
    result.test_failed = test_counts["failed"]
    if result.test_failed > 0:
        result.has_test_failure = True
        result.error_count = min(result.error_count + result.test_failed, max_errors)

    # ── Cap counts
    result.error_count   = min(result.error_count,   max_errors)
    result.warning_count = min(result.warning_count, max_warnings)
    result.install_steps = max(1, result.install_steps)

    # ── Root cause detection (priority order)
    result.root_cause = _detect_root_cause(result)

    return result


def _detect_root_cause(f: ParsedLogFeatures) -> str:
    """Determine the most likely root cause from parsed features."""
    if f.has_timeout:
        return "Timeout"
    if f.has_permission_error:
        return "Permission Denied"
    if f.has_dep_failure:
        return "Dependency Failure"
    if f.has_stack_trace and f.error_count > 0:
        return "Runtime Exception"
    if f.has_test_failure:
        return "Test Failure"
    if f.error_count >= 5:
        return "Build Error"
    if f.warning_count >= 5:
        return "Warning Accumulation"
    if f.error_count > 0:
        return "Build Error"
    return "None"


# ─────────────────────────────────────────────
# CONVENIENCE WRAPPER
# ─────────────────────────────────────────────

def parse_logs_to_features(log_text: str, conclusion: Optional[str] = None) -> dict:
    """
    High-level wrapper used by github_integration.py and jenkins_integration.py.
    Returns a dict compatible with predict_failure() inputs.
    """
    features = parse_log(log_text)
    result = features.to_model_dict()
    result["root_cause"] = features.root_cause

    # If the run concluded as failure, ensure at least minimal signal
    if conclusion == "failure" and result["error_count"] == 0:
        result["error_count"] = 2
        result["warning_count"] = max(result["warning_count"], 1)

    return result
