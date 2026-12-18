"""Lightweight statistical data drift monitor comparing incoming sensors vs training stats."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.stats import ks_2samp


def compute_psi(expected_probs: list[float], actual_counts: np.ndarray, total_actual: int) -> float:
    """Population Stability Index using training histogram bin proportions."""
    eps = 1e-4
    psi = 0.0
    for idx, exp_p in enumerate(expected_probs):
        exp = max(float(exp_p), eps)
        act = max(float(actual_counts[idx]) / max(total_actual, 1), eps)
        psi += (act - exp) * math.log(act / exp)
    return round(float(psi), 4)


def assess_feature_drift(
    recent_observations: list[dict[str, float]],
    reference_stats: dict[str, Any],
    seed: int = 42,
) -> dict[str, Any]:
    """Compare incoming sensor distribution against reference training statistics.

    Method:
    - Population Stability Index (PSI) across the 10 training histogram bins.
      Thresholds: PSI < 0.10 (Stable), 0.10 <= PSI < 0.25 (Moderate Shift), PSI >= 0.25 (Significant Drift).
    - Approximate two-sample KS test against synthetic samples reconstructed from training bin edges/probs
      when sample size >= 20, providing a p-value indicator alongside mean z-shift.
    """
    numeric_ref = reference_stats.get("numeric", {})
    n_obs = len(recent_observations)
    if n_obs < 10 or not numeric_ref:
        return {
            "status": "insufficient_data",
            "sample_count": n_obs,
            "minimum_required": 10,
            "overall_drift_detected": False,
            "features": {},
            "note": (
                "At least 10 observations are required for distribution drift analysis. "
                "Drift checks monitor feature shift only and never auto-retrain the model."
            ),
        }

    rng = np.random.default_rng(seed)
    feature_reports: dict[str, dict[str, Any]] = {}
    any_significant = False

    for col, ref in numeric_ref.items():
        vals = np.array([float(row[col]) for row in recent_observations if col in row], dtype=float)
        if len(vals) < 10:
            continue

        edges = np.array(ref["hist_edges"], dtype=float)
        probs = np.array(ref["hist_probs"], dtype=float)
        probs = probs / max(probs.sum(), 1e-9)

        # Count incoming values inside training histogram edges (clipping extremes to outer bins)
        clipped = np.clip(vals, edges[0], edges[-1])
        actual_counts, _ = np.histogram(clipped, bins=edges)
        psi_val = compute_psi(probs.tolist(), actual_counts, len(vals))

        # Reconstruct reference sample from histogram for KS diagnostic
        ref_sample_size = 1000
        bin_indices = rng.choice(len(probs), size=ref_sample_size, p=probs)
        ref_sample = rng.uniform(edges[bin_indices], edges[bin_indices + 1])
        ks_stat, ks_p = ks_2samp(ref_sample, vals)

        incoming_mean = float(np.mean(vals))
        ref_mean = float(ref["mean"])
        ref_std = max(float(ref["std"]), 1e-6)
        z_shift = round((incoming_mean - ref_mean) / ref_std, 3)

        if psi_val >= 0.25 or abs(z_shift) >= 1.5:
            drift_level = "Significant Drift"
            any_significant = True
        elif psi_val >= 0.10 or abs(z_shift) >= 0.75:
            drift_level = "Moderate Shift"
        else:
            drift_level = "Stable"

        feature_reports[col] = {
            "reference_mean": round(ref_mean, 3),
            "reference_std": round(ref_std, 3),
            "incoming_mean": round(incoming_mean, 3),
            "incoming_std": round(float(np.std(vals)), 3),
            "mean_z_shift": z_shift,
            "psi": psi_val,
            "ks_statistic": round(float(ks_stat), 4),
            "ks_p_value": round(float(ks_p), 4),
            "drift_level": drift_level,
        }

    return {
        "status": "evaluated",
        "sample_count": n_obs,
        "overall_drift_detected": any_significant,
        "thresholds": {
            "psi_moderate": 0.10,
            "psi_significant": 0.25,
            "abs_z_moderate": 0.75,
            "abs_z_significant": 1.5,
        },
        "features": feature_reports,
        "note": (
            "Lightweight PSI & reconstructed-reference KS check against AI4I 2020 training split. "
            "Model retraining requires explicit offline validation and is never triggered automatically."
        ),
    }
