# 🎯 AI CI/CD Failure Prediction System - Production Readiness Roadmap

**Current Status**: ✅ Fully functional MVP  
**Baseline**: Synthetic dataset with 3,560 balanced samples, Gradient Boosting (78.51% accuracy)  
**Goal**: Enterprise-grade failure prediction system

---

## Phase 1: Real Data Ingestion (2-3 weeks)

### 1.1 GitHub Actions History Collector
**File**: `src/github_history_ingester.py` (NEW)

```python
# Collect real workflow run data with rich features:
- Repository name and URL
- Workflow name and ID
- Run ID, status, conclusion
- Timestamp (created_at, updated_at, run_started_at)
- Job count, step count
- Commit info (SHA, message, author, ref)
- Changed files count, lines added/removed
- Test results (if available in logs)
- Build duration (in_progress_ms)
- Triggering event (push, pull_request, schedule)

# Store in new table: workflow_runs (timestamp-indexed)
CREATE TABLE workflow_runs (
  id INTEGER PRIMARY KEY,
  repo_url TEXT,
  workflow_name TEXT,
  run_id TEXT UNIQUE,
  status TEXT,
  conclusion TEXT,
  created_at TIMESTAMP,
  completed_at TIMESTAMP,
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
);
```

### 1.2 Jenkins Build History Collector
**File**: `src/jenkins_history_ingester.py` (NEW)

```python
# Collect Jenkins build data:
- Job name, build number
- Result (SUCCESS, FAILURE, ABORTED, UNSTABLE)
- Duration (in ms)
- Timestamp (started, finished)
- Cause (e.g., user, timer, upstream)
- Changed files, commit info
- Test summary (passed, failed, skipped)
- Log text (first 10KB for pattern analysis)

# Store in new table: jenkins_builds
CREATE TABLE jenkins_builds (
  id INTEGER PRIMARY KEY,
  job_name TEXT,
  build_number INTEGER,
  result TEXT,
  duration_ms INTEGER,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  cause TEXT,
  changed_files INTEGER,
  test_passed INTEGER,
  test_failed INTEGER,
  test_skipped INTEGER,
  log_text TEXT,
  external_run_id TEXT
);
```

### 1.3 Historical Data Importer
**File**: `src/import_historical_data.py` (NEW)

```python
# CLI tool to backfill data from GitHub/Jenkins
python src/import_historical_data.py \
  --source github \
  --org <org> \
  --repo <repo> \
  --token <PAT> \
  --days 90 \
  --output data/raw_github_runs.csv

# And for Jenkins:
python src/import_historical_data.py \
  --source jenkins \
  --url <jenkins_url> \
  --job <job_name> \
  --user <user> \
  --token <api_token> \
  --builds 500
```

**Goal**: Ingest 1000+ real pipeline runs with ground truth labels.

---

## Phase 2: Feature Engineering & Data Validation (2-3 weeks)

### 2.1 Rich Feature Extraction
**File**: `src/feature_engineering_v2.py` (REPLACE existing)

**Time-based features:**
- Build duration trend (avg over last 7, 30 days)
- Queue time (if available)
- Frequency of failures in last 7 days
- Days since last failure
- Retry count in last 7 days

**Code change features:**
- Lines changed (added, deleted, modified)
- Number of files changed
- Dependency changes detected
- Test file changes
- Large commits (>1000 LOC)
- Merge size category (small, medium, large)

**Log pattern features:**
- Error keyword count (exception, error, failed, timeout)
- Warning count
- Stack trace presence
- Specific error types (OOM, timeout, network, disk)
- Log entropy (variability in logs)

**Environmental features:**
- Branch type (main, develop, feature, hotfix)
- Repository age (days since creation)
- Team activity level
- Test coverage % (if available)
- Build frequency (builds/day)

**Workflow features:**
- Number of parallel jobs
- Job timeout settings
- Retry strategy presence
- Artifact size (if tracked)
- Environment variable count

### 2.2 Data Quality & Labeling
**File**: `src/data_validator.py` (NEW)

```python
# Validate workflow run labels:
- Success: conclusion == 'success'
- Failure: conclusion in ['failure', 'timed_out', 'cancelled'] or test failures > 0
- Label confidence score based on data completeness

# Handle edge cases:
- Cancelled runs: mark as unknown or soft-failure
- Flaky tests: track failure ratio over time
- Infrastructure failures vs code failures: heuristic detection

# Data splits:
- 70% train, 15% validation, 15% test (time-ordered, not shuffled)
```

### 2.3 Feature Correlation & Selection
**File**: `src/feature_selection.py` (NEW)

