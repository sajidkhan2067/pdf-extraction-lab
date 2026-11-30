"""The evidence register must not turn proposed corner cases into tested facts."""

import json
from collections import Counter
from pathlib import Path

from scripts.coverage_catalogue import audit, build_rows

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_ids_and_original_states_remain_auditable():
    historical = json.loads((ROOT / "results/medtech/coverage.json").read_text())
    rows = {row["id"]: row for row in build_rows()}
    assert len(historical) == 105
    for old in historical:
        assert rows[old["id"]]["challenge"] == old["challenge"]
        assert rows[old["id"]]["legacy_status"] == old["status"]
    assert Counter(row["legacy_status"] for row in rows.values() if "legacy_status" in row) == {
        "source_observed": 37,
        "spot_checked": 14,
        "not_validated": 36,
        "unit_only": 12,
        "unresolved": 6,
    }


def test_new_cases_and_combinations_are_not_reported_as_passing_tests():
    result = audit()
    rows = result["cases"]
    assert len({row["id"] for row in rows}) == len(rows)
    assert [row["id"] for row in rows] == [f"C{n:03}" for n in range(1, len(rows) + 1)]
    assert all(
        row["status"] in {"not_validated", "unresolved"}
        for row in rows
        if "legacy_status" not in row
    )
    assert result["accuracy_claim"] is False and result["exhaustive_claim"] is False
    assert not any(row["acceptance_evaluated"] for row in rows)
    assert sum(result["current_evidence_state_counts"].values()) == len(rows)
    for scenario in result["compound_scenarios"]:
        assert scenario["status"] == "not_validated" and scenario["source_sha256"] is None
        assert len(scenario["case_ids"]) >= 3
        assert set(scenario["case_ids"]) <= {row["id"] for row in rows}


def test_known_formula_failure_and_sidebar_scope_stay_unresolved():
    rows = {row["id"]: row for row in build_rows()}
    assert all(rows[id]["status"] == "unresolved" for id in ["C028", "C099", "C164"])
    evidence = json.loads(
        (ROOT / "benchmarks/research_papers/measured/formula_execution.json").read_text()
    )
    formula = next(record for record in evidence if record["source"] == "tableformer")
    assert any(
        f["evidence"]["missing_source_numeric_literals"] == ["512"] for f in formula["findings"]
    )
    assert rows["C164"]["evidence"] and rows["C164"]["priority"] == "P0"


def test_row_grids_and_changing_columns_have_explicit_acceptance_without_fake_sources():
    rows = {row["id"]: row for row in build_rows()}
    for id in ["C121", "C181", "C183", "C184", "C186", "C188"]:
        row = rows[id]
        assert row["status"] == "not_validated" and row["source_url"] is None
        assert len(row["acceptance"]) > 60
    assert "row-first" in rows["C181"]["acceptance"]
    assert "one global" in rows["C184"]["acceptance"]
    assert rows["C013"]["status"] == "spot_checked"
    assert "Anydoc" in rows["C014"]["handling"]


def test_geometry_and_field_counts_do_not_upgrade_unrelated_semantic_tests():
    rows = {row["id"]: row for row in build_rows()}
    assert all(rows[id]["status"] == "not_validated" for id in ["C008", "C022", "C096"])
    backend = json.loads((ROOT / "results/backend_validation.json").read_text())
    rotated = [row for row in backend["documents"] if any(row["rotations"])]
    assert rotated and all(row["native_characters"] == 0 for row in rotated)


def test_missing_evidence_is_an_error_rather_than_a_silent_claim(tmp_path):
    (tmp_path / "results/medtech").mkdir(parents=True)
    (tmp_path / "results/medtech/sources.json").write_text(
        (ROOT / "results/medtech/sources.json").read_text()
    )
    import pytest

    with pytest.raises(ValueError, match="Missing audit evidence"):
        audit(tmp_path)
