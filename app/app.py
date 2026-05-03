"""
app/app.py  — Main Flask application
──────────────────────────────────────
Integrations added vs original:
  ✅ Flask-Login + bcrypt authentication (app/auth.py)
  ✅ Jenkins build analysis  (/jenkins_predict)
  ✅ Server-side Matplotlib charts  (/charts)
  ✅ Real log parsing via real_log_parser.py
  ✅ Secrets from .env via python-dotenv
  ✅ Proper secret key (not hardcoded)
"""

import sys
import os
import json

# Load .env before anything else
from dotenv import load_dotenv
load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import joblib
import pandas as pd
from flask import Flask, request, jsonify, render_template, redirect, url_for
from flask_login import login_required, current_user

from src.predict import predict_failure, predict_from_github, get_suggestions
from src.jenkins_integration import get_jenkins_builds, test_jenkins_connection
from app.auth import init_auth
from app.database import (
    init_db, insert_prediction,
    get_predictions, get_all_predictions, get_summary_stats
)

# ─────────────────────────────────────────────
# APP FACTORY
# ─────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)

    # Secret key MUST come from environment — never hardcoded
    app.secret_key = os.getenv("SECRET_KEY") or _warn_and_generate_key()

    app.config["THRESHOLD"] = 0.5

    # Authentication (Flask-Login + bcrypt)
    init_auth(app)

    # Database
    init_db()

    # Register all routes
    _register_routes(app)

    return app


def _warn_and_generate_key() -> str:
    import secrets
    key = secrets.token_hex(32)
    print(
        "\n⚠️  WARNING: SECRET_KEY not set in .env\n"
        "   Generated a temporary key — sessions won't persist across restarts.\n"
        "   Add SECRET_KEY to your .env file.\n"
    )
    return key


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

