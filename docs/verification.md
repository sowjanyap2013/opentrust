# Local verification record

## 0.2.0 job profiles

Built the core wheel offline and installed it in the project virtual environment on Windows with Python 3.12.14. All packaged Python files matched the source and pip reported no broken requirements.

- 24 tests passed against the installed package, including all twelve CLI commands. Five optional tests skipped because PyYAML, PyArrow, FastAPI, the OpenTelemetry SDK and the pinned DataFlow checkout were unavailable.
- The PowerShell workflow in [the job guide](jobs.md) assessed 20 synthetic profiles. It allowed 6, denied 10, deferred 3 and escalated 1. Assessment created no release directory. Publication by run ID and verification succeeded.
- Verified three historical 0.1.0 releases against their saved local audit stores. The new code assigns a new version to newly ingested data.
- Tests covered changed reference bytes, stale run IDs, missing validators, unapproved destinations, duplicate keys, custom checks and the DataFlow file adapter. The local CLI used argparse. Standard dependencies and remote CI were not exercised in this run.

## 0.1.0 customer audience

The core wheel was built using setuptools and installed into an isolated Python 3.12.14 virtual environment with offline wheels repacked from the available Pydantic installation. The repository source path was removed from PYTHONPATH for the installed demo. pip check passed. Releasing again returned the same approved output digest.

- 20 tests passed under unittest discovery. The CLI test exercised all ten commands in separate processes. Customer release tests covered identity conflicts, permission scope, revocation after evaluation, eligibility and contact limits. The pinned DataFlow integration exercised actual RecordLedger.report and export_outcomes output with pandas. Checkpoint coverage used a synthetic v1 manifest matching the reviewed schema.
- Four optional tests were skipped because the sandbox lacked PyYAML, PyArrow, FastAPI and the OpenTelemetry SDK. OPA responses and outages were simulated. The installed demonstration used the argparse fallback.
- PyPI access was blocked. Pytest, Ruff and mypy were unavailable locally. Docker was unavailable. CI defines the standard dependency tests, lint, type checks and CLI smoke test. No remote workflow, Docker build, live OPA service, OpenLineage server or security audit was verified.
- See [the measured benchmark](../BENCHMARK.md) for the local timing and decision comparison.

The local filesystem is the integrity anchor. Retain the private SQLite database with the release files. A version directory alone is insufficient for the current verify command.
