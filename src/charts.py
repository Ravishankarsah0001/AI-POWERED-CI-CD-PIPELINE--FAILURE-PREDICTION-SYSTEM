"""
src/charts.py
─────────────
Server-side chart generation using Matplotlib + Seaborn.
Returns base64 PNG strings for embedding in HTML/JSON responses.

Charts produced:
  1. ROC Curve
  2. Confusion Matrix
  3. Feature Importance (bar)
  4. Precision-Recall Curve
  5. Probability Distribution (histogram)
  6. Model Comparison (grouped bar)
"""

import io
import os
import base64
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")          # non-interactive backend — safe in Flask
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns

from sklearn.metrics import (
    roc_curve, auc,
    confusion_matrix,
    precision_recall_curve,
    average_precision_score,
)

# ── shared style ──────────────────────────────────────────────────────────────

DARK_BG   = "#0f1117"
SURFACE   = "#1a1d27"
ACCENT    = "#6c63ff"
SUCCESS   = "#22c55e"
DANGER    = "#ef4444"
WARNING   = "#f59e0b"
INFO      = "#3b82f6"
TEXT      = "#e2e8f0"
MUTED     = "#64748b"

PALETTE = [ACCENT, SUCCESS, WARNING, DANGER]

sns.set_theme(style="dark")

def _apply_dark_style(fig, axes):
    """Apply the dashboard's dark theme to any figure."""
    fig.patch.set_facecolor(DARK_BG)
    for ax in (axes if hasattr(axes, "__iter__") else [axes]):
        ax.set_facecolor(SURFACE)
        ax.tick_params(colors=MUTED, labelsize=9)
        ax.xaxis.label.set_color(MUTED)
        ax.yaxis.label.set_color(MUTED)
        ax.title.set_color(TEXT)
        for spine in ax.spines.values():
            spine.set_edgecolor("#2a2d3e")


