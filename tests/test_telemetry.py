"""What leaves the process for AgentOps: labels, timings and counts, never invoice content."""

from ledgerguard import agentops_runtime as ops
from ledgerguard.workflow import process_invoice_job as job


def test_idle_poll_reports_nothing(db_session, monkeypatch):
    sent = []
    monkeypatch.setenv("AGENTOPS_ENABLED", "true")
    monkeypatch.setenv("AGENTOPS_WRITE_KEY", "test")
    monkeypatch.setattr(ops, "_enqueue", sent.append)
    assert job.process_next_invoice_job(db_session) == {"processed": False}
    assert sent == []


def test_error_text_is_not_exported():
    summary = job._telemetry({"processed": True, "invoice_id": "x", "error": "private supplier name"})
    assert summary == {"failed": True, "decision": "processing_failed"}


def test_outcome_becomes_the_decision():
    summary = job._telemetry({"processed": True, "invoice_id": "x", "outcome": "duplicate_hold"})
    assert summary == {"skip": False, "decision": "duplicate_hold"}
