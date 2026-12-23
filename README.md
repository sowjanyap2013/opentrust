# OpenTrust DataGate

DataGate governs the release of enterprise datasets for analytics and AI. It compares each record with owner-supplied evidence, explains exclusions and publishes a verified subset. It runs locally on Python 3.12 under [Apache 2.0](LICENSE).

## Try it

From the repository root with an activated Python 3.12 virtual environment, install the standard features, then work in a fresh private directory.

```sh
python -m pip install ".[standard]"
mkdir lab
cd lab
datagate demo
datagate explain r10
datagate explain r11
datagate explain r13
datagate benchmark --repeats 20
```

The demo checks 15 synthetic records labeled odd or even. It approves 6, denies 6, defers 2 and escalates 1. The explanations show an incorrect label on r10, missing source authorization evidence for r11 and conflicting reference findings for r13.

Look in `.datagate/releases/<version>/` for `data.jsonl`, `manifest.json` and `openlineage.json`. Pass the printed 64-character version to `datagate verify VERSION`. Rerun `datagate release` to check idempotence. Each new demo needs a fresh directory to protect existing input files.

After installation, the demo runs offline with generated data. The core install (`python -m pip install .`) requires only Pydantic and uses argparse when Typer is absent. It supports JSONL and the JSON subset of YAML. Standard adds Typer, PyYAML, Parquet and the OpenTelemetry API. Docker users can run `docker build -t datagate .` and `docker run --rm datagate` for an ephemeral demo.

## Use case — three agents, one remaining request

A learner has already received one of two optional requests allowed this week. Tutoring, library and advising agents each propose a feedback request. All three records pass DataGate against the same history. Acting on all three would bring the total to four.

Run the [shared attention example](examples/shared_attention/README.md) from the repository root after installation.

```sh
python -m examples.shared_attention.replay
```

The example runs DataGate locally, then compares two ways to allocate the remaining slot. Across 90 possible orderings, cached checks exceed the limit in 72. A simulated exclusive reservation permits exactly one request in every ordering. DataGate itself approves records for local file release. It sends no requests and holds no shared capacity.

## Set up a recurring job

A [job profile](docs/jobs.md) tells DataGate which files to read and what use to assess. The data owner sets the rules in a separate contract. The proposed destination is a policy label. All output stays local.

In a fresh private directory, run `datagate init` to create `profile.json` and `contract.yaml`. Existing files are preserved. Edit both files and supply the source and reference files. To practice with synthetic data, run `datagate init` in the demo directory above and reuse the files from the demo.

```sh
datagate plan profile.json
datagate run profile.json
datagate explain r1
datagate release
```

- **Plan** loads the files and lists the owner, row count, policy, mandatory conditions and effective checks. It writes no audit entries. A missing validator or disallowed use produces a nonzero exit. A successful plan says the job is configured. Record decisions and any OPA checks happen during assessment.
- **Run** ingests, validates and evaluates. Review the decision counts and any candidate before publication. Running a job alone never publishes a release.
- **Release** rechecks the current approval and publishes eligible rows. Repeating a release for the same version verifies and reuses the immutable result.

For scheduled jobs, use [the deployment guide](docs/jobs.md) to bind each step to the intended version and run. The [Python API](ARCHITECTURE.md#custom-validators-and-source-adapters) supports team-specific checks and data formats.

## Run individual stages

Use a private work directory for one active pipeline. Supply relative paths inside it, with no symlinks. Copy raw inputs into the directory before running these commands.

1. Run `datagate init` to create a sample contract and profile. These individual commands only use the contract. Edit it for your use case. Fields specify required top-level names and types. Additional fields are allowed.
2. Have a trusted curator supply [truth.json](docs/jobs.md#reference-format). It maps canonical record digests to independent source authorization, findings and observation times.
3. Run the following stages. The purpose and destination name the proposed use. DataGate only writes local files.

```sh
datagate ingest --artifact records.jsonl --contract contract.yaml --truth truth.json --purpose analytics --destination local
datagate validate
datagate evaluate
datagate explain r1
datagate release
```

A successful evaluation command means the assessment completed. Check the individual decisions. An empty approval fails publication. To test externally staged bytes, use `datagate release --artifact candidate.jsonl`. To compare two releases retained in the same working directory, run `datagate compare LEFT_VERSION RIGHT_VERSION`. Ingest again after changing inputs. Past releases remain verifiable from the local audit store.

| State | Effect |
| --- | --- |
| ALLOW | Eligible for the approved subset |
| DENY | Excluded due to a violation |
| DEFER | Excluded pending sufficient fresh evidence |
| ESCALATE | Excluded pending resolution of a conflict or review |

DataGate enforces source authorization, freshness, schema, completeness, duplicate and fixture-canary checks even if omitted from the validator list. The sample contract also compares `label` with the expected value and checks for conflicting findings. Set `mandatory_conditions: [whole_batch]` to block the entire batch on any non-ALLOW. A `human_review` hold cannot be bypassed with a score. The MVP has no interactive override.

## Integrate

- [DataFlow adapter](examples/dataflow/README.md) imports final output files and optional checkpoint and ledger metadata. No DataFlow installation is required.
- For an additional OPA veto, serve [the sample policy](policies/datagate.rego) locally on port 8181 using OPA v1 and set `policy: opa` in the trusted contract. Any missing, malformed or unavailable decision blocks release. Local checks always apply.
- Install the api extra and run `uvicorn opentrust_datagate.api:app --host 127.0.0.1` in the same directory. GET /evaluation returns counts and identifiers. This local example has no authentication.
- See [architecture and SDK](ARCHITECTURE.md), [design decisions](docs/decisions.md), [threat model](THREAT_MODEL.md), [benchmark](BENCHMARK.md), [contributing](CONTRIBUTING.md) and [roadmap](ROADMAP.md).

This MVP assumes a trusted operator, clock, reference file and local filesystem. Its synthetic canary check is not a general privacy scanner. SHA-256 detects differences against a trusted reference. It cannot establish source truth, compliance or resistance to privileged tampering.