def _register_routes(app: Flask):

    FEATURE_COLUMNS = [
        "error_count", "warning_count", "dependency_downloads",
        "install_steps", "has_git_clone", "has_high_error",
        "has_many_warnings", "error_warning_ratio", "pipeline_complexity"
    ]

    # ── HOME ─────────────────────────────────────────────────────────────────

    @app.route("/")
    @login_required
    def home():
        return render_template("index.html", username=current_user.username)

    # ── MANUAL PREDICTION ────────────────────────────────────────────────────

    @app.route("/predict", methods=["POST"])
    @login_required
    def predict():
        try:
            data = request.json or {}
            ec  = int(data.get("error_count",          0))
            wc  = int(data.get("warning_count",        0))
            dd  = int(data.get("dependency_downloads", 0))
            ist = int(data.get("install_steps",        1))
            hgc = int(data.get("has_git_clone",        1))

            result = predict_failure(ec, wc, dd, ist, hgc)
            prob   = result["probability"]
            pred   = result["prediction"]
            alert  = "FAILURE RISK" if prob > app.config["THRESHOLD"] else "SAFE"

            suggestions = get_suggestions(ec, wc, dd, ist, hgc, prob)
            insert_prediction(ec, wc, dd, ist, hgc, pred, prob)

            return jsonify({
                "prediction":  pred,
                "probability": prob,
                "alert":       alert,
                "explanation": result.get("explanation", []),
                "root_cause":  result.get("root_cause", "Unknown"),
                "breakdown": {
                    "error_risk":      round(min(ec / 6, 1) * 100, 1),
                    "warning_risk":    round(min(wc / 8, 1) * 100, 1),
                    "complexity_risk": round(min((dd * ist) / 120, 1) * 100, 1),
                    "history_risk":    round(prob * 100, 1),
                },
                "suggestions": suggestions
            })

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    # ── GITHUB PREDICTION ────────────────────────────────────────────────────

    @app.route("/github_predict", methods=["POST"])
    @login_required
    def github_predict():
        try:
            data  = request.json or {}
            repo  = data.get("repo", "").strip()
            token = (data.get("token") or "").strip()

            if not repo:
                return jsonify({"error": "Repository not provided"}), 400
            if "/" not in repo:
                return jsonify({"error": "Format: owner/repo"}), 400

            results = predict_from_github(repo, token=token or None)

            if isinstance(results, dict) and "error" in results:
                return jsonify(results), 400

            return jsonify({"repo": repo, "results": results})

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    # ── JENKINS PREDICTION ───────────────────────────────────────────────────

    @app.route("/jenkins_predict", methods=["POST"])
    @login_required
    def jenkins_predict():
        """
        Body:
          { "jenkins_url": "http://...", "job_name": "my-job",
            "user": "admin", "token": "api-token", "max_builds": 10 }
        """
        try:
            data        = request.json or {}
            jenkins_url = data.get("jenkins_url", "").strip()
            job_name    = data.get("job_name",    "").strip()
            user        = data.get("user",  os.getenv("JENKINS_USER",  "")).strip() or None
            token       = data.get("token", os.getenv("JENKINS_TOKEN", "")).strip() or None
            max_builds  = int(data.get("max_builds", 10))

            if not jenkins_url:
                return jsonify({"error": "jenkins_url is required"}), 400
            if not job_name:
                return jsonify({"error": "job_name is required"}), 400

            raw_builds = get_jenkins_builds(
                jenkins_url, job_name, user, token, max_builds
            )

            if isinstance(raw_builds, dict) and "error" in raw_builds:
                return jsonify(raw_builds), 400

            # Run ML prediction on each build's features
            enriched = []
            for build in raw_builds:
                result = predict_failure(
                    error_count=build.get("error_count", 0),
                    warning_count=build.get("warning_count", 0),
                    dependency_downloads=build.get("dependency_downloads", 20),
                    install_steps=build.get("install_steps", 1),
                    has_git_clone=build.get("has_git_clone", 1),
                )

                conclusion = build.get("conclusion", "unknown")
                building   = build.get("building", False)

                if building:
                    result["prediction"]  = 0
                    result["probability"] = 0.2
                    result["risk_level"]  = "RUNNING"
                else:
                    # Preserve the model's raw score so every Jenkins build keeps
                    # its own probability instead of collapsing into a fixed band.
                    p = result["probability"]
                    result["prediction"] = 1 if p >= 0.5 else 0
                    result["risk_level"] = (
                        "LOW" if p < 0.3 else "MEDIUM" if p < 0.6 else "HIGH"
                    )

                result["run_name"]   = build.get("run_name",    "Build")
                result["conclusion"] = conclusion
                result["status"]     = build.get("status", "completed")
                result["root_cause"] = build.get("root_cause", result.get("root_cause", "Unknown"))
                result["suggestions"] = get_suggestions(
                    build.get("error_count", 0),
                    build.get("warning_count", 0),
                    build.get("dependency_downloads", 20),
                    build.get("install_steps", 1),
                    build.get("has_git_clone", 1),
                    result["probability"]
                )
                enriched.append(result)

            return jsonify({
                "jenkins_url": jenkins_url,
                "job_name":    job_name,
                "results":     enriched
            })

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    # ── JENKINS CONNECTION TEST ───────────────────────────────────────────────

    @app.route("/jenkins_test", methods=["POST"])
    @login_required
    def jenkins_test():
        data = request.json or {}
        result = test_jenkins_connection(
            data.get("jenkins_url", ""),
            data.get("user",  os.getenv("JENKINS_USER",  "")),
            data.get("token", os.getenv("JENKINS_TOKEN", ""))
        )
        return jsonify(result)

    # ── MATPLOTLIB CHARTS ────────────────────────────────────────────────────

    @app.route("/charts")
    @login_required
    def charts_endpoint():
        """
        Generates Matplotlib/Seaborn charts for the Models tab.
        Returns base64 PNG images embedded in JSON.
        """
        try:
            from src.charts import (
                roc_curve_chart, confusion_matrix_chart,
                feature_importance_chart, precision_recall_chart,
                model_comparison_chart, probability_distribution_chart
            )

            model_path   = os.path.join(BASE_DIR, "models", "model.pkl")
            data_path    = os.path.join(BASE_DIR, "data", "processed", "dataset.csv")
            results_path = os.path.join(BASE_DIR, "models", "results.json")

            if not os.path.exists(model_path):
                return jsonify({"error": "Model not found. Run train_model.py first."}), 404

            model = joblib.load(model_path)

            charts = {}

            # Model comparison (no test data needed — just results.json)
            if os.path.exists(results_path):
                with open(results_path) as f:
                    results = json.load(f)
                charts["model_comparison"] = model_comparison_chart(
                    results.get("models", {})
                )

            # Charts requiring test data
            if os.path.exists(data_path):
                from sklearn.model_selection import train_test_split
                import numpy as np

                df = pd.read_csv(data_path)
                df["has_high_error"]      = (df["error_count"] >= 3).astype(int)
                df["has_many_warnings"]   = (df["warning_count"] >= 5).astype(int)
                df["error_warning_ratio"] = df["error_count"] / (df["warning_count"] + 1)
                df["pipeline_complexity"] = df["dependency_downloads"] * df["install_steps"]

                X = df[FEATURE_COLUMNS]
                y = df["label"]

                _, X_test, _, y_test = train_test_split(
                    X, y, test_size=0.2, random_state=42, stratify=y
                )

                y_pred = model.predict(X_test)
                y_prob = model.predict_proba(X_test)[:, 1]

                charts["roc"]             = roc_curve_chart(y_test.values, y_prob)
                charts["confusion"]       = confusion_matrix_chart(y_test.values, y_pred)
                charts["precision_recall"]= precision_recall_chart(y_test.values, y_prob)

                if hasattr(model, "feature_importances_"):
                    importances = model.feature_importances_
                elif hasattr(model, "coef_"):
                    importances = abs(model.coef_[0])
                else:
                    importances = [1.0] * len(FEATURE_COLUMNS)

                charts["feature_importance"] = feature_importance_chart(
                    FEATURE_COLUMNS, list(importances)
                )

            # Probability distribution from stored predictions
            all_preds = get_all_predictions()
            if len(all_preds) >= 5:
                probs = [float(row[7]) for row in all_preds if row[7] is not None]
                if probs:
                    charts["probability_dist"] = probability_distribution_chart(probs)

            return jsonify(charts)

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/charts/data")
    @login_required
    def charts_data():
        """
        Returns numeric chart data (JSON) suitable for client-side Chart.js rendering.
        """
        try:
            model_path   = os.path.join(BASE_DIR, "models", "model.pkl")
            data_path    = os.path.join(BASE_DIR, "data", "processed", "dataset.csv")
            results_path = os.path.join(BASE_DIR, "models", "results.json")

            if not os.path.exists(model_path):
                return jsonify({"error": "Model not found. Run train_model.py first."}), 404

            model = joblib.load(model_path)

            out = {}

            if os.path.exists(data_path):
                from sklearn.model_selection import train_test_split
                import numpy as np

                df = pd.read_csv(data_path)
                df["has_high_error"]      = (df["error_count"] >= 3).astype(int)
                df["has_many_warnings"]   = (df["warning_count"] >= 5).astype(int)
                df["error_warning_ratio"] = df["error_count"] / (df["warning_count"] + 1)
                df["pipeline_complexity"] = df["dependency_downloads"] * df["install_steps"]

                FEATURE_COLUMNS = [
                    "error_count", "warning_count", "dependency_downloads",
                    "install_steps", "has_git_clone", "has_high_error",
                    "has_many_warnings", "error_warning_ratio", "pipeline_complexity"
                ]

                X = df[FEATURE_COLUMNS]
                y = df["label"]

                _, X_test, _, y_test = train_test_split(
                    X, y, test_size=0.2, random_state=42, stratify=y
                )

                y_pred = model.predict(X_test)
                y_prob = model.predict_proba(X_test)[:, 1]

                # ROC
                from sklearn.metrics import roc_curve, auc, confusion_matrix, precision_recall_curve, average_precision_score
                fpr, tpr, _ = roc_curve(y_test.values, y_prob)
                roc_auc = float(auc(fpr, tpr))
                out["roc"] = {"fpr": fpr.tolist(), "tpr": tpr.tolist(), "auc": roc_auc}

                # Confusion matrix
                cm = confusion_matrix(y_test.values, y_pred).tolist()
                out["confusion"] = {"matrix": cm}

                # Precision-Recall
                precision, recall, _ = precision_recall_curve(y_test.values, y_prob)
                ap = float(average_precision_score(y_test.values, y_prob))
                out["precision_recall"] = {"precision": precision.tolist(), "recall": recall.tolist(), "ap": ap}

                # Feature importances
                if hasattr(model, "feature_importances_"):
                    importances = list(map(float, model.feature_importances_))
                elif hasattr(model, "coef_"):
                    importances = list(map(float, abs(model.coef_[0])))
                else:
                    importances = [1.0] * len(FEATURE_COLUMNS)

                out["feature_importance"] = {"names": FEATURE_COLUMNS, "importances": importances}

            # Model comparison
            if os.path.exists(results_path):
                with open(results_path) as f:
                    results = json.load(f)
                out["model_comparison"] = results.get("models", {})

            # Probability distribution from stored predictions
            from app.database import get_all_predictions
            all_preds = get_all_predictions()
            probs = [float(row[7]) for row in all_preds if row[7] is not None]
            out["probability_dist"] = probs

            return jsonify(out)

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    # ── HISTORY ──────────────────────────────────────────────────────────────

    @app.route("/history")
    @login_required
    def history():
        try:
            rows = get_predictions()
            return jsonify([_row_to_dict(r) for r in rows])
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/history/all")
    @login_required
    def history_all():
        try:
            rows = get_all_predictions()
            return jsonify([_row_to_dict(r) for r in rows])
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/summary")
    @login_required
    def summary():
        try:
            return jsonify(get_summary_stats())
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/model-stats")
    @login_required
    def model_stats():
        try:
            result_path = os.path.join(BASE_DIR, "models", "results.json")
            if not os.path.exists(result_path):
                return jsonify({"error": "Run train_model.py first."}), 404
            with open(result_path) as f:
                return jsonify(json.load(f))
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/health")
    def health():
        return jsonify({
            "status": "running",
            "user":   current_user.username if current_user.is_authenticated else "anonymous"
        })


def _row_to_dict(r) -> dict:
    return {
        "id":                   r[0],
        "error_count":          r[1],
        "warning_count":        r[2],
        "dependency_downloads": r[3],
        "install_steps":        r[4],
        "has_git_clone":        r[5],
        "prediction":           r[6],
        "probability":          r[7],
        "timestamp":            r[8],
    }


# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)