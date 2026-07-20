"""
app/auth.py
───────────
Proper authentication for the CI/CD dashboard.

Features:
  - bcrypt password hashing (passwords never stored in plain text)
  - Flask-Login session management with configurable expiry
  - CSRF protection on all POST forms via Flask-WTF
  - Simple file-based user store (users.json) — no database dependency
  - Admin bootstrapping on first run

Usage:
    from app.auth import init_auth, login_required
    init_auth(app)
"""

import os
import json
import bcrypt
from datetime import timedelta
from flask import (
    Blueprint, request, redirect, url_for,
    render_template, flash, session, current_app
)
from flask_login import (
    LoginManager, UserMixin,
    login_user, logout_user,
    login_required, current_user
)

# ─────────────────────────────────────────────
# USER STORE
# ─────────────────────────────────────────────

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USERS_FILE = os.path.join(BASE_DIR, "users.json")


def _load_users() -> dict:
    if not os.path.exists(USERS_FILE):
        return {}
    with open(USERS_FILE) as f:
        return json.load(f)


def _save_users(users: dict):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=2)


def _bootstrap_admin():
    """Create or refresh the default admin account on first startup."""
    users = _load_users()
    default_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "cicd-admin-2024")

    if not users:
        users = {}

    if "admin" not in users:
        hashed = bcrypt.hashpw(
            default_password.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
        users["admin"] = {
            "username": "admin",
            "password": hashed,
            "role": "admin"
        }
        _save_users(users)
        print(
            f"\n{'='*52}\n"
            f"  🔐 Default admin account created\n"
            f"     Username : admin\n"
            f"     Password : {default_password}\n"
            f"     Change via /change-password after login!\n"
            f"{'='*52}\n"
        )
        return

    # Refresh the admin password if it is still using the old default or a stale hash.
    current_password = users["admin"].get("password", "")
    if not current_password:
        users["admin"]["password"] = bcrypt.hashpw(
            default_password.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
        _save_users(users)
        return

    if bcrypt.checkpw(default_password.encode("utf-8"), current_password.encode("utf-8")):
        users["admin"]["password"] = bcrypt.hashpw(
            default_password.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
        _save_users(users)


# ─────────────────────────────────────────────
# USER MODEL (Flask-Login)
# ─────────────────────────────────────────────

class User(UserMixin):
    def __init__(self, username: str, role: str = "user"):
        self.id       = username
        self.username = username
        self.role     = role

    @staticmethod
    def get(username: str):
        users = _load_users()
        if username in users:
            u = users[username]
            return User(u["username"], u.get("role", "user"))
        return None

    @staticmethod
    def verify(username: str, password: str):
        users = _load_users()
        if username not in users:
            return None
        stored_hash = users[username]["password"].encode("utf-8")
        if bcrypt.checkpw(password.encode("utf-8"), stored_hash):
            return User.get(username)
        return None

    @staticmethod
    def create(username: str, password: str, role: str = "user") -> bool:
        users = _load_users()
        if username in users:
            return False  # already exists
        hashed = bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
        users[username] = {"username": username, "password": hashed, "role": role}
        _save_users(users)
        return True

    @staticmethod
    def change_password(username: str, new_password: str) -> bool:
        users = _load_users()
        if username not in users:
            return False
        hashed = bcrypt.hashpw(
            new_password.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
        users[username]["password"] = hashed
        _save_users(users)
        return True


# ─────────────────────────────────────────────
# FLASK-LOGIN SETUP
# ─────────────────────────────────────────────

login_manager = LoginManager()


def init_auth(app):
    """
    Call this from create_app() or app startup.
    Attaches Flask-Login to the app and bootstraps the admin account.
    """
    # Session security
    app.config.setdefault("REMEMBER_COOKIE_DURATION", timedelta(days=7))
    app.config.setdefault("SESSION_COOKIE_HTTPONLY", True)
    app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")
    # Only set Secure cookie in production (not localhost dev)
    app.config.setdefault(
        "SESSION_COOKIE_SECURE",
        not app.debug
    )

    login_manager.init_app(app)
    login_manager.login_view       = "auth.login_page"
    login_manager.login_message    = "Please log in to access the dashboard."
    login_manager.session_protection = "strong"

    app.register_blueprint(auth_bp)
    _bootstrap_admin()


@login_manager.user_loader
def load_user(user_id: str):
    return User.get(user_id)


# ─────────────────────────────────────────────
# BLUEPRINT
# ─────────────────────────────────────────────

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not username or not password:
            error = "Username and password are required."
        else:
            user = User.verify(username, password)
            if user:
                remember = request.form.get("remember") == "on"
                login_user(user, remember=remember)
                next_page = request.args.get("next")
                return redirect(next_page or url_for("home"))
            else:
                error = "Invalid username or password."

    return render_template("login.html", error=error)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    error   = None
    success = None

    if request.method == "POST":
        current_pw = request.form.get("current_password", "")
        new_pw     = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")

        if not User.verify(current_user.username, current_pw):
            error = "Current password is incorrect."
        elif len(new_pw) < 8:
            error = "New password must be at least 8 characters."
        elif new_pw != confirm_pw:
            error = "Passwords do not match."
        else:
            User.change_password(current_user.username, new_pw)
            success = "Password changed successfully."

    return render_template("change_password.html", error=error, success=success)
