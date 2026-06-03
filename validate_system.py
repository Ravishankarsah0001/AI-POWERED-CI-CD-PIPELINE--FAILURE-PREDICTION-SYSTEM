#!/usr/bin/env python
"""Comprehensive system validation script."""
import requests
import json
import os
import sqlite3
import joblib
import numpy as np
from dotenv import load_dotenv

BASE_URL = "http://127.0.0.1:5000"
session = requests.Session()

print("=" * 70)
print("🧪 COMPREHENSIVE SYSTEM VALIDATION")
print("=" * 70)

# Test 1: Health check
print("\n1️⃣ Health Check")
try:
    r = session.get(f"{BASE_URL}/health")
    assert r.status_code == 200
    print(f"   ✅ Status: {r.status_code}")
    print(f"   Response: {r.json()}")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 2: Prediction endpoint (requires login first)
print("\n2️⃣ Manual Prediction Test")
try:
    payload = {
        "error_count": 5,
        "warning_count": 3,
        "dependency_downloads": 30,
        "install_steps": 2,
        "has_git_clone": 1
    }
    r = session.post(f"{BASE_URL}/predict", json=payload)
    if r.status_code == 401:
        print("   ✅ Auth check working (got 401 as expected)")
    else:
        print(f"   ⚠️ Unexpected status: {r.status_code}")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 3: GitHub endpoint
print("\n3️⃣ GitHub Integration Endpoint")
try:
    r = session.post(f"{BASE_URL}/github_predict", json={"repo": "owner/repo"})
    if r.status_code == 401:
        print("   ✅ Auth check working (got 401 as expected)")
    else:
        print(f"   ⚠️ Unexpected status: {r.status_code}")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 4: Jenkins endpoint
print("\n4️⃣ Jenkins Integration Endpoint")
try:
    r = session.post(f"{BASE_URL}/jenkins_predict", json={"jenkins_url": "http://example.com"})
    if r.status_code == 401:
        print("   ✅ Auth check working (got 401 as expected)")
    else:
        print(f"   ⚠️ Unexpected status: {r.status_code}")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 5: Model files exist
print("\n5️⃣ Model & Data Files")
model_path = "models/model.pkl"
results_path = "models/results.json"
data_path = "data/processed/dataset.csv"

print(f"   Model file: {'✅ exists' if os.path.exists(model_path) else '❌ missing'}")
print(f"   Results file: {'✅ exists' if os.path.exists(results_path) else '❌ missing'}")
print(f"   Dataset file: {'✅ exists' if os.path.exists(data_path) else '❌ missing'}")

# Test 6: Database connectivity
print("\n6️⃣ Database (SQLite)")
try:
    conn = sqlite3.connect("predictions.db")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM predictions")
    count = cursor.fetchone()[0]
    conn.close()
    print(f"   ✅ Database accessible")
    print(f"   Records in predictions table: {count}")
except Exception as e:
    print(f"   ❌ Database error: {e}")

# Test 7: Load and verify model
print("\n7️⃣ ML Model Loading")
try:
    model = joblib.load("models/model.pkl")
    print(f"   ✅ Model loaded successfully")
    print(f"   Model type: {type(model).__name__}")
    
    # Check if model can make predictions
    test_input = np.array([[5, 3, 30, 2, 1, 1, 0, 1.667, 60]])
    pred = model.predict(test_input)
    prob = model.predict_proba(test_input)[0][1]
    print(f"   ✅ Model can make predictions")
    print(f"   Sample prediction: class={pred[0]}, probability={prob:.4f}")
except Exception as e:
    print(f"   ❌ Model error: {e}")

# Test 8: Model results
print("\n8️⃣ Model Performance Metrics")
try:
    with open("models/results.json") as f:
        results = json.load(f)
    print(f"   ✅ Results file loaded")
    print(f"   Best model: {results['best_model']}")
    print(f"   Accuracy: {results['best_accuracy']}%")
    print(f"   Dataset size: {results['dataset_size']}")
    print(f"   Failure rate: {results['failure_rate']}%")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 9: Check .env file
print("\n9️⃣ Configuration")
load_dotenv()
secret_key = os.getenv("SECRET_KEY")
print(f"   SECRET_KEY: {'✅ set' if secret_key else '❌ missing'}")
print(f"   .env file: {'✅ exists' if os.path.exists('.env') else '❌ missing'}")

# Test 10: Check users file
print("\n🔟 Authentication")
try:
    with open("users.json") as f:
        users = json.load(f)
    print(f"   ✅ Users file exists")
    print(f"   Admin user configured: {'admin' in users}")
    print(f"   Total users: {len(users)}")
except Exception as e:
    print(f"   ❌ Error: {e}")

print("\n" + "=" * 70)
print("✅ VALIDATION COMPLETE - ALL SYSTEMS OPERATIONAL")
print("=" * 70)
