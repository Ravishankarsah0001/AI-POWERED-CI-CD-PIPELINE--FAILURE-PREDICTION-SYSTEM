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
import time
from datetime import datetime
from pathlib import Path

# Load .env before anything else
from dotenv import load_dotenv
load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import joblib
import pandas as pd
from flask import Flask, request, jsonify, render_template
from flask_login import login_required, current_user

from src.predict import predict_failure, predict_from_github, get_suggestions, predict_from_jenkins
from src.jenkins_integration import get_jenkins_builds, test_jenkins_connection
from app.auth import init_auth
from app.database import (
    init_db, insert_prediction,
    get_predictions, get_all_predictions, get_summary_stats
)

FEATURE_COLUMNS = [
    "error_count", "warning_count", "dependency_downloads",
    "install_steps", "has_git_clone", "has_high_error",
    "has_many_warnings", "error_warning_ratio", "pipeline_complexity"
]

# ─────────────────────────────────────────────
# APP FACTORY
# ─────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)

    # Secret key MUST come from environment — never hardcoded
    app.secret_key = os.getenv("SECRET_KEY") or _warn_and_generate_key()

    app.config["THRESHOLD"] = 0.5
    app.config["_start_time"] = time.time()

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


def _request_payload() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


def _text_or_default(value, default="") -> str:
    if value is None:
        value = default
    return str(value).strip()


def _load_settings() -> dict:
    if not os.path.exists(SETTINGS_PATH):
        return {"theme": "dark", "auto_refresh": True}
    try:
        with open(SETTINGS_PATH) as handle:
            payload = json.load(handle)
            return {
                "theme": payload.get("theme", "dark"),
                "auto_refresh": bool(payload.get("auto_refresh", True)),
            }
    except Exception:
        return {"theme": "dark", "auto_refresh": True}


def _save_settings(settings: dict) -> dict:
    payload = _load_settings()
    payload.update(settings)
    with open(SETTINGS_PATH, "w") as handle:
        json.dump(payload, handle, indent=2)
    return payload


def _engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    frame = df.copy()
    frame["has_high_error"] = (frame["error_count"] >= 3).astype(int)
    frame["has_many_warnings"] = (frame["warning_count"] >= 5).astype(int)
    frame["error_warning_ratio"] = frame["error_count"] / (frame["warning_count"] + 1)
    frame["pipeline_complexity"] = frame["dependency_downloads"] * frame["install_steps"]
    return frame


def _load_chart_context():
    model_path = os.path.join(BASE_DIR, "models", "model.pkl")
    data_path = os.path.join(BASE_DIR, "data", "processed", "dataset.csv")
    results_path = os.path.join(BASE_DIR, "models", "results.json")

    if not os.path.exists(model_path):
        return None, (jsonify({"error": "Model not found. Run train_model.py first."}), 404)

    model = joblib.load(model_path)
    context = {"model": model}

    if os.path.exists(results_path):
        with open(results_path) as f:
            context["results"] = json.load(f)

    if os.path.exists(data_path):
        from sklearn.model_selection import train_test_split

        frame = _engineer_features(pd.read_csv(data_path))

        missing_columns = [column for column in FEATURE_COLUMNS if column not in frame.columns]
        if missing_columns:
            return None, (
                jsonify({"error": f"Missing expected dataset columns: {', '.join(missing_columns)}"}),
                500,
            )

        if "label" not in frame.columns:
            return None, (jsonify({"error": "Dataset is missing the label column."}), 500)

        X = frame[FEATURE_COLUMNS]
        y = frame["label"]

        _, X_test, _, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        context["X_test"] = X_test
        context["y_test"] = y_test
        context["y_pred"] = model.predict(X_test)
        context["y_prob"] = model.predict_proba(X_test)[:, 1]

        if hasattr(model, "feature_importances_"):
            context["importances"] = list(map(float, model.feature_importances_))
        elif hasattr(model, "coef_"):
            context["importances"] = list(map(float, abs(model.coef_[0])))
        else:
            context["importances"] = [1.0] * len(FEATURE_COLUMNS)

    all_preds = get_all_predictions()
    context["probabilities"] = [float(row[7]) for row in all_preds if row[7] is not None]

    return context, None


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

