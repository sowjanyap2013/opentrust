# OpenTrust DataGate

DataGate governs the release of enterprise datasets for analytics, customer engagement and AI. It compares each record with owner-supplied evidence, explains exclusions and publishes a verified subset. It runs locally on Python 3.12 under [Apache 2.0](LICENSE).

## From unified data to an approved audience

A CRM account and a billing account match the same customer. Can the marketing team include that customer in a savings promotion? A correct identity match answers only the first question. The team also needs a current permission for that purpose, brand, channel and contact point, plus evidence that the customer qualifies for the product and is within the contact limit.

| Enterprise use case | What DataGate checks |
| --- | --- |
| Customer master reconciliation | Compare the proposed customer ID with the master index and independent billing evidence. Route conflicting links to a steward. |
| Consent and preference management | Exclude withdrawn permissions and service-only grants from promotional audiences. Hold missing permission evidence for refresh. |
| Audience selection | Apply product eligibility and a rolling seven-day contact limit, even for highly ranked recommendations. |
| Governed data sharing | Restrict purpose and destination, reject stale snapshots, and verify each exported file against the approval. |

The [customer unification walkthrough](examples/customer_unification/README.md) uses fictional identifiers. The demo creates a local audience file. It never sends a message.

## Try it

From the repository root with an activated Python 3.12 virtual environment, install the standard features, then work in a fresh private directory.

```sh
python -m pip install ".[standard]"
mkdir lab
cd lab
datagate demo
datagate explain r13
datagate explain r16
datagate explain r17
datagate benchmark --repeats 20
```

The demo evaluates 20 synthetic audience rows. It approves 6, denies 10, defers 3 and escalates 1. The three explanations above show a disputed identity, a service-only permission and missing consent evidence.

Look in `.datagate/releases/<version>/` for `data.jsonl`, `manifest.json` and `openlineage.json`. Pass the printed 64-character version to `datagate verify VERSION`. Rerun `datagate release` to check idempotence. Each new demo needs a fresh directory to protect existing input files.

No network, provider credentials, customer data, model calls or external services are needed after installation. The core install (`python -m pip install .`) requires only Pydantic and uses argparse when Typer is absent. It supports JSONL and the JSON subset of YAML. Standard adds Typer, PyYAML, Parquet and the OpenTelemetry API. Docker users can run `docker build -t datagate .` and `docker run --rm datagate` for an ephemeral demo.

## Set up a recurring job

A [job profile](examples/customer_unification/profile.json) tells DataGate which files to read and what use to assess. The data owner sets the rules in a separate [contract](examples/customer_unification/contract.yaml). The proposed destination is a policy label. All output stays local.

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

1. Run `datagate init` to create a sample contract and profile. These individual commands only use the contract. Edit it for your use case. Fields specify required top-level names and types. Additional fields are allowed. See the [example](examples/customer_unification/contract.yaml).
2. Have a trusted curator supply `truth.json`. It maps canonical record digests to independent source authorization, identity findings, permissions, eligibility, contact history and observation times. See [reference format](examples/customer_unification/README.md). Never use a generator's own permission claim.
3. Run the following stages. The purpose and destination name the proposed use. DataGate only writes local files.

```sh
datagate ingest --artifact records.jsonl --contract contract.yaml --truth truth.json --purpose product-promotion --destination local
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

An allowlist, source grant, fresh evidence, schema, completeness, duplicate and fixture-canary checks are enforced even if omitted from the validator list. The default contract also requires master identity, independent findings, scoped consent, product eligibility and contact frequency checks. Set `mandatory_conditions: [whole_batch]` to block the entire batch on any non-ALLOW. A `human_review` hold cannot be bypassed with a score. The MVP has no interactive override.

## Integrate

- [DataFlow adapter](examples/dataflow/README.md) imports final output files and optional checkpoint and ledger metadata. No DataFlow installation is required.
- For an additional OPA veto, serve [the sample policy](policies/datagate.rego) locally on port 8181 using OPA v1 and set `policy: opa` in the trusted contract. Any missing, malformed or unavailable decision blocks release. Local checks always apply.
- Install the api extra and run `uvicorn opentrust_datagate.api:app --host 127.0.0.1` in the same directory. GET /evaluation returns counts and identifiers. This local example has no authentication.
- See [architecture and SDK](ARCHITECTURE.md), [design decisions](docs/decisions.md), [threat model](THREAT_MODEL.md), [benchmark](BENCHMARK.md), [contributing](CONTRIBUTING.md) and [roadmap](ROADMAP.md).

This MVP assumes a trusted operator, clock, reference file and local filesystem. Its synthetic canary check is not a general privacy scanner. SHA-256 detects differences against a trusted reference. It cannot establish source truth, compliance or resistance to privileged tampering.
