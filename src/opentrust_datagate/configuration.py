"""Load a strict JSON or YAML configuration, rejecting duplicate YAML keys and aliases."""
from typing import Any

from .files import canonical, decode


def parse(data: bytes) -> bytes:
    if len(data) > 65536:
        raise ValueError("oversized configuration")
    if data.lstrip().startswith(b"{"):
        raw = decode(data)
    else:
        import yaml
        from yaml.tokens import AliasToken

        class Loader(yaml.SafeLoader):
            def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
                result = super().construct_mapping(node, deep=deep)
                if len(result) != len(node.value):
                    raise ValueError("duplicate YAML key")
                return result

        if any(isinstance(token, AliasToken) for token in yaml.scan(data)):
            raise ValueError("aliases disabled")
        raw = yaml.load(data, Loader=Loader)
    return canonical(raw)
