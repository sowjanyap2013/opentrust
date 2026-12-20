import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from opentrust_datagate import fixtures, profiles, releases
from opentrust_datagate.files import canonical, decode
from opentrust_datagate.pipeline import Inputs, Pipeline
from opentrust_datagate.validators import BASELINE, Validator, verdict

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/customer_unification/profile.json"


class Profiles(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        fixtures.generate()
        self.profile = Path("profile.json")
        self.profile.write_bytes(EXAMPLE.read_bytes())
        self.inputs = profiles.load("profile.json")
        self.pipeline = Pipeline()

    def test_plan_does_not_validate_or_write(self):
        self.assertEqual(self.inputs, Inputs())
        contract = fixtures.CONTRACT.model_copy(update={
            "policy": "opa", "required_validators": ("missing",),
        })
        Path("contract.yaml").write_text(contract.model_dump_json())
        with patch("opentrust_datagate.policies.opa") as opa:
            report = profiles.plan(self.pipeline, self.inputs)
            opa.assert_not_called()
        self.assertEqual(report["validators"], (*BASELINE, "missing"))
        self.assertEqual(report["missing_validators"], ["missing"])
        self.assertFalse(report["ready_to_assess"])
        self.assertNotIn(b"BILL-1001", canonical(report))
        self.assertFalse(Path(".datagate").exists())

    def test_profile_cannot_override_contract_or_load_code(self):
        raw = self.profile.read_bytes()
        for invalid in ({"policy": "local"}, {"required_validators": []},
                        {"reference": ""}, {"source": {"module": "arbitrary"}}):
            self.profile.write_bytes(canonical({**decode(raw), **invalid}))
            with self.assertRaises(ValueError):
                profiles.load("profile.json")
        self.profile.write_bytes(b'{"purpose":"other",' + raw[1:])
        with self.assertRaises(ValueError):
            profiles.load("profile.json")
        with self.assertRaises(ValueError):
            profiles.plan(self.pipeline, Inputs(artifact="../outside"))
        report = profiles.plan(self.pipeline, Inputs(destination="unknown"))
        self.assertFalse(report["use_in_contract"])
        self.assertFalse(report["ready_to_assess"])

    def test_assess_then_publish_selected_run(self):
        version = profiles.plan(self.pipeline, self.inputs)["version"]
        first = self.pipeline.run(self.inputs, version=version)
        second = self.pipeline.run(self.inputs, version=version)
        with self.assertRaises(ValueError):
            releases.publish(self.pipeline, run_id=first.run_id)
        self.assertFalse(Path(".datagate/releases").exists())
        manifest = releases.publish(self.pipeline, run_id=second.run_id)
        self.assertEqual(manifest, releases.verify(version))
        self.assertEqual(len(manifest.approved_records), 6)

    def test_snapshot_change_stops_before_ingest(self):
        version = profiles.plan(self.pipeline, self.inputs)["version"]
        with Path("truth.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "differs from plan"):
            self.pipeline.run(self.inputs, version=version)
        self.assertFalse(Path(".datagate").exists())

    def test_registered_check_and_dataflow_source(self):
        def email_only(ctx):
            return verdict(ctx.row.get("channel") == "email")

        contract = fixtures.CONTRACT.model_copy(update={
            "required_validators": (*fixtures.CONTRACT.required_validators, "email_only"),
        })
        Path("contract.yaml").write_text(contract.model_dump_json())
        raw = decode(self.profile.read_bytes())
        raw["source"]["adapter"] = "dataflow"
        self.profile.write_bytes(canonical(raw))
        inputs = profiles.load("profile.json")
        pipeline = Pipeline(validators={"email_only": Validator("1", email_only)})
        plan = profiles.plan(pipeline, inputs)
        self.assertTrue(plan["ready_to_assess"])
        run = pipeline.run(inputs, version=plan["version"])
        self.assertEqual(run.operator, "dataflow")
        self.assertIn("email_only", run.dataset.validator_digests)
        self.assertEqual(len(run.evidence), 20 * 12)
