"""Unit tests for CSV validation, formula-injection sanitization, and SQLite persistence."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database.session import DatabaseManager  # noqa: E402
from backend.app.schemas.prediction import SensorObservationInput  # noqa: E402
from backend.app.services.csv_utils import (  # noqa: E402
    build_safe_csv_export,
    parse_sensor_csv,
    sanitize_csv_cell,
)
from backend.app.services.persistence import persist_predictions_batch, query_predictions  # noqa: E402
from backend.app.services.recommendations import generate_recommendations  # noqa: E402


def test_csv_parsing_handles_valid_and_invalid_rows():
    valid_csv = (PROJECT_ROOT / "data" / "samples" / "valid_sensor_batch.csv").read_bytes()
    valid_rows, valid_errors, total = parse_sensor_csv(valid_csv)
    assert total == 10
    assert len(valid_rows) == 10
    assert len(valid_errors) == 0

    invalid_csv = (PROJECT_ROOT / "data" / "samples" / "invalid_sensor_batch.csv").read_bytes()
    in_valid, in_errors, in_total = parse_sensor_csv(invalid_csv)
    assert in_total == 6
    assert len(in_valid) == 1
    assert len(in_errors) == 5


def test_csv_parsing_rejects_missing_required_columns():
    bad_csv = b"Type,Torque [Nm]\nL,42.0\n"
    with pytest.raises(ValueError, match="Missing required CSV columns"):
        parse_sensor_csv(bad_csv)


def test_csv_formula_injection_sanitization():
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("-1+1") == "'-1+1"
    assert sanitize_csv_cell("@SUM(1,2)") == "'@SUM(1,2)"
    exported = build_safe_csv_export(["Equipment"], [["=1+1"], ["CNC-01"]])
    assert "'=1+1" in exported
    assert "CNC-01" in exported


def test_database_transaction_persistence_and_query(tmp_path: Path):
    db_file = tmp_path / "test_machintel.db"
    db_mgr = DatabaseManager(f"sqlite:///{db_file.as_posix()}")
    db_mgr.init_db()

    obs = SensorObservationInput(
        equipment_id="DB-TEST-01",
        product_type="L",
        air_temp_k=303.1,
        process_temp_k=310.5,
        rotational_speed_rpm=1290.0,
        torque_nm=64.0,
        tool_wear_min=215.0,
    )
    recs = generate_recommendations(obs, risk_score=0.88, risk_category="Critical")
    eval_res = {
        "predicted_failure": 1,
        "risk_score": 0.88,
        "risk_category": "Critical",
        "health_indicator": 12.0,
        "priority_score": 88.4,
        "recommendations": recs,
        "local_explanations": [],
        "sensor_readings": {
            "Type": "L",
            "Air temperature [K]": 303.1,
            "Process temperature [K]": 310.5,
            "Rotational speed [rpm]": 1290.0,
            "Torque [Nm]": 64.0,
            "Tool wear [min]": 215.0,
        },
        "model_version": "test-v1",
    }

    with db_mgr.SessionLocal() as db:
        saved = persist_predictions_batch(db, [obs], [eval_res], source_type="single")
        assert len(saved) == 1
        total, queried = query_predictions(db, equipment_id="DB-TEST-01")
        assert total == 1
        assert queried[0].risk_category == "Critical"
        assert len(queried[0].recommendations) >= 1
    db_mgr.engine.dispose()