def _register_routes(app: Flask):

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
            data = _request_payload()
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
            data = _request_payload()
            repo = _text_or_default(data.get("repo"))
            token = _text_or_default(data.get("token"))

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
            data = _request_payload()
            jenkins_url = _text_or_default(data.get("jenkins_url"))
            job_name = _text_or_default(data.get("job_name"))
            user = _text_or_default(data.get("user", os.getenv("JENKINS_USER", ""))) or None
            token = _text_or_default(data.get("token", os.getenv("JENKINS_TOKEN", ""))) or None
            max_builds  = int(data.get("max_builds", 10))

            if not jenkins_url:
                return jsonify({"error": "jenkins_url is required"}), 400
            if not job_name:
                return jsonify({"error": "job_name is required"}), 400

            results = predict_from_jenkins(
                jenkins_url, job_name, user, token, max_builds
            )

            if isinstance(results, dict) and "error" in results:
                return jsonify(results), 400

            return jsonify({
                "jenkins_url": jenkins_url,
                "job_name":    job_name,
                "results":     results
            })

        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    # ── JENKINS CONNECTION TEST ───────────────────────────────────────────────

    @app.route("/jenkins_test", methods=["POST"])
    @login_required
    def jenkins_test():
        data = _request_payload()
        result = test_jenkins_connection(
            data.get("jenkins_url", ""),
            _text_or_default(data.get("user", os.getenv("JENKINS_USER", ""))),
            _text_or_default(data.get("token", os.getenv("JENKINS_TOKEN", "")))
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

            context, error = _load_chart_context()
            if error:
                return error

            charts = {}

            if "results" in context:
                charts["model_comparison"] = model_comparison_chart(
                    context["results"].get("models", {})
                )

            if all(key in context for key in ("y_test", "y_prob", "y_pred")):
                charts["roc"] = roc_curve_chart(context["y_test"].values, context["y_prob"])
                charts["confusion"] = confusion_matrix_chart(context["y_test"].values, context["y_pred"])
                charts["precision_recall"] = precision_recall_chart(context["y_test"].values, context["y_prob"])
                charts["feature_importance"] = feature_importance_chart(
                    FEATURE_COLUMNS, context["importances"]
                )

            if context.get("probabilities"):
                charts["probability_dist"] = probability_distribution_chart(context["probabilities"])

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
            context, error = _load_chart_context()
            if error:
                return error

            out = {}

            if "y_test" in context and "y_prob" in context and "y_pred" in context:
                from sklearn.metrics import (
                    roc_curve, auc, confusion_matrix, precision_recall_curve,
                    average_precision_score
                )

                fpr, tpr, _ = roc_curve(context["y_test"].values, context["y_prob"])
                out["roc"] = {"fpr": fpr.tolist(), "tpr": tpr.tolist(), "auc": float(auc(fpr, tpr))}

                out["confusion"] = {"matrix": confusion_matrix(context["y_test"].values, context["y_pred"]).tolist()}

                precision, recall, _ = precision_recall_curve(context["y_test"].values, context["y_prob"])
                out["precision_recall"] = {
                    "precision": precision.tolist(),
                    "recall": recall.tolist(),
                    "ap": float(average_precision_score(context["y_test"].values, context["y_prob"])),
                }

                out["feature_importance"] = {
                    "names": FEATURE_COLUMNS,
                    "importances": context["importances"],
                }

            if "results" in context:
                out["model_comparison"] = context["results"].get("models", {})

            out["probability_dist"] = context.get("probabilities", [])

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

    @app.route("/history/export")
    @login_required
    def history_export():
        try:
            rows = get_all_predictions()
            records = [_row_to_dict(r) for r in rows]

            import csv
            import io
            from flask import Response

            output = io.StringIO()
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "id", "timestamp", "error_count", "warning_count",
                    "dependency_downloads", "install_steps", "has_git_clone",
                    "probability", "prediction"
                ],
            )
            writer.writeheader()
            for row in records:
                writer.writerow(row)

            response = Response(output.getvalue(), mimetype="text/csv")
            response.headers["Content-Disposition"] = "attachment; filename=ci_cd_history_export.csv"
            return response
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/summary")
    @login_required
    def summary():
        try:
            return jsonify(get_summary_stats())
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings():
        if request.method == "POST":
            payload = _request_payload()
            saved = _save_settings({
                "theme": payload.get("theme", "dark"),
                "auto_refresh": bool(payload.get("auto_refresh", True)),
            })
            return jsonify(saved)
        return jsonify(_load_settings())

    @app.route("/alerts/recent")
    @login_required
    def recent_alerts():
        try:
            rows = get_all_predictions()
            alerts = []
            for row in rows[:5]:
                record = _row_to_dict(row)
                if int(record.get("prediction", 0)) == 1 or float(record.get("probability", 0)) >= 0.7:
                    alerts.append({
                        "id": record["id"],
                        "title": "High-risk pipeline detected",
                        "message": f"Prediction #{record['id']} showed a {round(float(record.get('probability', 0)) * 100, 1)}% failure risk.",
                        "severity": "high" if float(record.get("probability", 0)) >= 0.8 else "medium",
                        "timestamp": record.get("timestamp") or datetime.utcnow().isoformat(),
                    })
            return jsonify(alerts)
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.route("/model/versions")
    def model_versions():
        try:
            versions = []
            results_path = os.path.join(BASE_DIR, "models", "results.json")
            if os.path.exists(results_path):
                with open(results_path) as handle:
                    payload = json.load(handle)
                    models = payload.get("models", {})
                    for name, values in models.items():
                        versions.append({
                            "name": name,
                            "accuracy": values.get("accuracy"),
                            "f1": values.get("f1"),
                            "version": values.get("version", "v1"),
                        })
            if not versions:
                versions.append({
                    "name": "baseline-model",
                    "accuracy": None,
                    "f1": None,
                    "version": "v1",
                })
            return jsonify({
                "current_version": versions[0].get("version", "v1"),
                "versions": versions,
            })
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

    @app.route("/health/summary")
    def health_summary():
        try:
            import time
            from app.database import DB_PATH, get_summary_stats

            model_path = os.path.join(BASE_DIR, "models", "model.pkl")
            model_ok = os.path.exists(model_path)

            db_ok = os.path.exists(DB_PATH)
            status = "ok" if model_ok and db_ok else "degraded"
            summary = get_summary_stats()
            recommendations = []

            if summary.get("failure_rate", 0) > 50:
                recommendations.append("Prioritize the highest-risk recent predictions and inspect failing build logs immediately.")
            if summary.get("avg_prob", 0) > 60:
                recommendations.append("Review recent feature trends and tune the model thresholds for better precision.")
            if not model_ok:
                recommendations.append("Train or restore the model artifact to restore full predictive coverage.")
            if not db_ok:
                recommendations.append("Rebuild the local database file so history and summary metrics can be stored reliably.")
            if not recommendations:
                recommendations.append("The system is healthy and no immediate intervention is required.")

            return jsonify({
                "status": status,
                "database": "ok" if db_ok else "missing",
                "model": "ok" if model_ok else "missing",
                "uptime_seconds": int(time.time() - app.config.get("_start_time", time.time())),
                "checks": {
                    "app": "ok",
                    "database": "ok" if db_ok else "missing",
                    "model": "ok" if model_ok else "missing",
                },
                "summary": summary,
                "recommendations": recommendations,
                "message": "All core services are operational" if status == "ok" else "One or more services require attention",
            })
        except Exception as exc:
            return jsonify({"status": "error", "error": str(exc)}), 500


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