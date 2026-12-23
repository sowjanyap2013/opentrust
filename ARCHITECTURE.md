# Architecture

DataGate is a single-process admission and publication layer. An upstream data pipeline proposes records outside the governance boundary. The release operator controls the working directory, reference, registered adapters and validators and contract. Each CLI invocation reads the most recent stage from SQLite. The API exposes a read-only summary.

```text
owner contract + reference       source export + optional sidecars
             |                                  |
             +---------- ingest / version ------+
                               |
                    record lineage + validators
                               |
                     evidence -> assessment
                               |
                   mandatory gates -> policy veto
                               |
                    approved JSONL candidate
                               |
                publication recheck -> version directory
                               |
               verify against SQLite -> compare versions
```

## Python modules

| Responsibility | Where to work | What it owns |
| --- | --- | --- |
| Job setup | `profiles.py`, `configuration.py` | Load a proposed use and inspect its configuration. |
| Source data | `adapters/`, `snapshots.py` | Normalize files, preserve upstream status and bind the data to a version. |
| Owner requirements | `contracts/`, `models.py` | Define fields, allowed uses, required checks and release conditions. |
| Validation | `validators/quality.py`, `reference.py`, `audience.py` | Check record structure, source evidence and customer outreach eligibility. |
| Evidence | `evidence/`, `assessment/` | Record observations and identify conflicts and gaps. |
| Release decisions | `policies/`, `decisions/` | Apply mandatory checks and any additional policy veto. |
| Publication and audit | `releases/`, `provenance/` | Verify approved bytes, record receipts and compare releases. |
| Coordination | `pipeline.py`, `cli/`, `api/` | Run stages through Python or the CLI and expose read-only summaries. |

Profiles describe the job. The contract selects validator IDs and sets thresholds. The host registers trusted Python implementations. A new source format belongs in an adapter, while a new business requirement belongs in a validator or the contract. Both use the existing decision and release path.

## Governance principles

| Principle | Implementation |
| --- | --- |
| Evidence and verification | A digest links each row to the curator’s reference. Validators record conflicting observations, limitations and expiry. Publication and verification check the approved output separately. |
| Efficient validation | DataGate reuses upstream artifacts and stored evidence, detects duplicates with a hash set and runs deterministic checks without an LLM. Each evaluation makes at most one optional OPA request per eligible batch. |
| Downstream risk | Policy checks the intended use, destination and budget. Optional OPA rules can also check classification. Decisions explain exposure, error propagation and evidence gaps. Unresolved conflicts require review. |
| Ownership and integration | Owners define contracts and register trusted validators and adapters. DataGate reads DataFlow sidecars and supports OpenTelemetry and OpenLineage export. |
| Release eligibility | Mandatory checks take precedence. A quality threshold can exclude additional records. A high score cannot override a failed gate. |

## Evidence and decisions

The SDK returns PASS, FAIL, UNKNOWN or ERROR. Missing validators and absent references produce explicit unavailable evidence. Exceptions become ERROR without capturing exception text. The canary scanner is heuristic. A probability is allowed only for calibrated results. The default checks assign none. A completeness fraction is a measurement of populated fields.

The source grant comes from the curator, never from fields in a row. All validators run locally. The evidence deadline is bounded by both validation age and the reference observation deadline. The policy consumer groups one result per validator per positional ID. Explicit failures take precedence over contradictions and review holds, then missing, stale or failed-to-run checks defer. The quality score is the mean of check scores, using measured fractions when available, one for an ordinary pass and zero for a failure. Missing evidence leaves it unset. Required validator failures cannot be compensated.

