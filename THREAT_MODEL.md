# Trust boundary

Run in a private, single-writer directory on a trusted local filesystem. The data owner controls the contract, reference attestations, intended purpose and approved destinations. The release operator controls the installation, clock, SQLite store and release directory. The release operator also controls job profiles, which select the contract and reference paths. The generator supplies untrusted records only. Keep these roles separate outside the synthetic demo. Local filesystem access is the authorization boundary. There is no multi-user identity or approval service.

| Threat | Control | Residual risk |
| --- | --- | --- |
| Forged source, prompt injection or claimed success | Bind trusted attestations to exact row content. Never evaluate input code or import Python modules named in data. | A malicious owner can lie. Registered validators and adapters are trusted code. |
| Missing, expired, conflicting or failed checks | Require positive evidence. Defer or escalate, with explicit denials taking precedence. | Clock and evaluator integrity are assumed. Review requires new evidence. |
| Revoked authorization | Recheck reference bytes at publication and require fresh evidence. | An offline snapshot cannot detect later revocations. Refresh the source and enforce permissions at the point of use. |
| Several agents spend the same remaining allowance | The [shared attention example](examples/shared_attention/README.md) demonstrates an exclusive reservation in a separate model. | DataGate has no shared reservation service. Each participating adapter must coordinate before acting. A missing acknowledgment cannot establish that a slot is free. |
| Swapped inputs or candidate | Digest the configuration, source and approval. Recheck at publication and compare exact bytes. | Local hashes cannot prove origin, truth, compliance or resistance to privileged tampering. |
| Path traversal and overwrite | Constrain file access under the working directory, reject links and unsafe components, derive release names from hashes. | Concurrent hostile filesystem mutation, hard links and privileged writers are outside scope. |
| Audit disclosure | Use fixed reason codes, digests, synthetic IDs and bounded metric dimensions. Keep candidate, input and release files private. | Local data is plaintext. Digests may be linkable. Apply OS permissions, retention and encryption separately. |
| Parser or resource abuse | Parse data only. Limit file sizes and reject ambiguous JSON. | No hardened sandbox for native Arrow, decompression, YAML or deep nesting. Isolate hostile files and restrict resources externally. |
| Network exposure | Offline default. Optional OPA receives bounded facts on loopback only after local admission. | Trust the local OPA process. The read-only HTTP example needs authentication and deployment controls before exposure. |

The detector recognizes fixture markers only. It can miss personal information and secrets. Production readiness and regulatory compliance have not been independently verified. Never give the generator write access to governance state.
