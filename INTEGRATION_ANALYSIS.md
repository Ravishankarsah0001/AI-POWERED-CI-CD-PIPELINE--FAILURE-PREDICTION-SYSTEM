# 📊 PROJECT DEPENDENCY & INTEGRATION ANALYSIS

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    USER BROWSER (Frontend)                      │
│              HTML/CSS/JavaScript Dashboard                       │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTP Requests
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                   FLASK WEB SERVER (run.py)                     │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ app/app.py                                               │   │
│  │  - Routes & endpoints                                    │   │
│  │  - Request handling                                      │   │
│  │  - Response generation                                   │   │
│  └──────────────────────────────────────────────────────────┘   │
│                         │                                        │
│        ┌────────────────┼────────────────┐                      │
│        ▼                ▼                ▼                      │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐                  │
│  │ app/     │    │ src/     │    │ app/     │                  │
│  │ auth.py  │    │ predict. │    │ database │                  │
│  │ database │    │ py       │    │ .py      │                  │
│  └──────────┘    └──────────┘    └──────────┘                  │
└──────────┬────────────┬────────────┬────────────────────────────┘
           │            │            │
           ▼            ▼            ▼
      ┌────────┐   ┌─────────┐   ┌──────────┐
      │  .env  │   │ models/ │   │  SQLite  │
      │ config │   │ ML Data │   │ Database │
      └────────┘   └─────────┘   └──────────┘
```

## Module Dependency Graph

```
run.py
  └─ app/app.py
      ├─ app/auth.py
      │   └─ users.json
      ├─ app/database.py
      │   └─ predictions.db (SQLite)
      ├─ src/predict.py
      │   ├─ src/github_integration.py
      │   └─ models/model.pkl (joblib)
      ├─ src/jenkins_integration.py
      ├─ src/charts.py
      │   └─ models/results.json
      └─ app/templates/ + app/static/
          ├─ HTML templates
          ├─ CSS styling
          └─ JavaScript logic
```

## File Integration Matrix

| Source | Imports From | Type | Required |
|--------|--------------|------|----------|
| run.py | app.app | Module | ✅ YES |
| app/app.py | app.auth, app.database, src.predict, src.charts | Module | ✅ YES |
| app/auth.py | users.json | Data | ✅ YES |
| app/database.py | predictions.db | Database | ✅ YES |
| src/predict.py | models/model.pkl, src/github_integration | Data/Module | ✅ YES |
| src/charts.py | models/results.json, sklearn | Data/Library | ✅ YES |
| app/templates/ | app/static/ | Static | ✅ YES |
| app/static/script.js | /api endpoints (from Flask) | Dynamic | ✅ YES |

## Critical Path: Request → Response

```
1. User Action (Browser)
   └─► /predict endpoint (Flask route)
       ├─► Extract form data
       ├─► Call src/predict.py::predict_failure()
       │   └─► Load models/model.pkl
       │       └─► Make prediction
       ├─► Call src/charts.py::generate_matplotlib_charts()
       │   └─► Read models/results.json
       ├─► Call app/database.py::insert_prediction()
       │   └─► Store in predictions.db
       └─► Return JSON response
           └─► Browser renders with JavaScript
```

## Environment & Configuration

```
Configuration Sources:
  .env
   ├─ SECRET_KEY (Flask session key)
   ├─ JENKINS_USER (optional)
   └─ JENKINS_TOKEN (optional)

Data Sources:
  users.json
   └─ User credentials (bcrypt hashed)
  
  models/
   ├─ model.pkl (RandomForest classifier)
   └─ results.json (model metrics)
  
  data/
   └─ processed/dataset.csv (training data)

Generated Files:
  predictions.db (SQLite - predictions history)
  .pytest_cache/ (test artifacts)
  __pycache__/ (Python cache)
```

## Safe to Delete (With Cleanup Script)

```
✅ SAFE TO DELETE (Not used after installation):
   .venv/                   - Duplicate virtual environment
   app/__pycache__/         - Python bytecode cache
   src/__pycache__/         - Python bytecode cache
   tests/__pycache__/       - Python bytecode cache
   .pytest_cache/           - Pytest artifacts

❌ NEVER DELETE:
   venv/                    - Active Python environment
   requirements.txt         - Dependency list
   .env                     - Configuration
   run.py                   - Entry point
   app/                     - Application code
   src/                     - Source code
   models/                  - Trained model
   predictions.db           - Data (if valuable)
   users.json               - User credentials
