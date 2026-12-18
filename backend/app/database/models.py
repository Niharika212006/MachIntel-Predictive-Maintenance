"""SQLAlchemy ORM models for MachIntel SQLite persistence."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    equipment_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    product_type: Mapped[str] = mapped_column(String(4), nullable=False)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    observations: Mapped[list["SensorObservation"]] = relationship(back_populates="equipment")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="equipment")


class CsvImportHistory(Base):
    __tablename__ = "csv_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    invalid_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SimulationSession(Base):
    __tablename__ = "simulation_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    scenario: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    interval_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=1500)
    records_generated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelMetadataRecord(Base):
    __tablename__ = "model_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SensorObservation(Base):
    __tablename__ = "sensor_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    equipment_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id"), index=True, nullable=True)
    import_id: Mapped[int | None] = mapped_column(ForeignKey("csv_imports.id"), index=True, nullable=True)
    simulation_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("simulation_sessions.id"), index=True, nullable=True
    )
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="single", index=True, nullable=False)
    dedup_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)

    product_type: Mapped[str] = mapped_column(String(4), nullable=False)
    air_temp_k: Mapped[float] = mapped_column(Float, nullable=False)
    process_temp_k: Mapped[float] = mapped_column(Float, nullable=False)
    rotational_speed_rpm: Mapped[float] = mapped_column(Float, nullable=False)
    torque_nm: Mapped[float] = mapped_column(Float, nullable=False)
    tool_wear_min: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    equipment: Mapped["Equipment | None"] = relationship(back_populates="observations")
    prediction: Mapped["Prediction | None"] = relationship(back_populates="observation", uselist=False)


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    observation_id: Mapped[int] = mapped_column(
        ForeignKey("sensor_observations.id"), unique=True, index=True, nullable=False
    )
    equipment_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id"), index=True, nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_failure: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    health_indicator: Mapped[float] = mapped_column(Float, nullable=False)
    priority_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    explanations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    observation: Mapped["SensorObservation"] = relationship(back_populates="prediction")
    equipment: Mapped["Equipment | None"] = relationship(back_populates="predictions")
    alerts: Mapped[list["RiskAlert"]] = relationship(back_populates="prediction", cascade="all, delete-orphan")
    recommendations: Mapped[list["InspectionRecommendation"]] = relationship(
        back_populates="prediction", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_predictions_risk_cat_created", "risk_category", "created_at"),
    )


class RiskAlert(Base):
    __tablename__ = "risk_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), index=True, nullable=False)
    equipment_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id"), index=True, nullable=True)
    severity: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    prediction: Mapped["Prediction"] = relationship(back_populates="alerts")


class InspectionRecommendation(Base):
    __tablename__ = "inspection_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), index=True, nullable=False)
    trigger_condition: Mapped[str] = mapped_column(String(200), nullable=False)
    suggested_inspection: Mapped[str] = mapped_column(String(255), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    related_sensors_json: Mapped[str] = mapped_column(Text, nullable=False)
    threshold_provenance: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    prediction: Mapped["Prediction"] = relationship(back_populates="recommendations")
