# MachIntel

A local predictive maintenance and equipment health monitoring system built with C# (.NET 10 Windows Forms), Python (FastAPI + scikit-learn), SQLite, and a JavaScript/Chart.js web dashboard.

I built this project to explore how condition-based monitoring pipelines work end to end: from cleaning and modelling industrial sensor data without target leakage, to serving predictions over a REST API, to building both a native Windows desktop tool for CSV batch checks and a browser dashboard for visual inspection.

> **Note:** All models are trained on the synthetic [UCI AI4I 2020 Predictive Maintenance Dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset). Outputs are risk scores and heuristic inspection prompts for study and demonstration, not certified industrial safety advice or remaining-useful-life forecasts.

## What It Does

1. **ML Failure Risk Pipeline (`ml/`):** Trains and compares Logistic Regression, Decision Tree, Random Forest, and Gradient Boosting on the 10,000-row AI4I 2020 dataset, using stratified 60/20/20 splits and 5-fold cross-validation.
2. **FastAPI Backend + SQLite (`backend/`):** Exposes prediction, CSV import, alert, recommendation, drift-monitoring, and simulation endpoints on `localhost:8000`, storing everything in a single local SQLite database.
3. **C# WinForms Desktop App (`desktop/`):** Provides native Windows tabs for system overview, CSV validation and batch scoring (including sample valid/invalid CSVs), single-machine checks, searchable prediction history, and API connection diagnostics.
4. **Web Analytics Dashboard (`dashboard/`):** Dark-theme control-room UI served directly by FastAPI with offline Chart.js charts, priority ranking, local feature impact deltas, and a controllable synthetic sensor stream.

## Architecture

```mermaid
flowchart LR
    WinForms["C# WinForms Desktop App (MachIntel.exe)"] -->|HTTP / JSON| API["FastAPI Backend (localhost:8000)"]
    Web["HTML / CSS / Chart.js Dashboard"] -->|Fetch API| API
    API --> ML["Scikit-learn Pipeline (.joblib)"]
    API --> Rules["Inspection Rule Engine"]
    API --> Drift["PSI / KS Drift Check"]
    API --> DB[("SQLite")]
```

I chose **C# WinForms** for the desktop client because Windows desktop tools are common on shop-floor engineering workstations and `HttpClient` + `CsvHelper` handle async file parsing cleanly without freezing the UI. **Python** handles the ML pipeline and FastAPI backend, and routing both clients through FastAPI avoids SQLite write-locking issues. More details are in [docs/architecture.md](docs/architecture.md).

## Model Results (Held-Out Test Set)

Using a stratified 60/20/20 split (`random_state=42`), I excluded identifiers (`UDI`, `Product ID`) and failure sub-mode flags (`TWF`, `HDF`, `PWF`, `OSF`, `RNF`) from the inputs to avoid leakage. Adding three physical interaction features (`Process - Air` temperature difference, shaft power `Torque * omega`, and `Tool wear * Torque`) improved 5-fold CV PR-AUC across every model family (Gradient Boosting rose from `0.8013` to `0.9124`; Random Forest from `0.7347` to `0.8981`).

After comparing candidates and calibration methods on the validation split, I selected a sigmoid-calibrated `GradientBoostingClassifier` with an operational threshold of `0.10` (tuned on validation for >= 80% failure recall). On the untouched 2,000-row test split (68 failures):

| Metric | Final Model | Majority Baseline |
| :--- | :---: | :---: |
| Accuracy | 98.55% | 96.60% |
| Failure Precision | 75.32% | 0.00% |
| Failure Recall | 85.29% | 0.00% |
| Failure F1-Score | 80.00% | 0.00% |
| ROC-AUC | 0.9611 | 0.5000 |
| PR-AUC | 0.8994 | 0.0340 |
| Brier / 10-bin ECE | 0.00649 / 0.00401 | 0.03400 / 0.03400 |
| Confusion Matrix | TN=1913, FP=19, FN=10, TP=58 | TN=1932, FP=0, FN=68, TP=0 |

Full EDA findings and model comparisons are in [docs/dataset-analysis.md](docs/dataset-analysis.md) and [docs/model-evaluation.md](docs/model-evaluation.md).

## Screenshots

### Desktop Client (C# .NET 10 WinForms)
![MachIntel Desktop Overview](screenshots/winforms_overview.png)

### Web Dashboard (Chart.js)
![MachIntel Web Dashboard](screenshots/dashboard_overview.png)

## Getting Started (Windows)

Requires Python 3.12+ and the .NET 10 SDK (with Windows Desktop runtime).

```powershell
git clone https://github.com/Niharika212006/MachIntel-Predictive-Maintenance.git
cd MachIntel-Predictive-Maintenance

# Set up Python venv, install requirements, download AI4I 2020 CSV, restore NuGet packages
.\scripts\setup_env.ps1

# Run EDA and train the model artifact
.\scripts\train_model.ps1

# Build MachIntel.exe into desktop\publish\
.\scripts\build_desktop.ps1

# Start FastAPI, open the web dashboard, and launch the desktop app
.\scripts\start_machintel.ps1
```

If you only want to run the API server manually:

```powershell
.\scripts\start_backend.ps1
# Swagger UI: http://127.0.0.1:8000/docs
# Dashboard:  http://127.0.0.1:8000/
```

### Troubleshooting Tips
- **Desktop app cannot connect:** Make sure `start_backend.ps1` is running on port `8000` and check the URL in the **Settings & Diagnostics** tab.
- **503 Model Unavailable:** Run `.\scripts\train_model.ps1` so `ml\artifacts\machintel_model_v1.joblib` exists.
- **`dotnet` not found:** Add `%LocalAppData%\Microsoft\dotnet` to `PATH`, or use `scripts\build_desktop.ps1` which checks both locations.

## Running Tests

```powershell
.\scripts\run_tests.ps1
```

Latest local verification after final edits:
- `ruff check` (`E9,F63,F7,F82`): passed
- `pytest backend\tests -v`: 15/15 passed
- `dotnet test desktop\MachIntel.Tests\MachIntel.Tests.csproj`: 6/6 passed
- End-to-end restart check (`scripts\benchmark_and_e2e.py`): 511 persisted predictions verified across server teardown and restart

## Documentation

- [System Architecture](docs/architecture.md)
- [Dataset Analysis (EDA)](docs/dataset-analysis.md)
- [Model Evaluation](docs/model-evaluation.md)
- [Literature Survey](docs/literature-survey.md)
- [API Notes](docs/api-documentation.md)
- [Test & Benchmark Results](docs/testing-report.md)
- [Known Limitations](docs/limitations.md)

## Author

Niharika Kuruva ([GitHub](https://github.com/Niharika212006)) - MIT License.
