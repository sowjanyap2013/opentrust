# Customer data unification and audience release

A retail data team is preparing a savings promotion. Its CRM identifies contact points, billing links accounts to customers, and the customer master supplies an independent mapping. The team needs to decide which proposed rows may enter the audience export.

Run `datagate demo` in an empty private directory. The [fixture generator](../../src/opentrust_datagate/fixtures.py) joins fictional CRM and billing data on account keys. It writes a candidate dataset to `records.jsonl`, an owner reference to `truth.json` and the [contract](contract.yaml) to `contract.yaml`. The release contains only approved rows. No addresses, phone numbers, customer data platforms or delivery APIs are needed.

## Inspect a decision

Run `datagate explain r16`. The proposed row has a recommendation score of 99 and a valid identity match. Its grant covers account service only. The consent validator denies promotional use. In contrast, r17 has no consent observation, so it waits for evidence. Neither is exported.

| Record | Evidence or defect | Outcome |
| --- | --- | --- |
| r1 to r6 | Matching identity, current permission and eligibility, one prior contact | ALLOW |
| r7 and r8 | Invalid score type or missing billing ID | DENY |
| r9 | Sensitive-information test marker | DENY |
| r10 | Proposed customer ID differs from the master | DENY |
| r11 and r12 | Missing source authorization or expired snapshot | DEFER |
| r13 | Master and billing evidence identify different customers | ESCALATE |
| r14 | Source use explicitly prohibited | DENY |
| r15 and r16 | Withdrawn consent or service-only scope | DENY |
| r17 | Missing consent observation | DEFER |
| r18 and r19 | Product exclusion or two prior contacts in seven days | DENY |
| r20 | Exact duplicate of the first row | DENY |

## Reference format

The demo joins CRM-1 and BILL-1001 to propose customer C001. This is the corresponding reference entry for r1 with an illustrative timestamp. The expected ID comes from the master index and the independent finding comes from billing. The permission covers a specific retail email contact point for a promotional purpose.

```json
{
  "records": {
    "b657396e39824a563f5db703cd91498b4865add9f74f11996deb36646c078b11": {
      "source": "customer-master",
      "version": "v1",
      "authorized": true,
      "observed_at": "2026-01-01T00:00:00Z",
      "expected": "C001",
      "independent_findings": ["C001"],
      "consent": {
        "contact_id": "CP-1",
        "brand": "retail",
        "channel": "email",
        "purpose": "product-promotion",
        "granted": true
      },
      "product_eligible": true,
      "contacts_7d": 1
    }
  }
}
```

The key is the lowercase SHA-256 digest of the full candidate row serialized as UTF-8 JSON with sorted keys, compact separators, finite values and unescaped Unicode. Use `sha(canonical(row))` from opentrust_datagate.files. Even a change to one contact point requires a new attestation. The approved source must be on the contract allowlist. The sample freshness window is 24 hours.

## Handle a preference change

A customer can withdraw permission after selection. For a local exercise, set the first record's `consent.granted` to false in the synthetic reference and rerun `datagate ingest`, `datagate validate`, `datagate evaluate` and `datagate release`. The revised version excludes r1 and its duplicate. Use `datagate compare OLD_VERSION NEW_VERSION` to inspect the removed digest. Attempting to release a changed snapshot without a new evaluation fails.

The fixture models a single proposed contact per unique customer plus one exact duplicate. The contact count is a snapshot. Distinct concurrent recommendations can exceed the cap if a delivery system fails to coordinate them. For external use, refresh identity and permission evidence, minimize export fields and enforce the current rules at delivery time. The demo does not send messages or implement live synchronization.
