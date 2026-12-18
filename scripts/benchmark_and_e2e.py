"""End-to-end persistence verification and genuine performance benchmarking."""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.schemas.prediction import SensorObservationInput  # noqa: E402
from backend.app.services.risk_engine import RiskAssessmentEngine  # noqa: E402


def run_benchmarks() -> dict:
    model_path = PROJECT_ROOT / "ml" / "artifacts" / "machintel_model_v1.joblib"
    engine = RiskAssessmentEngine(model_path)
    if not engine.is_available:
        raise RuntimeError("Model artifact missing")

    sample_obs = SensorObservationInput(
        equipment_id="BENCH-01",
        product_type="L",
        air_temp_k=301.5,
        process_temp_k=310.8,
        rotational_speed_rpm=1390.0,
        torque_nm=54.2,
        tool_wear_min=175.0,
    )

    # 1. Model inference timings (including local explanations + recommendations)
    t0 = time.perf_counter()
    engine.evaluate_batch([sample_obs])
    single_eval_ms = (time.perf_counter() - t0) * 1000.0

    batch_100 = [sample_obs] * 100
    t0 = time.perf_counter()
    engine.evaluate_batch(batch_100)
    batch_100_ms = (time.perf_counter() - t0) * 1000.0

    batch_1000 = [sample_obs] * 1000
    t0 = time.perf_counter()
    engine.evaluate_batch(batch_1000)
    batch_1000_ms = (time.perf_counter() - t0) * 1000.0

    # 2. End-to-End API + Restart Persistence + Large Batch
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "e2e_bench.db"
        cfg = Settings(
            db_path=db_file,
            model_path=model_path,
            metadata_path=PROJECT_ROOT / "ml" / "artifacts" / "model_metadata_v1.json",
            dashboard_dir=PROJECT_ROOT / "dashboard",
        )

        # Instance 1: Import valid CSV, run single & large batch, export report
        app1 = create_app(cfg)
        with TestClient(app1) as c1:
            t0 = time.perf_counter()
            r_health = c1.get("/health")
            health_ms = (time.perf_counter() - t0) * 1000.0
            assert r_health.status_code == 200

            t0 = time.perf_counter()
            r_single = c1.post("/api/v1/predict", json=sample_obs.model_dump())
            api_single_ms = (time.perf_counter() - t0) * 1000.0
            assert r_single.status_code == 201

            valid_csv = (PROJECT_ROOT / "data" / "samples" / "valid_sensor_batch.csv").read_bytes()
            t0 = time.perf_counter()
            r_csv = c1.post("/api/v1/import/csv", files={"file": ("valid_sensor_batch.csv", valid_csv, "text/csv")})
            csv_10_ms = (time.perf_counter() - t0) * 1000.0
            assert r_csv.status_code == 201
            assert r_csv.json()["valid_rows"] == 10

            # Large batch (500 observations)
            large_obs = [sample_obs.model_dump() for _ in range(500)]
            t0 = time.perf_counter()
            r_500 = c1.post("/api/v1/predict/batch", json={"observations": large_obs})
            api_500_ms = (time.perf_counter() - t0) * 1000.0
            assert r_500.status_code == 201
            assert r_500.json()["total_processed"] == 500

            # Edge cases: empty CSV, missing columns
            r_empty = c1.post("/api/v1/import/csv", files={"file": ("empty.csv", b"", "text/csv")})
            assert r_empty.status_code == 422

            r_bad_cols = c1.post("/api/v1/import/csv", files={"file": ("bad.csv", b"Type,Torque [Nm]\nL,40\n", "text/csv")})
            assert r_bad_cols.status_code == 422

            t0 = time.perf_counter()
            r_sum = c1.get("/api/v1/dashboard/summary")
            summary_ms = (time.perf_counter() - t0) * 1000.0
            assert r_sum.status_code == 200
            assert r_sum.json()["total_observations"] == 511

            t0 = time.perf_counter()
            r_exp = c1.get("/api/v1/reports/export")
            export_ms = (time.perf_counter() - t0) * 1000.0
            assert r_exp.status_code == 200

        # Instance 2: Simulate backend restart and verify SQLite persistence
        app2 = create_app(cfg)
        with TestClient(app2) as c2:
            r_hist = c2.get("/api/v1/predictions?limit=50")
            assert r_hist.status_code == 200
            assert r_hist.json()["total"] == 511

    results = {
        "model_inference_and_explain_1_row_ms": round(single_eval_ms, 2),
        "model_inference_and_explain_100_rows_ms": round(batch_100_ms, 2),
        "model_inference_and_explain_1000_rows_ms": round(batch_1000_ms, 2),
        "api_health_latency_ms": round(health_ms, 2),
        "api_single_predict_with_db_ms": round(api_single_ms, 2),
        "api_csv_import_10_rows_ms": round(csv_10_ms, 2),
        "api_batch_500_rows_with_db_ms": round(api_500_ms, 2),
        "api_dashboard_summary_query_ms": round(summary_ms, 2),
        "api_csv_export_511_rows_ms": round(export_ms, 2),
        "restart_persistence_verified": True,
        "persisted_record_count_after_restart": 511,
    }
    out_path = PROJECT_ROOT / "reports" / "performance_benchmark.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    print(json.dumps(run_benchmarks(), indent=2))
