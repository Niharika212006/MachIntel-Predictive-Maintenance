"""Unit tests for ML preprocessing, leakage prevention, and RiskAssessmentEngine."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.schemas.prediction import SensorObservationInput  # noqa: E402
from backend.app.services.risk_engine import RiskAssessmentEngine  # noqa: E402
from ml.preprocessing.features import (  # noqa: E402
    LEAKAGE_AND_ID_COLUMNS,
    RAW_FEATURE_COLUMNS,
    PhysicalFeatureEngineer,
    select_safe_features,
    validate_input_dataframe,
)


def test_select_safe_features_excludes_leakage_columns():
    df = pd.DataFrame(
        [
            {
                "UDI": 1,
                "Product ID": "L47181",
                "Type": "L",
                "Air temperature [K]": 298.1,
                "Process temperature [K]": 308.6,
                "Rotational speed [rpm]": 1551,
                "Torque [Nm]": 42.8,
                "Tool wear [min]": 15,
                "Machine failure": 1,
                "TWF": 0,
                "HDF": 1,
                "PWF": 0,
                "OSF": 0,
                "RNF": 0,
            }
        ]
    )
    safe = select_safe_features(df)
    assert list(safe.columns) == RAW_FEATURE_COLUMNS
    for col in LEAKAGE_AND_ID_COLUMNS:
        assert col not in safe.columns


def test_validate_input_dataframe_rejects_invalid_product_type():
    df = pd.DataFrame(
        [
            {
                "Type": "Z",
                "Air temperature [K]": 298.1,
                "Process temperature [K]": 308.6,
                "Rotational speed [rpm]": 1551,
                "Torque [Nm]": 42.8,
                "Tool wear [min]": 15,
            }
        ]
    )
    with pytest.raises(ValueError, match="Unsupported Product Type"):
        validate_input_dataframe(df)


def test_physical_feature_engineer_outputs_expected_physics():
    df = pd.DataFrame(
        [
            {
                "Type": "M",
                "Air temperature [K]": 300.0,
                "Process temperature [K]": 310.0,
                "Rotational speed [rpm]": 1500.0,
                "Torque [Nm]": 40.0,
                "Tool wear [min]": 100.0,
            }
        ]
    )
    eng = PhysicalFeatureEngineer(include_engineered=True)
    out = eng.transform(df)
    assert out.loc[0, "temp_diff_k"] == pytest.approx(10.0)
    assert out.loc[0, "wear_torque"] == pytest.approx(4000.0)
    assert out.loc[0, "power_w"] == pytest.approx(6283.1853, rel=1e-4)


def test_risk_engine_handles_missing_model_gracefully(tmp_path: Path):
    missing_path = tmp_path / "nonexistent.joblib"
    engine = RiskAssessmentEngine(missing_path)
    assert not engine.is_available
    assert engine.model_version == "unavailable"
    assert engine.load_error is not None
    with pytest.raises(RuntimeError):
        engine.evaluate_batch(
            [
                SensorObservationInput(
                    product_type="L",
                    air_temp_k=299.0,
                    process_temp_k=309.0,
                    rotational_speed_rpm=1500.0,
                    torque_nm=40.0,
                    tool_wear_min=50.0,
                )
            ]
        )


def test_risk_engine_scores_low_and_high_risk_observations():
    model_path = PROJECT_ROOT / "ml" / "artifacts" / "machintel_model_v1.joblib"
    if not model_path.exists():
        pytest.skip("Trained model artifact not present")

    engine = RiskAssessmentEngine(model_path)
    assert engine.is_available

    nominal = SensorObservationInput(
        equipment_id="EQ-LOW",
        product_type="M",
        air_temp_k=298.5,
        process_temp_k=309.0,
        rotational_speed_rpm=1550.0,
        torque_nm=38.0,
        tool_wear_min=40.0,
    )
    stressed = SensorObservationInput(
        equipment_id="EQ-HIGH",
        product_type="L",
        air_temp_k=303.2,
        process_temp_k=310.7,
        rotational_speed_rpm=1275.0,
        torque_nm=65.0,
        tool_wear_min=228.0,
    )
    results = engine.evaluate_batch([nominal, stressed])
    assert len(results) == 2
    assert results[0]["risk_category"] in {"Low", "Moderate"}
    assert results[1]["risk_category"] in {"High", "Critical"}
    assert results[1]["risk_score"] > results[0]["risk_score"]
    assert results[1]["health_indicator"] < results[0]["health_indicator"]
    assert len(results[1]["local_explanations"]) == 6
