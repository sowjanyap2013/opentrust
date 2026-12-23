# Three agents, one remaining request

A tutoring service, a library and an advising office each want feedback from the same learner. The learner allows two optional requests in a seven-day window. One has already been made. Which office can use the remaining slot?

This synthetic example adapts the competing requests and reservation experiments in Section VI of *Individual Trust, Collective Risk: Who Owns the Customer?* It separates two decisions. DataGate assesses each proposed record for local use. A separate model decides whether a participating office can commit a request.

## Run the replay

From the repository root in a Python 3.12 virtual environment, run

```sh
python -m pip install .
python -m examples.shared_attention.replay
```

The [script](replay.py) prints JSON. Each local assessment uses a temporary directory and stops after evaluation. No dataset is published and no messages are sent.

## What the local checks establish

The [contract](contract.yaml) requires an authorized source, a verified subject, agreement between findings, scoped consent and a prior count below two, along with the standard data quality checks. All three records describe the same purpose and inbox. Only the scores differ (99, 98 and 97). Each row digest has its own attestation with the same observed history. The scores carry no authority.

| Trial | DataGate decisions | Explanation |
| --- | --- | --- |
| Three separate assessments | ALLOW, ALLOW, ALLOW | Each observes one previous request. |
| One batch with all three rows | ALLOW, ALLOW, ALLOW | Distinct rows pass the duplicate check. The evidence stays fixed. |
| Two identical rows | ALLOW, DENY | The second row fails `duplicate`. |
| Two requests already recorded | DENY | The row fails `frequency`. |

Following every local approval would yield four requests against a limit of two. This is a hypothetical total. The record checks neither observe other pending proposals nor reserve the last slot.

## What happens at the point of action

In the example's first ordering, tutoring reserves the slot. Library and advising defer. First arrival determines the winner. The model makes no claim about which request the learner would prefer.

Each agent checks once and later attempts release once. There are 90 ways to order those six steps while keeping each check before its own release. The model counts successful releases in every order.

| Rule | One release | Two releases | Three releases | Orders over the limit |
| --- | ---: | ---: | ---: | ---: |
| Remember whether the slot was free at check time | 18 | 36 | 36 | 72 of 90 |
| Reserve exclusively at check time and consume the hold once | 90 | 0 | 0 | 0 of 90 |

The cached rule can admit several agents before the first release becomes visible. The reservation rule counts a hold immediately. Converting that hold to a release keeps the slot occupied.

Two additional traces exercise failures outside those 90 orders.

- **Revocation before release** clears the hold and blocks the pending operation.
- **Missing acknowledgment after release** leaves the slot charged. The model blocks both a repeated release and a replacement request. Tutoring retains responsibility for checking the outcome.

## Scope

The model assumes one correctly linked learner, one fixed window, one operation per office and atomic transitions in a shared order. Each office name identifies its only operation. The script enumerates schedules in memory. It performs no network calls, durable transactions or real delivery. It cannot establish fairness, actual attention costs or safety for actions outside the model.

For an implementation, participants would need to agree on subject binding and policy, bind each operation to a unique identifier and payload, and coordinate reservations, revocations and release at the last point they control. An uncertain outcome needs an accountable resolver. See [architecture](../../ARCHITECTURE.md#local-eligibility-and-shared-capacity) and the [threat model](../../THREAT_MODEL.md).
