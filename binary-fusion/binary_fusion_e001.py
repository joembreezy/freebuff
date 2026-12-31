"""BF-E001 inquiry engine.

RECONSTRUCTED file. The original was lost with the earlier chat folder.
This version keeps the behavior recorded in the project notes:

- takes two or more inputs (for example two sources that disagree, or one
  side with missing evidence) and asks a local OpenAI-compatible model for a
  strict JSON answer;
- rejects malformed model output;
- guards the definition_key;
- rejects duplicate input_id values;
- validates issues strictly and checks evidence claims;
- recurses only when the state is unresolved AND a material issue is open
  AND next_inquiry is non-blank.

Environment variables (all server-side):
  BF_E001_MODEL_BASE_URL  default http://127.0.0.1:11434/v1
  BF_E001_MODEL           default qwen2.5-coder:7b
  BF_E001_API_KEY         default ollama
  BF_E001_TIMEOUT         default 120 seconds
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "qwen2.5-coder:7b"
DEFAULT_API_KEY = "ollama"
DEFAULT_TIMEOUT = 120.0

STATUSES = ("resolved", "unresolved")
ISSUE_KINDS = ("contradiction", "missing_evidence", "gap")

REQUEST_KEYS = {"definition_key", "question", "inputs"}
INPUT_KEYS = {"input_id", "source", "content", "evidence"}
MODEL_OUTPUT_KEYS = {"definition_key", "status", "issues", "next_inquiry"}
ISSUE_KEYS = {"issue_id", "kind", "input_ids", "material", "description"}


class InquiryInputError(ValueError):
    """The inquiry request itself is not valid."""


class ModelCallError(RuntimeError):
    """The model endpoint could not be reached or gave no usable answer."""


def _is_blank(value: Any) -> bool:
    return not isinstance(value, str) or value.strip() == ""


def validate_request(request: Any) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise InquiryInputError("request must be a JSON object")
    extra = set(request) - REQUEST_KEYS
    missing = REQUEST_KEYS - set(request)
    if extra:
        raise InquiryInputError(f"request has unknown fields: {sorted(extra)}")
    if missing:
        raise InquiryInputError(f"request is missing fields: {sorted(missing)}")
    if _is_blank(request["definition_key"]):
        raise InquiryInputError("definition_key must be a non-blank string")
    if len(request["definition_key"]) > 128:
        raise InquiryInputError("definition_key must be 128 characters or fewer")
    if _is_blank(request["question"]):
        raise InquiryInputError("question must be a non-blank string")
    inputs = request["inputs"]
    if not isinstance(inputs, list) or len(inputs) < 2:
        raise InquiryInputError("inputs must be a list with at least 2 entries")

    seen_ids: set[str] = set()
    clean_inputs: list[dict[str, Any]] = []
    for index, item in enumerate(inputs):
        if not isinstance(item, dict):
            raise InquiryInputError(f"inputs[{index}] must be an object")
        extra = set(item) - INPUT_KEYS
        if extra:
            raise InquiryInputError(
                f"inputs[{index}] has unknown fields: {sorted(extra)}"
            )
        for key in ("input_id", "source", "content"):
            if _is_blank(item.get(key)):
                raise InquiryInputError(
                    f"inputs[{index}].{key} must be a non-blank string"
                )
        input_id = item["input_id"]
        if input_id in seen_ids:
            raise InquiryInputError(f"duplicate input_id: {input_id!r}")
        seen_ids.add(input_id)

        evidence = item.get("evidence", [])
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise InquiryInputError(f"inputs[{index}].evidence must be a list")
        clean_evidence: list[str] = []
        for entry in evidence:
            if _is_blank(entry):
                raise InquiryInputError(
                    f"inputs[{index}].evidence entries must be non-blank strings"
                )
            clean_evidence.append(entry)
        clean_inputs.append(
            {
                "input_id": input_id,
                "source": item["source"],
                "content": item["content"],
                "evidence": clean_evidence,
            }
        )

    return {
        "definition_key": request["definition_key"],
        "question": request["question"],
        "inputs": clean_inputs,
    }


def _build_messages(request: dict[str, Any]) -> list[dict[str, str]]:
    system = (
        "You are the respondent for BF-E001. Compare the given inputs and "
        "answer the question as strict JSON only. Do not use markdown fences "
        "or any text outside the JSON object.\n"
        "Return exactly these keys:\n"
        '  "definition_key": copy the request definition_key exactly\n'
        '  "status": "resolved" or "unresolved"\n'
        '  "issues": list of issue objects. Each issue has exactly the keys '
        '"issue_id", "kind", "input_ids", "material", "description". '
        '"kind" is one of "contradiction", "missing_evidence", "gap". '
        '"input_ids" lists the input_id values the issue is about. '
        '"material" is true only when the issue blocks a confident answer. '
        '"description" is a short non-blank string.\n'
        '  "next_inquiry": string. Give a concrete next question only when '
        "status is unresolved, a material issue is open, and more evidence "
        "is needed. Otherwise use an empty string.\n"
        "Rules: a contradiction issue must cite at least 2 inputs. A "
        "missing_evidence issue must cite only inputs whose evidence list is "
        "empty. Use status unresolved when any material issue is open "
        "because it cannot be settled from the evidence given."
    )
    user = json.dumps(
        {
            "definition_key": request["definition_key"],
            "question": request["question"],
            "inputs": request["inputs"],
        },
        ensure_ascii=True,
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def query_model(request: dict[str, Any]) -> str:
    """Call the local OpenAI-compatible chat completions endpoint.

    Returns the raw assistant text, unchanged.
    """
    base_url = os.environ.get("BF_E001_MODEL_BASE_URL", DEFAULT_BASE_URL).rstrip(
        "/"
    )
    model = os.environ.get("BF_E001_MODEL", DEFAULT_MODEL)
    api_key = os.environ.get("BF_E001_API_KEY", DEFAULT_API_KEY)
    try:
        timeout = float(os.environ.get("BF_E001_TIMEOUT", str(DEFAULT_TIMEOUT)))
    except ValueError:
        timeout = DEFAULT_TIMEOUT

    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": _build_messages(request),
    }
    endpoint = f"{base_url}/chat/completions"
    http_request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(http_request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ModelCallError(
            f"model endpoint returned HTTP {error.code}: {detail}"
        ) from error
    except urllib.error.URLError as error:
        raise ModelCallError(
            f"could not reach model endpoint {endpoint}: {error.reason}"
        ) from error
    except TimeoutError as error:
        raise ModelCallError(f"model call timed out after {timeout} seconds") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ModelCallError(f"model endpoint returned non-JSON: {error}") from error

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise ModelCallError(
            "model endpoint response has no choices[0].message.content"
        ) from error
    if not isinstance(content, str):
        raise ModelCallError("model endpoint returned non-string content")
    return content


def validate_model_output(
    raw_answer: str, request: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    """Parse and validate the raw model text. Strict: any fault rejects it."""
    errors: list[str] = []
    try:
        parsed = json.loads(raw_answer)
    except (json.JSONDecodeError, TypeError) as error:
        return None, [f"model output is not valid JSON: {error}"]
    if not isinstance(parsed, dict):
        return None, ["model output must be a JSON object"]

    keys = set(parsed)
    missing = MODEL_OUTPUT_KEYS - keys
    extra = keys - MODEL_OUTPUT_KEYS
    if missing:
        errors.append(f"model output is missing keys: {sorted(missing)}")
    if extra:
        errors.append(f"model output has unknown keys: {sorted(extra)}")

    definition_key = parsed.get("definition_key")
    if not isinstance(definition_key, str):
        errors.append("definition_key must be a string")
    elif definition_key != request["definition_key"]:
        errors.append(
            "definition_key mismatch: "
            f"expected {request['definition_key']!r}, got {definition_key!r}"
        )

    status = parsed.get("status")
    if status not in STATUSES:
        errors.append(f"status must be one of {list(STATUSES)}")

    next_inquiry = parsed.get("next_inquiry")
    if not isinstance(next_inquiry, str):
        errors.append("next_inquiry must be a string")

    known_ids = {item["input_id"] for item in request["inputs"]}
    evidence_by_id = {
        item["input_id"]: item["evidence"] for item in request["inputs"]
    }
    issues_raw = parsed.get("issues")
    clean_issues: list[dict[str, Any]] = []
    if not isinstance(issues_raw, list):
        errors.append("issues must be a list")
        issues_raw = []

    seen_issue_ids: set[str] = set()
    for index, issue in enumerate(issues_raw):
        label = f"issues[{index}]"
        if not isinstance(issue, dict):
            errors.append(f"{label} must be an object")
            continue
        issue_keys = set(issue)
        issue_missing = ISSUE_KEYS - issue_keys
        issue_extra = issue_keys - ISSUE_KEYS
        if issue_missing:
            errors.append(f"{label} is missing keys: {sorted(issue_missing)}")
        if issue_extra:
            errors.append(f"{label} has unknown keys: {sorted(issue_extra)}")

        issue_id = issue.get("issue_id")
        if _is_blank(issue_id):
            errors.append(f"{label}.issue_id must be a non-blank string")
        elif issue_id in seen_issue_ids:
            errors.append(f"{label}.issue_id is duplicated: {issue_id!r}")
        else:
            seen_issue_ids.add(issue_id)

        kind = issue.get("kind")
        if kind not in ISSUE_KINDS:
            errors.append(f"{label}.kind must be one of {list(ISSUE_KINDS)}")

        material = issue.get("material")
        if not isinstance(material, bool):
            errors.append(f"{label}.material must be a boolean")

        description = issue.get("description")
        if _is_blank(description):
            errors.append(f"{label}.description must be a non-blank string")

        input_ids = issue.get("input_ids")
        cited: list[str] = []
        if (
            not isinstance(input_ids, list)
            or len(input_ids) == 0
            or any(_is_blank(value) for value in input_ids)
        ):
            errors.append(f"{label}.input_ids must be a non-empty list of strings")
        else:
            if len(set(input_ids)) != len(input_ids):
                errors.append(f"{label}.input_ids must not repeat an input")
            unknown = [value for value in input_ids if value not in known_ids]
            if unknown:
                errors.append(f"{label}.input_ids has unknown ids: {unknown}")
            cited = list(dict.fromkeys(input_ids))

        if kind == "contradiction" and len(cited) < 2:
            errors.append(
                f"{label}: a contradiction issue must cite at least 2 inputs"
            )
        if kind == "missing_evidence":
            with_evidence = [
                value for value in cited if evidence_by_id.get(value)
            ]
            if with_evidence:
                errors.append(
                    f"{label}: missing_evidence issue cites input(s) that "
                    f"have evidence: {with_evidence}"
                )

        clean_issues.append(
            {
                "issue_id": issue_id,
                "kind": kind,
                "input_ids": input_ids,
                "material": material,
                "description": description,
            }
        )

    if errors:
        return None, errors

    return (
        {
            "definition_key": definition_key,
            "status": status,
            "issues": clean_issues,
            "next_inquiry": next_inquiry,
        },
        [],
    )


def _invalid_verdict(
    definition_key: str,
    raw_answer: str,
    errors: list[str],
    elapsed_ms: int,
) -> dict[str, Any]:
    return {
        "definition_key": definition_key,
        "valid": False,
        "status": "invalid",
        "issues": [],
        "recursion": {"decision": False, "next_inquiry": ""},
        "errors": errors,
        "model_raw_answer": raw_answer,
        "elapsed_ms": elapsed_ms,
    }


def run_inquiry(
    request: Any, model_call: Any = None
) -> dict[str, Any]:
    """Run one BF-E001 inquiry and return the engine verdict."""
    started = time.monotonic()
    clean_request = validate_request(request)
    definition_key = clean_request["definition_key"]
    caller = model_call or query_model

    try:
        raw_answer = caller(clean_request)
    except ModelCallError as error:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return _invalid_verdict(
            definition_key, "", [str(error)], elapsed_ms
        )

    elapsed_ms = int((time.monotonic() - started) * 1000)
    parsed, errors = validate_model_output(raw_answer, clean_request)
    if parsed is None:
        return _invalid_verdict(definition_key, raw_answer, errors, elapsed_ms)

    has_material_issue = any(issue["material"] for issue in parsed["issues"])
    next_inquiry = parsed["next_inquiry"].strip()
    # AND rule: recursion needs unresolved state AND a material unresolved
    # issue AND a non-blank next_inquiry.
    decision = (
        parsed["status"] == "unresolved"
        and has_material_issue
        and next_inquiry != ""
    )

    return {
        "definition_key": definition_key,
        "valid": True,
        "status": parsed["status"],
        "issues": parsed["issues"],
        "recursion": {
            "decision": decision,
            "next_inquiry": next_inquiry if decision else "",
        },
        "errors": [],
        "model_raw_answer": raw_answer,
        "elapsed_ms": elapsed_ms,
    }
