# AI CI/CD Failure Prediction Dashboard

Flask web app that predicts CI/CD pipeline failures, explains the result, stores prediction history, and visualizes model performance with interactive charts.

## Features

- **Manual Prediction:** Get instant failure risk analysis with explanations, root cause, and actionable suggestions.
- **GitHub Integration:** Analyze recent workflow runs from any public or private GitHub repository.
- **Jenkins Integration:** Connect to a Jenkins instance to analyze build history using real-time log parsing.
- **Historical Analytics:** View trends, failure rates, and probability distributions over time.
- **Prediction History:** A searchable and sortable log of all predictions made by the system.
- **Model Diagnostics:** An in-depth dashboard to compare ML models, view ROC curves, confusion matrices, and feature importance.
- **Secure Authentication:** A login-protected dashboard with user sessions managed by Flask-Login.
- **Containerized Deployment:** Easily run the entire application using Docker Compose.

## Current validated model output

- Best model: Gradient Boosting
- Best accuracy: 78.51%
- Dataset size: 3560 samples
- Failure rate: 50% training-set balance
- Trained models: Random Forest, Logistic Regression, Decision Tree, Gradient Boosting

Note: this 50% value is the label balance in the training data, not a live runtime error rate.
If you want that metric below 15%, you need to regenerate the dataset with a lower failure ratio and retrain the model.
That will usually reduce failure recall, so it is a trade-off rather than a free improvement.

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Flask, Flask-Login |
| ML | scikit-learn, pandas, numpy, joblib |
| Charts | Chart.js in the browser, Matplotlib/Seaborn on the server |
| Data | SQLite |
| Auth | bcrypt, Flask-Login |
| Utilities | requests, python-dotenv |

## Project structure

```text
.
├── run.py
├── requirements.txt
├── .env
├── .env.example
├── users.json
├── predictions.db
├── app/
│   ├── app.py
│   ├── auth.py
│   ├── database.py
│   ├── static/
│   │   ├── script.js
│   │   └── style.css
│   └── templates/
│       ├── index.html
│       ├── login.html
│       └── change_password.html
├── src/
│   ├── predict.py
│   ├── train_model.py
│   ├── charts.py
│   ├── github_integration.py
│   ├── jenkins_integration.py
│   └── real_log_parser.py
│   ├── github_history_ingester.py
│   ├── jenkins_history_ingester.py
│   └── import_historical_data.py
├── data/
│   └── processed/dataset.csv
├── models/
│   ├── model.pkl
│   └── results.json
└── tests/
    └── test_model.py
```

## Setup

### Prerequisites

- Python 3.8+
- `venv` virtual environment

### Install dependencies

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### Environment file

Copy the template first, then fill in your values:

```bash
copy .env.example .env
```

`.env` is required. The app reads configuration from it, especially:

- `SECRET_KEY` for Flask sessions
- `DEFAULT_ADMIN_PASSWORD` for first-time admin bootstrapping
- Optional `JENKINS_USER`
- Optional `JENKINS_TOKEN`
- Optional `GITHUB_TOKEN_1`
- Optional `GITHUB_TOKEN_2`
- Optional `DEBUG_GITHUB`

If `SECRET_KEY` is missing, the app will generate a temporary one, but sessions will not persist across restarts.

### Train or refresh the model

This step is crucial as it generates the `model.pkl` file the application needs.

```bash
python src/train_model.py
```

## Run the app

```bash
python run.py
```

### Docker

```bash
docker build -t ci-cd-dashboard .
docker run -p 5000:5000 ci-cd-dashboard
```

### Production-style deployment

The app now supports environment variables for host, port, and debug mode:

```bash
HOST=0.0.0.0 PORT=5000 DEBUG=0 python run.py
```

Expected output:

```text
==================================================
  🚀 AI CI/CD Failure Prediction Dashboard
  → http://127.0.0.1:5000
==================================================
```

Open `http://127.0.0.1:5000/` in your browser.

## Dashboard tabs

### Predict

- Enter pipeline metrics
- Get a prediction, probability, risk breakdown, explanation, and suggestions

### Analytics

- Failure trend line
- Failure vs safe doughnut chart
- Probability distribution bars
- Error count distribution

### History

- Shows stored predictions from SQLite
- Supports filtering and sorting

### GitHub

- Analyze a repository in `owner/repo` format
- Optional token field for private repos or higher rate limits

### Jenkins

- Analyze Jenkins builds from a configured instance
- Supports connection testing and build analysis

### Models

- Model comparison metrics
- ROC curve
- Confusion matrix
- Feature importance
- Precision-recall curve
- Probability distribution

## API endpoints

### Authentication

- `GET /login`
- `POST /login`
- `GET /logout`
- `GET /change-password`

### Predictions and dashboard data

- `POST /predict`
- `POST /github_predict`
- `POST /jenkins_predict`
- `POST /jenkins_test`
- `GET /history`
- `GET /history/all`
- `GET /summary`
- `GET /model-stats`
- `GET /charts`
- `GET /charts/data`
- `GET /health`

### Example prediction payload

```json
{
  "error_count": 6,
  "warning_count": 5,
  "dependency_downloads": 48,
  "install_steps": 3,
  "has_git_clone": 1
}
```

### Example response

```json
{
  "prediction": 1,
  "probability": 0.95,
  "alert": "FAILURE RISK",
  "root_cause": "Error Count",
  "suggestions": [
    {
      "level": "high",
      "icon": "🔴",
      "title": "High Failure Risk",
      "message": "95% failure probability.",
      "action": "Prioritize fixing errors immediately"
    }
  ]
}
```

## Model details

### Features used by the model

1. `error_count`
2. `warning_count`
3. `dependency_downloads`
4. `install_steps`
5. `has_git_clone`
6. `has_high_error`
7. `has_many_warnings`
8. `error_warning_ratio`
9. `pipeline_complexity`

### Database schema

The `predictions` table stores:

- `id`
- `error_count`
- `warning_count`
- `dependency_downloads`
- `install_steps`
- `has_git_clone`
- `prediction`
- `probability`
- `timestamp`

## Testing

Run the tests with:

```bash
pytest tests/test_model.py -v
```

Validated behavior includes:

- login-protected routes
- prediction history writes
- dashboard tab rendering
- analytics chart loading
- model stats rendering
- GitHub and Jenkins tab presence

## Configuration notes

- Keep `.env` in place for runtime configuration
- Use `.env.example` as the template when creating a fresh local config
- Use only `venv/` as the project environment
- Do not recreate `.venv/`; it was removed during cleanup
- `requirements.txt` is the single source of truth for dependencies
- `.env.example` is optional, but recommended for onboarding and safe setup

## Troubleshooting

- If the app shows missing package errors, activate `venv` and reinstall from `requirements.txt`
- If charts do not load, confirm the Flask server is running on port 5000
- If GitHub analysis fails, check repo format and optional token permissions
- If Jenkins analysis fails, confirm the Jenkins URL, job name, and credentials

## License

This project is provided as-is for learning and development.
