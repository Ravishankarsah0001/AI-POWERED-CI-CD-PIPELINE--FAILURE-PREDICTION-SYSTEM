import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(BASE_DIR, "predictions.db")


def _ensure_history_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workflow_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            repo_url TEXT,
            workflow_name TEXT,
            run_id TEXT UNIQUE,
            status TEXT,
            conclusion TEXT,
            created_at TEXT,
            completed_at TEXT,
            duration_ms INTEGER,
            commit_sha TEXT,
            changed_files INTEGER,
            lines_added INTEGER,
            lines_deleted INTEGER,
            job_count INTEGER,
            step_count INTEGER,
            failure_reason TEXT,
            test_count INTEGER,
            test_failures INTEGER,
            log_summary TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_created_at ON workflow_runs(created_at)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS jenkins_builds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_name TEXT,
            build_number INTEGER,
            result TEXT,
            duration_ms INTEGER,
            started_at TEXT,
            completed_at TEXT,
            cause TEXT,
            changed_files INTEGER,
            test_passed INTEGER,
            test_failed INTEGER,
            test_skipped INTEGER,
            log_text TEXT,
            external_run_id TEXT
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_jenkins_builds_started_at ON jenkins_builds(started_at)")


def _to_int(value, default=None):
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


# -----------------------------
# INIT DATABASE
# -----------------------------
def init_db():
    conn   = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            error_count          INTEGER,
            warning_count        INTEGER,
            dependency_downloads INTEGER,
            install_steps        INTEGER,
            has_git_clone        INTEGER,
            prediction           INTEGER,
            probability          REAL,
            timestamp            TEXT
        )
    """)

    cursor.execute("PRAGMA table_info(predictions)")
    existing_columns = [row[1] for row in cursor.fetchall()]

    if "timestamp" not in existing_columns:
        cursor.execute("ALTER TABLE predictions ADD COLUMN timestamp TEXT")
        cursor.execute(
            "UPDATE predictions SET timestamp = datetime('now') WHERE timestamp IS NULL"
        )

    _ensure_history_tables(cursor)

    conn.commit()
    conn.close()


# -----------------------------
# INSERT DATA
# ✅ FIX: explicitly pass datetime('now') so timestamp is never NULL
# -----------------------------
def insert_prediction(error_count, warning_count, dependency_downloads,
                      install_steps, has_git_clone, prediction, probability):
    conn   = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO predictions
        (error_count, warning_count, dependency_downloads,
         install_steps, has_git_clone, prediction, probability, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
    """, (error_count, warning_count, dependency_downloads,
          install_steps, has_git_clone, prediction, probability))
    conn.commit()
    conn.close()


def insert_workflow_run(run: dict):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO workflow_runs (
            repo_url, workflow_name, run_id, status, conclusion,
            created_at, completed_at, duration_ms, commit_sha,
            changed_files, lines_added, lines_deleted, job_count,
            step_count, failure_reason, test_count, test_failures, log_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        run.get("repo_url"),
        run.get("workflow_name"),
        str(run.get("run_id")) if run.get("run_id") is not None else None,
        run.get("status"),
        run.get("conclusion"),
        run.get("created_at"),
        run.get("completed_at"),
        _to_int(run.get("duration_ms")),
        run.get("commit_sha"),
        _to_int(run.get("changed_files")),
        _to_int(run.get("lines_added")),
        _to_int(run.get("lines_deleted")),
        _to_int(run.get("job_count")),
        _to_int(run.get("step_count")),
        run.get("failure_reason"),
        _to_int(run.get("test_count")),
        _to_int(run.get("test_failures")),
        run.get("log_summary"),
    ))
    conn.commit()
    conn.close()


def insert_jenkins_build(build: dict):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO jenkins_builds (
            job_name, build_number, result, duration_ms, started_at,
            completed_at, cause, changed_files, test_passed, test_failed,
            test_skipped, log_text, external_run_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        build.get("job_name"),
        _to_int(build.get("build_number")),
        build.get("result"),
        _to_int(build.get("duration_ms")),
        build.get("started_at"),
        build.get("completed_at"),
        build.get("cause"),
        _to_int(build.get("changed_files")),
        _to_int(build.get("test_passed")),
        _to_int(build.get("test_failed")),
        _to_int(build.get("test_skipped")),
        build.get("log_text"),
        build.get("external_run_id"),
    ))
    conn.commit()
    conn.close()


# -----------------------------
# FETCH RECENT 10 (dashboard)
# -----------------------------
def get_predictions():
    conn   = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(predictions)")
    cols = [r[1] for r in cursor.fetchall()]
    ts   = "timestamp" if "timestamp" in cols else "'N/A'"

    cursor.execute(f"""
        SELECT id, error_count, warning_count, dependency_downloads,
               install_steps, has_git_clone, prediction, probability, {ts}
        FROM predictions
        ORDER BY id DESC
        LIMIT 10
    """)
    data = cursor.fetchall()
    conn.close()
    return data


# -----------------------------
# FETCH ALL (history analyser)
# -----------------------------
def get_all_predictions():
    conn   = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(predictions)")
    cols = [r[1] for r in cursor.fetchall()]
    ts   = "timestamp" if "timestamp" in cols else "'N/A'"

    cursor.execute(f"""
        SELECT id, error_count, warning_count, dependency_downloads,
               install_steps, has_git_clone, prediction, probability, {ts}
        FROM predictions
        ORDER BY id DESC
    """)
    data = cursor.fetchall()
    conn.close()
    return data


# -----------------------------
# FETCH SUMMARY STATS
# -----------------------------
def get_summary_stats():
    conn   = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT COUNT(*) FROM predictions")
        total = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM predictions WHERE prediction = 1")
        failures = cursor.fetchone()[0]

        cursor.execute("SELECT AVG(probability) FROM predictions")
        avg_prob = cursor.fetchone()[0] or 0

        cursor.execute("SELECT AVG(probability) FROM predictions WHERE prediction = 1")
        avg_fail_prob = cursor.fetchone()[0] or 0

        cursor.execute("SELECT AVG(probability) FROM predictions WHERE prediction = 0")
        avg_safe_prob = cursor.fetchone()[0] or 0
    except sqlite3.OperationalError:
        total = failures = 0
        avg_prob = avg_fail_prob = avg_safe_prob = 0
    finally:
        conn.close()

    return {
        "total":         total,
        "failures":      failures,
        "safe":          total - failures,
        "failure_rate":  round((failures / total * 100) if total > 0 else 0, 2),
        "avg_prob":      round(avg_prob      * 100, 2),
        "avg_fail_prob": round(avg_fail_prob * 100, 2),
        "avg_safe_prob": round(avg_safe_prob * 100, 2),
    }