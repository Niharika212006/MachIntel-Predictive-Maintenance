"""API integration tests covering all FastAPI endpoints and persistence."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path):
    model_path = PROJECT_ROOT / "ml" / "artifacts" / "machintel_model_v1.joblib"
    if not model_path.exists():
        pytest.skip("Trained model artifact not present")

    cfg = Settings(
        db_path=tmp_path / "api_test.db",
        model_path=model_path,
        metadata_path=PROJECT_ROOT / "ml" / "artifacts" / "model_metadata_v1.json",
        dashboard_dir=PROJECT_ROOT / "dashboard",
    )
    app = create_app(cfg)
    with TestClient(app) as tc:
        yield tc


def test_health_and_model_endpoints(client: TestClient):
    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True
    assert body["model_available"] is True

    r_info = client.get("/api/v1/model/info")
    assert r_info.status_code == 200
    assert "selected_model_family" in r_info.json()

    r_metrics = client.get("/api/v1/model/metrics")
    assert r_metrics.status_code == 200
    assert "held_out_test_metrics" in r_metrics.json()


def test_single_batch_csv_history_alerts_and_export_flow(client: TestClient):
    # 1. Single prediction
    single_payload = {
        "equipment_id": "CNC-INT-01",
        "product_type": "L",
        "air_temp_k": 303.2,
        "process_temp_k": 310.7,
        "rotational_speed_rpm": 1275.0,
        "torque_nm": 64.5,
        "tool_wear_min": 225.0,
    }
    r_single = client.post("/api/v1/predict", json=single_payload)
    assert r_single.status_code == 201
    pred = r_single.json()
    assert pred["equipment_id"] == "CNC-INT-01"
    assert pred["risk_category"] in {"High", "Critical"}
    assert len(pred["recommendations"]) >= 1
    assert len(pred["local_explanations"]) == 6

    # 2. Retrieve by ID
    r_get = client.get(f"/api/v1/predictions/{pred['prediction_id']}")
    assert r_get.status_code == 200
    assert r_get.json()["prediction_id"] == pred["prediction_id"]

    # 3. Batch prediction
    batch_payload = {
        "observations": [
            {
                "equipment_id": "CNC-INT-02",
                "product_type": "M",
                "air_temp_k": 298.4,
                "process_temp_k": 308.9,
                "rotational_speed_rpm": 1520.0,
                "torque_nm": 40.0,
                "tool_wear_min": 35.0,
            }
        ]
    }
    r_batch = client.post("/api/v1/predict/batch", json=batch_payload)
    assert r_batch.status_code == 201
    assert r_batch.json()["total_processed"] == 1

    # 4. CSV import (valid and mixed-invalid)
    valid_bytes = (PROJECT_ROOT / "data" / "samples" / "valid_sensor_batch.csv").read_bytes()
    r_csv = client.post(
        "/api/v1/import/csv",
        files={"file": ("valid_sensor_batch.csv", valid_bytes, "text/csv")},
    )
    assert r_csv.status_code == 201
    csv_data = r_csv.json()
    assert csv_data["valid_rows"] == 10
    assert csv_data["invalid_rows"] == 0

    invalid_bytes = (PROJECT_ROOT / "data" / "samples" / "invalid_sensor_batch.csv").read_bytes()
    r_bad_csv = client.post(
        "/api/v1/import/csv",
        files={"file": ("invalid_sensor_batch.csv", invalid_bytes, "text/csv")},
    )
    assert r_bad_csv.status_code == 201
    bad_data = r_bad_csv.json()
    assert bad_data["invalid_rows"] == 5
    assert len(bad_data["validation_errors"]) == 5

    # 5. Summary, alerts, recommendations, drift
    r_sum = client.get("/api/v1/dashboard/summary")
    assert r_sum.status_code == 200
    assert r_sum.json()["total_observations"] == 13

    r_alerts = client.get("/api/v1/alerts")
    assert r_alerts.status_code == 200
    assert len(r_alerts.json()) >= 1
    first_alert_id = r_alerts.json()[0]["alert_id"]
    r_ack = client.post(f"/api/v1/alerts/{first_alert_id}/acknowledge")
    assert r_ack.status_code == 200
    assert r_ack.json()["is_acknowledged"] is True

    r_recs = client.get("/api/v1/recommendations")
    assert r_recs.status_code == 200
    assert len(r_recs.json()) >= 1

    r_drift = client.get("/api/v1/drift/status")
    assert r_drift.status_code == 200
    assert r_drift.json()["status"] == "evaluated"

    # 6. Export CSV
    r_exp = client.get("/api/v1/reports/export")
    assert r_exp.status_code == 200
    assert "text/csv" in r_exp.headers["content-type"]
    assert "CNC-INT-01" in r_exp.text


def test_simulation_lifecycle_and_validation_errors(client: TestClient):
    r_start = client.post(
        "/api/v1/simulation/start",
        json={
            "scenario": "gradual_deterioration",
            "equipment_id": "SIM-TEST-01",
            "product_type": "L",
            "interval_ms": 400,
        },
    )
    assert r_start.status_code == 200
    assert r_start.json()["status"] == "running"
    time.sleep(0.5)

    r_pause = client.post("/api/v1/simulation/pause")
    assert r_pause.status_code == 200
    assert r_pause.json()["status"] == "paused"

    r_stop = client.post("/api/v1/simulation/stop")
    assert r_stop.status_code == 200
    assert r_stop.json()["status"] == "stopped"
    assert r_stop.json()["records_generated"] >= 1

    # Validation & 404 checks
    r_bad = client.post(
        "/api/v1/predict",
        json={
            "product_type": "Z",
            "air_temp_k": 300.0,
            "process_temp_k": 310.0,
            "rotational_speed_rpm": 1500.0,
            "torque_nm": 40.0,
            "tool_wear_min": 50.0,
        },
    )
    assert r_bad.status_code == 422

    r_missing = client.get("/api/v1/predictions/999999")
    assert r_missing.status_code == 404


def test_unavailable_model_returns_503(tmp_path: Path):
    cfg = Settings(
        db_path=tmp_path / "nomodel.db",
        model_path=tmp_path / "missing.joblib",
        dashboard_dir=PROJECT_ROOT / "dashboard",
    )
    app = create_app(cfg)
    with TestClient(app) as tc:
        r_health = tc.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["model_available"] is False

        r_pred = tc.post(
            "/api/v1/predict",
            json={
                "product_type": "L",
                "air_temp_k": 300.0,
                "process_temp_k": 310.0,
                "rotational_speed_rpm": 1500.0,
                "torque_nm": 40.0,
                "tool_wear_min": 50.0,
            },
        )
        assert r_pred.status_code == 503