An optional loopback OPA decision can veto otherwise eligible records. Its request contains only the approved purpose, destination and classification. See the [OPA Data API](https://www.openpolicyagent.org/docs/rest-api). Remote bundle identity is not attested. The recorded policy digest covers local enforcement and the contract. OPA is queried again before a new publication.

For model or transfer integrations, policies.guarded_call takes the row, trusted reference and destination-bound operation. It checks the required built-in validators, purpose and destination before passing canonical bytes to the operation. This single-row guard cannot detect batch duplicates and blocks contracts requiring custom validators. It does not grant dataset release. The host must bind the operation to the stated destination. No external data sink or model client ships here.

## Reference checks

The `ground_truth` validator compares the field named by `truth_field` with the curator’s `expected` value. A mismatch fails validation. The `contradiction` validator checks agreement among `independent_findings` and the expected value. A conflict triggers review unless another check requires denial.

Contracts can opt into additional checks. For example, `consent` checks a grant against the contact point, brand, channel and intended purpose. `eligibility` requires a positive eligibility finding, and `frequency` requires a prior seven-day count below `max_contacts_7d`.

Changing a local reference invalidates the pending approval. Refresh the reference when permissions change and evaluate the revised inputs before publication.

## Local eligibility and shared capacity

An `ALLOW` decision covers a record under the evaluated contract, purpose and destination. Publication verifies the local file. Neither step grants an agent the right to spend a shared allowance. For instance, `frequency` reads a prior count from the reference. Two agents can see the same available slot, and distinct proposals can both pass `duplicate`.

The [shared attention replay](examples/shared_attention/README.md) models a separate coordinator for one subject and window. A reservation immediately occupies the slot. Release checks that the agent still holds it and authority remains valid, then charges the slot once. A missing acknowledgment leaves the charge in place. This simulation is outside the DataGate pipeline. Production enforcement would require participating adapters to order conflicting operations and authority changes together and retain recovery evidence.

## Provenance and release

The dataset ID hashes source, reference and contract bytes, validator versions and implementation digests, policy digest, code/configuration, adapter and sidecar metadata. Even a source formatting change can yield a new version. Each run has a UUID and record IDs r1 through rN. Each evidence entry links the version, record, source and validator. The supporting digest commits to the canonical record digest, reference digest and version. Available DataFlow execution hints are separate from the local adapter version.

SQLite events store input configuration, validated and evaluated runs and manifest receipts. Paths in the private input snapshot must contain no secrets. Dataset payloads stay in files. Publication checks stage order, reloads current inputs, compares exact candidate bytes with the approved rows, rechecks policy and expiry, then stages a directory and renames it. An existing version can only be verified and reused. No replacement is supported. A crash can leave an unpublished staging directory or receipt. Verification requires both the directory and the trusted SQLite audit. It checks historical approval, not ongoing authorization to reuse the dataset. Re-evaluate for new uses.

## Custom validators and source adapters

Save the following in a trusted Python module. Add `odd_only` to `required_validators` in the sample contract. Run the module from the job directory with the same registrations at each stage.

```python
from opentrust_datagate import profiles
from opentrust_datagate.pipeline import Pipeline
from opentrust_datagate.releases import publish
from opentrust_datagate.validators import Context, Validator, verdict

def odd_only(ctx):
    return verdict(ctx.row.get("label") == "odd")

pipeline = Pipeline(validators={"odd_only": Validator("1", odd_only)})
inputs = profiles.load("profile.json")
plan = profiles.plan(pipeline, inputs)
if not plan["ready_to_assess"]:
    raise ValueError("Review the contract and registered checks")
run = pipeline.run(inputs, version=plan["version"])
# After reviewing the decisions, the release operator can call
# publish(pipeline, run_id=run.run_id)
```

Adapters implement `load(path, data, sidecars) -> Batch` and expose a version string. Register them with `Pipeline(adapters={"name": instance})`. Registered adapters and validators must be trusted, deterministic, source-backed and versioned. Never execute generator output. Return bounded status codes, digest metadata and available usage through CostRecord. Unreported calls and tokens remain null. The validation budget covers reported USD charges only. Local deterministic checks incur no billed API costs.

## Telemetry

The [OpenTelemetry Python API](https://opentelemetry.io/docs/languages/python/instrumentation/) uses the host application's providers. The host controls telemetry delivery. DataGate configures no automatic network instrumentation. Spans cover validation, evaluation, release and the whole demo. Histograms measure stage and validator seconds. Counters track evaluated records, four decision totals, denied records as policy violations, validator charges and available LLM calls and tokens. Dimensions are fixed stages, built-in validator IDs or `custom`, and decision state. Automatic exception capture is disabled. No row or prompt enters the instruments.

The local [OpenLineage RunEvent](https://openlineage.io/docs/spec/object-model/) describes a completed release using digest identifiers. The manifest links it to the approval. It is a file export without a server or transport.
