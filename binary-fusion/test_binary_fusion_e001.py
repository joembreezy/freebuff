#!/usr/bin/env python3
"""Tests for the reconstructed BF-E001 engine and CLI.

Run: python3 binary-fusion/test_binary_fusion_e001.py
"""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bf_e001_cli as cli  # noqa: E402
import binary_fusion_e001 as engine  # noqa: E402


def make_request(**overrides):
    request = {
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
                "evidence": ["release-runbook.md: build triggered by tag v*"],
            },
        ],
    }
    request.update(overrides)
    return request


def make_answer(**overrides):
    answer = {
        "definition_key": "release-build-trigger",
        "status": "unresolved",
        "issues": [
            {
                "issue_id": "issue-1",
                "kind": "contradiction",
                "input_ids": ["ci-config", "release-notes"],
                "material": True,
                "description": "The two sources disagree about the trigger.",
            }
        ],
        "next_inquiry": "Ask the release team which trigger is current.",
    }
    answer.update(overrides)
    return answer


def fake_model(answer):
    raw = answer if isinstance(answer, str) else json.dumps(answer)

    def call(_request):
        return raw

    return call


class EngineTests(unittest.TestCase):
    def test_valid_unresolved_recurses(self):
        verdict = engine.run_inquiry(make_request(), fake_model(make_answer()))
        self.assertTrue(verdict["valid"])
        self.assertEqual(verdict["status"], "unresolved")
        self.assertEqual(len(verdict["issues"]), 1)
        self.assertTrue(verdict["recursion"]["decision"])
        self.assertTrue(verdict["recursion"]["next_inquiry"])
        self.assertEqual(verdict["errors"], [])
        self.assertEqual(verdict["definition_key"], "release-build-trigger")
        self.assertIn("definition_key", verdict["model_raw_answer"])
        self.assertGreaterEqual(verdict["elapsed_ms"], 0)

    def test_valid_resolved_does_not_recurse(self):
        answer = make_answer(status="resolved", issues=[], next_inquiry="")
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertEqual(verdict["status"], "resolved")
        self.assertFalse(verdict["recursion"]["decision"])
        self.assertEqual(verdict["recursion"]["next_inquiry"], "")

    def test_malformed_output_rejected(self):
        for raw in (
            "not json",
            "",
            "```json\n" + json.dumps(make_answer()) + "\n```",
            "[]",
            '"resolved"',
        ):
            verdict = engine.run_inquiry(make_request(), fake_model(raw))
            self.assertFalse(verdict["valid"], raw)
            self.assertEqual(verdict["status"], "invalid")
            self.assertFalse(verdict["recursion"]["decision"])
            self.assertEqual(verdict["recursion"]["next_inquiry"], "")
            self.assertTrue(verdict["errors"])

    def test_missing_output_keys_rejected(self):
        answer = make_answer()
        del answer["next_inquiry"]
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("missing keys" in e for e in verdict["errors"]))

    def test_extra_output_key_rejected(self):
        answer = make_answer(extra_field="nope")
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("unknown keys" in e for e in verdict["errors"]))

    def test_definition_key_guard(self):
        answer = make_answer(definition_key="other-key")
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("definition_key mismatch" in e for e in verdict["errors"]))

    def test_blank_definition_key_rejected_at_request(self):
        with self.assertRaises(engine.InquiryInputError):
            engine.validate_request(make_request(definition_key="  "))

    def test_duplicate_input_id_rejected_at_request(self):
        request = make_request()
        request["inputs"][1]["input_id"] = "ci-config"
        with self.assertRaises(engine.InquiryInputError) as caught:
            engine.validate_request(request)
        self.assertIn("duplicate input_id", str(caught.exception))

    def test_fewer_than_two_inputs_rejected(self):
        request = make_request()
        request["inputs"] = request["inputs"][:1]
        with self.assertRaises(engine.InquiryInputError):
            engine.validate_request(request)

    def test_recursion_needs_non_blank_next_inquiry(self):
        answer = make_answer(next_inquiry="   ")
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertEqual(verdict["status"], "unresolved")
        self.assertFalse(verdict["recursion"]["decision"])
        self.assertEqual(verdict["recursion"]["next_inquiry"], "")

    def test_recursion_needs_material_issue(self):
        answer = make_answer()
        answer["issues"][0]["material"] = False
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertFalse(verdict["recursion"]["decision"])

    def test_recursion_needs_unresolved_state(self):
        # Resolved state with a material issue and a next inquiry must not
        # recurse: the unresolved-state requirement blocks it.
        answer = make_answer(status="resolved")
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertEqual(verdict["status"], "resolved")
        self.assertFalse(verdict["recursion"]["decision"])
        self.assertEqual(verdict["recursion"]["next_inquiry"], "")

    def test_unresolved_without_issues_does_not_recurse(self):
        answer = make_answer(issues=[])
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertEqual(verdict["status"], "unresolved")
        self.assertFalse(verdict["recursion"]["decision"])

    def test_missing_evidence_issue_with_evidence_is_rejected(self):
        answer = make_answer()
        answer["issues"][0]["kind"] = "missing_evidence"
        answer["issues"][0]["input_ids"] = ["ci-config"]
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("have evidence" in e for e in verdict["errors"]))

    def test_missing_evidence_issue_without_evidence_is_accepted(self):
        request = make_request()
        request["inputs"][1]["evidence"] = []
        answer = make_answer(definition_key="release-build-trigger")
        answer["issues"][0]["kind"] = "missing_evidence"
        answer["issues"][0]["input_ids"] = ["release-notes"]
        verdict = engine.run_inquiry(request, fake_model(answer))
        self.assertTrue(verdict["valid"])
        self.assertTrue(verdict["recursion"]["decision"])

    def test_contradiction_needs_two_inputs(self):
        answer = make_answer()
        answer["issues"][0]["input_ids"] = ["ci-config"]
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("at least 2 inputs" in e for e in verdict["errors"]))

    def test_issue_strict_validation(self):
        bad_kinds = ("guess", "", None)
        for kind in bad_kinds:
            answer = make_answer()
            answer["issues"][0]["kind"] = kind
            verdict = engine.run_inquiry(make_request(), fake_model(answer))
            self.assertFalse(verdict["valid"], kind)

        answer = make_answer()
        answer["issues"][0]["unknown"] = True
        self.assertFalse(
            engine.run_inquiry(make_request(), fake_model(answer))["valid"]
        )

        answer = make_answer()
        answer["issues"][0]["input_ids"] = ["no-such-input"]
        verdict = engine.run_inquiry(make_request(), fake_model(answer))
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("unknown ids" in e for e in verdict["errors"]))

        answer = make_answer()
        answer["issues"][0]["material"] = "yes"
        self.assertFalse(
            engine.run_inquiry(make_request(), fake_model(answer))["valid"]
        )

        answer = make_answer()
        answer["issues"][0]["issue_id"] = " "
        self.assertFalse(
            engine.run_inquiry(make_request(), fake_model(answer))["valid"]
        )

    def test_model_call_failure_is_invalid_not_crash(self):
        def failing(_request):
            raise engine.ModelCallError("connection refused")

        verdict = engine.run_inquiry(make_request(), failing)
        self.assertFalse(verdict["valid"])
        self.assertEqual(verdict["status"], "invalid")
        self.assertFalse(verdict["recursion"]["decision"])
        self.assertIn("connection refused", verdict["errors"][0])


class CliTests(unittest.TestCase):
    def test_cli_success_prints_json(self):
        with mock.patch.object(
            engine, "query_model", fake_model(make_answer())
        ):
            stdout = io.StringIO()
            with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(make_request()))):
                with mock.patch.object(sys, "stdout", stdout):
                    code = cli.main()
        self.assertEqual(code, 0)
        output = json.loads(stdout.getvalue())
        self.assertTrue(output["ok"])
        self.assertTrue(output["verdict"]["recursion"]["decision"])

    def test_cli_bad_request_reports_error(self):
        stdout = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("{not json")):
            with mock.patch.object(sys, "stdout", stdout):
                code = cli.main()
        self.assertEqual(code, 0)
        output = json.loads(stdout.getvalue())
        self.assertFalse(output["ok"])
        self.assertIn("not valid JSON", output["error"])

    def test_cli_duplicate_input_id_reports_error(self):
        request = make_request()
        request["inputs"][1]["input_id"] = "ci-config"
        stdout = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(request))):
            with mock.patch.object(sys, "stdout", stdout):
                code = cli.main()
        self.assertEqual(code, 0)
        output = json.loads(stdout.getvalue())
        self.assertFalse(output["ok"])
        self.assertIn("duplicate input_id", output["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
