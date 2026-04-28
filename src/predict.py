import os
import joblib
import pandas as pd

from src.github_integration import get_latest_workflow_runs, extract_features_from_runs


# -----------------------------
# LOAD MODEL
# -----------------------------
BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE_DIR, "models", "model.pkl")

if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(
        f"\n\n❌ Model not found at: {MODEL_PATH}"
        f"\n   Run: python src/train_model.py\n"
    )

model = joblib.load(MODEL_PATH)


# -----------------------------
# FEATURE ORDER
# -----------------------------
FEATURE_COLUMNS = [
    "error_count",
    "warning_count",
    "dependency_downloads",
    "install_steps",
    "has_git_clone",
    "has_high_error",
    "has_many_warnings",
    "error_warning_ratio",
    "pipeline_complexity"
]


# -----------------------------
# FEATURE ENGINEERING
# -----------------------------
def build_features(error_count, warning_count, dependency_downloads,
                   install_steps, has_git_clone):

    return {
        "error_count":          error_count,
        "warning_count":        warning_count,
        "dependency_downloads": dependency_downloads,
        "install_steps":        install_steps,
        "has_git_clone":        has_git_clone,
        "has_high_error":       1 if error_count >= 3 else 0,
        "has_many_warnings":    1 if warning_count >= 5 else 0,
        "error_warning_ratio":  error_count / (warning_count + 1),
        "pipeline_complexity":  dependency_downloads * install_steps
    }


# -----------------------------
# CORE PREDICTION
# -----------------------------
def predict_failure(error_count, warning_count, dependency_downloads,
                    install_steps, has_git_clone):

    features = build_features(
        error_count, warning_count,
        dependency_downloads, install_steps, has_git_clone
    )

    data = pd.DataFrame([features])[FEATURE_COLUMNS]

    pred = model.predict(data)[0]
    prob = float(model.predict_proba(data)[0][1])

    return {
        "prediction": int(pred),
        "probability": round(prob, 3)
    }


# -----------------------------
# SUGGESTIONS ENGINE
# -----------------------------
def get_suggestions(error_count, warning_count, dependency_downloads,
                    install_steps, has_git_clone, probability):

    suggestions = []

    if error_count >= 5:
        suggestions.append({
            "level": "critical",
            "icon": "🔴",
            "title": "High Error Count",
            "message": f"{error_count} errors detected."
        })

    if warning_count >= 5:
        suggestions.append({
            "level": "warning",
            "icon": "🟠",
            "title": "Too Many Warnings",
            "message": f"{warning_count} warnings detected."
        })

    if dependency_downloads > 40:
        suggestions.append({
            "level": "warning",
            "icon": "🟡",
            "title": "Heavy Dependency Load",
            "message": "Too many dependencies may slow pipeline."
        })

    if probability > 0.7:
        suggestions.append({
            "level": "critical",
            "icon": "🔴",
            "title": "High Failure Risk",
            "message": f"{round(probability*100)}% failure probability."
        })

    elif probability > 0.4:
        suggestions.append({
            "level": "warning",
            "icon": "🟠",
            "title": "Moderate Risk",
            "message": f"{round(probability*100)}% failure probability."
        })

    if not suggestions:
        suggestions.append({
            "level": "success",
            "icon": "🟢",
            "title": "Pipeline Healthy",
            "message": "Stable pipeline with low risk."
        })

    return suggestions


# -----------------------------
# GITHUB PREDICTION (FINAL)
# -----------------------------
def predict_from_github(repo):

    runs = get_latest_workflow_runs(repo)

    if isinstance(runs, dict) and "error" in runs:
        return runs

    extracted = extract_features_from_runs(runs, repo)

    results = []

    for item in extracted:

        result = predict_failure(
            error_count=item.get("error_count", 0),
            warning_count=item.get("warning_count", 0),
            dependency_downloads=item.get("dependency_downloads", 20),
            install_steps=item.get("install_steps", 1),
            has_git_clone=item.get("has_git_clone", 1),
        )

        conclusion = item.get("conclusion", "unknown")
        status     = item.get("status", "unknown")

        # -----------------------------
        # 🚀 RUNNING STATE (NEW FIX)
        # -----------------------------
        if conclusion == "unknown" or status in ["in_progress", "queued"]:
            result["prediction"] = 0
            result["probability"] = 0.2
            result["risk_level"] = "RUNNING"
            result["root_cause"] = "Pending"

            result["suggestions"] = [{
                "level": "info",
                "icon": "🔵",
                "title": "Pipeline Running",
                "message": "Workflow is still running. Final result not available yet."
            }]

        else:
            # -----------------------------
            # REALITY ALIGNMENT
            # -----------------------------
            if conclusion == "success":
                result["probability"] = min(result["probability"], 0.4)
                result["prediction"] = 0
                result["root_cause"] = "None"

            elif conclusion == "failure":
                result["probability"] = max(result["probability"], 0.6)
                result["prediction"] = 1

            # -----------------------------
            # RISK LEVEL
            # -----------------------------
            if result["probability"] < 0.3:
                risk = "LOW"
            elif result["probability"] < 0.6:
                risk = "MEDIUM"
            else:
                risk = "HIGH"

            result["risk_level"] = risk

            # -----------------------------
            # SUGGESTIONS
            # -----------------------------
            if conclusion == "success":
                result["suggestions"] = [{
                    "level": "success",
                    "icon": "🟢",
                    "title": "Pipeline Successful",
                    "message": "Pipeline completed successfully."
                }]
            else:
                result["suggestions"] = get_suggestions(
                    item.get("error_count", 0),
                    item.get("warning_count", 0),
                    item.get("dependency_downloads", 20),
                    item.get("install_steps", 1),
                    item.get("has_git_clone", 1),
                    result["probability"]
                )

        # -----------------------------
        # METADATA
        # -----------------------------
        result["status"]     = status
        result["run_name"]   = item.get("run_name", "Workflow Run")
        result["conclusion"] = conclusion

        results.append(result)

    return results