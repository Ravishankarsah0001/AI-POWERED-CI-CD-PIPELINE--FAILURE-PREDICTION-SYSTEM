import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.app import app
from src.predict import predict_from_github


def run_local_smoke_test():
    print("\n🚀 STARTING LOCAL SMOKE TEST\n")

    payloads = [
        {
            "name": "healthy pipeline",
            "payload": {
                "error_count": 0,
                "warning_count": 1,
                "dependency_downloads": 12,
                "install_steps": 1,
                "has_git_clone": 1,
            },
        },
        {
            "name": "high risk pipeline",
            "payload": {
                "error_count": 6,
                "warning_count": 5,
                "dependency_downloads": 48,
                "install_steps": 3,
                "has_git_clone": 1,
            },
        },
    ]

    results = []

    original_csrf_setting = app.config.get("WTF_CSRF_ENABLED", True)
    app.config["WTF_CSRF_ENABLED"] = False

    with app.test_client() as client:
        login_response = client.post("/login", data={"username": "smoke-test"}, follow_redirects=True)
        print(f"Login status: {login_response.status_code}")

        for item in payloads:
            print(f"\n🔍 Testing {item['name']}")
            response = client.post("/predict", json=item["payload"])
            print(f"Status: {response.status_code}")
            result = response.get_json()
            print(result)
            results.append((item["name"], response.status_code, result))

    app.config["WTF_CSRF_ENABLED"] = original_csrf_setting

    return results


def run_github_test(repo, token=None):
    print(f"\n🔍 Testing repo: {repo}")
    try:
        result = predict_from_github(repo, token=token)
        if isinstance(result, dict) and "error" in result:
            print("❌ Error:", result["error"])
        else:
            print("🔮 Prediction Result:")
            print(result)
        return result
    except Exception as exc:
        print("❌ Exception:", str(exc))
        return {"error": str(exc)}


if __name__ == "__main__":
    local_results = run_local_smoke_test()

    if os.getenv("RUN_GITHUB_TESTS") == "1":
        repos = [
            "ravishankarsah0001/AI-CI-CD-Test-Pipeline",
            "ssks23072004/AI-CI-CD-Test-Pipeline",
            "tensorflow/tensorflow",
        ]

        token = os.getenv("GITHUB_TOKEN")
        all_results = {}

        print("\n🚀 STARTING MULTI-REPO TEST\n")
        for repo in repos:
            all_results[repo] = run_github_test(repo, token=token)

        print("\n📊 FINAL SUMMARY:\n")
        for repo, result in all_results.items():
            print(f"\n👉 {repo}")
            print(result)

    print("\n📊 LOCAL SMOKE SUMMARY:\n")
    for name, status_code, result in local_results:
        print(f"\n👉 {name} ({status_code})")
        print(result)