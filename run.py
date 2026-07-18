"""
Entry point — always run this from the project root:
    python run.py
"""
import os
import sys

# Ensure project root is on the path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.app import app

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("DEBUG", "0").lower() in {"1", "true", "yes", "on"}

if __name__ == "__main__":
    print("=" * 50)
    print("  🚀 AI CI/CD Failure Prediction Dashboard")
    print(f"  → http://{HOST}:{PORT}")
    print("=" * 50)
    app.run(host=HOST, port=PORT, debug=DEBUG)