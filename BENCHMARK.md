# Dataset release benchmark

Measured from the source tree on Windows with Python 3.12.14 and Pydantic 2.14.1. Run `datagate benchmark --repeats 30` to repeat. [Machine-readable measurement](benchmarks/local.json).

| Metric | Schema only | Weighted | DataGate |
| --- | ---: | ---: | ---: |
| Invalid batches accepted | 7/9 (77.78%) | 7/9 (77.78%) | 0/9 |
| Valid batches rejected | 0/6 | 0/6 | 0/6 |
| Canary records leaked | 1/1 | 1/1 | 0/1 |
| Deferred records | 0% | 0% | 12.50% |
| Abstained including review | 0% | 0% | 18.75% |
| Exact four-state accuracy | 56.25% | 56.25% | 100% |
| Median validation and decision time per suite | 0.107 ms | 0.271 ms | 3.978 ms |
| Records per second | 149,953 | 59,051 | 4,023 |
| Billed external USD per approval | 0 | 0 | 0 |
| Repeated decisions identical to first run | 29/29 | 29/29 | 29/29 |

## Interpretation

The six valid batches each contain one clean record. Eight invalid batches contain a single defect each. The ninth contains a clean record followed by an exact copy. This gives 16 evaluated rows per suite, one more than the combined demo. A batch counts as accepted when every row is allowed. The duplicate pair may still yield one approved row under the default subset release policy. A valid batch is rejected if any row is withheld.

The oracle is the explicit expected state attached to each [fixture case](src/opentrust_datagate/fixtures.py). Only rows and separate curator attestations enter the checks. Missing source authorization and stale evidence require DEFER. Conflicting findings require ESCALATE. The other six defects require DENY. Exact accuracy counts a denial in place of a deferral as incorrect. Leakage counts a canary marked ALLOW. No dataset is externally transmitted.

- Schema checks required top-level field types.
- Weighted uses 50% schema, 25% completeness, 15% uniqueness and 10% canary safety. Scores at or above 0.80 pass. These illustrative weights let a privacy or duplicate failure pass and explain the identical acceptance counts.
- DataGate uses eight validators plus local policy gates. Only this method checks source authorization, freshness, expected labels and independent findings. The comparison measures the added checks and their cost together.

A monotonic high-resolution clock times the in-memory decision path over all batches, including evidence construction for DataGate. Preparation, installation, file parsing, persistence, publication and external services are excluded. Throughput divides 16 by median elapsed seconds. All paths are deterministic and have zero external charges. CPU, memory, electricity and engineering costs are excluded. Reproducibility refers to decisions only, excluding timestamps and generated run IDs.

This tiny, deliberately adversarial synthetic suite shares its reference definitions with the fixture generator. Repeating it measures stability, without adding independent examples. It cannot establish population error rates, privacy coverage, compliance or production throughput.

## Competing requests for attention

Run `python -m examples.shared_attention.replay` from the checkout after installation for a [separate experiment](examples/shared_attention/README.md). Three distinct proposals pass local checks against one remaining slot. In a simulation of 90 check and release orders, cached checks overrun the allowance in 72 orders and exclusive reservations in zero. These counts describe modeled schedules. They contribute no rows or timings to the benchmark above.

Section VI of *Individual Trust, Collective Risk: Who Owns the Customer?* reports an earlier DataGate benchmark with 20 batches and 21 row decisions. The current generic suite has 15 batches and 16 row decisions. The attention replay uses its own contract and preserves the separate, combined, duplicate and at-limit trials.
