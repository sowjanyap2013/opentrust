# DataFlow artifact import

Use a private work directory. Flush upstream writes and copy a finished JSONL or Parquet file. Run the following after supplying your own contract and trusted reference. Both sidecars are optional.

```sh
datagate ingest --adapter dataflow --artifact output.jsonl --checkpoint manifest.json --ledger report.json
datagate validate
datagate evaluate
datagate explain r1
datagate release
```

For recurring jobs, run `datagate init` and set the `source` field in [the job profile](../../docs/jobs.md) to the object below. Omit either sidecar key if the file is absent. Run `datagate plan profile.json` to inspect the result.

```json
{
  "adapter": "dataflow",
  "artifact": "output.jsonl",
  "checkpoint": "manifest.json",
  "ledger": "report.json"
}
```

The adapter consumes v1 checkpoint cursors and identities and ledger counts. It strips the default generation_outcome envelope from export_outcomes rows before computing row digests. Use the normalized row for reference keys. It retains source line and status, discarding upstream paths, error messages and stage names. Failed and skipped rows are denied. Pending rows defer unless another gate takes precedence. Without an envelope the status is UNKNOWN. A missing optional sidecar is not a failed mandatory validator. No inferred operator, code version or token usage.

The caller associates sidecars with a snapshot. An upstream checkpoint file length or report does not prove that association. The adapter neither opens paths embedded in metadata nor resumes a run. No pickle, arbitrary Python or generated pipelines are supported. See [review and pin](../../docs/decisions.md).

CI checks out three pinned upstream files under .local/reference, verifies their hashes and exercises a real RecordLedger export in an isolated process with pandas. Other adapter tests work entirely offline.
