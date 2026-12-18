# Test & Benchmark Summary

Tested on Windows 11 (`10.0.26300.0`) with Python `3.12.9` and .NET `10.0.405`.

## Automated Tests

| Suite | Command | Result |
| :--- | :--- | :--- |
| Ruff (`E9,F63,F7,F82`) | `ruff check backend ml scripts` | Passed |
| Pytest (unit + FastAPI integration) | `pytest backend\tests -v` | 15 / 15 passed |
| C# MSTest (`MachIntel.Tests`) | `dotnet test desktop\MachIntel.Tests\MachIntel.Tests.csproj` | 6 / 6 passed |

## End-to-End Persistence & Performance (`scripts/benchmark_and_e2e.py`)

- Restart persistence check: imported sample CSV, ran single + 500-row batch predictions, stopped the app cleanly, restarted a fresh app instance on the same SQLite file, and verified all **511** predictions persisted.
- Measured local timings (`reports/performance_benchmark.json`):
  - Model inference + local explainability: `117.24 ms` (1 row warm-up), `64.91 ms` (100 rows), `200.74 ms` (1,000 rows)
  - `GET /health`: `17.40 ms`
  - `POST /api/v1/predict` (with SQLite write): `69.47 ms`
  - `POST /api/v1/import/csv` (10 rows): `86.26 ms`
  - `POST /api/v1/predict/batch` (500 rows): `568.33 ms`
  - `GET /api/v1/dashboard/summary`: `81.15 ms`
  - `GET /api/v1/reports/export` (511 rows): `36.23 ms`
