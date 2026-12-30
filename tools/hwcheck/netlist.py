"""Reading KiCad netlists (the s-expression ``.net`` format SKiDL also writes)."""

from __future__ import annotations

import dataclasses


class NetlistError(ValueError):
    """The text is not a KiCad netlist."""


@dataclasses.dataclass(frozen=True)
class Component:
    ref: str
    value: str
    footprint: str
    fields: dict[str, str]


@dataclasses.dataclass(frozen=True)
class Net:
    name: str
    nodes: tuple[tuple[str, str], ...]  # (component reference, pin)


@dataclasses.dataclass(frozen=True)
class Netlist:
    components: tuple[Component, ...]
    nets: tuple[Net, ...]

    def connected_nets(self) -> list[Net]:
        """Nets that join at least two pins."""
        return [net for net in self.nets if len(net.nodes) >= 2]


def parse_sexpr(text: str):
    """Parse one s-expression into nested lists of strings."""
    tokens: list[str | tuple[str]] = []
    index, size = 0, len(text)
    while index < size:
        char = text[index]
        if char.isspace():
            index += 1
        elif char in "()":
            tokens.append(char)
            index += 1
        elif char == '"':
            index += 1
            chunk = []
            while index < size and text[index] != '"':
                if text[index] == "\\" and index + 1 < size:
                    index += 1
                chunk.append(text[index])
                index += 1
            if index >= size:
                raise NetlistError("unterminated string")
            index += 1
            tokens.append(("".join(chunk),))  # a tuple marks a quoted string
        else:
            start = index
            while index < size and not text[index].isspace() and text[index] not in '()"':
                index += 1
            tokens.append(text[start:index])

    stack: list[list] = [[]]
    for token in tokens:
        if token == "(":
            stack.append([])
        elif token == ")":
            if len(stack) == 1:
                raise NetlistError("unbalanced ')'")
            done = stack.pop()
            stack[-1].append(done)
        elif isinstance(token, tuple):
            stack[-1].append(token[0])
        else:
            stack[-1].append(token)
    if len(stack) != 1:
        raise NetlistError("unbalanced '('")
    if len(stack[0]) != 1 or not isinstance(stack[0][0], list):
        raise NetlistError("expected exactly one top-level expression")
    return stack[0][0]


def _children(node: list, name: str) -> list[list]:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]


def _value(node: list, name: str) -> str:
    """The text of the first ``(name text)`` child, or an empty string."""
    for child in _children(node, name):
        if len(child) > 1 and isinstance(child[1], str):
            return child[1]
    return ""


def parse(text: str) -> Netlist:
    tree = parse_sexpr(text)
    if not tree or tree[0] != "export":
        raise NetlistError("not a KiCad netlist: the top-level expression is not 'export'")
    components = []
    for section in _children(tree, "components"):
        for comp in _children(section, "comp"):
            fields: dict[str, str] = {}
            for group in _children(comp, "fields"):
                for field in _children(group, "field"):
                    name = _value(field, "name")
                    text_value = next((c for c in field[1:] if isinstance(c, str)), "")
                    if name:
                        fields[name] = text_value
            for prop in _children(comp, "property"):
                name = _value(prop, "name")
                if name:
                    fields[name] = _value(prop, "value")
            components.append(
                Component(
                    ref=_value(comp, "ref"),
                    value=_value(comp, "value"),
                    footprint=_value(comp, "footprint"),
                    fields=fields,
                )
            )
    nets = []
    for section in _children(tree, "nets"):
        for net in _children(section, "net"):
            nodes = tuple(
                (_value(node, "ref"), _value(node, "pin")) for node in _children(net, "node")
            )
            nets.append(Net(name=_value(net, "name"), nodes=nodes))
    return Netlist(components=tuple(components), nets=tuple(nets))
