"""FastAPI application factory and lifecycle hooks for MachIntel."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes import router
from backend.app.core.config import Settings, settings as default_settings
from backend.app.core.logging_config import configure_logging
from backend.app.database.session import DatabaseManager
from backend.app.schemas.prediction import SensorObservationInput
from backend.app.services.persistence import (
    get_prior_high_alert_counts,
    persist_predictions_batch,
    register_model_metadata,
)
from backend.app.services.risk_engine import RiskAssessmentEngine
from backend.app.services.simulator import SensorSimulatorManager

logger = logging.getLogger("machintel.app")


def create_app(app_settings: Settings | None = None) -> FastAPI:
    cfg = app_settings or default_settings
    configure_logging(cfg.log_level)

    db_manager = DatabaseManager(cfg.sqlite_url)
    risk_engine = RiskAssessmentEngine(cfg.model_path)

    def _handle_simulated_observation(obs: SensorObservationInput, sim_session_id: int) -> None:
        if not risk_engine.is_available:
            return
        with db_manager.SessionLocal() as db:
            prior_map = get_prior_high_alert_counts(
                db, [obs.equipment_id] if obs.equipment_id else []
            )
            evaluations = risk_engine.evaluate_batch([obs], prior_alerts_by_equipment=prior_map)
            persist_predictions_batch(
                db=db,
                observations=[obs],
                evaluations=evaluations,
                source_type="simulation",
                is_simulated=True,
                simulation_session_id=sim_session_id,
            )

    simulator = SensorSimulatorManager(on_observation=_handle_simulated_observation)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        db_manager.init_db()
        if risk_engine.is_available:
            with db_manager.SessionLocal() as db:
                register_model_metadata(db, risk_engine.metadata)
        logger.info("MachIntel API started (model_available=%s)", risk_engine.is_available)
        yield
        simulator.stop()
        db_manager.engine.dispose()
        logger.info("MachIntel API stopped")

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Industrial Predictive Maintenance & Equipment Health Monitoring REST API. "
            "Provides ML failure risk scoring, rule-based inspection recommendations, "
            "SQLite persistence, drift checks, and controllable simulation telemetry."
        ),
        lifespan=lifespan,
    )

    application.state.settings = cfg
    application.state.db_manager = db_manager
    application.state.risk_engine = risk_engine
    application.state.simulator = simulator

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "validation_error",
                "message": "Input payload failed validation.",
                "details": exc.errors(),
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "message": "An unexpected error occurred while processing the request.",
            },
        )

    application.include_router(router)

    dash_dir = Path(cfg.dashboard_dir)
    if dash_dir.exists():
        @application.get("/", include_in_schema=False)
        def serve_dashboard():
            return FileResponse(dash_dir / "index.html")

        application.mount("/dashboard", StaticFiles(directory=str(dash_dir), html=True), name="dashboard")
        for sub in ("css", "js", "assets"):
            sub_dir = dash_dir / sub
            if sub_dir.exists():
                application.mount(f"/{sub}", StaticFiles(directory=str(sub_dir)), name=f"dash_{sub}")

    return application


app = create_app()