```

## Post-Cleanup Verification Checklist

### 1. Python Path Resolution
```python
# These must work without errors:
from app.app import app
from app.auth import User, init_auth
from app.database import init_db, get_all_predictions
from src.predict import predict_failure
from src.github_integration import get_latest_workflow_runs
from src.jenkins_integration import test_jenkins_connection
from src.charts import generate_matplotlib_charts
```

### 2. Application Startup
```bash
python run.py
# Expected output:
# ==================================================
#   🚀 AI CI/CD Failure Prediction Dashboard
#   → http://127.0.0.1:5000
# ==================================================
```

### 3. Database Connectivity
```bash
sqlite3 predictions.db ".tables"
# Expected output: predictions
```

### 4. Model Loading
```python
import joblib
model = joblib.load("models/model.pkl")
# Should load without error
```

### 5. Configuration Loading
```bash
python -c "from dotenv import load_dotenv; import os; load_dotenv(); print(os.getenv('SECRET_KEY'))"
# Should print the SECRET_KEY without error
```

### 6. Test Suite
```bash
pytest tests/ -v
# Should run all tests successfully
```

## Size Analysis

### Before Cleanup
```
Directory                  Size        Reason
─────────────────────────────────────────────
venv/                    ~80-100 MB   Python packages
.venv/                   ~80-100 MB   Python packages (duplicate)
app/__pycache__/         ~2-5 MB      Python cache
src/__pycache__/         ~2-5 MB      Python cache
tests/__pycache__/       ~1-2 MB      Python cache
.pytest_cache/           ~1-2 MB      Test artifacts
Other files              ~5-10 MB     Source code, data, etc.
─────────────────────────────────────────────
TOTAL                    ~165-225 MB
```

### After Cleanup
```
Directory                  Size        Reason
─────────────────────────────────────────────
venv/                    ~80-100 MB   Python packages
app/                     ~1-2 MB      Application code
src/                     ~2-3 MB      Source code
models/                  ~10-20 MB    Model files
data/                    ~5-10 MB     Training data
tests/                   ~0.5-1 MB    Test code
Other files              ~5-10 MB     Config, db, etc.
─────────────────────────────────────────────
TOTAL                    ~100-150 MB  (50-75 MB freed)
```

## Dependency Chain Analysis

### Critical Path (Must Work)
```
run.py
  ↓ imports
app/app.py (Flask server)
  ├─ imports ─→ app/auth.py (authentication)
  │              └─ reads → users.json
  ├─ imports ─→ app/database.py (persistence)
  │              └─ reads/writes → predictions.db
  ├─ imports ─→ src/predict.py (ML inference)
  │              ├─ loads → models/model.pkl
  │              └─ imports → src/github_integration.py
  ├─ imports ─→ src/charts.py (visualization)
  │              └─ reads → models/results.json
  └─ serves ─→ app/templates/ + app/static/
               └─ JavaScript ↔ Flask API
```

### Optional Components (Can Fail Gracefully)
```
src/jenkins_integration.py - Optional feature
src/real_log_parser.py      - Optional utility
data/generate_dataset.py    - Used only for training
src/train_model.py          - Used only for training
```

## Import Resolution After Cleanup

Since we're using relative imports from project root:

```
# Before cleanup - works with both venv and .venv
python run.py  (uses whichever venv is activated)

# After cleanup - works with single venv
python run.py  (uses venv/)

# Python path setup in run.py:
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# This ensures imports work correctly:
from app.app import app  # ✅ Found in PROJECT_ROOT/app/
from src.predict import predict_failure  # ✅ Found in PROJECT_ROOT/src/
```

## Recommendations

### ✅ Do This:
1. Run the cleanup script: `.\cleanup_project.ps1`
2. Test the application: `python run.py`
3. Run the test suite: `pytest tests/ -v`
4. Commit the changes: `git add . && git commit -m "chore: cleanup"`

### ❌ Don't Do This:
1. Delete `venv/` (active environment)
2. Delete source code directories
3. Delete `.env` file
4. Delete database file without backup
5. Delete model files

---

**Analysis Date**: 2026-05-03  
**Project Status**: ✅ Ready for cleanup  
**Estimated Cleanup Time**: 2-3 minutes  
**Estimated Space Freed**: 50-75 MB
