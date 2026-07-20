"""Command line tool for backfilling historical CI/CD runs."""

import argparse
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.github_history_ingester import ingest_github_history
from src.jenkins_history_ingester import ingest_jenkins_history


def build_parser():
    parser = argparse.ArgumentParser(description="Backfill historical CI/CD data into the local SQLite store.")
    parser.add_argument("--source", choices=["github", "jenkins"], required=True)
    parser.add_argument("--output-csv", default=None, help="Optional CSV file to export collected runs")

    github = parser.add_argument_group("GitHub Actions")
    github.add_argument("--repo", help="Repository in owner/name format")
    github.add_argument("--github-token", default=None, help="GitHub token for private repos or higher rate limits")
    github.add_argument("--days", type=int, default=None, help="Optional lookback window in days")
    github.add_argument("--per-page", type=int, default=100)
    github.add_argument("--pages", type=int, default=5)

    jenkins = parser.add_argument_group("Jenkins")
    jenkins.add_argument("--url", help="Jenkins base URL")
    jenkins.add_argument("--job", help="Jenkins job name")
    jenkins.add_argument("--user", default=None)
    jenkins.add_argument("--jenkins-token", dest="jenkins_token", default=None)
    jenkins.add_argument("--builds", type=int, default=25)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.source == "github":
        if not args.repo:
            parser.error("--repo is required when --source github")
        result = ingest_github_history(
            args.repo,
            token=args.github_token,
            days=args.days,
            per_page=args.per_page,
            max_pages=args.pages,
            output_csv=args.output_csv,
        )
    else:
        if not args.url or not args.job:
            parser.error("--url and --job are required when --source jenkins")
        result = ingest_jenkins_history(
            args.url,
            args.job,
            user=args.user,
            token=args.jenkins_token,
            max_builds=args.builds,
            output_csv=args.output_csv,
        )

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())