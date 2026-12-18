# Data Directory

## Official Dataset Provenance & Licence

- **Dataset:** AI4I 2020 Predictive Maintenance Dataset
- **Creator / Donor:** Stephan Matzka (HTW Berlin), 2020
- **Source:** UCI Machine Learning Repository — [https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
- **DOI:** `10.24432/C5HS5C`
- **Licence:** Creative Commons Attribution 4.0 International (**CC BY 4.0**)

Raw downloaded files (`data/raw/*.csv`, `data/raw/*.zip`) are excluded from Git tracking via `.gitignore` and reproduced cleanly using:

```powershell
.\.venv\Scripts\python.exe scripts\acquire_dataset.py
```

## Sample Files (`data/samples/`)

- `valid_sensor_batch.csv`: Clean sample batch matching the MachIntel sensor input schema for testing CSV import and batch predictions.
- `invalid_sensor_batch.csv`: Intentionally malformed CSV containing missing values, invalid numeric types, unsupported product types, and out-of-range readings to verify validation error reporting.
