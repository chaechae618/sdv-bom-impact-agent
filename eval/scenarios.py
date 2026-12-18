"""Change scenarios built from the v1 ARXML, with expected impacts.

Each scenario is one kind of change an ECU developer makes. Labels were
written by hand from the BOM: which parts must change (required), which a
reviewer should look at (optional, not counted as false positives), and
which software areas are affected.

S7 repeats the real v1 -> v2 change with a BOM whose specification is
worded differently ("8-bit digital output, 0 to 100 C" instead of
"uint8, 0~100"). It checks what literal rules miss.
"""
from __future__ import annotations

import copy
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
V1 = (DATA / "cooling_ctrl_v1.arxml").read_text(encoding="utf-8")
V2 = (DATA / "cooling_ctrl_v2.arxml").read_text(encoding="utf-8")
BOM = json.loads((DATA / "bom_structure.json").read_text(encoding="utf-8"))


def _rename_only(xml: str) -> str:
    xml = re.sub(r"TempSensor_IF\b", "TempSensor_IF_V2", xml)
    return re.sub(r"TempSensor_In\b", "TempSensor_In_V2", xml)


def _range_only(xml: str) -> str:
    return xml.replace('<UPPER-LIMIT INTERVAL-TYPE="CLOSED">100</UPPER-LIMIT>', '<UPPER-LIMIT INTERVAL-TYPE="CLOSED">150</UPPER-LIMIT>')


def _width_only(xml: str) -> str:
    xml = xml.replace("<BASE-TYPE-SIZE>8</BASE-TYPE-SIZE>", "<BASE-TYPE-SIZE>16</BASE-TYPE-SIZE>")
    return re.sub(r"uint8\b", "uint16", xml)


def _reformat_only(xml: str) -> str:
    ET.register_namespace("", "http://autosar.org/schema/r4.0")
    ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")
    root = ET.fromstring(xml)
    ET.indent(root, space="    ")  # same content, 4-space indentation instead of 2
    return ET.tostring(root, encoding="unicode")


def _signal_added(xml: str) -> str:
    element = (
        "<VARIABLE-DATA-PROTOTYPE><SHORT-NAME>SensorFault</SHORT-NAME>"
        '<TYPE-TREF DEST="IMPLEMENTATION-DATA-TYPE">/DataTypes/ImplementationTypes/uint8</TYPE-TREF>'
        "</VARIABLE-DATA-PROTOTYPE>"
    )
    return xml.replace("</DATA-ELEMENTS>", element + "</DATA-ELEMENTS>", 1)


def _reworded_bom() -> dict:
    bom = copy.deepcopy(BOM)
    sensor = bom["ECU_CoolingCtrl"]["connected_hw"][0]
    sensor["spec"] = "NTC thermistor with 8-bit digital output, 0 to 100 C"
    return bom


ALL = {"interface_contract", "comm_stack", "buffer", "validation", "bom"}

SCENARIOS = [
    {
        "id": "S1", "name": "real change: uint8 0~100 -> float32, renamed",
        "base": V1, "head": V2, "bom": BOM,
        "kinds": {"PORT_RENAMED", "INTERFACE_RENAMED", "TYPE_CHANGED", "BIT_WIDTH_CHANGED", "ENCODING_CHANGED", "RANGE_CHANGED"},
        "required": {"HW-001"}, "optional": {"HW-002"}, "categories": ALL,
    },
    {
        "id": "S2", "name": "rename port and interface only",
        "base": V1, "head": _rename_only(V1), "bom": BOM,
        "kinds": {"PORT_RENAMED", "INTERFACE_RENAMED"},
        "required": set(), "optional": set(), "categories": {"interface_contract"},
    },
    {
        "id": "S3", "name": "range 0~100 -> 0~150 only",
        "base": V1, "head": _range_only(V1), "bom": BOM,
        "kinds": {"RANGE_CHANGED"},
        "required": {"HW-001"}, "optional": {"HW-002"}, "categories": {"validation", "bom"},
    },
    {
        "id": "S4", "name": "uint8 -> uint16 only",
        "base": V1, "head": _width_only(V1), "bom": BOM,
        "kinds": {"TYPE_CHANGED", "BIT_WIDTH_CHANGED"},
        "required": {"HW-001"}, "optional": set(), "categories": {"interface_contract", "comm_stack", "buffer", "bom"},
    },
    {
        "id": "S5", "name": "reformatted file, no semantic change",
        "base": V1, "head": _reformat_only(V1), "bom": BOM,
        "kinds": set(), "required": set(), "optional": set(), "categories": set(),
    },
    {
        "id": "S6", "name": "new SensorFault element on the interface",
        "base": V1, "head": _signal_added(V1), "bom": BOM,
        "kinds": {"SIGNAL_ADDED"},
        "required": set(), "optional": {"HW-001"}, "categories": {"interface_contract", "comm_stack", "buffer"},
    },
    {
        "id": "S7", "name": "S1 with a reworded BOM specification",
        "base": V1, "head": V2, "bom": _reworded_bom(),
        "kinds": {"PORT_RENAMED", "INTERFACE_RENAMED", "TYPE_CHANGED", "BIT_WIDTH_CHANGED", "ENCODING_CHANGED", "RANGE_CHANGED"},
        "required": {"HW-001"}, "optional": {"HW-002"}, "categories": ALL,
    },
]
