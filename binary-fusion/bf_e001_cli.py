#!/usr/bin/env python3
"""Thin stdin/stdout wrapper around the BF-E001 engine.

RECONSTRUCTED file. Reads one JSON inquiry from stdin and prints one JSON
object to stdout: {"ok": true, "verdict": ...} or {"ok": false, "error": ...}.
Exit code is 0 unless the process itself crashes.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import binary_fusion_e001 as engine  # noqa: E402


def run(raw_input: str) -> dict:
    try:
        request = json.loads(raw_input)
    except json.JSONDecodeError as error:
        return {"ok": False, "error": f"stdin is not valid JSON: {error}"}
    try:
        verdict = engine.run_inquiry(request)
    except engine.InquiryInputError as error:
        return {"ok": False, "error": str(error)}
    except Exception as error:  # noqa: BLE001 - report any fault as JSON
        return {"ok": False, "error": f"internal error: {error}"}
    return {"ok": True, "verdict": verdict}


def main() -> int:
    raw_input = sys.stdin.read()
    result = run(raw_input)
    sys.stdout.write(json.dumps(result, ensure_ascii=True, indent=2))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
