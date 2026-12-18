"""Pydantic schemas for MachIntel REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProductType = Literal["L", "M", "H"]
RiskCategory = Literal["Low", "Moderate", "High", "Critical"]
SimulationScenario = Literal[
    "normal",
    "gradual_deterioration",
    "abnormal_conditions",
    "high_risk",
    "recovery",
]


class SensorObservationInput(BaseModel):
    equipment_id: str | None = Field(
        default=None,
        max_length=64,
        description="Optional equipment identifier (e.g., CNC-MILL-01)",
    )
    product_type: ProductType = Field(description="Product quality variant: L, M, or H")
    air_temp_k: float = Field(ge=250.0, le=360.0, description="Air temperature in Kelvin")
    process_temp_k: float = Field(ge=250.0, le=380.0, description="Process temperature in Kelvin")
    rotational_speed_rpm: float = Field(ge=0.0, le=10000.0, description="Rotational speed in RPM")
    torque_nm: float = Field(ge=0.0, le=200.0, description="Torque in Nm")
    tool_wear_min: float = Field(ge=0.0, le=500.0, description="Tool wear in minutes")

    @field_validator("equipment_id")
    @classmethod
    def clean_equipment_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class BatchPredictionRequest(BaseModel):
    observations: list[SensorObservationInput] = Field(min_length=1, max_length=2000)


class RecommendationItem(BaseModel):
    trigger_condition: str
    suggested_inspection: str
    priority: str
    explanation: str
    related_sensors: dict[str, float | str]
    threshold_provenance: str


class FeatureContributionItem(BaseModel):
    feature: str
    input_value: float | str
    baseline_value: float | str
    risk_delta: float


class PredictionResultResponse(BaseModel):
    prediction_id: int
    observation_id: int
    equipment_id: str | None
    predicted_failure: int
    model_risk_score: float
    risk_category: RiskCategory
    estimated_health_indicator: float
    priority_score: float
    is_simulated: bool
    source_type: str
    sensor_readings: dict[str, float | str]
    recommendations: list[RecommendationItem]
    local_explanations: list[FeatureContributionItem]
    prediction_timestamp: datetime
    model_version: str


class BatchPredictionResponse(BaseModel):
    total_processed: int
    high_or_critical_count: int
    predictions: list[PredictionResultResponse]


class CsvRowValidationError(BaseModel):
    row_number: int
    error: str


class CsvImportResponse(BaseModel):
    import_id: int
    filename: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicates_skipped: int
    validation_errors: list[CsvRowValidationError]
    predictions: list[PredictionResultResponse]


class PredictionListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[PredictionResultResponse]


class AlertItemResponse(BaseModel):
    alert_id: int
    prediction_id: int
    equipment_id: str | None
    severity: str
    title: str
    message: str
    is_acknowledged: bool
    is_simulated: bool
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    total_observations: int
    historical_observations: int
    simulated_observations: int
    registered_equipment_count: int
    risk_distribution: dict[str, int]
    low_risk_count: int
    moderate_risk_count: int
    high_risk_count: int
    critical_alert_count: int
    unacknowledged_alerts: int
    last_analysis_timestamp: datetime | None
    model_available: bool
    model_version: str | None
    average_health_indicator: float | None
    maintenance_priority_queue: list[PredictionResultResponse]
    recent_observations: list[PredictionResultResponse]


class SimulationStartRequest(BaseModel):
    scenario: SimulationScenario = "gradual_deterioration"
    equipment_id: str = Field(default="SIM-MILL-01", min_length=1, max_length=64)
    product_type: ProductType = "L"
    interval_ms: int = Field(default=1500, ge=300, le=10000)


class SimulationStatusResponse(BaseModel):
    session_uid: str | None
    status: str
    scenario: str | None
    equipment_id: str | None
    interval_ms: int | None
    records_generated: int
    started_at: datetime | None
    stopped_at: datetime | None
