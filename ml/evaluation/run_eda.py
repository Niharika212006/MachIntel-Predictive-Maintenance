"""Exploratory Data Analysis for UCI AI4I 2020 Predictive Maintenance Dataset."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SENSOR_COLUMNS = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]
FAILURE_MODE_COLUMNS = ["TWF", "HDF", "PWF", "OSF", "RNF"]
TARGET_COLUMN = "Machine failure"


def compute_iqr_outliers(series: pd.Series) -> dict[str, float | int]:
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    mask = (series < lower) | (series > upper)
    return {
        "q1": round(q1, 4),
        "q3": round(q3, 4),
        "iqr": round(iqr, 4),
        "lower_fence": round(lower, 4),
        "upper_fence": round(upper, 4),
        "outlier_count": int(mask.sum()),
        "outlier_pct": round(float(mask.mean() * 100.0), 3),
    }


def run_eda(csv_path: Path, reports_dir: Path) -> dict:
    reports_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(csv_path)

    missing = {col: int(df[col].isna().sum()) for col in df.columns}
    duplicates_all = int(df.duplicated().sum())
    duplicates_features = int(
        df.duplicated(subset=["Type", *SENSOR_COLUMNS]).sum()
    )

    class_counts = df[TARGET_COLUMN].value_counts().sort_index().to_dict()
    total_rows = len(df)
    failure_count = int(class_counts.get(1, 0))
    healthy_count = int(class_counts.get(0, 0))

    failure_modes = {col: int(df[col].sum()) for col in FAILURE_MODE_COLUMNS}
    mode_sum = df[FAILURE_MODE_COLUMNS].sum(axis=1)
    failure_without_mode = int(((df[TARGET_COLUMN] == 1) & (mode_sum == 0)).sum())
    mode_without_failure = int(((df[TARGET_COLUMN] == 0) & (mode_sum > 0)).sum())

    numeric_cols = [*SENSOR_COLUMNS]
    distributions = {}
    outliers = {}
    outliers_in_failures = {}
    for col in numeric_cols:
        s = df[col]
        distributions[col] = {
            "mean": round(float(s.mean()), 4),
            "std": round(float(s.std()), 4),
            "min": round(float(s.min()), 4),
            "p05": round(float(s.quantile(0.05)), 4),
            "p25": round(float(s.quantile(0.25)), 4),
            "median": round(float(s.median()), 4),
            "p75": round(float(s.quantile(0.75)), 4),
            "p95": round(float(s.quantile(0.95)), 4),
            "p99": round(float(s.quantile(0.99)), 4),
            "max": round(float(s.max()), 4),
        }
        iqr_info = compute_iqr_outliers(s)
        outliers[col] = iqr_info
        out_mask = (s < iqr_info["lower_fence"]) | (s > iqr_info["upper_fence"])
        out_df = df.loc[out_mask, TARGET_COLUMN]
        outliers_in_failures[col] = {
            "total_outliers": int(out_mask.sum()),
            "failure_rate_among_outliers_pct": round(
                float(out_df.mean() * 100.0) if len(out_df) > 0 else 0.0, 2
            ),
        }

    # Physical derived checks
    df_derived = df.copy()
    df_derived["temp_diff_k"] = (
        df_derived["Process temperature [K]"] - df_derived["Air temperature [K]"]
    )
    df_derived["power_w"] = (
        df_derived["Torque [Nm]"]
        * df_derived["Rotational speed [rpm]"]
        * (2.0 * np.pi / 60.0)
    )
    df_derived["wear_torque"] = (
        df_derived["Tool wear [min]"] * df_derived["Torque [Nm]"]
    )

    corr_cols = [*SENSOR_COLUMNS, "temp_diff_k", "power_w", "wear_torque", TARGET_COLUMN]
    corr_matrix = df_derived[corr_cols].corr().round(4)

    group_means = (
        df_derived.groupby(TARGET_COLUMN)[
            [*SENSOR_COLUMNS, "temp_diff_k", "power_w", "wear_torque"]
        ]
        .agg(["mean", "median"])
        .round(4)
    )
    group_summary = {}
    for target_val in [0, 1]:
        group_summary[str(target_val)] = {
            col: {
                "mean": float(group_means.loc[target_val, (col, "mean")]),
                "median": float(group_means.loc[target_val, (col, "median")]),
            }
            for col in [*SENSOR_COLUMNS, "temp_diff_k", "power_w", "wear_torque"]
        }

    type_breakdown = {}
    for ptype, sub in df.groupby("Type"):
        type_breakdown[str(ptype)] = {
            "count": int(len(sub)),
            "pct": round(float(len(sub) / total_rows * 100.0), 2),
            "failures": int(sub[TARGET_COLUMN].sum()),
            "failure_rate_pct": round(float(sub[TARGET_COLUMN].mean() * 100.0), 2),
        }

    summary = {
        "rows": total_rows,
        "columns": list(df.columns),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "missing_values": missing,
        "duplicate_rows_exact": duplicates_all,
        "duplicate_rows_sensor_features": duplicates_features,
        "class_balance": {
            "healthy_0": healthy_count,
            "failure_1": failure_count,
            "failure_rate_pct": round(failure_count / total_rows * 100.0, 2),
            "imbalance_ratio": round(healthy_count / max(failure_count, 1), 2),
        },
        "failure_modes": failure_modes,
        "failure_without_mode_label": failure_without_mode,
        "mode_label_without_machine_failure": mode_without_failure,
        "product_type_breakdown": type_breakdown,
        "sensor_distributions": distributions,
        "iqr_outliers": outliers,
        "outliers_vs_failures": outliers_in_failures,
        "correlations_with_target": corr_matrix[TARGET_COLUMN].to_dict(),
        "group_comparison_by_failure": group_summary,
    }

    (reports_dir / "eda_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    # Generate diagnostic plots
    plt.style.use("dark_background")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].bar(["Normal (0)", "Failure (1)"], [healthy_count, failure_count], color=["#22c55e", "#ef4444"])
    axes[0].set_title("Machine Failure Class Distribution")
    axes[0].set_ylabel("Observation Count")
    for idx, val in enumerate([healthy_count, failure_count]):
        axes[0].text(idx, val + 120, f"{val} ({val/total_rows*100:.2f}%)", ha="center", fontsize=9)

    mode_names = list(failure_modes.keys())
    mode_vals = list(failure_modes.values())
    axes[1].bar(mode_names, mode_vals, color="#f59e0b")
    axes[1].set_title("Failure Sub-Mode Counts (Non-Exclusive)")
    axes[1].set_ylabel("Count")
    for idx, val in enumerate(mode_vals):
        axes[1].text(idx, val + 3, str(val), ha="center", fontsize=9)
    fig.tight_layout()
    fig.savefig(reports_dir / "eda_class_and_modes.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 6.5))
    im = ax.imshow(corr_matrix.values, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr_cols)))
    ax.set_yticks(range(len(corr_cols)))
    short_labels = [
        "Air Temp", "Proc Temp", "RPM", "Torque", "Tool Wear",
        "Temp Diff", "Power (W)", "Wear*Torque", "Failure"
    ]
    ax.set_xticklabels(short_labels, rotation=40, ha="right", fontsize=8.5)
    ax.set_yticklabels(short_labels, fontsize=8.5)
    for i in range(len(corr_cols)):
        for j in range(len(corr_cols)):
            ax.text(j, i, f"{corr_matrix.values[i, j]:.2f}", ha="center", va="center", fontsize=7.5, color="white")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    ax.set_title("Sensor & Derived Feature Correlation Matrix")
    fig.tight_layout()
    fig.savefig(reports_dir / "eda_correlation_heatmap.png", dpi=150)
    plt.close(fig)

    return summary


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    res = run_eda(root / "data" / "raw" / "ai4i2020.csv", root / "reports")
    print(json.dumps({k: res[k] for k in ["rows", "class_balance", "failure_modes", "product_type_breakdown"]}, indent=2))