```python
# Use correlation analysis and tree-based feature importance
# Rank features and remove highly correlated pairs
# Target: 20-30 final features (vs current 9)
# Output: feature_importance_report.html with visualizations
```

**Goal**: Move from 9 synthetic features to 25+ real, business-relevant features.

---

## Phase 3: Time-Based Validation & Model Selection (2-3 weeks)

### 3.1 Time-Series Train/Test Split
**File**: `src/train_model_v2.py` (REPLACE existing)

```python
# Instead of random split:
# - Sort by timestamp
# - Train on first 70% (by time)
# - Validate on next 15% (by time)
# - Test on last 15% (by time)
# - This simulates real forward-looking prediction

from sklearn.model_selection import TimeSeriesSplit

tscv = TimeSeriesSplit(n_splits=3)
for train_idx, test_idx in tscv.split(X):
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]
    # Train and evaluate
```

### 3.2 Model Comparison with Business Metrics
**File**: `src/train_model_v2.py` (expanded)

```python
# Track multiple metrics:
- Accuracy (overall correctness)
- Precision (false alarm rate): TP / (TP + FP)
- Recall (missed failures): TP / (TP + FN)
- ROC AUC (discrimination ability)
- PR AUC (precision-recall curve)
- F1 (harmonic mean)
- Cost: FP_cost * FP + FN_cost * FN
  (e.g., FP_cost=1 hour engineer time, FN_cost=2 hours incident response)

# Compare:
- Logistic Regression (baseline)
- Random Forest (tree-based)
- XGBoost / LightGBM (gradient boosting)
- Neural Network (optional, if data permits)

# Select model that minimizes business cost, not just accuracy
```

### 3.3 Probability Calibration
**File**: `src/calibration.py` (NEW)

```python
# Ensure predicted probabilities match reality
from sklearn.calibration import CalibratedClassifierCV

# E.g., if model predicts 0.80, failure should occur ~80% of the time
# Use Platt scaling or isotonic regression on validation set

# Output: calibration_curve.html showing predicted vs observed
```

### 3.4 Threshold Optimization
**File**: `src/threshold_optimization.py` (NEW)

```python
# Instead of default 0.5 threshold, find optimal threshold
# that minimizes business cost (or maximizes F1, depending on policy)

thresholds = np.linspace(0, 1, 100)
costs = []
for t in thresholds:
    pred = (y_prob >= t).astype(int)
    fp = ((pred == 1) & (y == 0)).sum()
    fn = ((pred == 0) & (y == 1)).sum()
    cost = 1 * fp + 2 * fn  # Customize weights
    costs.append(cost)

optimal_threshold = thresholds[np.argmin(costs)]
```

**Goal**: Model that predicts well on future, unseen data with calibrated probabilities.

---

## Phase 4: Monitoring & Retraining (1-2 weeks)

### 4.1 Drift Detection
**File**: `src/drift_detector.py` (NEW)

```python
# Monitor for data and performance drift
# - Feature distribution changes (Kolmogorov-Smirnov test)
# - Prediction distribution shifts
# - Actual failure rate changes
# - Model performance degradation on new data

# Alert if drift detected
# Trigger retraining if performance drops >5%
```

### 4.2 Automated Retraining
**File**: `src/scheduled_retrainer.py` (NEW)

```python
# Weekly or monthly retraining job
# - Collect new runs from last N days
# - Merge with training dataset
# - Retrain model
# - Evaluate on holdout test set
# - Compare with current model
# - Deploy if performance >= current model - threshold

# Versioning: model_v1_20260603.pkl, model_v1_20260610.pkl, etc.
```

### 4.3 Audit Log & Performance Dashboard
**File**: `src/model_registry.py` (NEW)

```python
# Track all model versions, retraining events, and performance
CREATE TABLE model_versions (
  id INTEGER PRIMARY KEY,
  version TEXT UNIQUE,
  created_at TIMESTAMP,
  training_date TIMESTAMP,
  train_samples INTEGER,
  accuracy REAL,
  precision REAL,
  recall REAL,
  roc_auc REAL,
  business_cost REAL,
  deployed_at TIMESTAMP,
  status TEXT,  -- 'active', 'archived'
  notes TEXT
);

# Dashboard endpoint: /model-history (shows version timeline & metrics)
```

---

## Phase 5: API & Dashboard Improvements (1-2 weeks)

### 5.1 Enhanced Prediction Response
**File**: `app/app.py` (update /predict route)

