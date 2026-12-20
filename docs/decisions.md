# Architecture decisions and implementation plan

1. Pin an upstream reference, map its boundaries, define the threat model and type the contract.
2. Build deterministic evidence producers and a policy consumer with no generator dependency.
3. Persist private run state, issue digest-bound decisions and publish a verified subset.
4. Exercise all states with synthetic unified customer profiles and measure two baselines against the same oracle.
5. Integrate DataFlow artifacts and opt-in telemetry without a serving dependency.
6. Check the package, test fault paths and report measured results and verification gaps.

## ADR 001 • Consume artifacts after execution

Reviewed [OpenDCAI/DataFlow at 3025ae6a7928ce08203ad93860d07de69e3ed061](https://github.com/OpenDCAI/DataFlow/tree/3025ae6a7928ce08203ad93860d07de69e3ed061) under Apache-2.0. DataGate is independently implemented. No upstream runtime code or sample data is distributed. The standard Apache license text is shared.

- [OperatorABC and serving](https://github.com/OpenDCAI/DataFlow/tree/3025ae6a7928ce08203ad93860d07de69e3ed061/dataflow/core) define run and generate_from_input. PromptedGenerator reads a storage frame and writes generated_content. Text2QA chains selection, generation and evaluation through storage.step().
- [Storage and execution utilities](https://github.com/OpenDCAI/DataFlow/tree/3025ae6a7928ce08203ad93860d07de69e3ed061/dataflow/utils) include FileStorage and buffered LazyFileStorage, read/write and per-step caches. Import only finished, flushed JSONL or Parquet. pipeline_runner dispatches legacy and checkpointed execution. pipeline_checkpoint supports whole files and JSONL/CSV batches. Its v1 manifest.json tracks identity, step, batch and committed file lengths. Length does not establish output identity.
- RecordLedger records outcomes by source line in SQLite, supports failed-only processing and exports report.json, successes or rows with generation_outcome. Preserve available counters and row status. Never infer original line numbers from filtered output.
- Registry decorators, OPERATOR_REGISTRY, PROMPT_REGISTRY and LazyLoader extend DataFlow. Loading arbitrary operators would bring generator code into the policy process. Use a data-only adapter instead, with no checkpoint resume or ledger writes.

## ADR 002 • Bind authorization to content

The local operator controls the contract and independent reference file. Bind attestations to canonical record SHA-256, so editing a row loses its authorization. Use positional IDs within a version to distinguish repeated rows. A release is an approved subset. An explicit contract option can require the whole batch. Retain old evaluations, recheck time and policy on publication, and verify published bytes against the local decision.

## ADR 003 • Local trust and optional dependencies

SQLite and a private working directory suit a single operator. A JSON-compatible YAML contract and a standard library CLI path keep the offline core install small. The standard install adds Typer, full YAML, Arrow and OpenTelemetry. External policy can only restrict local decisions. No implicit network fallback.

## ADR 004 • Keep jobs separate from owner requirements

Use Python for file access, checks, decisions and publication. A profile selects registered source code by adapter ID, supplies paths and describes the proposed use. The owner contract determines which checks apply. Teams register new checks and source formats in trusted Python code. The CLI and Python API share one assessment path.

An optional planning step reads the same snapshot as ingestion. It adds a full input read but lets a scheduler bind assessment to a known version. A separate release step can require the reviewed run ID. Both checks assume a single writer. Neither provides locking or reviewer authentication.
