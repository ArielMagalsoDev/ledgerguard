import json
from types import SimpleNamespace
from unittest.mock import Mock

from ledgerguard.extraction import extract


def test_openai_pdf_tool_contract(monkeypatch):
    monkeypatch.setattr(extract, "settings", lambda: SimpleNamespace(openai_model="gpt-4.1-mini", openai_api_key="test-key"))
    raw = {name: {"value": None, "quote": None} for name in extract.RawExtraction.model_fields if name != "lineItems"}
    raw["lineItems"] = []
    call = {"function": {"name": extract.EXTRACTION_TOOL["name"], "arguments": json.dumps(raw)}}
    body = {"choices": [{"message": {"tool_calls": [call]}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 200}}
    response = Mock()
    response.json.return_value = body
    post = Mock(return_value=response)
    monkeypatch.setattr(extract.httpx, "post", post)
    result, latency, cost = extract._call_extraction_tool(b"%PDF-test")
    assert json.loads(result) == raw
    assert cost == 0.00072
    assert latency >= 0
    assert post.call_args.args[0] == "https://api.openai.com/v1/chat/completions"
    request = post.call_args.kwargs
    assert request["headers"]["Authorization"] == "Bearer test-key"
    assert request["json"]["model"] == "gpt-4.1-mini"
    assert request["json"]["tool_choice"]["function"]["name"] == extract.EXTRACTION_TOOL["name"]
    file_part = request["json"]["messages"][0]["content"][0]
    assert file_part == {"type": "file", "file": {"filename": "invoice.pdf", "file_data": "data:application/pdf;base64,JVBERi10ZXN0"}}
    assert request["json"]["tools"][0]["function"]["parameters"] == extract.EXTRACTION_TOOL["input_schema"]
    response.raise_for_status.assert_called_once()

def test_retry_includes_first_attempt_cost(monkeypatch):
    raw = {name: {"value": None, "quote": None} for name in extract.RawExtraction.model_fields if name != "lineItems"}
    raw["lineItems"] = []
    calls = iter([("{}", 10, 0.001), (json.dumps(raw), 20, 0.002)])
    monkeypatch.setattr(extract, "extract_text_layer", lambda _: [])
    monkeypatch.setattr(extract, "llm_enabled", lambda: True)
    monkeypatch.setattr(extract, "settings", lambda: SimpleNamespace(openai_model="gpt-4.1-mini"))
    monkeypatch.setattr(extract, "_call_extraction_tool", lambda _: next(calls))
    monkeypatch.setattr(extract, "align_extraction", lambda *_: {})
    monkeypatch.setattr(extract, "compute_arithmetic_controls", lambda *_: [])
    monkeypatch.setattr(extract, "validate_required_fields", lambda *_: (False, []))
    result = extract.extract_invoice(b"%PDF test", 0.02)
    assert abs(result.cost_usd - 0.003) < 1e-9
    assert result.latency_ms == 30

def test_spend_adjustment_records_over_and_under_reservation():
    from ledgerguard.limits import adjust_spend
    row = SimpleNamespace(spend_usd=0.03)
    db = Mock()
    db.get.return_value = row
    adjust_spend(db, -0.02)
    assert abs(row.spend_usd - 0.01) < 1e-9
    adjust_spend(db, 0.04)
    assert abs(row.spend_usd - 0.05) < 1e-9