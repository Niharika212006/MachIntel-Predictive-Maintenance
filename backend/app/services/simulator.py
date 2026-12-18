"""Controllable live sensor simulation engine (synthetic telemetry clearly labeled)."""

from __future__ import annotations

import math
import random
import threading
import uuid
from datetime import datetime, timezone
from typing import Callable

from backend.app.schemas.prediction import (
    ProductType,
    SensorObservationInput,
    SimulationScenario,
)


class SensorSimulatorManager:
    """Background thread generator producing controllable synthetic sensor trajectories."""

    def __init__(self, on_observation: Callable[[SensorObservationInput, int], None]) -> None:
        self._on_observation = on_observation
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._rng = random.Random(42)

        self.session_uid: str | None = None
        self.db_session_id: int | None = None
        self.status: str = "stopped"
        self.scenario: SimulationScenario | None = None
        self.equipment_id: str | None = None
        self.product_type: ProductType = "L"
        self.interval_ms: int = 1500
        self.records_generated: int = 0
        self.started_at: datetime | None = None
        self.stopped_at: datetime | None = None
        self._step_idx: int = 0

    def _generate_step(self, step: int) -> SensorObservationInput:
        scen = self.scenario or "normal"
        noise = lambda scale: self._rng.gauss(0.0, scale)

        if scen == "normal":
            air = 299.8 + noise(0.35)
            proc = air + 10.2 + noise(0.25)
            rpm = 1540.0 + noise(35.0)
            torque = 39.5 + noise(2.5)
            wear = min(140.0, 20.0 + (step % 60) * 1.8)
        elif scen == "gradual_deterioration":
            prog = min(1.0, step / 25.0)
            air = 300.2 + prog * 2.4 + noise(0.25)
            proc = air + (10.3 - prog * 2.3) + noise(0.2)
            rpm = 1550.0 - prog * 220.0 + noise(20.0)
            torque = 40.0 + prog * 24.0 + noise(1.8)
            wear = min(245.0, 45.0 + prog * 190.0)
        elif scen == "abnormal_conditions":
            air = 302.6 + noise(0.4)
            proc = air + 7.9 + noise(0.3)
            rpm = 1310.0 + noise(30.0)
            torque = 57.5 + noise(3.0)
            wear = min(230.0, 150.0 + (step % 20) * 3.5)
        elif scen == "high_risk":
            air = 303.4 + noise(0.3)
            proc = air + 7.6 + noise(0.2)
            rpm = 1265.0 + noise(25.0)
            torque = 64.5 + noise(2.5)
            wear = min(248.0, 205.0 + (step % 12) * 3.0)
        else:  # recovery
            prog = min(1.0, step / 18.0)
            air = 303.0 - prog * 3.0 + noise(0.25)
            proc = air + (7.8 + prog * 2.5) + noise(0.2)
            rpm = 1280.0 + prog * 260.0 + noise(20.0)
            torque = 62.0 - prog * 22.0 + noise(1.8)
            wear = max(12.0, 210.0 - prog * 190.0)

        return SensorObservationInput(
            equipment_id=self.equipment_id or "SIM-MILL-01",
            product_type=self.product_type,
            air_temp_k=round(max(290.0, min(315.0, air)), 2),
            process_temp_k=round(max(300.0, min(325.0, proc)), 2),
            rotational_speed_rpm=round(max(1000.0, min(3000.0, rpm)), 1),
            torque_nm=round(max(5.0, min(85.0, torque)), 2),
            tool_wear_min=round(max(0.0, min(260.0, wear)), 1),
        )

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            if not self._pause_event.is_set():
                with self._lock:
                    step = self._step_idx
                    self._step_idx += 1
                    db_id = self.db_session_id
                if db_id is not None:
                    obs = self._generate_step(step)
                    try:
                        self._on_observation(obs, db_id)
                        with self._lock:
                            self.records_generated += 1
                    except Exception:
                        pass
            self._stop_event.wait(self.interval_ms / 1000.0)

    def start(
        self,
        scenario: SimulationScenario,
        equipment_id: str,
        product_type: ProductType,
        interval_ms: int,
        db_session_id: int,
        session_uid: str | None = None,
    ) -> dict:
        self.stop()
        with self._lock:
            self.session_uid = session_uid or f"sim-{uuid.uuid4().hex[:10]}"
            self.db_session_id = db_session_id
            self.scenario = scenario
            self.equipment_id = equipment_id
            self.product_type = product_type
            self.interval_ms = interval_ms
            self.records_generated = 0
            self.started_at = datetime.now(timezone.utc)
            self.stopped_at = None
            self.status = "running"
            self._step_idx = 0
            self._stop_event.clear()
            self._pause_event.clear()

            # Generate initial observation immediately so UI updates at once
            obs = self._generate_step(0)
            self._step_idx = 1
            self._on_observation(obs, db_session_id)
            self.records_generated += 1

            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="MachIntelSimulator")
            self._thread.start()
            return self.get_status()

    def pause(self) -> dict:
        with self._lock:
            if self.status == "running":
                self._pause_event.set()
                self.status = "paused"
            return self.get_status()

    def resume(self) -> dict:
        with self._lock:
            if self.status == "paused":
                self._pause_event.clear()
                self.status = "running"
            return self.get_status()

    def stop(self) -> dict:
        thread_to_join: threading.Thread | None = None
        with self._lock:
            self._stop_event.set()
            self._pause_event.clear()
            thread_to_join = self._thread
            self._thread = None
            if self.status in {"running", "paused"}:
                self.status = "stopped"
                self.stopped_at = datetime.now(timezone.utc)
        if thread_to_join and thread_to_join.is_alive():
            thread_to_join.join(timeout=2.0)
        return self.get_status()

    def get_status(self) -> dict:
        return {
            "session_uid": self.session_uid,
            "status": self.status,
            "scenario": self.scenario,
            "equipment_id": self.equipment_id,
            "interval_ms": self.interval_ms,
            "records_generated": self.records_generated,
            "started_at": self.started_at,
            "stopped_at": self.stopped_at,
        }
