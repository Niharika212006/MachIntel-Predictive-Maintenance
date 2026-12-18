# MachIntel REST API Documentation

Base URL (local default): `http://127.0.0.1:8000`
Interactive OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

## Endpoints Overview

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service, SQLite database, and ML model availability check |
| `GET` | `/api/v1/model/info` | Model version, algorithm, calibration, threshold, and permutation importance |
| `GET` | `/api/v1/model/metrics` | Cross-validation, validation comparison, calibration, and held-out test metrics |
| `POST` | `/api/v1/predict` | Score a single sensor observation and persist prediction + alerts + recommendations |
| `POST` | `/api/v1/predict/batch` | Score up to 2,000 observations in one atomic transaction |
| `POST` | `/api/v1/import/csv` | Upload & validate `.csv` file (max 5 MB), skip in-file duplicates, persist valid rows |
| `GET` | `/api/v1/predictions` | Paginated, searchable, filterable, sortable prediction history |
| `GET` | `/api/v1/predictions/{id}` | Retrieve full details for one prediction |
| `GET` | `/api/v1/dashboard/summary` | KPI totals, risk distribution, priority queue, and recent observations (`source_filter=all\|historical\|simulated`) |
| `GET` | `/api/v1/alerts` | List High & Critical risk alerts |
| `POST` | `/api/v1/alerts/{id}/acknowledge` | Acknowledge an alert |
| `GET` | `/api/v1/recommendations` | List rule-based inspection recommendations |
| `GET` | `/api/v1/reports/export` | Export formula-injection-sanitized CSV analysis report |
| `GET` | `/api/v1/drift/status` | PSI & KS statistical drift check comparing incoming observations vs training split |
| `POST` | `/api/v1/simulation/start` | Start controllable synthetic telemetry generator (`normal`, `gradual_deterioration`, `abnormal_conditions`, `high_risk`, `recovery`) |
| `POST` | `/api/v1/simulation/pause` | Pause active simulation |
| `POST` | `/api/v1/simulation/resume` | Resume paused simulation |
| `POST` | `/api/v1/simulation/stop` | Stop active simulation |
| `GET` | `/api/v1/simulation/status` | Query current simulator state and record count |

## Example Request: `POST /api/v1/predict`

```json
{
  "equipment_id": "CNC-MILL-05",
  "product_type": "L",
  "air_temp_k": 303.2,
  "process_temp_k": 310.8,
  "rotational_speed_rpm": 1285,
  "torque_nm": 64.8,
  "tool_wear_min": 225
}
```

## Security & Validation Guarantees

- Localhost binding (`127.0.0.1`) by default.
- Strict Pydantic v2 field bounds (`air_temp_k` 250–360 K, `process_temp_k` 250–380 K, `rotational_speed_rpm` 0–10000, `torque_nm` 0–200, `tool_wear_min` 0–500, `product_type` in `L`/`M`/`H`).
- 5 MB file upload size cap and 2,000-row batch cap.
- Sanitized error payloads (stack traces are logged server-side, never returned in API responses).
- CSV formula injection neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`) during export.
