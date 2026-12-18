"""Transaction-safe SQLite repository functions for MachIntel."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session, joinedload

from backend.app.database.models import (
    CsvImportHistory,
    Equipment,
    InspectionRecommendation,
    ModelMetadataRecord,
    Prediction,
    RiskAlert,
    SensorObservation,
    SimulationSession,
)
from backend.app.schemas.prediction import (
    AlertItemResponse,
    FeatureContributionItem,
    PredictionResultResponse,
    RecommendationItem,
    SensorObservationInput,
)


def compute_row_dedup_hash(obs: SensorObservationInput, source_type: str) -> str:
    payload = (
        f"{source_type}|{obs.equipment_id or ''}|{obs.product_type}|"
        f"{obs.air_temp_k:.4f}|{obs.process_temp_k:.4f}|{obs.rotational_speed_rpm:.2f}|"
        f"{obs.torque_nm:.4f}|{obs.tool_wear_min:.2f}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get_or_create_equipment(
    db: Session,
    equipment_code: str | None,
    product_type: str,
) -> Equipment | None:
    if not equipment_code:
        return None
    stmt = select(Equipment).where(Equipment.equipment_code == equipment_code)
    eq = db.execute(stmt).scalar_one_or_none()
    if eq is None:
        eq = Equipment(
            equipment_code=equipment_code,
            product_type=product_type,
            name=f"Asset {equipment_code}",
        )
        db.add(eq)
        db.flush()
    elif eq.product_type != product_type:
        eq.product_type = product_type
        eq.updated_at = datetime.now(timezone.utc)
    return eq


def get_prior_high_alert_counts(db: Session, equipment_codes: list[str]) -> dict[str, int]:
    codes = [c for c in set(equipment_codes) if c]
    if not codes:
        return {}
    stmt = (
        select(Equipment.equipment_code, func.count(Prediction.id))
        .join(Prediction, Prediction.equipment_id == Equipment.id)
        .where(
            Equipment.equipment_code.in_(codes),
            Prediction.risk_category.in_(["High", "Critical"]),
        )
        .group_by(Equipment.equipment_code)
    )
    return {code: int(cnt) for code, cnt in db.execute(stmt).all()}


def register_model_metadata(db: Session, metadata: dict[str, Any]) -> None:
    version = str(metadata.get("model_version", "unknown"))
    existing = db.execute(
        select(ModelMetadataRecord).where(ModelMetadataRecord.model_version == version)
    ).scalar_one_or_none()
    if existing is not None:
        return
    rec = ModelMetadataRecord(
        model_version=version,
        algorithm=str(metadata.get("selected_model_family", "unknown")),
        threshold=float(metadata.get("selected_threshold", 0.5)),
        metrics_json=json.dumps(metadata.get("held_out_test_metrics", {})),
    )
    db.add(rec)
    db.commit()


def persist_predictions_batch(
    db: Session,
    observations: list[SensorObservationInput],
    evaluations: list[dict[str, Any]],
    source_type: str = "single",
    is_simulated: bool = False,
    import_id: int | None = None,
    simulation_session_id: int | None = None,
) -> list[PredictionResultResponse]:
    """Persist observations, predictions, alerts, and recommendations in one atomic transaction."""
    responses: list[PredictionResultResponse] = []
    created_preds: list[tuple[Prediction, SensorObservation, Equipment | None, dict[str, Any]]] = []

    for obs, eval_res in zip(observations, evaluations):
        eq = get_or_create_equipment(db, obs.equipment_id, obs.product_type)
        obs_row = SensorObservation(
            equipment_id=eq.id if eq else None,
            import_id=import_id,
            simulation_session_id=simulation_session_id,
            is_simulated=is_simulated,
            source_type=source_type,
            dedup_hash=compute_row_dedup_hash(obs, source_type),
            product_type=obs.product_type,
            air_temp_k=obs.air_temp_k,
            process_temp_k=obs.process_temp_k,
            rotational_speed_rpm=obs.rotational_speed_rpm,
            torque_nm=obs.torque_nm,
            tool_wear_min=obs.tool_wear_min,
        )
        db.add(obs_row)
        db.flush()

        explanations_payload = [e.model_dump() for e in eval_res["local_explanations"]]
        pred_row = Prediction(
            observation_id=obs_row.id,
            equipment_id=eq.id if eq else None,
            model_version=eval_res["model_version"],
            predicted_failure=eval_res["predicted_failure"],
            risk_score=eval_res["risk_score"],
            risk_category=eval_res["risk_category"],
            health_indicator=eval_res["health_indicator"],
            priority_score=eval_res["priority_score"],
            explanations_json=json.dumps(explanations_payload),
        )
        db.add(pred_row)
        db.flush()

        if eval_res["risk_category"] in {"High", "Critical"}:
            target_label = obs.equipment_id or f"Obs #{obs_row.id}"
            sim_tag = " [SIMULATED]" if is_simulated else ""
            alert = RiskAlert(
                prediction_id=pred_row.id,
                equipment_id=eq.id if eq else None,
                severity=eval_res["risk_category"],
                title=f"{eval_res['risk_category']} Risk: {target_label}{sim_tag}",
                message=(
                    f"Model risk score {eval_res['risk_score']:.3f} "
                    f"(Torque {obs.torque_nm:.1f} Nm, Wear {obs.tool_wear_min:.0f} min, "
                    f"RPM {obs.rotational_speed_rpm:.0f})."
                ),
            )
            db.add(alert)

        for rec in eval_res["recommendations"]:
            rec_row = InspectionRecommendation(
                prediction_id=pred_row.id,
                trigger_condition=rec.trigger_condition,
                suggested_inspection=rec.suggested_inspection,
                priority=rec.priority,
                explanation=rec.explanation,
                related_sensors_json=json.dumps(rec.related_sensors),
                threshold_provenance=rec.threshold_provenance,
            )
            db.add(rec_row)

        created_preds.append((pred_row, obs_row, eq, eval_res))

    db.commit()

    for pred_row, obs_row, eq, eval_res in created_preds:
        responses.append(
            PredictionResultResponse(
                prediction_id=pred_row.id,
                observation_id=obs_row.id,
                equipment_id=eq.equipment_code if eq else None,
                predicted_failure=pred_row.predicted_failure,
                model_risk_score=pred_row.risk_score,
                risk_category=pred_row.risk_category,  # type: ignore[arg-type]
                estimated_health_indicator=pred_row.health_indicator,
                priority_score=pred_row.priority_score,
                is_simulated=obs_row.is_simulated,
                source_type=obs_row.source_type,
                sensor_readings=eval_res["sensor_readings"],
                recommendations=eval_res["recommendations"],
                local_explanations=eval_res["local_explanations"],
                prediction_timestamp=pred_row.created_at,
                model_version=pred_row.model_version,
            )
        )
    return responses


def prediction_orm_to_schema(pred: Prediction) -> PredictionResultResponse:
    obs = pred.observation
    sensor_readings = {
        "Type": obs.product_type,
        "Air temperature [K]": obs.air_temp_k,
        "Process temperature [K]": obs.process_temp_k,
        "Rotational speed [rpm]": obs.rotational_speed_rpm,
        "Torque [Nm]": obs.torque_nm,
        "Tool wear [min]": obs.tool_wear_min,
    }
    recs = [
        RecommendationItem(
            trigger_condition=r.trigger_condition,
            suggested_inspection=r.suggested_inspection,
            priority=r.priority,
            explanation=r.explanation,
            related_sensors=json.loads(r.related_sensors_json),
            threshold_provenance=r.threshold_provenance,
        )
        for r in pred.recommendations
    ]
    raw_exp = json.loads(pred.explanations_json) if pred.explanations_json else []
    exps = [FeatureContributionItem(**item) for item in raw_exp]
    return PredictionResultResponse(
        prediction_id=pred.id,
        observation_id=obs.id,
        equipment_id=pred.equipment.equipment_code if pred.equipment else None,
        predicted_failure=pred.predicted_failure,
        model_risk_score=pred.risk_score,
        risk_category=pred.risk_category,  # type: ignore[arg-type]
        estimated_health_indicator=pred.health_indicator,
        priority_score=pred.priority_score,
        is_simulated=obs.is_simulated,
        source_type=obs.source_type,
        sensor_readings=sensor_readings,
        recommendations=recs,
        local_explanations=exps,
        prediction_timestamp=pred.created_at,
        model_version=pred.model_version,
    )


def query_predictions(
    db: Session,
    limit: int = 50,
    offset: int = 0,
    risk_category: str | None = None,
    equipment_id: str | None = None,
    search: str | None = None,
    source_type: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> tuple[int, list[PredictionResultResponse]]:
    base = (
        select(Prediction)
        .join(Prediction.observation)
        .outerjoin(Prediction.equipment)
        .options(
            joinedload(Prediction.observation),
            joinedload(Prediction.equipment),
            joinedload(Prediction.recommendations),
        )
    )
    count_stmt = select(func.count(Prediction.id)).join(Prediction.observation).outerjoin(Prediction.equipment)

    filters = []
    if risk_category and risk_category != "All":
        filters.append(Prediction.risk_category == risk_category)
    if equipment_id:
        filters.append(Equipment.equipment_code == equipment_id)
    if source_type and source_type != "all":
        filters.append(SensorObservation.source_type == source_type)
    if is_simulated is not None:
        filters.append(SensorObservation.is_simulated == is_simulated)
    if date_from is not None:
        filters.append(Prediction.created_at >= date_from)
    if date_to is not None:
        filters.append(Prediction.created_at <= date_to)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            (Equipment.equipment_code.ilike(term))
            | (Prediction.risk_category.ilike(term))
            | (SensorObservation.product_type.ilike(term))
            | (SensorObservation.source_type.ilike(term))
        )

    for cond in filters:
        base = base.where(cond)
        count_stmt = count_stmt.where(cond)

    total = int(db.execute(count_stmt).scalar_one())

    sort_map = {
        "created_at": Prediction.created_at,
        "risk_score": Prediction.risk_score,
        "priority_score": Prediction.priority_score,
        "health_indicator": Prediction.health_indicator,
        "id": Prediction.id,
    }
    sort_col = sort_map.get(sort_by, Prediction.created_at)
    order_expr = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)

    rows = (
        db.execute(base.order_by(order_expr, desc(Prediction.id)).offset(offset).limit(limit))
        .unique()
        .scalars()
        .all()
    )
    return total, [prediction_orm_to_schema(p) for p in rows]


def get_prediction_by_id(db: Session, prediction_id: int) -> PredictionResultResponse | None:
    stmt = (
        select(Prediction)
        .options(
            joinedload(Prediction.observation),
            joinedload(Prediction.equipment),
            joinedload(Prediction.recommendations),
        )
        .where(Prediction.id == prediction_id)
    )
    pred = db.execute(stmt).unique().scalar_one_or_none()
    return prediction_orm_to_schema(pred) if pred else None


def query_alerts(
    db: Session,
    limit: int = 50,
    severity: str | None = None,
    unacknowledged_only: bool = False,
) -> list[AlertItemResponse]:
    stmt = (
        select(RiskAlert, Equipment.equipment_code, SensorObservation.is_simulated)
        .join(Prediction, RiskAlert.prediction_id == Prediction.id)
        .join(SensorObservation, Prediction.observation_id == SensorObservation.id)
        .outerjoin(Equipment, RiskAlert.equipment_id == Equipment.id)
    )
    if severity and severity != "All":
        stmt = stmt.where(RiskAlert.severity == severity)
    if unacknowledged_only:
        stmt = stmt.where(RiskAlert.is_acknowledged.is_(False))

    rows = db.execute(stmt.order_by(desc(RiskAlert.created_at)).limit(limit)).all()
    return [
        AlertItemResponse(
            alert_id=alert.id,
            prediction_id=alert.prediction_id,
            equipment_id=eq_code,
            severity=alert.severity,
            title=alert.title,
            message=alert.message,
            is_acknowledged=alert.is_acknowledged,
            is_simulated=bool(is_sim),
            created_at=alert.created_at,
        )
        for alert, eq_code, is_sim in rows
    ]


def create_csv_import_record(
    db: Session,
    filename: str,
    file_hash: str,
    total_rows: int,
    valid_rows: int,
    invalid_rows: int,
    duplicates_skipped: int,
) -> CsvImportHistory:
    rec = CsvImportHistory(
        filename=filename,
        file_hash=file_hash,
        total_rows=total_rows,
        valid_rows=valid_rows,
        invalid_rows=invalid_rows,
        duplicates_skipped=duplicates_skipped,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def create_simulation_session(
    db: Session,
    session_uid: str,
    scenario: str,
    interval_ms: int,
) -> SimulationSession:
    sim = SimulationSession(
        session_uid=session_uid,
        scenario=scenario,
        status="running",
        interval_ms=interval_ms,
        records_generated=0,
    )
    db.add(sim)
    db.commit()
    db.refresh(sim)
    return sim


def update_simulation_session_stop(
    db: Session,
    session_uid: str | None,
    records_generated: int,
    status: str = "stopped",
) -> None:
    if not session_uid:
        return
    sim = db.execute(
        select(SimulationSession).where(SimulationSession.session_uid == session_uid)
    ).scalar_one_or_none()
    if sim is not None:
        sim.status = status
        sim.records_generated = records_generated
        if status == "stopped":
            sim.stopped_at = datetime.now(timezone.utc)
        db.commit()
