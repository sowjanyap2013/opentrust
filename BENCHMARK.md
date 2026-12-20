# Customer audience release benchmark

Measured with the installed 0.1.0 core wheel on Windows x64, Python 3.12.14 and Pydantic 2.14.1. Run `datagate benchmark --repeats 30` to repeat. [Machine-readable measurement](benchmarks/local.json).

| Metric | Schema only | Weighted | DataGate |
| --- | ---: | ---: | ---: |
| Invalid batches accepted | 12/14 (85.71%) | 12/14 (85.71%) | 0/14 |
| Valid batches rejected | 0/6 | 0/6 | 0/6 |
| Canary records leaked | 1/1 | 1/1 | 0/1 |
| Deferred records | 0% | 0% | 14.29% |
| Abstained including review | 0% | 0% | 19.05% |
| Exact four-state accuracy | 42.86% | 42.86% | 100% |
| Median validation and decision time per suite | 0.149 ms | 0.357 ms | 5.862 ms |
| Records per second | 140,798 | 58,840 | 3,582 |
| Billed external USD per approval | 0 | 0 | 0 |
| Repeated decisions identical to first run | 29/29 | 29/29 | 29/29 |

## Interpretation

The six valid batches each contain one clean customer profile. Thirteen invalid batches contain a single defect each. The fourteenth contains a clean record followed by an exact copy. This gives 21 evaluated rows per suite, one more than the combined demo. A batch counts as accepted when every row is allowed. The duplicate pair may still yield one approved row under the default subset release policy. A valid batch is rejected if any row is withheld.

The oracle is the explicit expected state attached to each [fixture case](examples/customer_unification/README.md). Only rows and separate curator attestations enter the checks. Missing source authorization, missing consent and stale evidence require DEFER. Conflicting customer identities require ESCALATE. The other ten defects require DENY. Exact accuracy counts a denial in place of a deferral as incorrect. Leakage counts a canary marked ALLOW. No dataset is externally transmitted.

- Schema checks required top-level field types.
- Weighted uses 50% schema, 25% completeness, 15% uniqueness and 10% canary safety. Scores at or above 0.80 pass. These illustrative weights let a privacy or duplicate failure pass and explain the identical acceptance counts.
- DataGate uses eleven validators plus local policy gates. Only this method consults independent identity, consent, product eligibility and contact history evidence. The comparison measures the added checks and their cost together.

A monotonic high-resolution clock times the in-memory decision path over all batches, including evidence construction for DataGate. Preparation, installation, file parsing, persistence, publication and external services are excluded. Throughput divides 21 by median elapsed seconds. All paths are deterministic and have zero external charges. CPU, memory, electricity and engineering costs are excluded. Reproducibility refers to decisions only, excluding timestamps and generated run IDs.

This tiny, deliberately adversarial synthetic suite shares its reference definitions with the fixture generator. Repeating it measures stability, without adding independent examples. It cannot establish population error rates, privacy coverage, compliance or production throughput.
