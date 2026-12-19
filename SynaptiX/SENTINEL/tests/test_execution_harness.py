from pathlib import Path
from backend.execution_harness.runner import compare_trials, run_harness_trial

def test_harness_reconciles_timeout_without_duplicate_and_syncs_calendar(tmp_path):
    result = run_harness_trial("test-event", tmp_path / "journal.db")
    snap = result["snapshot"]
    assert result["success"] is True
    assert len(snap["hall_reservations"]) == 1
    assert snap["duplicate_actions"] == 0
    assert len(snap["calendar_entries"]) == 1
    assert snap["invitations"] == ["Asha"]
    assert snap["spent"] <= snap["budget"]

def test_comparison_reports_baseline_and_harness_delta():
    result = compare_trials()
    assert result["controls"]["same_task"] is True
    assert result["baseline"]["completion_rate"] == 0
    assert result["harness"]["completion_rate"] == 1
    assert result["baseline"]["duplicate_actions"] == 1
    assert result["harness"]["duplicate_actions"] == 0


def test_harness_can_resume_from_sqlite_checkpoint_without_rebooking(tmp_path):
    journal = tmp_path / "resume.db"
    first = run_harness_trial("resume-event", journal)
    second = run_harness_trial("resume-event", journal)
    assert first["success"] is True
    assert second["success"] is True
    assert len(second["snapshot"]["hall_reservations"]) == 1
    assert second["snapshot"]["duplicate_actions"] == 0
