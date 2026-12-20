"""Local admission and optional loopback-only OPA veto."""
from collections.abc import Callable
from datetime import UTC, datetime
from http.client import HTTPConnection
from typing import Any, TypeVar

from ..files import canonical, decode, sha
from ..models import DatasetContract, Reference, Result, State
from ..validators import BUILTINS, Context, required

T = TypeVar("T")


def boundary(contract: DatasetContract, purpose: str, destination: str) -> bool:
    return purpose in contract.purposes and destination in contract.destinations


def opa(contract: DatasetContract, purpose: str, destination: str) -> State:
    connection = HTTPConnection("127.0.0.1", 8181, timeout=2)
    try:
        facts = {"purpose": purpose, "destination": destination,
                 "classification": contract.classification}
        connection.request("POST", "/v1/data/datagate/allow", canonical({"input": facts}),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            return State.DEFER
        body = response.read(4097)
        if len(body) > 4096:
            return State.DEFER
        result = decode(body).get("result")
        if type(result) is not bool:
            return State.DEFER
        return State.ALLOW if result else State.DENY
    except Exception:
        return State.DEFER
    finally:
        connection.close()


def authorize(contract: DatasetContract, purpose: str, destination: str,
              source_authorized: bool | None) -> State:
    if not boundary(contract, purpose, destination) or source_authorized is False:
        return State.DENY
    if source_authorized is not True:
        return State.DEFER
    if contract.policy == "opa":
        return opa(contract, purpose, destination)
    return State.ALLOW if contract.policy == "local" else State.DEFER


def guarded_call(contract: DatasetContract, purpose: str, destination: str,
                 row: dict[str, Any], reference: Reference, operation: Callable[[bytes], T]) -> T:
    """Pass only checked bytes to a trusted, destination-bound transport."""
    payload = canonical(row)
    ref = reference.records.get(sha(payload))
    context = Context(contract, row, ref, False, datetime.now(UTC), purpose)
    for key in required(contract):
        validator = BUILTINS.get(key)
        if validator is None or validator.check(context).result != Result.PASS:
            raise PermissionError("input blocked")
    if authorize(contract, purpose, destination, True) != State.ALLOW:
        raise PermissionError("transfer blocked")
    return operation(payload)
