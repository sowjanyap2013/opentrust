"""Typer commands with the same callable surface for minimal offline installs."""
import argparse
import inspect
import json
import sys
from collections import Counter
from collections.abc import Callable
from typing import Any

from .. import fixtures, profiles, provenance, releases
from ..benchmark import benchmark as measure
from ..files import create, safe
from ..models import ExecutionRun
from ..observability import span
from ..pipeline import Inputs, Pipeline, candidate_path


def output(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def init() -> None:
    """Create a sample contract and job profile without replacing existing files."""
    fixtures.initialize()
    if not safe("profile.json").exists():
        profile = profiles.Profile(
            source=profiles.Source(adapter="local", artifact="records.jsonl"),
            contract="contract.yaml", reference="truth.json",
            purpose="product-promotion", destination="local",
        )
        create("profile.json", profile.model_dump_json(indent=2, exclude_defaults=True).encode()
               + b"\n")
    output({"contract": "contract.yaml", "profile": "profile.json"})


def plan(profile: str) -> None:
    """Inspect a job profile and its inputs without writing audit or release files."""
    report = profiles.plan(Pipeline(), profiles.load(profile))
    output(report)
    if not report["ready_to_assess"]:
        raise SystemExit(1)


def run(profile: str, version: str | None = None) -> None:
    """Ingest, validate and evaluate a profile, optionally matching a planned version."""
    output(summary(Pipeline().run(profiles.load(profile), version=version)))


def ingest(artifact: str = "records.jsonl", contract: str = "contract.yaml",
           truth: str = "truth.json", purpose: str = "product-promotion", destination: str = "local",
           adapter: str = "local", checkpoint: str = "", ledger: str = "") -> None:
    """Bind the supplied artifact, reference, contract and adapter to a version."""
    inputs = Inputs(artifact=artifact, contract=contract, truth=truth, purpose=purpose,
                    destination=destination, adapter=adapter, checkpoint=checkpoint, ledger=ledger)
    output(Pipeline().ingest(inputs).model_dump(mode="json"))


def validate() -> None:
    """Run the validators on the current snapshot."""
    run = Pipeline().validate()
    output({"run": run.run_id, "evidence": len(run.evidence)})


def summary(run: ExecutionRun) -> dict[str, Any]:
    return {"run": run.run_id, "version": run.dataset.dataset_version_id,
            "decisions": Counter(d.state.value for d in run.decisions),
            "candidate": candidate_path(run) if any(d.state == "ALLOW" for d in run.decisions)
            else None}


def evaluate() -> None:
    """Decide eligibility independently from generation."""
    output(summary(Pipeline().evaluate()))


def explain(record: str) -> None:
    """Show the last evaluation of a positional record ID such as r1."""
    run = provenance.read_evaluation(provenance.latest("evaluated")[1])
    decision = next(d for d in run.decisions if d.record_id == record)
    output({"decision": decision.model_dump(mode="json"),
            "evidence": [e.model_dump(mode="json") for e in run.evidence if e.record_id == record]})


def release(artifact: str = "", run: str | None = None) -> None:
    """Publish approved bytes, optionally requiring a specific evaluation run."""
    output(releases.publish(Pipeline(), artifact, run_id=run).model_dump(mode="json"))


def verify(version: str) -> None:
    """Check the output, lineage event, manifest and original local approval."""
    manifest = releases.verify(version)
    output({"verified": version, "digest": manifest.output_digest})


def compare(left: str, right: str) -> None:
    """Compare two verified releases."""
    output(releases.compare(left, right))


def benchmark(repeats: int = 10) -> None:
    """Measure the three decision methods against synthetic labels."""
    output(measure(repeats))


def demo() -> None:
    """Unify synthetic customer records and verify an approved local audience."""
    with span("demo"):
        fixtures.generate()
        pipeline = Pipeline()
        run = pipeline.run(Inputs())
        manifest = releases.publish(pipeline, run_id=run.run_id)
        version = run.dataset.dataset_version_id
        releases.verify(version)
        output({**summary(run), "verified": manifest.output_digest,
                "release": releases.directory(version)})


COMMANDS = (init, plan, run, ingest, validate, evaluate, explain, release, verify, compare,
            benchmark, demo)


def offline_cli() -> None:
    parser = argparse.ArgumentParser(prog="datagate")
    commands = parser.add_subparsers(required=True)
    for command in COMMANDS:
        child = commands.add_parser(command.__name__, help=command.__doc__)
        child.set_defaults(function=command)
        for key, param in inspect.signature(command).parameters.items():
            if param.default is inspect.Parameter.empty:
                child.add_argument(key)
            else:
                kind = str if param.default is None else param.annotation
                child.add_argument("--" + key, type=kind, default=param.default)
    kwargs = vars(parser.parse_args())
    function: Callable[..., None] = kwargs.pop("function")
    function(**kwargs)


def main() -> None:
    try:
        try:
            import typer
        except ModuleNotFoundError as error:
            if error.name != "typer":
                raise
            offline_cli()
            return
        app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)
        for command in COMMANDS:
            app.command()(command)
        app()
    except Exception as exc:
        hint = "check inputs, stage order and file integrity"
        if isinstance(exc, ImportError):
            hint = "install the standard extra"
        if isinstance(exc, FileExistsError):
            hint = "use a fresh directory or reuse an existing release"
        print(f"DataGate stopped ({type(exc).__name__}), {hint}", file=sys.stderr)
        raise SystemExit(1) from None