def _to_base64(fig) -> str:
    """Convert a matplotlib figure to a base64-encoded PNG data URI."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode("utf-8")
    return f"data:image/png;base64,{b64}"


# ── 1. ROC Curve ──────────────────────────────────────────────────────────────

def roc_curve_chart(y_true, y_prob) -> str:
    """y_true: array of 0/1 labels, y_prob: predicted probabilities for class 1."""
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    roc_auc = auc(fpr, tpr)

    fig, ax = plt.subplots(figsize=(5, 4))
    _apply_dark_style(fig, ax)

    ax.plot(fpr, tpr, color=ACCENT, lw=2, label=f"AUC = {roc_auc:.3f}")
    ax.plot([0, 1], [0, 1], color=MUTED, lw=1, linestyle="--", label="Random")
    ax.fill_between(fpr, tpr, alpha=0.08, color=ACCENT)

    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("ROC Curve", fontsize=11, pad=10)
    ax.legend(facecolor=SURFACE, edgecolor="#2a2d3e", labelcolor=TEXT, fontsize=9)
    ax.set_xlim([0, 1])
    ax.set_ylim([0, 1.02])

    return _to_base64(fig)


# ── 2. Confusion Matrix ───────────────────────────────────────────────────────

def confusion_matrix_chart(y_true, y_pred) -> str:
    cm = confusion_matrix(y_true, y_pred)

    fig, ax = plt.subplots(figsize=(4.5, 3.8))
    _apply_dark_style(fig, ax)

    cmap = sns.color_palette([SURFACE, ACCENT], as_cmap=True)
    sns.heatmap(
        cm, annot=True, fmt="d", cmap="Blues",
        xticklabels=["Safe", "Failure"],
        yticklabels=["Safe", "Failure"],
        ax=ax, linewidths=0.5, linecolor="#2a2d3e",
        annot_kws={"size": 13, "color": TEXT},
        cbar=False
    )
    ax.set_xlabel("Predicted", labelpad=8)
    ax.set_ylabel("Actual",    labelpad=8)
    ax.set_title("Confusion Matrix", fontsize=11, pad=10)

    return _to_base64(fig)


# ── 3. Feature Importance ─────────────────────────────────────────────────────

def feature_importance_chart(feature_names, importances) -> str:
    """
    Works with tree-based feature_importances_ or coefficient magnitudes.
    feature_names: list[str], importances: list[float]
    """
    pairs = sorted(zip(importances, feature_names), reverse=True)
    vals, names = zip(*pairs)

    # Friendly display names
    name_map = {
        "error_count":          "Error Count",
        "warning_count":        "Warning Count",
        "dependency_downloads": "Dependency Downloads",
        "install_steps":        "Install Steps",
        "has_git_clone":        "Has Git Clone",
        "has_high_error":       "High Error Flag",
        "has_many_warnings":    "Many Warnings Flag",
        "error_warning_ratio":  "Error/Warning Ratio",
        "pipeline_complexity":  "Pipeline Complexity",
    }
    names = [name_map.get(n, n) for n in names]

    fig, ax = plt.subplots(figsize=(5.5, 4))
    _apply_dark_style(fig, ax)

    colors = [ACCENT if v == max(vals) else INFO for v in vals]
    bars   = ax.barh(names[::-1], vals[::-1], color=colors[::-1], height=0.6)

    # Value labels on bars
    for bar, val in zip(bars, vals[::-1]):
        ax.text(
            bar.get_width() + 0.002, bar.get_y() + bar.get_height() / 2,
            f"{val:.3f}", va="center", ha="left", color=MUTED, fontsize=8
        )

    ax.set_xlabel("Importance Score")
    ax.set_title("Feature Importance", fontsize=11, pad=10)
    ax.set_xlim(0, max(vals) * 1.18)

    return _to_base64(fig)


# ── 4. Precision-Recall Curve ─────────────────────────────────────────────────

def precision_recall_chart(y_true, y_prob) -> str:
    precision, recall, _ = precision_recall_curve(y_true, y_prob)
    ap = average_precision_score(y_true, y_prob)

    fig, ax = plt.subplots(figsize=(5, 4))
    _apply_dark_style(fig, ax)

    ax.plot(recall, precision, color=SUCCESS, lw=2, label=f"AP = {ap:.3f}")
    ax.fill_between(recall, precision, alpha=0.08, color=SUCCESS)

    baseline = sum(y_true) / len(y_true)
    ax.axhline(baseline, color=MUTED, lw=1, linestyle="--",
               label=f"Baseline = {baseline:.2f}")

    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("Precision-Recall Curve", fontsize=11, pad=10)
    ax.legend(facecolor=SURFACE, edgecolor="#2a2d3e", labelcolor=TEXT, fontsize=9)
    ax.set_xlim([0, 1])
    ax.set_ylim([0, 1.05])

    return _to_base64(fig)


# ── 5. Probability Distribution ───────────────────────────────────────────────

def probability_distribution_chart(probabilities: list) -> str:
    """Histogram of predicted failure probabilities from stored predictions."""
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    _apply_dark_style(fig, ax)

    probs = np.array(probabilities)

    ax.hist(probs[probs <= 0.5], bins=10, color=SUCCESS, alpha=0.75,
            label="Safe (≤50%)", edgecolor="#2a2d3e")
    ax.hist(probs[probs > 0.5],  bins=10, color=DANGER,  alpha=0.75,
            label="Failure (>50%)", edgecolor="#2a2d3e")

    ax.axvline(0.5, color=WARNING, lw=1.5, linestyle="--", label="Threshold")
    ax.set_xlabel("Failure Probability")
    ax.set_ylabel("Number of Predictions")
    ax.set_title("Prediction Distribution", fontsize=11, pad=10)
    ax.legend(facecolor=SURFACE, edgecolor="#2a2d3e", labelcolor=TEXT, fontsize=9)

    return _to_base64(fig)


# ── 6. Model Comparison ───────────────────────────────────────────────────────

def model_comparison_chart(models_dict: dict) -> str:
    """
    models_dict format (from results.json):
    {
      "Logistic Regression": {"accuracy": 77.4, "precision": ..., "recall": ..., "f1_score": ...},
      ...
    }
    """
    names   = list(models_dict.keys())
    metrics = ["accuracy", "precision", "recall", "f1_score"]
    labels  = ["Accuracy", "Precision", "Recall", "F1 Score"]
    colors  = [ACCENT, SUCCESS, INFO, WARNING]

    x     = np.arange(len(names))
    width = 0.2

    fig, ax = plt.subplots(figsize=(7, 4.2))
    _apply_dark_style(fig, ax)

    for i, (metric, label, color) in enumerate(zip(metrics, labels, colors)):
        vals = [models_dict[n].get(metric, 0) for n in names]
        bars = ax.bar(x + i * width, vals, width, label=label,
                      color=color, alpha=0.85, edgecolor="#2a2d3e")

    short_names = [
        n.replace("Random Forest", "RF")
         .replace("Logistic Regression", "LR")
         .replace("Decision Tree", "DT")
         .replace("Gradient Boosting", "GB")
        for n in names
    ]

    ax.set_xticks(x + width * 1.5)
    ax.set_xticklabels(short_names)
    ax.set_ylabel("Score (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Model Comparison", fontsize=11, pad=10)
    ax.legend(
        facecolor=SURFACE, edgecolor="#2a2d3e",
        labelcolor=TEXT, fontsize=8, ncol=4,
        loc="upper right"
    )

    return _to_base64(fig)


# ── Master function: generate all charts from results.json + test data ────────

def generate_all_charts(
    results_json_path: str,
    model,
    X_test,
    y_test,
    feature_names: list
) -> dict:
    """
    Generate all charts in one call.
    Returns {"roc": "data:image/png;base64,...", "confusion": ..., ...}
    """
    charts = {}

    try:
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1]

        charts["roc"]             = roc_curve_chart(y_test, y_prob)
        charts["confusion"]       = confusion_matrix_chart(y_test, y_pred)
        charts["precision_recall"]= precision_recall_chart(y_test, y_prob)

        # Feature importance — works for tree-based and linear models
        if hasattr(model, "feature_importances_"):
            importances = model.feature_importances_
        elif hasattr(model, "coef_"):
            importances = abs(model.coef_[0])
        else:
            importances = np.ones(len(feature_names))

        charts["feature_importance"] = feature_importance_chart(feature_names, importances)

        # Model comparison from saved results
        if os.path.exists(results_json_path):
            with open(results_json_path) as f:
                results = json.load(f)
            charts["model_comparison"] = model_comparison_chart(results.get("models", {}))

    except Exception as exc:
        charts["error"] = str(exc)

    return charts

