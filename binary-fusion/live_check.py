#!/usr/bin/env python3
"""Live check: run one BF-E001 inquiry against a local OpenAI-compatible model.

RECONSTRUCTED file. The earlier live runner path was lost.

Examples:
  python3 binary-fusion/live_check.py
  python3 binary-fusion/live_check.py --case missing-evidence
  python3 binary-fusion/live_check.py --base-url http://127.0.0.1:11434/v1 --model qwen2.5-coder:7b

Environment variables:
  BF_E001_MODEL_BASE_URL, BF_E001_MODEL, BF_E001_API_KEY, BF_E001_TIMEOUT
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import binary_fusion_e001 as engine  # noqa: E402

CASES = {
    "contradiction": {
        "definition_key": "release-build-trigger",
        "question": "Does the build run on every commit?",
        "inputs": [
            {
                "input_id": "ci-config",
                "source": "ci-pipeline.yml",
                "content": "The build runs on every commit.",
                "evidence": ["ci-pipeline.yml line 12: on: [push]"],
            },
            {
                "input_id": "release-notes",
                "source": "release runbook",
                "content": "The build runs only for release tags.",
                "evidence": [
                    "release-runbook.md section 2: build triggered by tag v*"
                ],
            },
        ],
    },
    "missing-evidence": {
        "definition_key": "billing-database-engine",
        "question": "Which database does the billing service use?",
        "inputs": [
            {
                "input_id": "service-config",
                "source": "deploy/billing.yaml",
                "content": "Billing uses Postgres 16.",
                "evidence": ["deploy/billing.yaml: image: postgres:16"],
            },
            {
                "input_id": "team-note",
                "source": "team chat notes",
                "content": "Billing uses MySQL 8.",
                "evidence": [],
            },
        ],
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        choices=sorted(CASES),
        default="contradiction",
        help="which fixed inquiry to run",
    )
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--timeout", default=None)
    args = parser.parse_args()

    if args.base_url:
        os.environ["BF_E001_MODEL_BASE_URL"] = args.base_url
    if args.model:
        os.environ["BF_E001_MODEL"] = args.model
    if args.timeout:
        os.environ["BF_E001_TIMEOUT"] = args.timeout

    request = CASES[args.case]
    print("=== INPUT ===")
    print(json.dumps(request, ensure_ascii=False, indent=2))

    try:
        verdict = engine.run_inquiry(request)
    except engine.InquiryInputError as error:
        print(f"REQUEST REJECTED: {error}")
        return 2

    print("\n=== MODEL RAW ANSWER ===")
    print(verdict["model_raw_answer"] if verdict["model_raw_answer"] else "(none)")

    print("\n=== ENGINE VERDICT ===")
    summary = {
        "valid": verdict["valid"],
        "status": verdict["status"],
        "issues": verdict["issues"],
        "recursion": verdict["recursion"],
        "errors": verdict["errors"],
        "elapsed_ms": verdict["elapsed_ms"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nVALID: {verdict['valid']}")
    print(f"ELAPSED_MS: {verdict['elapsed_ms']}")
    return 0 if verdict["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
