"""Rule-based inspection recommendation engine (independent of generative AI)."""

from __future__ import annotations

import math

from backend.app.schemas.prediction import RecommendationItem, SensorObservationInput

# Threshold sources:
# - AI4I 2020 quantiles (p95/p99) and physical failure conditions from Matzka (2020).
# - Operational fallback thresholds for ML score escalation.

OVERSTRAIN_LIMIT_BY_TYPE = {
    "L": 11000.0,  # AI4I 2020 documented OSF threshold for L product type (min * Nm)
    "M": 12000.0,  # AI4I 2020 documented OSF threshold for M product type (min * Nm)
    "H": 13000.0,  # AI4I 2020 documented OSF threshold for H product type (min * Nm)
}


def generate_recommendations(
    obs: SensorObservationInput,
    risk_score: float,
    risk_category: str,
) -> list[RecommendationItem]:
    """Evaluate deterministic engineering sensor rules and return inspection suggestions."""
    temp_diff = obs.process_temp_k - obs.air_temp_k
    power_w = obs.torque_nm * obs.rotational_speed_rpm * (2.0 * math.pi / 60.0)
    wear_torque = obs.tool_wear_min * obs.torque_nm
    overstrain_limit = OVERSTRAIN_LIMIT_BY_TYPE.get(obs.product_type, 11000.0)

    recommendations: list[RecommendationItem] = []

    # Rule 1: Elevated process temperature (Dataset p95 = 312.5 K)
    if obs.process_temp_k >= 312.5:
        recommendations.append(
            RecommendationItem(
                trigger_condition=f"Process temperature >= 312.5 K (observed {obs.process_temp_k:.1f} K)",
                suggested_inspection="Inspect thermal management, spindle lubrication, and coolant flow.",
                priority="High" if obs.process_temp_k >= 313.2 else "Medium",
                explanation=(
                    "Process temperature exceeds the 95th percentile of the reference AI4I 2020 "
                    "distribution (312.5 K), indicating elevated thermal load."
                ),
                related_sensors={
                    "Process temperature [K]": round(obs.process_temp_k, 2),
                    "Air temperature [K]": round(obs.air_temp_k, 2),
                },
                threshold_provenance="AI4I 2020 p95 (312.5 K)",
            )
        )

    # Rule 2: Reduced heat dissipation gradient (AI4I HDF condition: delta T < 8.6 K & RPM < 1380)
    if temp_diff < 8.6:
        priority = "Critical" if obs.rotational_speed_rpm < 1380.0 else "High"
        recommendations.append(
            RecommendationItem(
                trigger_condition=(
                    f"Low process-to-air temperature differential (< 8.6 K; observed {temp_diff:.2f} K)"
                ),
                suggested_inspection="Inspect the cooling system, heat exchanger airflow, and ambient ventilation.",
                priority=priority,
                explanation=(
                    "When process-to-air temperature differential drops below 8.6 K—especially at "
                    "rotational speeds below 1380 rpm—heat dissipation capacity degrades sharply."
                ),
                related_sensors={
                    "Temp diff [K]": round(temp_diff, 2),
                    "Rotational speed [rpm]": round(obs.rotational_speed_rpm, 1),
                },
                threshold_provenance="AI4I 2020 HDF rule (delta T < 8.6 K)",
            )
        )

    # Rule 3: Abnormal rotational speed (Dataset p05 = 1332 rpm, p95 = 1868 rpm)
    if obs.rotational_speed_rpm < 1332.0 or obs.rotational_speed_rpm > 1868.0:
        direction = "below 1332 rpm" if obs.rotational_speed_rpm < 1332.0 else "above 1868 rpm"
        recommendations.append(
            RecommendationItem(
                trigger_condition=f"Rotational speed {direction} (observed {obs.rotational_speed_rpm:.0f} rpm)",
                suggested_inspection="Verify rotational speed settings, spindle drive controller, and feed load.",
                priority="Medium",
                explanation=(
                    "Spindle rotational speed lies outside the central 90% operating band of the "
                    "reference dataset (1332–1868 rpm), which can trigger low-speed heat accumulation or power spikes."
                ),
                related_sensors={
                    "Rotational speed [rpm]": round(obs.rotational_speed_rpm, 1),
                    "Power [W]": round(power_w, 1),
                },
                threshold_provenance="AI4I 2020 p05-p95 band (1332-1868 rpm)",
            )
        )

    # Rule 4: High torque (Dataset p95 = 56.1 Nm; IQR upper fence = 67.2 Nm where 90.6% failed)
    if obs.torque_nm >= 56.1:
        recommendations.append(
            RecommendationItem(
                trigger_condition=f"High mechanical torque >= 56.1 Nm (observed {obs.torque_nm:.1f} Nm)",
                suggested_inspection="Review mechanical load conditions, cutting depth, and chuck/workpiece alignment.",
                priority="Critical" if obs.torque_nm >= 67.2 else "High",
                explanation=(
                    "Torque exceeds the 95th percentile (56.1 Nm). In AI4I 2020 EDA, observations above "
                    "the upper IQR fence (67.2 Nm) exhibited a >90% failure association."
                ),
                related_sensors={
                    "Torque [Nm]": round(obs.torque_nm, 2),
                    "Power [W]": round(power_w, 1),
                },
                threshold_provenance="AI4I 2020 p95 (56.1 Nm) / IQR fence (67.2 Nm)",
            )
        )

    # Rule 5: Excessive tool wear (Dataset p95 = 206 min; TWF region ~200-240 min)
    if obs.tool_wear_min >= 200.0:
        recommendations.append(
            RecommendationItem(
                trigger_condition=f"Excessive tool wear >= 200 min (observed {obs.tool_wear_min:.0f} min)",
                suggested_inspection="Inspect cutting tool edge wear and schedule preventive tool replacement.",
                priority="Critical" if obs.tool_wear_min >= 220.0 else "High",
                explanation=(
                    "Tool wear approaches or enters the 200–240 minute wear-out zone where Tool Wear "
                    "Failure (TWF) and Overstrain Failure risk escalate."
                ),
                related_sensors={
                    "Tool wear [min]": round(obs.tool_wear_min, 1),
                    "Product type": obs.product_type,
                },
                threshold_provenance="AI4I 2020 TWF zone (200-240 min)",
            )
        )

    # Rule 6: Combined abnormal operating conditions (Overstrain & Power envelope)
    if wear_torque >= overstrain_limit or power_w < 3500.0 or power_w > 9000.0:
        conditions = []
        if wear_torque >= overstrain_limit:
            conditions.append(f"wear*torque {wear_torque:.0f} >= {overstrain_limit:.0f} ({obs.product_type})")
        if power_w < 3500.0 or power_w > 9000.0:
            conditions.append(f"mechanical power {power_w:.0f} W outside 3500-9000 W envelope")
        recommendations.append(
            RecommendationItem(
                trigger_condition="Combined operating stress: " + "; ".join(conditions),
                suggested_inspection="Examine combined equipment operating conditions, tool load, and drive power stability.",
                priority="Critical",
                explanation=(
                    "Combined sensor interactions exceed safe mechanical overstrain or shaft power envelopes "
                    "documented for this equipment class."
                ),
                related_sensors={
                    "Wear*Torque [min*Nm]": round(wear_torque, 1),
                    "Power [W]": round(power_w, 1),
                },
                threshold_provenance="AI4I 2020 OSF & PWF limits",
            )
        )

    # Fallback rule when ML model flags elevated risk without a specific deterministic threshold firing
    if not recommendations and risk_category in {"Moderate", "High", "Critical"}:
        recommendations.append(
            RecommendationItem(
                trigger_condition=(
                    f"Elevated ML model risk score ({risk_score:.3f}, category: {risk_category})"
                ),
                suggested_inspection="Examine equipment operating conditions and verify sensor calibration during next check.",
                priority="High" if risk_category in {"High", "Critical"} else "Medium",
                explanation=(
                    "Although no single univariate threshold breached, the multivariable ML risk model "
                    "detected an elevated risk pattern across combined sensor readings."
                ),
                related_sensors={
                    "Model risk score": round(risk_score, 4),
                    "Torque [Nm]": round(obs.torque_nm, 2),
                    "Tool wear [min]": round(obs.tool_wear_min, 1),
                },
                threshold_provenance="ML risk category escalation",
            )
        )

    if not recommendations:
        recommendations.append(
            RecommendationItem(
                trigger_condition="All monitored sensors within nominal operating bounds",
                suggested_inspection="Continue routine scheduled condition-based monitoring.",
                priority="Low",
                explanation="Sensor readings and model risk score remain in the nominal Low-risk region.",
                related_sensors={
                    "Model risk score": round(risk_score, 4),
                    "Temp diff [K]": round(temp_diff, 2),
                },
                threshold_provenance="Nominal operating range",
            )
        )

    return recommendations