```json
{
  "prediction": 1,
  "probability": 0.82,
  "calibrated_probability": 0.80,
  "confidence": 0.95,
  "alert": "FAILURE RISK",
  "risk_score": 8.2,
  "top_contributing_factors": [
    {
      "feature": "error_count",
      "value": 6,
      "contribution": 0.35,
      "interpretation": "6 errors is 3 std devs above average"
    },
    {
      "feature": "build_duration_trend",
      "value": 15000,
      "contribution": 0.25,
      "interpretation": "Build is 50% slower than usual"
    }
  ],
  "suggestions": [
    {
      "priority": "high",
      "action": "Reduce error count",
      "details": "Address the 6 compilation errors before merge"
    }
  ],
  "similar_historical_cases": [
    {
      "run_id": "12345",
      "repo": "team/service-a",
      "features_match": 0.92,
      "result": "failure"
    }
  ],
  "model_version": "v1_20260603",
  "timestamp": "2026-06-03T10:30:45Z"
}
```

### 5.2 Explainability Dashboard
**File**: `app/templates/explainability.html` (NEW)

- SHAP force plot for each prediction
- Feature contribution breakdown
- Historical similar cases browser
- Model decision boundary visualization

### 5.3 Team-Level Analytics
**File**: `app/templates/analytics_advanced.html` (NEW)

- Failure trends by team, repo, branch
- Top failure reasons
- Retraining history
- Model performance over time

---

## Phase 6: Deployment & Operations (1 week)

### 6.1 Production Deployment Config
**File**: `deployment/` (NEW directory)

```
deployment/
├── docker/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── .dockerignore
├── kubernetes/
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── configmap.yaml
│   └── secrets.yaml
├── monitoring/
│   ├── prometheus-rules.yaml
│   └── grafana-dashboard.json
└── scripts/
    ├── deploy.sh
    ├── rollback.sh
    └── health-check.sh
```

### 6.2 Database Migration (from SQLite to PostgreSQL)
**File**: `migrations/` (NEW)

```python
# Alembic migrations for schema versioning
# Move from file-based SQLite to production PostgreSQL
# Add connection pooling and backups
```

### 6.3 Secrets Management
**File**: `.env.example` (updated)

```bash
# Use AWS Secrets Manager or HashiCorp Vault
# Instead of .env file for production
VAULT_ADDR=https://vault.example.com
VAULT_TOKEN=...
```

---

## Implementation Checklist

### Week 1-3: Real Data
- [ ] Build GitHub Actions collector (collect 500+ runs)
- [ ] Build Jenkins collector (collect 500+ builds)
- [ ] Create labeling pipeline
- [ ] Validate data quality (>90% complete)
- [ ] Create data export scripts

### Week 4-6: Features & Validation
- [ ] Design 25+ features
- [ ] Implement feature extraction
- [ ] Run correlation analysis
- [ ] Implement time-based train/test split
- [ ] Compare models with real data

### Week 7-8: Calibration & Optimization
- [ ] Calibrate probabilities
- [ ] Optimize thresholds
- [ ] Add explainability
- [ ] Create performance report

### Week 9-10: Monitoring & Deployment
- [ ] Implement drift detection
- [ ] Set up retraining job
- [ ] Create model registry
- [ ] Containerize app
- [ ] Set up monitoring

---

## Success Metrics

| Metric | Current | Target | Timeline |
|--------|---------|--------|----------|
| Accuracy | 78.51% | 85%+ | Phase 2-3 |
| Precision | 74.94% | 88%+ | Phase 3 |
| Recall | 85.67% | 80%+ | Phase 3 |
| ROC AUC | ~0.88 | 0.92+ | Phase 3 |
| Calibration | Unknown | ±5% | Phase 4 |
| Data Coverage | 3,560 synthetic | 5,000+ real | Phase 1 |
| Features | 9 (synthetic) | 25+ (real) | Phase 2 |
| Retraining | Manual | Automatic | Phase 4 |
| Deployment | Local Flask | Kubernetes | Phase 6 |

---

## Risk Mitigation

| Risk | Mitigation |
|------|-----------|
| Data quality issues | Validation scripts + manual review of 100 samples |
| Model performance drops | A/B testing with old model before deployment |
| Production database issues | Read replicas + automatic backups |
| Prediction latency | Model caching + Redis |
| Token/credential leakage | Vault integration + audit logs |

---

## Next Steps

1. **Immediately**: Set up data collection infrastructure (GitHub + Jenkins)
2. **Week 1-2**: Ingest real historical data (500+ runs)
3. **Week 3-4**: Validate data quality & design features
4. **Week 5-6**: Retrain model on real data
5. **Week 7-8**: Calibrate and optimize
6. **Week 9-10**: Deploy with monitoring

---

**Owner**: You  
**Stakeholders**: Your CI/CD teams  
**Start Date**: Next sprint  
**Estimated Effort**: 10-12 weeks for full production-ready system
