# Contributing

Use Python 3.12 in a virtual environment. Install with `python -m pip install -e ".[standard,api,dev]" pandas`. Run `pytest -q`, `ruff check src tests`, `mypy src` and `datagate benchmark`. For a core-only install run `python -m unittest discover -s tests`. The pinned upstream test skips without a reference checkout. CI provisions it separately.

Keep tests deterministic and use synthetic inputs only. Cover both acceptance and failure paths. For validator changes document limitations, version changes and impact on past releases. Record architectural tradeoffs in docs/decisions.md. Keep private files, credentials, raw telemetry, customer content and generated datasets out of source control. Contributions are under Apache-2.0. Retain third-party licenses and identify any adapted work.

Report security concerns privately to the repository maintainer with a minimal synthetic reproducer. Do not post live secrets or private evidence in issues.
