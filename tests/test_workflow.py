import os
import tempfile
import unittest
from contextlib import chdir
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import ValidationError

from opentrust_datagate import decisions, fixtures, policies, provenance, releases
from opentrust_datagate.benchmark import benchmark
from opentrust_datagate.contracts import load
from opentrust_datagate.files import canonical, decode, read, safe, sha
from opentrust_datagate.models import Consent, CostRecord, Result, State, ValidationResult
from opentrust_datagate.pipeline import Inputs, Pipeline, candidate_path
from opentrust_datagate.validators import Validator


class Workspace(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        fixtures.generate()
        self.pipeline = Pipeline()

    def judge(self, **kwargs):
        self.pipeline.ingest(Inputs(**kwargs))
        self.pipeline.validate()
        return self.pipeline.evaluate()

    def contract(self, **kwargs):
        base = fixtures.CONTRACT.model_copy(update=kwargs)
        Path("contract.yaml").write_text(base.model_dump_json())

    def test_full_release(self):
        run = self.judge()
        historic = run.model_dump(mode="json")
        for decision in historic["decisions"]:
            decision["legacy_details"] = decision.pop("assessment")
        self.assertEqual(provenance.read_evaluation(canonical(historic)), run)
        expected = [case.expected for case in fixtures.cases(datetime.now(UTC))]
        self.assertEqual([d.state for d in run.decisions], expected)
        self.assertEqual(len(run.evidence), len(expected) * 8)
        self.assertIn("ground_truth", run.decisions[9].reasons)
        self.assertIsNone(run.decisions[10].quality)
        self.assertIn("source", run.decisions[10].assessment.unavailable)
        self.assertIn("contradiction", run.decisions[12].assessment.contradictions)
        self.assertIn("duplicate", run.decisions[-1].reasons)
        self.assertEqual(run, self.pipeline.evaluate())
        manifest = releases.publish(self.pipeline)
        self.assertEqual(manifest, releases.publish(self.pipeline))
        version = manifest.dataset.dataset_version_id
        self.assertEqual(releases.verify(version), manifest)
        data = read(releases.directory(version) + "/data.jsonl")
        self.assertEqual(data, b"\n".join(read("records.jsonl").splitlines()[:6]) + b"\n")
        self.assertNotIn(b"DG-CANARY", data)
        for artifact in [read(".datagate/state.sqlite"), read(releases.directory(version)
                                                               + "/openlineage.json")]:
            self.assertNotIn(b"DG-CANARY", artifact)
            self.assertNotIn(b"sample-001", artifact)
        self.contract(version="v2")
        other = self.judge()
        releases.publish(self.pipeline)
        diff = releases.compare(version, other.dataset.dataset_version_id)
        self.assertTrue(diff["contract_changed"])
        self.assertEqual(diff["added"], [])

    def test_approved_candidate_and_source_swap(self):
        run = self.judge()
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline, "records.jsonl")
        Path(candidate_path(run)).write_bytes(b"{}\n")
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline)
        Path("records.jsonl").write_bytes(b"{}\n")
        with self.assertRaises(ValueError):
            self.pipeline.validate()
        self.assertFalse(safe(".datagate/releases").exists())

    def scoped_sample(self):
        sample = fixtures.cases(datetime.now(UTC))[0]
        scope = dict(contact_id="point", brand="test", channel="email", purpose="analytics")
        ref = sample.attestation.model_copy(update={
            "consent": Consent(**scope, granted=True), "product_eligible": True, "contacts_7d": 1,
        })
        return {**sample.row, **scope}, ref

    def test_optional_release_controls(self):
        row, ref = self.scoped_sample()
        self.contract(max_contacts_7d=2, required_validators=(
            *fixtures.CONTRACT.required_validators, "consent", "eligibility", "frequency",
        ))
        Path("records.jsonl").write_bytes(canonical(row))
        revoked = ref.consent.model_copy(update={"granted": False})
        for update, reason, state in (
            ({}, None, State.ALLOW),
            ({"consent": revoked}, "consent", State.DENY),
            ({"consent": None}, "consent", State.DEFER),
            ({"product_eligible": False}, "eligibility", State.DENY),
            ({"contacts_7d": 2}, "frequency", State.DENY),
        ):
            with self.subTest(reason=reason, state=state):
                attestation = ref.model_copy(update=update)
                _, reference = fixtures.artifacts([fixtures.Case(row, attestation, state, "test")])
                Path("truth.json").write_text(reference.model_dump_json())
                decision = self.judge().decisions[0]
                self.assertEqual(decision.state, state)
                if reason:
                    self.assertIn(reason, decision.reasons)
                if update.get("consent") == revoked:
                    self.assertGreater(decision.quality, fixtures.CONTRACT.min_quality)
                    self.assertEqual(decision.downstream_risk, "exposure")

    def test_withdrawal_after_evaluation_requires_new_approval(self):
        run = self.judge()
        key = sha(read("records.jsonl").splitlines()[0])
        truth = decode(read("truth.json"))
        truth["records"][key]["authorized"] = False
        Path("truth.json").write_bytes(canonical(truth))
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline)
        revised = self.judge()
        self.assertNotEqual(revised.dataset, run.dataset)
        self.assertEqual(revised.decisions[0].state, State.DENY)
        self.assertNotIn(key, releases.publish(self.pipeline).approved_records.values())

    def test_consent_scope_is_enforced_before_transfer(self):
        row, ref = self.scoped_sample()
        contract = fixtures.CONTRACT.model_copy(update={"required_validators": ("consent",)})
        operation = Mock()
        for field in ("channel", "contact_id", "brand", "purpose"):
            grant = ref.consent.model_copy(update={field: "other"})
            changed = ref.model_copy(update={"consent": grant})
            _, reference = fixtures.artifacts([fixtures.Case(row, changed, State.DENY, field)])
            with self.assertRaises(PermissionError):
                policies.guarded_call(contract, "analytics", "local", row, reference, operation)
        operation.assert_not_called()

    def test_manifest_event_and_dataset_tampering(self):
        run = self.judge()
        releases.publish(self.pipeline)
        version = run.dataset.dataset_version_id
        for name in ("data.jsonl", "manifest.json", "openlineage.json"):
            path = Path(releases.directory(version), name)
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                releases.verify(version)
            with self.assertRaises(ValueError):
                releases.publish(self.pipeline)
            path.write_bytes(original)

    def test_stale_at_publish(self):
        run = self.judge()
        with patch("opentrust_datagate.releases.datetime") as clock:
            clock.now.return_value = run.created_at + timedelta(days=2)
            with self.assertRaises(ValueError):
                releases.publish(self.pipeline)

    def test_no_evidence_and_forged_authorization(self):
        row = decode(read("records.jsonl").splitlines()[0])
        row["authorized"] = True
        Path("records.jsonl").write_bytes(canonical(row))
        run = self.judge()
        self.assertEqual(run.decisions[0].state, State.DEFER)
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline)
        self.assertTrue(all(e.probability is None for e in run.evidence))

    def test_error_unknown_and_custom_validator(self):
        def broken(ctx):
            raise RuntimeError("secret message")

        self.contract(required_validators=("extra", "absent"))
        self.pipeline = Pipeline(validators={"extra": Validator("v1", broken)})
        run = self.judge()
        self.assertEqual(run.decisions[0].state, State.DEFER)
        self.assertEqual(run.evidence[6].result, Result.ERROR)
        self.assertNotIn(b"secret message", provenance.latest("evaluated")[1])
        with self.assertRaises(ValueError):
            Pipeline(validators={"source": Validator("v1", broken)})

    def test_no_score_override_or_omitted_baseline(self):
        self.contract(required_validators=("schema",), min_quality=0)
        run = self.judge()
        self.assertGreater(run.decisions[8].quality, 0.8)
        self.assertEqual(run.decisions[8].state, State.DENY)
        self.assertEqual(run.decisions[13].state, State.DENY)
        run = self.judge(destination="unapproved")
        self.assertTrue(all(d.state == State.DENY for d in run.decisions))

    def test_missing_result_and_budget(self):
        run = self.judge()
        now = datetime.now(UTC)
        partial = run.model_copy(update={"evidence": run.evidence[1:]})
        self.assertEqual(decisions.evaluate(partial, fixtures.CONTRACT, now)[0].state, State.DEFER)
        costly = run.model_copy(update={"cost": CostRecord(validation_usd=1)})
        self.assertEqual(decisions.evaluate(costly, fixtures.CONTRACT, now)[0].state, State.DENY)

    def test_whole_batch_and_review_gates(self):
        self.contract(mandatory_conditions=("whole_batch",))
        self.assertNotIn(State.ALLOW, [d.state for d in self.judge().decisions])
        self.contract(mandatory_conditions=("human_review",))
        self.assertEqual(self.judge().decisions[0].state, State.ESCALATE)

    def test_opa_outage_and_malformed_response(self):
        self.contract(policy="opa")
        with patch("opentrust_datagate.policies.HTTPConnection") as connection:
            client = connection.return_value
            client.request.side_effect = OSError()
            self.assertEqual(self.judge().decisions[0].state, State.DEFER)
            client.request.side_effect = None
            response = client.getresponse.return_value
            response.status = 200
            for value, expected in [(1, State.DEFER), (False, State.DENY), (True, State.ALLOW)]:
                response.read.return_value = canonical({"result": value})
                self.assertEqual(self.judge().decisions[0].state, expected)
            self.assertNotIn(b"record_id", client.request.call_args.args[2])

    def test_policy_precedes_operation(self):
        operation = Mock()
        contract = fixtures.CONTRACT.model_copy(update={"policy": "opa"})
        cases = fixtures.cases(datetime.now(UTC))
        _, reference = fixtures.artifacts(cases)
        with patch("opentrust_datagate.policies.opa") as opa:
            for destination, i in [("outside", 0), ("local", 8), ("local", 10),
                                   ("local", 11), ("local", 13)]:
                with self.assertRaises(PermissionError):
                    policies.guarded_call(contract, "analytics", destination, cases[i].row,
                                          reference, operation)
            opa.assert_not_called()
            operation.assert_not_called()
            opa.return_value = State.ALLOW
            policies.guarded_call(contract, "analytics", "local", cases[0].row,
                                  reference, operation)
            operation.assert_called_once_with(canonical(cases[0].row))

    def test_unsafe_files(self):
        for name in ("../data", "a/../b", "/tmp/x", "C:\\file", "NUL", "x:stream", "a\\..\\b"):
            with self.assertRaises(ValueError):
                safe(name)
        with self.assertRaises(ValueError):
            releases.verify("..")
        if os.name != "nt":
            Path("link").symlink_to("records.jsonl")
            with self.assertRaises(ValueError):
                read("link")

    def test_confidence_and_inputs(self):
        with self.assertRaises(ValidationError):
            ValidationResult(result=Result.UNKNOWN, confidence_type="unavailable", probability=0.7)
        with self.assertRaises(ValidationError):
            ValidationResult(result=Result.PASS, confidence_type="heuristic", probability=0.2)
        for data in (b'{"x":1,"x":2}', b'{"x":NaN}'):
            with self.assertRaises(ValueError):
                decode(data)
        with self.assertRaises(ValidationError):
            load(b'{"name":"bad"}')

    def test_benchmark(self):
        results = benchmark(3)
        self.assertEqual(results["datagate"]["accuracy"], 1)
        self.assertEqual(results["datagate"]["reproducibility"], 1)
        self.assertEqual(results["weighted"]["canary_leaks"], 1)
        self.assertGreater(results["schema"]["false_accept"], 0)
