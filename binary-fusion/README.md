# Binary Fusion BF-E001 (reconstructed)

Rebuilt files for the BF-E001 inquiry engine and its `binary_fusion_inquiry`
tool. The originals from the earlier chat folder were lost. This folder is a
reconstruction from the recorded behavior, not an exact copy.

## Files

- `binary_fusion_e001.py`: engine. Validates the inquiry, calls a local
  OpenAI-compatible model, validates the model's strict JSON answer, and
  returns a verdict.
- `bf_e001_cli.py`: stdin/stdout wrapper used by the tool handler.
- `live_check.py`: runs one fixed inquiry against Ollama and prints the input,
  the raw model answer, the verdict, and validity.
- `test_binary_fusion_e001.py`: unit tests for the engine and CLI guard rails.

## Guard rails

- Request checks: non-blank `definition_key`, at least two inputs, unique
  `input_id` values, non-blank evidence entries.
- Model output must be strict JSON with exact keys. Garbage, markdown fences,
  missing keys, or extra keys are rejected (`valid: false`, `status: "invalid"`).
- `definition_key` in the model answer must equal the request value.
- Issues are validated strictly: allowed kinds, known input ids, boolean
  `material`, unique ids, non-blank description.
- Evidence checks: `contradiction` must cite 2 or more inputs;
  `missing_evidence` must cite only inputs whose evidence list is empty.
- Recursion decision is true only when all three hold: status is
  `unresolved`, at least one issue is `material`, and `next_inquiry` is
  non-blank after trimming. A `resolved` status never recurses.

## Environment variables

Set these in the shell that runs the engine or the tool:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BF_E001_MODEL_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible base URL |
| `BF_E001_MODEL` | `qwen2.5-coder:7b` | Model name |
| `BF_E001_API_KEY` | `ollama` | Bearer token; Ollama ignores it |
| `BF_E001_TIMEOUT` | `120` | Request timeout in seconds |
| `BF_E001_PYTHON` | `python3` | Python executable used by the tool handler |

## Run the tests

```sh
python3 binary-fusion/test_binary_fusion_e001.py
```

## Run the live check

```sh
python3 binary-fusion/live_check.py --case contradiction
python3 binary-fusion/live_check.py --case missing-evidence
```

The default base URL is `http://127.0.0.1:11434/v1`, and the default model is
`qwen2.5-coder:7b`. Exit code is 0 when the verdict is valid, 1 when the
model answer is invalid, and 2 when the request is rejected.
