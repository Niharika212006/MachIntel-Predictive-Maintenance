# System Architecture

MachIntel splits the desktop interface, web analytics UI, ML inference, and database persistence into separate layers communicating over localhost HTTP.

```mermaid
flowchart LR
    subgraph Desktop["C# WinForms Client"]
        UI[WinForms Tabs]
        CsvSvc[CsvImportService]
        ApiClient[MachIntelApiClient]
        UI --> CsvSvc
        UI --> ApiClient
    end

    subgraph Web["Web Dashboard"]
        Dash[HTML / JS / Chart.js]
    end

    subgraph Backend["Python FastAPI Backend"]
        Routes[REST Endpoints]
        Risk[Risk Engine]
        Rec[Rule Engine]
        Drift[Drift Check]
        Sim[Sensor Simulator]
        DBLayer[SQLAlchemy ORM]
        Routes --> Risk
        Routes --> Rec
        Routes --> Drift
        Routes --> Sim
        Routes --> DBLayer
    end

    DB[(SQLite)]
    ApiClient -->|localhost:8000| Routes
    Dash -->|localhost:8000| Routes
    DBLayer --> DB
```

## Design Choices

- **C# (.NET 10 WinForms) + Python (FastAPI):** Windows engineering workstations often rely on native desktop clients for file imports and local utilities, while Python is much better suited to scikit-learn pipelines and REST APIs. Separating them over HTTP keeps both layers cleanly decoupled.
- **SQLite through FastAPI only:** Allowing both the C# app and Python backend to write directly to SQLite can cause lock contention. Having FastAPI own all SQLite reads and writes keeps transactions atomic.
- **Offline Chart.js bundle:** Serving `chart.umd.min.js` from `dashboard/assets/` means the web dashboard works locally without relying on external CDNs.

## Database Tables

SQLite (`backend/machintel.db`) is initialized automatically on startup via SQLAlchemy:
- `equipment` (`equipment_code`, `product_type`, `name`)
- `sensor_observations` (raw readings, `source_type`, `is_simulated`, `dedup_hash`, timestamps)
- `predictions` (`predicted_failure`, `risk_score`, `risk_category`, `health_indicator`, `priority_score`, `explanations_json`)
- `risk_alerts` (`severity`, `title`, `message`, `is_acknowledged`)
- `inspection_recommendations` (`trigger_condition`, `suggested_inspection`, `priority`, `threshold_provenance`)
- `csv_imports`, `model_metadata`, and `simulation_sessions`
