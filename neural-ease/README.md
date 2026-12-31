# NeuralEase (reconstructed stub)

NeuralEase is disabled by default. The earlier `README.md` and `adapter.py`
were lost with the earlier chat folder; this is a reconstruction from the
recorded fact that NeuralEase is an off-by-default interface.

- `NEURAL_EASE_ENABLED=1` turns the flag on. Any other value keeps it off.
- `adapter.status()` returns the enabled flag and reason.
- `adapter.complete(prompt)` raises `NeuralEaseDisabled` while disabled. When
  enabled it raises `NotImplementedError`, because no backend behavior was
  defined for this fork.

No code in the fork calls this adapter.
