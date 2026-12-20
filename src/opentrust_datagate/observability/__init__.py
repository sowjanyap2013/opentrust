"""Use host-provided telemetry only. Never attach run inputs or exception messages."""
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from functools import lru_cache
from importlib import import_module
from time import perf_counter
from typing import Any

from ..models import ExecutionRun, State

metrics: Any
trace: Any
try:
    metrics = import_module("opentelemetry.metrics")
    trace = import_module("opentelemetry.trace")
except ImportError:
    metrics = trace = None


@lru_cache
def instrument(name: str) -> Any:
    meter = metrics.get_meter("opentrust_datagate")
    if name.endswith(".seconds"):
        return meter.create_histogram("datagate." + name, unit="s")
    return meter.create_counter("datagate." + name)


def observe(name: str, value: float, **labels: str) -> None:
    if metrics is not None:
        metric = instrument(name)
        if name.endswith(".seconds"):
            metric.record(value, labels)
        else:
            metric.add(value, labels)


@contextmanager
def span(stage: str) -> Iterator[None]:
    start = perf_counter()
    context = (trace.get_tracer("opentrust_datagate").start_as_current_span(
        "datagate." + stage, record_exception=False, set_status_on_exception=False
    ) if trace is not None else nullcontext())
    with context:
        try:
            yield
        finally:
            observe("pipeline.seconds", perf_counter() - start, stage=stage)


def report(run: ExecutionRun) -> None:
    observe("evaluated", len(run.decisions))
    for state in State:
        total = sum(d.state == state for d in run.decisions)
        observe("decisions", total, state=state.value)
        if state == State.DENY:
            observe("violations", total)
    observe("validation.usd", run.cost.validation_usd)
    for key, n in (("calls", run.cost.llm_calls), ("tokens", run.cost.tokens)):
        if n is not None:
            observe("llm." + key, n)
