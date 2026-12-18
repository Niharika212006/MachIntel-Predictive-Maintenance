"""Acquire the official UCI AI4I 2020 Predictive Maintenance Dataset."""

from __future__ import annotations

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

UCI_DATASET_URL = (
    "https://archive.ics.uci.edu/static/public/601/"
    "ai4i+2020+predictive+maintenance+dataset.zip"
)


def download_ai4i2020(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_target = output_dir / "ai4i2020.csv"
    zip_target = output_dir / "ai4i2020.zip"

    print(f"Downloading UCI AI4I 2020 dataset from {UCI_DATASET_URL}...")
    req = urllib.request.Request(
        UCI_DATASET_URL,
        headers={"User-Agent": "MachIntel-Dataset-Acquisition/1.0"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = resp.read()

    zip_target.write_bytes(payload)
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if not csv_names:
            raise RuntimeError(f"No CSV found inside downloaded archive: {zf.namelist()}")
        with zf.open(csv_names[0]) as src, csv_target.open("wb") as dst:
            dst.write(src.read())

    sha256 = hashlib.sha256(csv_target.read_bytes()).hexdigest()
    print(f"Saved {csv_target} ({csv_target.stat().st_size} bytes, SHA-256: {sha256})")
    return csv_target


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[1]
    download_ai4i2020(project_root / "data" / "raw")
