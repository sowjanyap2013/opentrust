import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

from opentrust_datagate.adapters.dataflow import UPSTREAM, DataFlow
from opentrust_datagate.files import canonical, read, sha

PIN = "3025ae6a7928ce08203ad93860d07de69e3ed061"
REFERENCE = Path(__file__).resolve().parents[1] / ".local" / "reference"


class Integration(unittest.TestCase):
    def test_checkpoint_and_unknowns(self):
        self.assertEqual(UPSTREAM, PIN)
        adapter = DataFlow()
        empty = adapter.load("x.jsonl", b"{}", {})
        self.assertEqual(empty.metadata["ledger"], "UNKNOWN")
        cp = {"identity": "a" * 64, "version": 1, "step": 1, "batch": 0,
              "files": {"/untrusted/upstream.jsonl": 2}}
        batch = adapter.load("x.jsonl", b"{}", {"checkpoint": canonical(cp)})
        self.assertEqual(batch.metadata["step"], 1)
        self.assertNotIn("untrusted", str(batch.metadata))
        cp["step"] = 3
        with self.assertRaises(ValueError):
            adapter.load("x.jsonl", b"{}", {"checkpoint": canonical(cp)})

    @unittest.skipUnless(REFERENCE.exists(), "optional pinned DataFlow source not present")
    def test_real_ledger_export(self):
        # Verify upstream files before running them in a separate Python process.
        hashes = {
            "jsonl_reader.py": "2dcbc47c607bf67a9e1acf7fbf2b4f582b54197679b5376331cfaa984fb4fe71",
            "pipeline_checkpoint.py": "79904024d9349683a2a6bf1ffc060e1f810a9e0ba48565f59732485117d41bd0",
            "record_ledger.py": "02f5c2729085f6293dbeace69cf900a9442688cc58b24c585e11420bd36177fa",
        }
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            for name, digest in hashes.items():
                src = REFERENCE / "dataflow" / "utils" / name
                data = src.read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(sha(data), digest)
                dst = Path("dataflow/utils", name)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
            Path("source.jsonl").write_bytes(b'{"a":1}\n{"a":2}\n')
            subprocess.run([sys.executable, "-c", """
from dataflow.utils.record_ledger import RecordLedger
with RecordLedger("ledger", "source.jsonl", {}) as ledger:
    ledger.record(1, "success", result={"generated_content": "sample"})
    ledger.record(2, "failed", code="synthetic")
    ledger.publish()
    ledger.export_outcomes("output.jsonl")
"""], check=True, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
            batch = DataFlow().load("output.jsonl", read("output.jsonl"),
                                    {"ledger": read("ledger/report.json")})
            self.assertEqual(batch.outcomes, {0: (1, "success"), 1: (2, "failed")})
            self.assertEqual(batch.metadata["failed"], 1)
            self.assertNotIn("generation_outcome", batch.rows[0])
            self.assertEqual(batch.rows[0]["generated_content"], "sample")
