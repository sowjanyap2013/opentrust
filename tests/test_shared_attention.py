import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import opentrust_datagate


class SharedAttention(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = Path(__file__).resolve().parents[1] / "examples/shared_attention/replay.py"
        package = Path(opentrust_datagate.__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            output = subprocess.check_output(
                [sys.executable, str(script)], cwd=tmp,
                env={**os.environ, "PYTHONPATH": str(package)},
            )
        cls.report = json.loads(output)

    def test_local_snapshot_does_not_reserve_capacity(self):
        local = self.report["local"]
        self.assertEqual((local["prior"], local["limit"], local["if_all_acted"]), (1, 2, 4))
        self.assertEqual(local["separate"], ["ALLOW"] * 3)
        self.assertEqual(local["combined"], ["ALLOW"] * 3)
        self.assertEqual(local["duplicate"], ["ALLOW", "DENY"])
        self.assertEqual(local["duplicate_reasons"], ["duplicate"])
        self.assertEqual(local["at_cap"], "DENY")
        self.assertEqual(local["at_cap_reasons"], ["frequency"])

    def test_exclusive_reservation(self):
        self.assertEqual(self.report["first_arrival"],
                         {"tutoring": "RESERVED", "library": "DEFER", "advising": "DEFER"})
        model = self.report["model"]
        self.assertEqual(model["orders"], 90)
        self.assertEqual(model["cached"], {
            "releases_per_order": {"1": 18, "2": 36, "3": 36}, "overruns": 72,
        })
        self.assertEqual(model["reserved"], {"releases_per_order": {"1": 90}, "overruns": 0})

    def test_revocation_and_missing_acknowledgment(self):
        controls = self.report["controls"]
        self.assertFalse(controls["released_after_revocation"])
        self.assertEqual(controls["missing_ack"], {
            "repeated_release": False, "replacement_reserved": False,
            "reconciliation_owner": "tutoring",
        })
