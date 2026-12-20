import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

import opentrust_datagate


class Cli(unittest.TestCase):
    def test_stages_in_separate_processes(self):
        package = Path(opentrust_datagate.__file__).resolve().parents[1]

        def invoke(*args):
            result = subprocess.run(
                [sys.executable, "-m", "opentrust_datagate", *args],
                capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(package)},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            profile = invoke("init")["profile"]
            example = Path(__file__).resolve().parents[1] / "examples/customer_unification"
            self.assertEqual(json.loads(Path(profile).read_bytes()),
                             json.loads((example / "profile.json").read_bytes()))
            first = invoke("demo")
            self.assertEqual(first["decisions"]["ALLOW"], 6)
            self.assertEqual(invoke("explain", "r11")["decision"]["state"], "DEFER")
            self.assertEqual(invoke("verify", first["version"])["digest"], first["verified"])
            second = invoke("ingest", "--artifact", "records.jsonl", "--adapter", "dataflow")
            self.assertEqual(invoke("validate")["evidence"], 220)
            approved = invoke("evaluate")
            self.assertEqual(approved["version"], second["dataset_version_id"])
            release = invoke("release", "--artifact", approved["candidate"])
            self.assertEqual(release["output_digest"], first["verified"])
            delta = invoke("compare", first["version"], approved["version"])
            self.assertEqual(delta["removed"], [])
            plan = invoke("plan", profile)
            self.assertTrue(plan["ready_to_assess"])
            self.assertEqual(plan["version"], first["version"])
            job = invoke("run", profile, "--version", plan["version"])
            self.assertEqual(job["decisions"], first["decisions"])
            self.assertEqual(invoke("release", "--run", job["run"])["output_digest"],
                             first["verified"])
            self.assertEqual(invoke("benchmark", "--repeats", "2")["repeats"], 2)
