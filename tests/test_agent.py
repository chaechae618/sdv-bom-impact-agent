import hashlib
import hmac
import json
from pathlib import Path

from fastapi.testclient import TestClient

from sdv_agent import github, slack
from sdv_agent.arxml import parse_arxml
from sdv_agent.diff import diff_models
from sdv_agent.pipeline import analyze_change
from sdv_agent.server import app

DATA = Path(__file__).resolve().parents[1] / "data"
V1 = (DATA / "cooling_ctrl_v1.arxml").read_text(encoding="utf-8")
V2 = (DATA / "cooling_ctrl_v2.arxml").read_text(encoding="utf-8")
BOM = json.loads((DATA / "bom_structure.json").read_text(encoding="utf-8"))


def test_v1_signal_is_resolved_to_base_type_and_range():
    (sig,) = parse_arxml(V1).signals()
    assert (sig.component, sig.port, sig.interface, sig.element) == ("CoolingCtrl", "TempSensor_In", "TempSensor_IF", "Temperature")
    assert (sig.type_name, sig.bits, sig.encoding, sig.limits.text()) == ("uint8", 8, "NONE", "0~100")


def test_rename_is_matched_not_added_and_removed():
    kinds = [c.kind for c in diff_models(parse_arxml(V1), parse_arxml(V2))]
    assert "SIGNAL_ADDED" not in kinds and "SIGNAL_REMOVED" not in kinds
    assert set(kinds) == {"PORT_RENAMED", "INTERFACE_RENAMED", "TYPE_CHANGED", "BIT_WIDTH_CHANGED", "ENCODING_CHANGED", "RANGE_CHANGED"}


def test_identical_files_have_no_changes():
    assert diff_models(parse_arxml(V1), parse_arxml(V1)) == []


def test_rules_flag_the_sensor_only():
    report = analyze_change(V1, V2, BOM, use_llm=False)
    assert [p["part_id"] for p in report["rules"]["parts"]] == ["HW-001"]
    assert set(report["rules"]["categories"]) == {"interface_contract", "comm_stack", "buffer", "validation", "bom"}


def test_slack_message_has_changes_and_parts():
    msg = slack.build_message(analyze_change(V1, V2, BOM, use_llm=False), {"number": 7, "html_url": "https://example.com/pr/7"})
    text = json.dumps(msg, ensure_ascii=False)
    assert "PR #7" in text and "HW-001" in text and "BIT_WIDTH_CHANGED" in text


def test_signature_check():
    body = b'{"x": 1}'
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert github.verify_signature(body, sig, "s3cret")
    assert not github.verify_signature(body, sig, "other")
    assert not github.verify_signature(body, None, "s3cret")


def test_webhook_ignores_other_events(monkeypatch):
    monkeypatch.delenv("GITHUB_WEBHOOK_SECRET", raising=False)
    client = TestClient(app)
    resp = client.post("/webhook/github", content=b"{}", headers={"X-GitHub-Event": "push"})
    assert resp.json()["status"] == "ignored"


def test_webhook_rejects_bad_signature(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "s3cret")
    client = TestClient(app)
    resp = client.post("/webhook/github", content=b"{}", headers={"X-GitHub-Event": "pull_request", "X-Hub-Signature-256": "sha256=0"})
    assert resp.status_code == 401
