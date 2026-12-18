"""Safe CSV import parsing and formula-injection-protected CSV export utilities."""

from __future__ import annotations

import csv
import io
from typing import Iterable

from backend.app.schemas.prediction import CsvRowValidationError, SensorObservationInput

REQUIRED_CSV_COLUMNS = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

COLUMN_ALIASES = {
    "type": "Type",
    "product_type": "Type",
    "product type": "Type",
    "air temperature [k]": "Air temperature [K]",
    "air_temp_k": "Air temperature [K]",
    "air_temperature_k": "Air temperature [K]",
    "process temperature [k]": "Process temperature [K]",
    "process_temp_k": "Process temperature [K]",
    "process_temperature_k": "Process temperature [K]",
    "rotational speed [rpm]": "Rotational speed [rpm]",
    "rotational_speed_rpm": "Rotational speed [rpm]",
    "torque [nm]": "Torque [Nm]",
    "torque_nm": "Torque [Nm]",
    "tool wear [min]": "Tool wear [min]",
    "tool_wear_min": "Tool wear [min]",
    "equipment_id": "equipment_id",
    "equipment id": "equipment_id",
    "product id": "equipment_id",
}

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection payloads during CSV export."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def parse_sensor_csv(
    raw_bytes: bytes,
    max_rows: int = 2000,
) -> tuple[list[SensorObservationInput], list[CsvRowValidationError], int]:
    """Parse and validate CSV sensor rows with row-level error diagnostics."""
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded.") from exc

    if not text.strip():
        raise ValueError("Uploaded CSV file is empty.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is missing a header row.")

    normalized_headers: dict[str, str] = {}
    for raw_header in reader.fieldnames:
        key = raw_header.strip().lower()
        if key in COLUMN_ALIASES:
            normalized_headers[raw_header] = COLUMN_ALIASES[key]

    present_canonical = set(normalized_headers.values())
    missing = [col for col in REQUIRED_CSV_COLUMNS if col not in present_canonical]
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

    valid_rows: list[SensorObservationInput] = []
    errors: list[CsvRowValidationError] = []
    total_rows = 0

    for idx, raw_row in enumerate(reader, start=2):
        total_rows += 1
        if total_rows > max_rows:
            raise ValueError(f"CSV exceeds maximum allowed batch size of {max_rows} data rows.")

        mapped: dict[str, str] = {}
        for orig_col, cell_val in raw_row.items():
            if orig_col in normalized_headers:
                mapped[normalized_headers[orig_col]] = (cell_val or "").strip()

        try:
            obs = SensorObservationInput(
                equipment_id=mapped.get("equipment_id") or None,
                product_type=mapped.get("Type", "").upper(),  # type: ignore[arg-type]
                air_temp_k=float(mapped["Air temperature [K]"]),
                process_temp_k=float(mapped["Process temperature [K]"]),
                rotational_speed_rpm=float(mapped["Rotational speed [rpm]"]),
                torque_nm=float(mapped["Torque [Nm]"]),
                tool_wear_min=float(mapped["Tool wear [min]"]),
            )
            valid_rows.append(obs)
        except Exception as exc:
            errors.append(CsvRowValidationError(row_number=idx, error=str(exc)))

    if total_rows == 0:
        raise ValueError("CSV contains a header row but no sensor data rows.")

    return valid_rows, errors, total_rows


def build_safe_csv_export(headers: list[str], rows: Iterable[list[object]]) -> str:
    """Serialize rows into CSV text with formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()
