import os
import sys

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