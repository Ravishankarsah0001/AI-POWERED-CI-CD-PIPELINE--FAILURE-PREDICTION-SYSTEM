import os
import pandas as pd
import random
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "data", "processed", "dataset.csv")


# -----------------------------
# ✅ FIX: Sigmoid label — smooth probability curve
# so intermediate values give realistic probabilities
# -----------------------------
def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def generate_label(error, warning, dependency, install_steps):
    # Normalised score — each factor contributes proportionally
    error_score      = (error   / 6.0) * 3.0   # max contribution: 3
    warning_score    = (warning / 8.0) * 1.5   # max contribution: 1.5
    dep_score        = (dependency / 60.0) * 0.8
    install_score    = (install_steps - 1) * 0.4

    raw = error_score + warning_score + dep_score + install_score - 2.2

    # Sigmoid gives smooth 0–1 probability
    prob = sigmoid(raw)

    # Small noise so model doesn't overfit
    noise = random.uniform(-0.08, 0.08)
    prob  = min(1.0, max(0.0, prob + noise))

    return 1 if prob > 0.5 else 0


# -----------------------------
# ✅ FIX: Wider, more realistic feature ranges
# -----------------------------
def generate_sample():
    # Errors: 0–8, normally distributed around 1.5
    error_count = int(np.clip(abs(np.random.normal(loc=1.5, scale=1.5)), 0, 8))

    # Warnings: 0–10, normally distributed around 3
    warning_count = int(np.clip(abs(np.random.normal(loc=3.0, scale=2.5)), 0, 10))

    # Light noise
    error_count   = max(0, error_count   + random.choice([-1, 0, 0, 1]))
    warning_count = max(0, warning_count + random.choice([-1, 0, 0, 1]))

    # Dependency downloads correlated with errors
    dependency_downloads = int(np.clip(
        abs(np.random.normal(loc=20 + error_count * 2, scale=12)),
        5, 70
    ))

    install_steps = random.choices([1, 2, 3], weights=[0.6, 0.3, 0.1])[0]
    has_git_clone = 1

    return {
        "error_count":          error_count,
        "warning_count":        warning_count,
        "dependency_downloads": dependency_downloads,
        "install_steps":        install_steps,
        "has_git_clone":        has_git_clone,
    }


# -----------------------------
# Generate & Balance Dataset
# -----------------------------
def generate_dataset(size=1000):
    data = []
    for _ in range(size):
        sample = generate_sample()
        sample["label"] = generate_label(
            sample["error_count"],
            sample["warning_count"],
            sample["dependency_downloads"],
            sample["install_steps"],
        )
        data.append(sample)

    df   = pd.DataFrame(data)
    df_0 = df[df["label"] == 0]
    df_1 = df[df["label"] == 1]
    n    = min(len(df_0), len(df_1))

    df_balanced = pd.concat([
        df_0.sample(n, random_state=42),
        df_1.sample(n, random_state=42)
    ]).sample(frac=1, random_state=42).reset_index(drop=True)

    return df_balanced


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    df = generate_dataset(size=1000)
    df.to_csv(OUT_PATH, index=False)
    print(f"✅ Dataset saved: {len(df)} records")
    print(f"\nLabel distribution:\n{df['label'].value_counts().to_string()}")
    print(f"\nError count range  : {df['error_count'].min()} – {df['error_count'].max()}")
    print(f"Warning count range: {df['warning_count'].min()} – {df['warning_count'].max()}")