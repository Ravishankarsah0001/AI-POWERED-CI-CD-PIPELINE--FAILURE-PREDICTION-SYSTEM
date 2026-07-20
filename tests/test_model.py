import os
import sys
import json

import bcrypt
import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app import auth as auth_module
    from app import database as db_module

    users_file = tmp_path / "users.json"
    db_file = tmp_path / "predictions.db"

    monkeypatch.setattr(auth_module, "USERS_FILE", str(users_file))
    monkeypatch.setattr(db_module, "DB_PATH", str(db_file))

    from app.app import create_app

    app = create_app()
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    # Create deterministic test user for login-required routes.
    auth_module.User.create("smoke-test", "test-password-123")

    with app.test_client() as test_client:
        yield test_client


def _login(client):
    return client.post(
        "/login",
        data={"username": "smoke-test", "password": "test-password-123"},
        follow_redirects=False,
    )


def test_predict_requires_auth(client):
    response = client.post(
        "/predict",
        json={
            "error_count": 1,
            "warning_count": 1,
            "dependency_downloads": 10,
            "install_steps": 1,
            "has_git_clone": 1,
        },
    )
    assert response.status_code == 302
    assert "/login" in response.headers.get("Location", "")


def test_predict_endpoint_after_login(client):
    login_response = _login(client)
    assert login_response.status_code == 302

    response = client.post(
        "/predict",
        json={
            "error_count": 0,
            "warning_count": 1,
            "dependency_downloads": 12,
            "install_steps": 1,
            "has_git_clone": 1,
        },
    )
    assert response.status_code == 200

    payload = response.get_json()
    assert isinstance(payload, dict)
    assert "prediction" in payload
    assert "probability" in payload
    assert "suggestions" in payload


def test_history_has_prediction_after_insert(client):
    _login(client)

    predict_response = client.post(
        "/predict",
        json={
            "error_count": 4,
            "warning_count": 4,
            "dependency_downloads": 40,
            "install_steps": 2,
            "has_git_clone": 1,
        },
    )
    assert predict_response.status_code == 200

    history_response = client.get("/history")
    assert history_response.status_code == 200

    rows = history_response.get_json()
    assert isinstance(rows, list)
    assert len(rows) >= 1
    assert "timestamp" in rows[0]


def test_history_export_endpoint_returns_csv(client):
    _login(client)

    predict_response = client.post(
        "/predict",
        json={
            "error_count": 4,
            "warning_count": 4,
            "dependency_downloads": 40,
            "install_steps": 2,
            "has_git_clone": 1,
        },
    )
    assert predict_response.status_code == 200

    export_response = client.get("/history/export")
    assert export_response.status_code == 200
    assert export_response.mimetype == "text/csv"
    assert b"error_count" in export_response.data


def test_recent_alerts_endpoint_returns_items(client):
    _login(client)

    response = client.post(
        "/predict",
        json={
            "error_count": 6,
            "warning_count": 5,
            "dependency_downloads": 48,
            "install_steps": 3,
            "has_git_clone": 1,
        },
    )
    assert response.status_code == 200

    alerts_response = client.get("/alerts/recent")
    assert alerts_response.status_code == 200
    payload = alerts_response.get_json()
    assert isinstance(payload, list)
    assert len(payload) >= 1


def test_model_versions_endpoint_returns_manifest(client):
    response = client.get("/model/versions")
    assert response.status_code == 200
    payload = response.get_json()
    assert "current_version" in payload
    assert isinstance(payload.get("versions"), list)


def test_settings_endpoint_persists_preferences(client):
    _login(client)

    response = client.get("/settings")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["theme"] in {"dark", "light"}
    assert isinstance(payload["auto_refresh"], bool)

    update_response = client.post(
        "/settings",
        json={"theme": "light", "auto_refresh": False},
    )
    assert update_response.status_code == 200

    follow_up = client.get("/settings")
    assert follow_up.status_code == 200
    updated = follow_up.get_json()
    assert updated["theme"] == "light"
    assert updated["auto_refresh"] is False


def test_summary_stats_handles_missing_predictions_table(tmp_path, monkeypatch):
    from app import database as db_module

    db_file = tmp_path / "predictions.db"
    monkeypatch.setattr(db_module, "DB_PATH", str(db_file))

    db_module.init_db()

    import sqlite3
    conn = sqlite3.connect(str(db_file))
    conn.execute("DROP TABLE predictions")
    conn.commit()
    conn.close()

    stats = db_module.get_summary_stats()

    assert stats["total"] == 0
    assert stats["failures"] == 0
    assert stats["safe"] == 0
    assert stats["failure_rate"] == 0
    assert stats["avg_prob"] == 0


def test_health_summary_endpoint(client):
    response = client.get("/health/summary")
    assert response.status_code == 200

    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["model"] == "ok"
    assert payload["uptime_seconds"] >= 0


def test_health_summary_returns_actionable_recommendations(client):
    _login(client)

    client.post(
        "/predict",
        json={
            "error_count": 6,
            "warning_count": 5,
            "dependency_downloads": 48,
            "install_steps": 3,
            "has_git_clone": 1,
        },
    )

    response = client.get("/health/summary")
    assert response.status_code == 200

    payload = response.get_json()
    assert isinstance(payload.get("recommendations"), list)
    assert len(payload["recommendations"]) >= 1


def test_bootstrap_admin_refreshes_password_for_current_default(tmp_path, monkeypatch):
    from app import auth as auth_module
    from app import database as db_module

    users_file = tmp_path / "users.json"
    db_file = tmp_path / "predictions.db"

    monkeypatch.setattr(auth_module, "USERS_FILE", str(users_file))
    monkeypatch.setattr(db_module, "DB_PATH", str(db_file))
    monkeypatch.setenv("DEFAULT_ADMIN_PASSWORD", "bootstrap-password-123")

    stale_hash = bcrypt.hashpw(b"stale-password", bcrypt.gensalt()).decode("utf-8")
    users_file.write_text(json.dumps({
        "admin": {
            "username": "admin",
            "password": stale_hash,
            "role": "admin",
        }
    }))

    auth_module._bootstrap_admin()

    assert auth_module.User.verify("admin", "bootstrap-password-123") is not None
    assert auth_module.User.verify("admin", "stale-password") is None