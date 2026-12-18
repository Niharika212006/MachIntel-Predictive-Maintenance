"""FastAPI REST API routes for MachIntel."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.database.models import (
    Equipment,
    InspectionRecommendation,
    Prediction,
    RiskAlert,
    SensorObservation,
)
from backend.app.schemas.prediction import (
    AlertItemResponse,
    BatchPredictionRequest,
    BatchPredictionResponse,
    CsvImportResponse,
    DashboardSummaryResponse,
    PredictionListResponse,
    PredictionResultResponse,
    SensorObservationInput,
    SimulationStartRequest,
    SimulationStatusResponse,
)
from backend.app.services.csv_utils import build_safe_csv_export, parse_sensor_csv
from backend.app.services.drift_monitor import assess_feature_drift
from backend.app.services.persistence import (
    compute_row_dedup_hash,
    create_csv_import_record,
    create_simulation_session,
    get_prediction_by_id,
    get_prior_high_alert_counts,
    persist_predictions_batch,
    prediction_orm_to_schema,
    query_alerts,
    query_predictions,
    update_simulation_session_stop,
)

logger = logging.getLogger("machintel.api")
router = APIRouter()


def get_db(request: Request):
    yield from request.app.state.db_manager.get_session()


def get_engine(request: Request):
    return request.app.state.risk_engine


def get_simulator(request: Request):
    return request.app.state.simulator


@router.get("/health", tags=["System"])
def health_check(request: Request, db: Session = Depends(get_db)):
    engine = get_engine(request)
    db_ok = True
    try:
        db.execute(select(func.count(Prediction.id))).scalar_one()
    except Exception:
        db_ok = False
    return {
        "status": "ok" if (db_ok and engine.is_available) else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "database_connected": db_ok,
        "model_available": engine.is_available,
        "model_version": engine.model_version,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/api/v1/model/info", tags=["Model"])
def get_model_info(request: Request):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact is currently unavailable.",
        )
    meta = engine.metadata
    return {
        "model_version": engine.model_version,
        "selected_model_family": meta.get("selected_model_family"),
        "calibration": meta.get("calibration_comparison_on_val", {}).get("selected_calibration"),
        "threshold": engine.threshold,
        "risk_boundaries": meta.get("risk_boundaries"),
        "trained_at_utc": meta.get("trained_at_utc"),
        "dataset": meta.get("dataset"),
        "feature_engineering": meta.get("feature_engineering"),
        "global_permutation_importance": meta.get("global_permutation_importance"),
        "calibration_note": meta.get("calibration_comparison_on_val", {}).get("note"),
    }


@router.get("/api/v1/model/metrics", tags=["Model"])
def get_model_metrics(request: Request):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact is currently unavailable.",
        )
    meta = engine.metadata
    return {
        "model_version": engine.model_version,
        "selected_model_family": meta.get("selected_model_family"),
        "selected_threshold": meta.get("selected_threshold"),
        "cv_model_selection": meta.get("cv_model_selection"),
        "validation_model_comparison_at_0_5": meta.get("validation_model_comparison_at_0_5"),
        "calibration_comparison_on_val": meta.get("calibration_comparison_on_val"),
        "validation_metrics_at_selected_threshold": meta.get("validation_metrics_at_selected_threshold"),
        "held_out_test_metrics": meta.get("held_out_test_metrics"),
        "held_out_dummy_baseline_metrics": meta.get("held_out_dummy_baseline_metrics"),
    }


@router.post(
    "/api/v1/predict",
    response_model=PredictionResultResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Predictions"],
)
def predict_single(
    payload: SensorObservationInput,
    request: Request,
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact is unavailable; predictions cannot be computed.",
        )
    prior_map = get_prior_high_alert_counts(
        db, [payload.equipment_id] if payload.equipment_id else []
    )
    evaluations = engine.evaluate_batch([payload], prior_alerts_by_equipment=prior_map)
    saved = persist_predictions_batch(db, [payload], evaluations, source_type="single")
    return saved[0]


@router.post(
    "/api/v1/predict/batch",
    response_model=BatchPredictionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Predictions"],
)
def predict_batch(
    payload: BatchPredictionRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact is unavailable; batch predictions cannot be computed.",
        )
    if len(payload.observations) > settings.max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Batch size exceeds limit of {settings.max_batch_size} observations.",
        )

    eq_codes = [o.equipment_id for o in payload.observations if o.equipment_id]
    prior_map = get_prior_high_alert_counts(db, eq_codes)
    evaluations = engine.evaluate_batch(payload.observations, prior_alerts_by_equipment=prior_map)
    saved = persist_predictions_batch(db, payload.observations, evaluations, source_type="batch")
    high_cnt = sum(1 for item in saved if item.risk_category in {"High", "Critical"})
    return BatchPredictionResponse(
        total_processed=len(saved),
        high_or_critical_count=high_cnt,
        predictions=saved,
    )


@router.post(
    "/api/v1/import/csv",
    response_model=CsvImportResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["CSV Import"],
)
async def import_csv(
    request: Request,
    file: UploadFile = File(...),
    deduplicate_within_file: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact is unavailable.",
        )

    filename = (file.filename or "upload.csv").strip()
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are accepted.",
        )

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file exceeds maximum allowed size of {settings.max_upload_bytes} bytes.",
        )

    try:
        valid_rows, errors, total_rows = parse_sensor_csv(
            raw_bytes, max_rows=settings.max_batch_size
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    duplicates_skipped = 0
    deduped_rows: list[SensorObservationInput] = []
    seen_hashes: set[str] = set()
    for obs in valid_rows:
        h = compute_row_dedup_hash(obs, "csv_batch")
        if deduplicate_within_file and h in seen_hashes:
            duplicates_skipped += 1
            continue
        seen_hashes.add(h)
        deduped_rows.append(obs)

    import hashlib

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    import_rec = create_csv_import_record(
        db=db,
        filename=filename[:255],
        file_hash=file_hash,
        total_rows=total_rows,
        valid_rows=len(deduped_rows),
        invalid_rows=len(errors),
        duplicates_skipped=duplicates_skipped,
    )

    saved_predictions: list[PredictionResultResponse] = []
    if deduped_rows:
        eq_codes = [o.equipment_id for o in deduped_rows if o.equipment_id]
        prior_map = get_prior_high_alert_counts(db, eq_codes)
        evaluations = engine.evaluate_batch(deduped_rows, prior_alerts_by_equipment=prior_map)
        saved_predictions = persist_predictions_batch(
            db,
            deduped_rows,
            evaluations,
            source_type="csv_batch",
            import_id=import_rec.id,
        )

    return CsvImportResponse(
        import_id=import_rec.id,
        filename=import_rec.filename,
        total_rows=total_rows,
        valid_rows=len(deduped_rows),
        invalid_rows=len(errors),
        duplicates_skipped=duplicates_skipped,
        validation_errors=errors,
        predictions=saved_predictions,
    )


@router.get("/api/v1/predictions", response_model=PredictionListResponse, tags=["Predictions"])
def list_predictions(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    risk_category: str | None = Query(default=None),
    equipment_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_by: Literal["created_at", "risk_score", "priority_score", "health_indicator", "id"] = "created_at",
    sort_dir: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
):
    total, items = query_predictions(
        db=db,
        limit=limit,
        offset=offset,
        risk_category=risk_category,
        equipment_id=equipment_id,
        search=search,
        source_type=source_type,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return PredictionListResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/api/v1/predictions/{prediction_id}", response_model=PredictionResultResponse, tags=["Predictions"])
def get_prediction(prediction_id: int, db: Session = Depends(get_db)):
    item = get_prediction_by_id(db, prediction_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prediction {prediction_id} not found.",
        )
    return item


@router.get("/api/v1/dashboard/summary", response_model=DashboardSummaryResponse, tags=["Dashboard"])
def get_dashboard_summary(
    request: Request,
    source_filter: Literal["all", "historical", "simulated"] = Query(default="all"),
    db: Session = Depends(get_db),
):
    engine = get_engine(request)

    is_sim_filter: bool | None = None
    if source_filter == "historical":
        is_sim_filter = False
    elif source_filter == "simulated":
        is_sim_filter = True

    total_obs = int(db.execute(select(func.count(SensorObservation.id))).scalar_one())
    hist_obs = int(
        db.execute(
            select(func.count(SensorObservation.id)).where(SensorObservation.is_simulated.is_(False))
        ).scalar_one()
    )
    sim_obs = int(
        db.execute(
            select(func.count(SensorObservation.id)).where(SensorObservation.is_simulated.is_(True))
        ).scalar_one()
    )
    eq_count = int(db.execute(select(func.count(Equipment.id))).scalar_one())

    risk_stmt = (
        select(Prediction.risk_category, func.count(Prediction.id))
        .join(SensorObservation, Prediction.observation_id == SensorObservation.id)
    )
    if is_sim_filter is not None:
        risk_stmt = risk_stmt.where(SensorObservation.is_simulated == is_sim_filter)
    risk_rows = db.execute(risk_stmt.group_by(Prediction.risk_category)).all()

    dist = {"Low": 0, "Moderate": 0, "High": 0, "Critical": 0}
    for cat, cnt in risk_rows:
        if cat in dist:
            dist[cat] = int(cnt)

    unack_alerts = int(
        db.execute(
            select(func.count(RiskAlert.id)).where(RiskAlert.is_acknowledged.is_(False))
        ).scalar_one()
    )

    avg_health_stmt = (
        select(func.avg(Prediction.health_indicator))
        .join(SensorObservation, Prediction.observation_id == SensorObservation.id)
    )
    if is_sim_filter is not None:
        avg_health_stmt = avg_health_stmt.where(SensorObservation.is_simulated == is_sim_filter)
    avg_health_val = db.execute(avg_health_stmt).scalar_one()
    avg_health = round(float(avg_health_val), 2) if avg_health_val is not None else None

    last_ts = db.execute(select(func.max(Prediction.created_at))).scalar_one()

    _, priority_queue = query_predictions(
        db=db,
        limit=10,
        offset=0,
        is_simulated=is_sim_filter,
        sort_by="priority_score",
        sort_dir="desc",
    )
    _, recent_obs = query_predictions(
        db=db,
        limit=40,
        offset=0,
        is_simulated=is_sim_filter,
        sort_by="created_at",
        sort_dir="desc",
    )

    return DashboardSummaryResponse(
        total_observations=total_obs,
        historical_observations=hist_obs,
        simulated_observations=sim_obs,
        registered_equipment_count=eq_count,
        risk_distribution=dist,
        low_risk_count=dist["Low"],
        moderate_risk_count=dist["Moderate"],
        high_risk_count=dist["High"],
        critical_alert_count=dist["Critical"],
        unacknowledged_alerts=unack_alerts,
        last_analysis_timestamp=last_ts,
        model_available=engine.is_available,
        model_version=engine.model_version if engine.is_available else None,
        average_health_indicator=avg_health,
        maintenance_priority_queue=priority_queue,
        recent_observations=recent_obs,
    )


@router.get("/api/v1/alerts", response_model=list[AlertItemResponse], tags=["Alerts"])
def list_alerts(
    limit: int = Query(default=50, ge=1, le=200),
    severity: str | None = Query(default=None),
    unacknowledged_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return query_alerts(db, limit=limit, severity=severity, unacknowledged_only=unacknowledged_only)


@router.post("/api/v1/alerts/{alert_id}/acknowledge", tags=["Alerts"])
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.execute(select(RiskAlert).where(RiskAlert.id == alert_id)).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    alert.is_acknowledged = True
    db.commit()
    return {"alert_id": alert_id, "is_acknowledged": True}


@router.get("/api/v1/recommendations", tags=["Recommendations"])
def list_recommendations(
    limit: int = Query(default=50, ge=1, le=200),
    priority: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(InspectionRecommendation, Prediction, Equipment.equipment_code, SensorObservation.is_simulated)
        .join(Prediction, InspectionRecommendation.prediction_id == Prediction.id)
        .join(SensorObservation, Prediction.observation_id == SensorObservation.id)
        .outerjoin(Equipment, Prediction.equipment_id == Equipment.id)
    )
    if priority and priority != "All":
        stmt = stmt.where(InspectionRecommendation.priority == priority)
    rows = db.execute(stmt.order_by(desc(InspectionRecommendation.created_at)).limit(limit)).all()
    return [
        {
            "recommendation_id": rec.id,
            "prediction_id": pred.id,
            "equipment_id": eq_code,
            "risk_category": pred.risk_category,
            "is_simulated": bool(is_sim),
            "trigger_condition": rec.trigger_condition,
            "suggested_inspection": rec.suggested_inspection,
            "priority": rec.priority,
            "explanation": rec.explanation,
            "threshold_provenance": rec.threshold_provenance,
            "created_at": rec.created_at.isoformat(),
        }
        for rec, pred, eq_code, is_sim in rows
    ]


@router.get("/api/v1/reports/export", tags=["Reports"])
def export_csv_report(
    request: Request,
    risk_category: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    limit: int = Query(default=1000, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    total, items = query_predictions(
        db=db,
        limit=limit,
        offset=0,
        risk_category=risk_category,
        source_type=source_type,
        sort_by="priority_score",
        sort_dir="desc",
    )

    headers = [
        "Prediction ID",
        "Timestamp (UTC)",
        "Equipment ID",
        "Source Type",
        "Is Simulated",
        "Product Type",
        "Air Temp [K]",
        "Process Temp [K]",
        "Rotational Speed [rpm]",
        "Torque [Nm]",
        "Tool Wear [min]",
        "Predicted Failure",
        "Model Risk Score",
        "Risk Category",
        "Est. Health Indicator (%)",
        "Priority Score",
        "Primary Inspection Recommendation",
        "Model Version",
    ]
    rows = []
    for item in items:
        sr = item.sensor_readings
        top_rec = item.recommendations[0].suggested_inspection if item.recommendations else ""
        rows.append(
            [
                item.prediction_id,
                item.prediction_timestamp.isoformat(),
                item.equipment_id or "UNASSIGNED",
                item.source_type,
                "YES" if item.is_simulated else "NO",
                sr.get("Type", ""),
                sr.get("Air temperature [K]", ""),
                sr.get("Process temperature [K]", ""),
                sr.get("Rotational speed [rpm]", ""),
                sr.get("Torque [Nm]", ""),
                sr.get("Tool wear [min]", ""),
                item.predicted_failure,
                f"{item.model_risk_score:.4f}",
                item.risk_category,
                f"{item.estimated_health_indicator:.2f}",
                f"{item.priority_score:.2f}",
                top_rec,
                item.model_version or engine.model_version,
            ]
        )

    csv_text = build_safe_csv_export(headers, rows)
    timestamp_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="machintel_report_{timestamp_tag}.csv"',
            "X-Total-Matching-Records": str(total),
        },
    )


@router.get("/api/v1/drift/status", tags=["Monitoring"])
def get_drift_status(
    request: Request,
    window: int = Query(default=200, ge=10, le=2000),
    include_simulated: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact unavailable for drift baseline.",
        )

    stmt = select(SensorObservation).order_by(desc(SensorObservation.observed_at)).limit(window)
    if not include_simulated:
        stmt = (
            select(SensorObservation)
            .where(SensorObservation.is_simulated.is_(False))
            .order_by(desc(SensorObservation.observed_at))
            .limit(window)
        )
    obs_rows = db.execute(stmt).scalars().all()
    records = [
        {
            "Air temperature [K]": o.air_temp_k,
            "Process temperature [K]": o.process_temp_k,
            "Rotational speed [rpm]": o.rotational_speed_rpm,
            "Torque [Nm]": o.torque_nm,
            "Tool wear [min]": o.tool_wear_min,
        }
        for o in obs_rows
    ]
    return assess_feature_drift(records, engine.reference_stats)


@router.post("/api/v1/simulation/start", response_model=SimulationStatusResponse, tags=["Simulation"])
def start_simulation(
    payload: SimulationStartRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    engine = get_engine(request)
    if not engine.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model artifact unavailable; cannot score simulated telemetry.",
        )
    sim = get_simulator(request)
    session_uid = f"sim-{uuid.uuid4().hex[:10]}"
    db_sim = create_simulation_session(db, session_uid, payload.scenario, payload.interval_ms)
    status_dict = sim.start(
        scenario=payload.scenario,
        equipment_id=payload.equipment_id,
        product_type=payload.product_type,
        interval_ms=payload.interval_ms,
        db_session_id=db_sim.id,
        session_uid=session_uid,
    )
    return SimulationStatusResponse(**status_dict)


@router.post("/api/v1/simulation/pause", response_model=SimulationStatusResponse, tags=["Simulation"])
def pause_simulation(request: Request, db: Session = Depends(get_db)):
    sim = get_simulator(request)
    status_dict = sim.pause()
    update_simulation_session_stop(
        db, status_dict["session_uid"], status_dict["records_generated"], status=status_dict["status"]
    )
    return SimulationStatusResponse(**status_dict)


@router.post("/api/v1/simulation/resume", response_model=SimulationStatusResponse, tags=["Simulation"])
def resume_simulation(request: Request, db: Session = Depends(get_db)):
    sim = get_simulator(request)
    status_dict = sim.resume()
    update_simulation_session_stop(
        db, status_dict["session_uid"], status_dict["records_generated"], status=status_dict["status"]
    )
    return SimulationStatusResponse(**status_dict)


@router.post("/api/v1/simulation/stop", response_model=SimulationStatusResponse, tags=["Simulation"])
def stop_simulation(request: Request, db: Session = Depends(get_db)):
    sim = get_simulator(request)
    status_dict = sim.stop()
    update_simulation_session_stop(
        db, status_dict["session_uid"], status_dict["records_generated"], status="stopped"
    )
    return SimulationStatusResponse(**status_dict)


@router.get("/api/v1/simulation/status", response_model=SimulationStatusResponse, tags=["Simulation"])
def get_simulation_status(request: Request):
    sim = get_simulator(request)
    return SimulationStatusResponse(**sim.get_status())
