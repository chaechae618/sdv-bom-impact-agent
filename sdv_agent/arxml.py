"""Read the parts of an AUTOSAR ARXML file that matter for hardware impact.

The parser resolves every port of every software component down to the
signal it carries: interface, data element, implementation type, base type
(bit width and encoding) and value range. Comparing two files at this level
is what turns a noisy XML diff into a handful of meaningful changes.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass(frozen=True)
class BaseType:
    name: str
    bits: int | None
    encoding: str | None


@dataclass(frozen=True)
class Limits:
    lower: str | None
    upper: str | None
    lower_type: str | None = None
    upper_type: str | None = None

    def text(self) -> str:
        if self.lower is None and self.upper is None:
            return "unbounded"
        return f"{self.lower}~{self.upper}"


@dataclass(frozen=True)
class ImplType:
    name: str
    base_ref: str | None
    constr_ref: str | None


@dataclass(frozen=True)
class DataElement:
    name: str
    type_ref: str | None


@dataclass(frozen=True)
class Interface:
    name: str
    elements: tuple[DataElement, ...]


@dataclass(frozen=True)
class Port:
    name: str
    direction: str  # "R" (require) or "P" (provide)
    interface_ref: str | None


@dataclass(frozen=True)
class Component:
    name: str
    ports: tuple[Port, ...]


@dataclass(frozen=True)
class Signal:
    """One data element as seen through one port of one component."""

    component: str
    direction: str
    port: str
    interface: str
    element: str
    type_name: str | None
    bits: int | None
    encoding: str | None
    limits: Limits

    @property
    def key(self) -> tuple[str, str, str]:
        # Stable across renames of the port or the interface.
        return (self.component, self.direction, self.element)

    def label(self) -> str:
        return f"{self.component}.{self.port}/{self.element}"


@dataclass
class ArxmlModel:
    base_types: dict[str, BaseType] = field(default_factory=dict)
    constraints: dict[str, Limits] = field(default_factory=dict)
    impl_types: dict[str, ImplType] = field(default_factory=dict)
    interfaces: dict[str, Interface] = field(default_factory=dict)
    components: dict[str, Component] = field(default_factory=dict)

    def signals(self) -> list[Signal]:
        out: list[Signal] = []
        for comp in self.components.values():
            for port in comp.ports:
                iface = self.interfaces.get(port.interface_ref or "")
                if iface is None:
                    continue
                for element in iface.elements:
                    impl = self.impl_types.get(element.type_ref or "")
                    base = self.base_types.get(impl.base_ref or "") if impl else None
                    limits = self.constraints.get(impl.constr_ref or "", Limits(None, None)) if impl else Limits(None, None)
                    out.append(
                        Signal(
                            component=comp.name,
                            direction=port.direction,
                            port=port.name,
                            interface=iface.name,
                            element=element.name,
                            type_name=impl.name if impl else None,
                            bits=base.bits if base else None,
                            encoding=base.encoding if base else None,
                            limits=limits,
                        )
                    )
        return out


def _strip_namespaces(root: ET.Element) -> None:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    found = el.find(path)
    if found is None or found.text is None:
        return None
    return found.text.strip()


def _read_element(el: ET.Element, pkg_path: str, model: ArxmlModel) -> None:
    name = _text(el, "SHORT-NAME")
    if not name:
        return
    path = f"{pkg_path}/{name}"
    tag = el.tag

    if tag == "SW-BASE-TYPE":
        size = _text(el, "BASE-TYPE-SIZE")
        model.base_types[path] = BaseType(name, int(size) if size else None, _text(el, "BASE-TYPE-ENCODING"))
    elif tag == "DATA-CONSTR":
        lower = el.find(".//INTERNAL-CONSTRS/LOWER-LIMIT")
        upper = el.find(".//INTERNAL-CONSTRS/UPPER-LIMIT")
        model.constraints[path] = Limits(
            lower.text.strip() if lower is not None and lower.text else None,
            upper.text.strip() if upper is not None and upper.text else None,
            lower.get("INTERVAL-TYPE") if lower is not None else None,
            upper.get("INTERVAL-TYPE") if upper is not None else None,
        )
    elif tag == "IMPLEMENTATION-DATA-TYPE":
        model.impl_types[path] = ImplType(name, _text(el, ".//BASE-TYPE-REF"), _text(el, ".//DATA-CONSTR-REF"))
    elif tag == "SENDER-RECEIVER-INTERFACE":
        elements = tuple(
            DataElement(_text(v, "SHORT-NAME") or "", _text(v, "TYPE-TREF"))
            for v in el.findall("DATA-ELEMENTS/VARIABLE-DATA-PROTOTYPE")
        )
        model.interfaces[path] = Interface(name, elements)
    elif tag.endswith("SW-COMPONENT-TYPE"):
        ports: list[Port] = []
        for p in el.findall("PORTS/R-PORT-PROTOTYPE"):
            ports.append(Port(_text(p, "SHORT-NAME") or "", "R", _text(p, "REQUIRED-INTERFACE-TREF")))
        for p in el.findall("PORTS/P-PORT-PROTOTYPE"):
            ports.append(Port(_text(p, "SHORT-NAME") or "", "P", _text(p, "PROVIDED-INTERFACE-TREF")))
        model.components[path] = Component(name, tuple(ports))


def _walk(pkg: ET.Element, prefix: str, model: ArxmlModel) -> None:
    name = _text(pkg, "SHORT-NAME") or ""
    path = f"{prefix}/{name}"
    elements = pkg.find("ELEMENTS")
    if elements is not None:
        for el in elements:
            _read_element(el, path, model)
    for sub in pkg.findall("AR-PACKAGES/AR-PACKAGE"):
        _walk(sub, path, model)


def parse_arxml(source: str | bytes) -> ArxmlModel:
    """Parse ARXML text (not a path) into a model."""
    root = ET.fromstring(source)
    _strip_namespaces(root)
    model = ArxmlModel()
    for pkg in root.findall("AR-PACKAGES/AR-PACKAGE"):
        _walk(pkg, "", model)
    return model
