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
from opentrust_datagate.models import CostRecord, Result, State, ValidationResult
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
        self.assertEqual(len(run.evidence), len(expected) * 11)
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
            self.assertNotIn(b"BILL-1001", artifact)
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

    def test_customer_release_controls(self):
        run = self.judge()
        for position, reason, state in (
            (10, "ground_truth", State.DENY), (13, "contradiction", State.ESCALATE),
            (15, "consent", State.DENY), (16, "consent", State.DENY),
            (17, "consent", State.DEFER), (18, "eligibility", State.DENY),
            (19, "frequency", State.DENY),
        ):
            decision = run.decisions[position - 1]
            self.assertEqual(decision.state, state)
            self.assertIn(reason, decision.reasons)
        self.assertGreater(run.decisions[14].quality, fixtures.CONTRACT.min_quality)
        self.assertEqual(run.decisions[14].downstream_risk, "exposure")
        first = decode(read(candidate_path(run)).splitlines()[0])
        self.assertEqual((first["crm_id"], first["billing_id"], first["customer_id"]),
                         ("CRM-1", "BILL-1001", "C001"))

    def test_withdrawal_after_evaluation_requires_new_approval(self):
        run = self.judge()
        key = sha(read("records.jsonl").splitlines()[0])
        truth = decode(read("truth.json"))
        truth["records"][key]["consent"]["granted"] = False
        Path("truth.json").write_bytes(canonical(truth))
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline)
        revised = self.judge()
        self.assertNotEqual(revised.dataset, run.dataset)
        self.assertEqual(revised.decisions[0].state, State.DENY)
        self.assertNotIn(key, releases.publish(self.pipeline).approved_records.values())

    def test_consent_scope_is_enforced_before_transfer(self):
        sample = fixtures.cases(datetime.now(UTC))[0]
        operation = Mock()
        for field, value in (("channel", "sms"), ("contact_id", "CP-2"),
                             ("brand", "business"), ("purpose", "account-service")):
            grant = sample.attestation.consent.model_copy(update={field: value})
            ref = sample.attestation.model_copy(update={"consent": grant})
            _, reference = fixtures.artifacts([fixtures.Case(sample.row, ref, State.DENY, field)])
            with self.assertRaises(PermissionError):
                policies.guarded_call(fixtures.CONTRACT, "product-promotion", "local",
                                      sample.row, reference, operation)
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
            self.assertNotIn(b"contact_id", client.request.call_args.args[2])

    def test_policy_precedes_operation(self):
        operation = Mock()
        contract = fixtures.CONTRACT.model_copy(update={"policy": "opa"})
        cases = fixtures.cases(datetime.now(UTC))
        _, reference = fixtures.artifacts(cases)
        with patch("opentrust_datagate.policies.opa") as opa:
            for destination, i in [("outside", 0), ("local", 8), ("local", 10),
                                   ("local", 11), ("local", 13)]:
                with self.assertRaises(PermissionError):
                    policies.guarded_call(contract, "product-promotion", destination, cases[i].row,
                                          reference, operation)
            opa.assert_not_called()
            operation.assert_not_called()
            opa.return_value = State.ALLOW
            policies.guarded_call(contract, "product-promotion", "local", cases[0].row,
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
