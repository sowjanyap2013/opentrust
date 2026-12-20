# Run a recurring dataset review

Use a private directory for each job and allow one writer at a time. A scheduler can run the assessment while a separate operator reviews the decisions and publishes the approved data. Enforce access to those steps outside DataGate. The CLI has no user accounts or approval service.

## Prepare the files

Run `datagate init` once. It preserves existing files. Keep these responsibilities separate even if one person performs several of them.

| File | Maintainer | Contents |
| --- | --- | --- |
| [profile.json](../examples/customer_unification/profile.json) | Job operator | Source adapter and file, contract and reference paths, purpose and destination |
| [contract.yaml](../examples/customer_unification/contract.yaml) | Data owner | Allowed uses, required checks, evidence lifetime and release conditions |
| [truth.json](../examples/customer_unification/README.md) | Trusted curator | Independent facts tied to each proposed record |
| records.jsonl | Upstream data team | Final source records, one object per line |

All paths are relative to the working directory, including paths inside a profile stored in a subdirectory. Keep credentials out of these files. The core install reads JSON. The standard install also reads YAML profiles and contracts, and Parquet data.

The `local` adapter takes a finished file. For [DataFlow](../examples/dataflow/README.md), use `dataflow` and optionally supply checkpoint and ledger paths. A platform that can produce a local extract can use the same workflow. Live service connections and scheduled execution are outside this package.

## Assess a snapshot

The following PowerShell example stops on a configuration error and passes the inspected dataset version into the assessment.

```powershell
$plan = datagate plan profile.json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$plan.ready_to_assess) {
    throw "Check the source files, permitted use and registered validators."
}
$job = datagate run profile.json --version $plan.version | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$job.run) {
    throw "Assessment failed. Check for changed inputs and repeat the plan."
}
$job | Format-List
```

Planning reads the full snapshot. It does not execute validators, check individual permissions or reserve a version. The version covers the effective inputs, including the contract, reference, artifact, code and proposed use. Reformatting the profile alone keeps the same version. Changing the contract or reference bytes requires a new plan.

## Review and publish

Inspect the decision counts. Use `datagate explain r1` to examine one record in the latest evaluation. A null candidate means no rows qualified. Retain the reviewed run ID and dataset version for the publication step. These commands use the same PowerShell session.

```powershell
if (!$job.candidate) { throw "No approved rows." }
datagate release --run $job.run
if ($LASTEXITCODE -ne 0) { throw "Release stopped. Check the evaluation and input files." }
datagate verify $job.version
if ($LASTEXITCODE -ne 0) { throw "Release verification failed." }
```

The run ID must match the latest evaluation. Publication uses the recorded inputs, so editing a profile does not redirect a pending release. Assess any revised job again. Reusing an existing version returns its original verified receipt. Keep the private SQLite audit store alongside the release directory.

## Upgrade from 0.1.0

The individual CLI stages and Python registrations remain available. Finish pending assessments before upgrading or ingest again with the new code. Code changes affect dataset versions. Previously published versions can still be verified. Custom validators now use the telemetry label `custom`.
