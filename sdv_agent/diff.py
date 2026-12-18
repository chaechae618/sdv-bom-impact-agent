"""Compare two ARXML models signal by signal.

Signals are matched on (component, direction, data element), so renaming a
port or an interface shows up as a rename of the same signal rather than as
one signal removed and another added.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .arxml import ArxmlModel, Signal

KINDS = (
    "PORT_RENAMED",
    "INTERFACE_RENAMED",
    "TYPE_CHANGED",
    "BIT_WIDTH_CHANGED",
    "ENCODING_CHANGED",
    "RANGE_CHANGED",
    "SIGNAL_ADDED",
    "SIGNAL_REMOVED",
)


@dataclass(frozen=True)
class Change:
    kind: str
    signal: str
    before: str | None
    after: str | None

    def to_dict(self) -> dict:
        return asdict(self)


def _signal_changes(old: Signal, new: Signal) -> list[Change]:
    label = new.label()
    pairs = [
        ("PORT_RENAMED", old.port, new.port),
        ("INTERFACE_RENAMED", old.interface, new.interface),
        ("TYPE_CHANGED", old.type_name, new.type_name),
        ("BIT_WIDTH_CHANGED", old.bits, new.bits),
        ("ENCODING_CHANGED", old.encoding, new.encoding),
        ("RANGE_CHANGED", old.limits.text(), new.limits.text()),
    ]
    return [
        Change(kind, label, None if a is None else str(a), None if b is None else str(b))
        for kind, a, b in pairs
        if a != b
    ]


def diff_models(base: ArxmlModel, head: ArxmlModel) -> list[Change]:
    old = {s.key: s for s in base.signals()}
    new = {s.key: s for s in head.signals()}
    changes: list[Change] = []
    for key in sorted(old.keys() & new.keys()):
        changes.extend(_signal_changes(old[key], new[key]))
    for key in sorted(new.keys() - old.keys()):
        s = new[key]
        changes.append(Change("SIGNAL_ADDED", s.label(), None, f"{s.type_name} ({s.bits} bit)"))
    for key in sorted(old.keys() - new.keys()):
        s = old[key]
        changes.append(Change("SIGNAL_REMOVED", s.label(), f"{s.type_name} ({s.bits} bit)", None))
    return changes
