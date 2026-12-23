import importlib.util
import tempfile
import unittest
from contextlib import chdir
from io import BytesIO

from opentrust_datagate import fixtures
from opentrust_datagate.adapters import rows
from opentrust_datagate.contracts import load
from opentrust_datagate.pipeline import Inputs, Pipeline


class Extras(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("yaml"), "requires PyYAML")
    def test_yaml(self):
        import yaml

        raw = yaml.safe_dump(fixtures.CONTRACT.model_dump(mode="json")).encode()
        self.assertEqual(load(raw), fixtures.CONTRACT)
        with self.assertRaises(ValueError):
            load(raw + b"name: second\n")

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "requires Arrow")
    def test_parquet(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        data = BytesIO()
        pq.write_table(pa.table({"value": [3, 4]}), data)
        self.assertEqual(rows("test.parquet", data.getvalue()), [{"value": 3}, {"value": 4}])

    @unittest.skipUnless(importlib.util.find_spec("fastapi"), "requires FastAPI")
    def test_read_only_api(self):
        from fastapi.testclient import TestClient

        from opentrust_datagate.api import app

        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), TestClient(app) as client:
            self.assertEqual(client.get("/evaluation").status_code, 404)
            fixtures.generate()
            pipeline = Pipeline()
            pipeline.ingest(Inputs())
            pipeline.validate()
            pipeline.evaluate()
            result = client.get("/evaluation").json()
            self.assertEqual(result["decisions"]["ALLOW"], 6)
            self.assertNotIn("candidate", result)

    @unittest.skipUnless(importlib.util.find_spec("opentelemetry")
                         and importlib.util.find_spec("opentelemetry.sdk"), "requires OTel SDK")
    def test_safe_telemetry(self):
        from unittest.mock import patch

        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import InMemoryMetricReader
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

        from opentrust_datagate import observability as obs

        reader = InMemoryMetricReader()
        provider = MeterProvider(metric_readers=[reader])
        traces = TracerProvider()
        exporter = InMemorySpanExporter()
        traces.add_span_processor(SimpleSpanProcessor(exporter))
        obs.instrument.cache_clear()
        self.addCleanup(obs.instrument.cache_clear)
        with (patch.object(obs, "metrics", provider), patch.object(obs, "trace", traces),
              tempfile.TemporaryDirectory() as tmp, chdir(tmp)):
            fixtures.generate()
            pipeline = Pipeline()
            pipeline.ingest(Inputs())
            pipeline.validate()
            run = pipeline.evaluate()
            data = reader.get_metrics_data().to_json()
            spans = [s.to_json() for s in exporter.get_finished_spans()]
            self.assertIn("datagate.evaluated", data)
            self.assertEqual(len(spans), 2)
            for secret in ("DG-CANARY-", "internal_note", run.run_id, "sample-001"):
                self.assertNotIn(secret, data + str(spans))
