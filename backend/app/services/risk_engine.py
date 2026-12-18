"""Equipment Health, ML Inference, Local Explanation, and Priority Ranking Engine."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.schemas.prediction import (  # noqa: E402
    FeatureContributionItem,
    RecommendationItem,
    RiskCategory,
    SensorObservationInput,
)
from backend.app.services.recommendations import generate_recommendations  # noqa: E402

logger = logging.getLogger("machintel.risk_engine")

CATEGORY_WEIGHTS = {
    "Low": 0.0,
    "Moderate": 10.0,
    "High": 20.0,
    "Critical": 30.0,
}


def observation_to_df_row(obs: SensorObservationInput) -> dict[str, Any]:
    return {
        "Type": obs.product_type,
        "Air temperature [K]": float(obs.air_temp_k),
        "Process temperature [K]": float(obs.process_temp_k),
        "Rotational speed [rpm]": float(obs.rotational_speed_rpm),
        "Torque [Nm]": float(obs.torque_nm),
        "Tool wear [min]": float(obs.tool_wear_min),
    }


class RiskAssessmentEngine:
    """Loads versioned ML pipeline artifact and scores equipment observations."""

    def __init__(self, model_path: Path) -> None:
        self.model_path = model_path
        self.bundle: dict[str, Any] | None = None
        self.load_error: str | None = None
        self.reload()

    @property
    def is_available(self) -> bool:
        return self.bundle is not None

    @property
    def model_version(self) -> str:
        if self.bundle is None:
            return "unavailable"
        return str(self.bundle.get("model_version", "unknown"))

    @property
    def threshold(self) -> float:
        if self.bundle is None:
            return 0.5
        return float(self.bundle.get("threshold", 0.5))

    @property
    def metadata(self) -> dict[str, Any]:
        if self.bundle is None:
            return {}
        return dict(self.bundle.get("metadata", {}))

    @property
    def reference_stats(self) -> dict[str, Any]:
        if self.bundle is None:
            return {}
        return dict(self.bundle.get("reference_stats", {}))

    def reload(self) -> bool:
        try:
            if not self.model_path.exists():
                self.bundle = None
                self.load_error = f"Model artifact not found at {self.model_path}"
                logger.warning(self.load_error)
                return False
            loaded = joblib.load(self.model_path)
            if not isinstance(loaded, dict) or "model" not in loaded:
                raise ValueError("Invalid model artifact bundle format")
            self.bundle = loaded
            self.load_error = None
            logger.info("Loaded ML model artifact %s", self.model_version)
            return True
        except Exception as exc:
            self.bundle = None
            self.load_error = f"Failed to load model artifact: {exc}"
            logger.exception("Model load failed")
            return False

    def classify_risk(self, risk_score: float) -> RiskCategory:
        boundaries = (self.bundle or {}).get("risk_boundaries", {})
        low_max = float(boundaries.get("low_max", 0.04))
        moderate_max = float(boundaries.get("moderate_max", self.threshold))
        critical_min = float(boundaries.get("critical_min", 0.50))

        if risk_score >= critical_min:
            return "Critical"
        if risk_score >= moderate_max:
            return "High"
        if risk_score >= low_max:
            return "Moderate"
        return "Low"

    def _baseline_row(self) -> dict[str, Any]:
        numeric_stats = self.reference_stats.get("numeric", {})
        cat_stats = self.reference_stats.get("categorical", {}).get("Type", {})
        mode_type = max(cat_stats.items(), key=lambda kv: kv[1])[0] if cat_stats else "L"
        return {
            "Type": mode_type,
            "Air temperature [K]": float(numeric_stats.get("Air temperature [K]", {}).get("median", 300.1)),
            "Process temperature [K]": float(numeric_stats.get("Process temperature [K]", {}).get("median", 310.1)),
            "Rotational speed [rpm]": float(numeric_stats.get("Rotational speed [rpm]", {}).get("median", 1503.0)),
            "Torque [Nm]": float(numeric_stats.get("Torque [Nm]", {}).get("median", 40.1)),
            "Tool wear [min]": float(numeric_stats.get("Tool wear [min]", {}).get("median", 108.0)),
        }

    def explain_local_batch(
        self,
        rows: list[dict[str, Any]],
        base_risks: list[float],
    ) -> list[list[FeatureContributionItem]]:
        """Compute deterministic leave-one-feature-out risk deltas vs training median baseline."""
        if not self.is_available or not rows:
            return [[] for _ in rows]

        model = self.bundle["model"]
        baseline = self._baseline_row()
        feature_names = list(baseline.keys())

        perturbed_rows: list[dict[str, Any]] = []
        for row in rows:
            for feat in feature_names:
                mod = dict(row)
                mod[feat] = baseline[feat]
                perturbed_rows.append(mod)

        perturbed_df = pd.DataFrame(perturbed_rows)
        perturbed_probs = model.predict_proba(perturbed_df)[:, 1]

        all_explanations: list[list[FeatureContributionItem]] = []
        num_feats = len(feature_names)
        for row_idx, row in enumerate(rows):
            orig_risk = base_risks[row_idx]
            items: list[FeatureContributionItem] = []
            start = row_idx * num_feats
            for f_idx, feat in enumerate(feature_names):
                alt_prob = float(perturbed_probs[start + f_idx])
                delta = round(orig_risk - alt_prob, 4)
                items.append(
                    FeatureContributionItem(
                        feature=feat,
                        input_value=row[feat],
                        baseline_value=baseline[feat],
                        risk_delta=delta,
                    )
                )
            items.sort(key=lambda item: abs(item.risk_delta), reverse=True)
            all_explanations.append(items)
        return all_explanations

    def compute_priority_score(
        self,
        risk_score: float,
        risk_category: RiskCategory,
        recommendations: list[RecommendationItem],
        prior_high_alerts: int = 0,
    ) -> float:
        """Rank maintenance urgency (0-100) using risk score, category, rules, and equipment history."""
        score_component = risk_score * 55.0
        cat_component = CATEGORY_WEIGHTS.get(risk_category, 0.0)

        critical_rules = sum(1 for r in recommendations if r.priority == "Critical")
        high_rules = sum(1 for r in recommendations if r.priority == "High")
        sensor_bonus = min(10.0, critical_rules * 5.0 + high_rules * 2.5)
        history_bonus = min(5.0, float(prior_high_alerts) * 1.25)

        return round(min(100.0, score_component + cat_component + sensor_bonus + history_bonus), 2)

    def evaluate_batch(
        self,
        observations: list[SensorObservationInput],
        prior_alerts_by_equipment: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.is_available:
            raise RuntimeError(self.load_error or "ML model artifact is not available")
        if not observations:
            return []

        model = self.bundle["model"]
        rows = [observation_to_df_row(obs) for obs in observations]
        df = pd.DataFrame(rows)
        probs = [float(p) for p in model.predict_proba(df)[:, 1]]
        explanations_list = self.explain_local_batch(rows, probs)
        history_map = prior_alerts_by_equipment or {}

        results: list[dict[str, Any]] = []
        for idx, obs in enumerate(observations):
            risk_score = round(min(1.0, max(0.0, probs[idx])), 4)
            predicted_failure = 1 if risk_score >= self.threshold else 0
            risk_category = self.classify_risk(risk_score)
            health_indicator = round(max(0.0, min(100.0, (1.0 - risk_score) * 100.0)), 2)
            recs = generate_recommendations(obs, risk_score, risk_category)
            prior_count = history_map.get(obs.equipment_id or "", 0)
            priority_score = self.compute_priority_score(
                risk_score, risk_category, recs, prior_high_alerts=prior_count
            )
            results.append(
                {
                    "predicted_failure": predicted_failure,
                    "risk_score": risk_score,
                    "risk_category": risk_category,
                    "health_indicator": health_indicator,
                    "priority_score": priority_score,
                    "recommendations": recs,
                    "local_explanations": explanations_list[idx],
                    "sensor_readings": rows[idx],
                    "model_version": self.model_version,
                }
            )
        return results
