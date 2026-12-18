"""Unit tests for rule-based recommendations and statistical drift monitor."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.schemas.prediction import SensorObservationInput  # noqa: E402
from backend.app.services.drift_monitor import assess_feature_drift  # noqa: E402
from backend.app.services.recommendations import generate_recommendations  # noqa: E402


def test_recommendations_for_nominal_vs_multi_fault_readings():
    nominal = SensorObservationInput(
        product_type="M",
        air_temp_k=299.5,
        process_temp_k=309.8,
        rotational_speed_rpm=1520.0,
        torque_nm=39.0,
        tool_wear_min=60.0,
    )
    nom_recs = generate_recommendations(nominal, risk_score=0.01, risk_category="Low")
    assert len(nom_recs) == 1
    assert nom_recs[0].priority == "Low"

    severe = SensorObservationInput(
        product_type="L",
        air_temp_k=304.0,
        process_temp_k=312.5,
        rotational_speed_rpm=1280.0,
        torque_nm=68.0,
        tool_wear_min=225.0,
    )
    sev_recs = generate_recommendations(severe, risk_score=0.92, risk_category="Critical")
    assert len(sev_recs) >= 4
    suggestions = " ".join(r.suggested_inspection.lower() for r in sev_recs)
    assert "cooling" in suggestions
    assert "tool" in suggestions
    assert "load" in suggestions or "torque" in suggestions


def test_drift_monitor_detects_shift_and_insufficient_samples():
    ref = {
        "numeric": {
            "Torque [Nm]": {
                "mean": 40.0,
                "std": 10.0,
                "hist_edges": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0],
                "hist_probs": [0.05, 0.15, 0.30, 0.30, 0.15, 0.05],
            }
        }
    }
    too_few = assess_feature_drift([{"Torque [Nm]": 40.0}] * 5, ref)
    assert too_few["status"] == "insufficient_data"

    shifted = assess_feature_drift([{"Torque [Nm]": 68.0}] * 25, ref)
    assert shifted["status"] == "evaluated"
    assert shifted["overall_drift_detected"] is True
    assert shifted["features"]["Torque [Nm]"]["drift_level"] == "Significant Drift"
