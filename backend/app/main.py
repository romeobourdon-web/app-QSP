from __future__ import annotations

import asyncio
import csv
import io
import json
import math
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db, init_db
from app.models import (
    Alarm,
    AppSetting,
    ConfigAudit,
    DetectionRule,
    Format,
    FormatSpec,
    Measurement,
    Parameter,
    SpcCoefficient,
    Workstation,
)
from app.schemas import (
    AlarmUpdate,
    ActiveFormatUpdate,
    DataModeUpdate,
    DriftCreate,
    FormatCreate,
    FormatUpdate,
    ImportMapping,
    ParameterCreate,
    ParameterUpdate,
    RuleUpdate,
    SpecUpdate,
    WorkstationCreate,
    WorkstationUpdate,
)
from app.seed_data import seed_database
from app.simulation import ACTIVE_DRIFTS, activate_drift, generate_cycle, reset_drifts
from app.spc import build_chart, status_max


CONFIG_SCHEMA = {
    "spec_fields": [
        {"name": "target", "label": "Cible", "type": "number"},
        {"name": "lower_spec", "label": "LI", "type": "number"},
        {"name": "upper_spec", "label": "LS", "type": "number"},
        {"name": "hard_lower_spec", "label": "Limite interdite basse", "type": "number"},
        {"name": "hard_upper_spec", "label": "Limite interdite haute", "type": "number"},
        {"name": "subgroup_size", "label": "Taille sous-groupe", "type": "integer"},
        {"name": "sample_frequency", "label": "Fréquence", "type": "text"},
    ],
    "rule_fields": [
        {"name": "enabled", "label": "Active", "type": "boolean"},
        {"name": "threshold", "label": "Seuil", "type": "integer"},
        {"name": "severity", "label": "Sévérité", "type": "select", "options": ["warning", "violation"]},
    ],
    "chart_types": ["Xbar_R", "p", "np", "c", "trend"],
    "parameter_kinds": ["variable", "attribute"],
}


def _setting_value(db: Session, key: str, fallback: Any = None) -> Any:
    setting = db.get(AppSetting, key)
    return setting.value.get("value") if setting and setting.value else fallback


def _set_setting(db: Session, key: str, value: Any) -> None:
    setting = db.get(AppSetting, key) or AppSetting(key=key)
    setting.value = {"value": value}
    db.add(setting)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _session_started_at(db: Session) -> datetime | None:
    raw_value = _setting_value(db, "format_started_at")
    if not raw_value:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw_value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _audit(db: Session, entity_type: str, entity_id: str, action: str, snapshot: dict[str, Any]) -> None:
    db.add(ConfigAudit(entity_type=entity_type, entity_id=entity_id, action=action, snapshot=snapshot))


def _format_dict(item: Format) -> dict[str, Any]:
    return {
        "id": item.id,
        "label": item.label,
        "nominal_value": item.nominal_value,
        "unit": item.unit,
        "display_order": item.display_order,
        "is_active": item.is_active,
    }


def _workstation_dict(item: Workstation, parameters: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "display_order": item.display_order,
        "description": item.description,
        "icon": item.icon,
        "is_active": item.is_active,
        "parameters": parameters or [],
    }


def _parameter_dict(
    item: Parameter,
    specs: Optional[list[dict[str, Any]]] = None,
    rules: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    return {
        "id": item.id,
        "workstation_id": item.workstation_id,
        "name": item.name,
        "kind": item.kind,
        "chart_type": item.chart_type,
        "unit": item.unit,
        "display_order": item.display_order,
        "notes": item.notes,
        "is_active": item.is_active,
        "specs": specs or [],
        "rules": rules or [],
    }


def _spec_dict(item: FormatSpec) -> dict[str, Any]:
    return {
        "id": item.id,
        "parameter_id": item.parameter_id,
        "format_id": item.format_id,
        "target": item.target,
        "lower_spec": item.lower_spec,
        "upper_spec": item.upper_spec,
        "hard_lower_spec": item.hard_lower_spec,
        "hard_upper_spec": item.hard_upper_spec,
        "subgroup_size": item.subgroup_size,
        "sample_frequency": item.sample_frequency,
        "simulation": item.simulation or {},
        "guidance": item.guidance or {},
        "version": item.version,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _rule_dict(item: DetectionRule) -> dict[str, Any]:
    return {
        "id": item.id,
        "parameter_id": item.parameter_id,
        "rule_key": item.rule_key,
        "label": item.label,
        "enabled": item.enabled,
        "threshold": item.threshold,
        "severity": item.severity,
        "settings": item.settings or {},
        "version": item.version,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _alarm_dict(item: Alarm) -> dict[str, Any]:
    return {
        "id": item.id,
        "timestamp": item.timestamp.isoformat() if item.timestamp else None,
        "station_name": item.station_name,
        "parameter_id": item.parameter_id,
        "parameter_name": item.parameter_name,
        "format_id": item.format_id,
        "rule": item.rule,
        "description": item.description,
        "status": item.status,
        "cause": item.cause,
        "comment": item.comment,
    }


def _parse_iso_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not value:
        return datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _issue_point(chart: dict[str, Any], issue: dict[str, Any]) -> Optional[dict[str, Any]]:
    indexes = issue.get("indexes") or []
    if not indexes:
        return (chart.get("points") or [None])[-1]
    data_key = "range_points" if issue.get("rule_key") == "range_control_limit" else "points"
    points = chart.get(data_key) or []
    index = indexes[-1]
    return points[index] if 0 <= index < len(points) else ((points or [None])[-1])


def _issue_description(chart: dict[str, Any], issue: dict[str, Any], point: Optional[dict[str, Any]]) -> str:
    rule_key = issue.get("rule_key")
    value = point.get("value") if point else None
    limits = chart.get("range_limits") if rule_key == "range_control_limit" else chart.get("limits")
    limits = limits or {}

    if rule_key in {"one_point_control_limit", "range_control_limit"}:
        upper = limits.get("upper_control")
        lower = limits.get("lower_control")
        if upper is not None and value is not None and value > upper:
            return "Point au-dessus de la LSC"
        if lower is not None and value is not None and value < lower:
            return "Point en-dessous de la LIC"
        return "Point hors limites de contrôle"

    if rule_key == "same_side_target":
        center = chart.get("center")
        if center is not None and value is not None and value < center:
            return "7 points consécutifs en-dessous de la cible"
        return "7 points consécutifs au-dessus de la cible"

    if rule_key == "monotonic_trend":
        indexes = issue.get("indexes") or []
        points = chart.get("points") or []
        values = [points[index]["value"] for index in indexes if 0 <= index < len(points) and points[index].get("value") is not None]
        if len(values) >= 2 and values[-1] < values[0]:
            return "7 points consécutifs en tendance décroissante"
        return "7 points consécutifs en tendance croissante"

    if rule_key == "hard_lower_spec":
        return "Mesure individuelle inférieure à TU2"
    if rule_key == "lower_spec":
        return "Point en-dessous de la tolérance inférieure"
    if rule_key == "upper_spec":
        return "Point au-dessus de la tolérance supérieure"
    return issue.get("label") or "Violation SPC"


def _record_chart_alarms(db: Session, parameter: Parameter, format_id: str, chart: dict[str, Any]) -> None:
    if not chart.get("issues"):
        return
    station = db.get(Workstation, parameter.workstation_id)
    station_name = station.name if station else parameter.workstation_id

    for issue in chart.get("issues") or []:
        point = _issue_point(chart, issue)
        timestamp = _parse_iso_datetime(point.get("timestamp") if point else chart.get("latest_timestamp"))
        description = _issue_description(chart, issue, point)
        rule_key = issue.get("rule_key") or "spc_violation"
        signature = f"{parameter.id}:{format_id}:{rule_key}:{timestamp.isoformat()}:{description}"
        if db.query(Alarm).filter(Alarm.signature == signature).first():
            continue
        db.add(
            Alarm(
                signature=signature,
                timestamp=timestamp,
                station_name=station_name,
                parameter_id=parameter.id,
                parameter_name=parameter.name,
                format_id=format_id,
                rule=rule_key,
                description=description,
                status="open",
            )
        )


def _emt_decree_78_166(nominal: float) -> float:
    if nominal <= 50:
        return nominal * 0.09
    if nominal <= 100:
        return 4.5
    if nominal <= 200:
        return nominal * 0.045
    if nominal <= 300:
        return 9.0
    if nominal <= 500:
        return nominal * 0.03
    return 15.0


def _decree_78_166_rows(db: Session, line_id: int = 1) -> list[dict[str, Any]]:
    _ = line_id
    volume_specs = {
        spec.format_id: spec
        for spec in db.query(FormatSpec).filter(FormatSpec.parameter_id == "filling_volume").all()
    }
    rows: list[dict[str, Any]] = []
    formats = db.query(Format).filter(Format.is_active.is_(True)).order_by(Format.display_order, Format.id).all()
    for format_item in formats:
        nominal = float(format_item.nominal_value or 0)
        emt = _emt_decree_78_166(nominal)
        tu1 = nominal - emt
        tu2 = nominal - 2 * emt
        spec = volume_specs.get(format_item.id)
        ti_configured = spec.lower_spec if spec else None
        compliant = ti_configured is not None and ti_configured >= tu1 - 1e-9
        rows.append(
            {
                "format_id": format_item.id,
                "format_name": format_item.label,
                "nominal": round(nominal, 4),
                "unit": format_item.unit or "mL",
                "emt": round(emt, 4),
                "tu1": round(tu1, 4),
                "tu2": round(tu2, 4),
                "ti_configured": round(ti_configured, 4) if ti_configured is not None else None,
                "compliant": compliant,
            }
        )
    return rows


def _full_config(db: Session) -> dict[str, Any]:
    formats = db.query(Format).order_by(Format.display_order, Format.id).all()
    workstations = db.query(Workstation).order_by(Workstation.display_order, Workstation.id).all()
    parameters = db.query(Parameter).order_by(Parameter.display_order, Parameter.id).all()
    specs = db.query(FormatSpec).all()
    rules = db.query(DetectionRule).order_by(DetectionRule.id).all()

    specs_by_parameter: dict[str, list[dict[str, Any]]] = {}
    for spec in specs:
        specs_by_parameter.setdefault(spec.parameter_id, []).append(_spec_dict(spec))
    rules_by_parameter: dict[str, list[dict[str, Any]]] = {}
    for rule in rules:
        rules_by_parameter.setdefault(rule.parameter_id, []).append(_rule_dict(rule))

    parameters_by_station: dict[str, list[dict[str, Any]]] = {}
    for parameter in parameters:
        parameters_by_station.setdefault(parameter.workstation_id, []).append(
            _parameter_dict(parameter, specs_by_parameter.get(parameter.id), rules_by_parameter.get(parameter.id))
        )

    return {
        "schema": CONFIG_SCHEMA,
        "settings": {
            "active_format_id": _setting_value(db, "active_format_id"),
            "data_mode": _setting_value(db, "data_mode", "simulation"),
        },
        "formats": [_format_dict(item) for item in formats],
        "workstations": [_workstation_dict(item, parameters_by_station.get(item.id, [])) for item in workstations],
        "active_drifts": ACTIVE_DRIFTS,
    }


def _chart_for_parameter(db: Session, parameter_id: str, format_id: str, limit: int = 250) -> dict[str, Any]:
    limit = max(5, min(int(limit or 250), 500))
    parameter = db.get(Parameter, parameter_id)
    if not parameter:
        raise HTTPException(status_code=404, detail="Paramètre introuvable.")
    spec = (
        db.query(FormatSpec)
        .filter(FormatSpec.parameter_id == parameter_id, FormatSpec.format_id == format_id)
        .one_or_none()
    )
    if not spec:
        raise HTTPException(status_code=404, detail="Spécification introuvable pour ce format.")
    coefficient = db.get(SpcCoefficient, spec.subgroup_size) if spec.subgroup_size else None
    rules = db.query(DetectionRule).filter(DetectionRule.parameter_id == parameter_id).all()
    measurements = (
        db.query(Measurement)
        .filter(Measurement.parameter_id == parameter_id, Measurement.format_id == format_id)
        .order_by(Measurement.timestamp.desc(), Measurement.id.desc())
        .limit(limit)
        .all()
    )
    chart = build_chart(parameter, spec, rules, list(reversed(measurements)), coefficient)
    chart["spec"] = _spec_dict(spec)
    chart["rules"] = [_rule_dict(rule) for rule in rules]
    _record_chart_alarms(db, parameter, format_id, chart)
    return chart


def _line_state(
    db: Session,
    active_format_id: str,
    station_payload: list[dict[str, Any]],
) -> dict[str, Any]:
    settings = _setting_value(db, "simulation_line", {}) or {}
    capacity = int(settings.get("line_capacity", 32))
    cycle_seconds = int(settings.get("cycle_seconds", 2))
    nominal_rate_bph = int(settings.get("nominal_rate_bph", 1800))
    station_window = float(settings.get("station_window_percent", 10))

    first_parameter = (
        db.query(Parameter)
        .filter(Parameter.is_active.is_(True))
        .order_by(Parameter.workstation_id, Parameter.display_order)
        .first()
    )
    cycle_count = 0
    session_started_at = _session_started_at(db)
    if first_parameter:
        cycle_query = db.query(Measurement).filter(
            Measurement.parameter_id == first_parameter.id,
            Measurement.format_id == active_format_id,
        )
        if session_started_at:
            cycle_query = cycle_query.filter(Measurement.timestamp >= session_started_at)
        cycle_count = cycle_query.count()

    stations = station_payload
    if stations:
        if len(stations) == 1:
            station_positions = {stations[0]["id"]: 50.0}
        else:
            station_positions = {
                station["id"]: 16.0 + (index * 68.0 / (len(stations) - 1))
                for index, station in enumerate(stations)
            }
    else:
        station_positions = {}

    counts_by_station = {station["id"]: 0 for station in stations}
    line_running = bool(_setting_value(db, "line_running", True))
    if line_running:
        occupancy_ratio = 0.74 + 0.18 * math.sin(cycle_count / 4.0) + 0.08 * math.sin(cycle_count / 9.0)
        dynamic_capacity = max(8, min(capacity, round(capacity * occupancy_ratio)))
        bottle_count = min(capacity, cycle_count, dynamic_capacity)
    else:
        bottle_count = min(capacity, cycle_count)
    denominator = max(bottle_count - 1, 1)
    now = datetime.now(timezone.utc)
    if line_running and bottle_count > 1:
        started_at = session_started_at or datetime.fromtimestamp(0, timezone.utc)
        elapsed_seconds = max((now - started_at).total_seconds(), 0)
        spacing_percent = 100.0 / denominator
        motion_phase = ((elapsed_seconds / max(cycle_seconds, 1)) % 1) * spacing_percent
    else:
        motion_phase = 0.0
    bottles: list[dict[str, Any]] = []
    for age in range(bottle_count):
        progress = round(((age / denominator) * 100 + motion_phase) % 100, 2)
        nearest_station = None
        nearest_distance = 1000.0
        for station in stations:
            distance = abs(progress - station_positions[station["id"]])
            if distance < nearest_distance:
                nearest_station = station
                nearest_distance = distance

        station_id = nearest_station["id"] if nearest_station and nearest_distance <= station_window else None
        if station_id:
            counts_by_station[station_id] += 1
        bottles.append(
            {
                "id": max(cycle_count - age, 1),
                "progress": progress,
                "station_id": station_id,
                "status": nearest_station["status"] if nearest_station and station_id else "ok",
            }
        )

    defect_query = db.query(Measurement).filter(
        Measurement.format_id == active_format_id,
        Measurement.defect_count.isnot(None),
    )
    if session_started_at:
        defect_query = defect_query.filter(Measurement.timestamp >= session_started_at)
    defect_measurements = defect_query.all()
    nonconforming_detected = sum(item.defect_count or 0 for item in defect_measurements)
    completed = max(cycle_count - capacity, 0)

    return {
        "mode_label": "Simulation ligne",
        "running": line_running,
        "format_started_at": session_started_at.isoformat() if session_started_at else None,
        "cycle_seconds": cycle_seconds,
        "nominal_rate_bph": nominal_rate_bph,
        "cycle_count": cycle_count,
        "bottles_on_line": bottle_count,
        "line_capacity": capacity,
        "completed_bottles": completed,
        "nonconforming_detected": nonconforming_detected,
        "accepted_bottles": max(completed - nonconforming_detected, 0),
        "station_positions": station_positions,
        "counts_by_station": counts_by_station,
        "bottles": bottles,
    }


def _status_snapshot(db: Session) -> dict[str, Any]:
    active_format_id = _setting_value(db, "active_format_id")
    workstations = db.query(Workstation).filter(Workstation.is_active.is_(True)).order_by(Workstation.display_order).all()
    station_payload = []
    global_status = "ok"

    for station in workstations:
        station_status = "ok"
        parameter_payload = []
        parameters = (
            db.query(Parameter)
            .filter(Parameter.workstation_id == station.id, Parameter.is_active.is_(True))
            .order_by(Parameter.display_order)
            .all()
        )
        for parameter in parameters:
            try:
                chart = _chart_for_parameter(db, parameter.id, active_format_id, limit=180)
            except HTTPException:
                continue
            station_status = status_max(station_status, chart["status"])
            latest = chart["points"][-1] if chart["points"] else None
            parameter_payload.append(
                {
                    "id": parameter.id,
                    "name": parameter.name,
                    "chart_type": parameter.chart_type,
                    "unit": parameter.unit,
                    "status": chart["status"],
                    "latest_value": latest["value"] if latest else None,
                    "issues": chart["issues"][:3],
                    "spec": chart["spec"],
                }
            )
        global_status = status_max(global_status, station_status)
        station_payload.append(
            {
                **_workstation_dict(station),
                "status": station_status,
                "parameters": parameter_payload,
            }
        )

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "active_format_id": active_format_id,
        "data_mode": _setting_value(db, "data_mode", "simulation"),
        "global_status": global_status,
        "workstations": station_payload,
        "line_state": _line_state(db, active_format_id, station_payload),
        "active_drifts": ACTIVE_DRIFTS,
    }


async def _simulation_loop() -> None:
    while True:
        await asyncio.sleep(2)
        with SessionLocal() as db:
            if _setting_value(db, "data_mode", "simulation") == "simulation" and _setting_value(db, "line_running", True):
                generate_cycle(db)
                db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        if db.query(Format).count() == 0:
            seed_database(db)
            _set_setting(db, "format_started_at", _now_iso())
            for _ in range(35):
                generate_cycle(db)
            db.commit()
    task = asyncio.create_task(_simulation_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="MSP/SPC Ligne savon liquide", version="1.0.0", lifespan=lifespan)
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "SPC_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=os.getenv("SPC_CORS_ORIGIN_REGEX", r"https://.*\.vercel\.app"),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
def get_config(db: Session = Depends(get_db)) -> dict[str, Any]:
    return _full_config(db)


@app.get("/api/status")
def get_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    snapshot = _status_snapshot(db)
    db.commit()
    return snapshot


@app.get("/api/charts/{parameter_id}")
def get_chart(
    parameter_id: str,
    format_id: Optional[str] = None,
    limit: int = 250,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    selected_format = format_id or _setting_value(db, "active_format_id")
    chart = _chart_for_parameter(db, parameter_id, selected_format, limit=limit)
    db.commit()
    return chart


@app.get("/api/norms/decree-78-166")
@app.get("/norms/decree-78-166")
def get_decree_78_166(line_id: int = 1, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return _decree_78_166_rows(db, line_id=line_id)


@app.get("/api/alarms/stats")
@app.get("/alarms/stats")
def get_alarm_stats(db: Session = Depends(get_db)) -> dict[str, int]:
    open_count = db.query(Alarm).filter(Alarm.status == "open").count()
    acked_count = db.query(Alarm).filter(Alarm.status == "acked").count()
    closed_count = db.query(Alarm).filter(Alarm.status == "closed").count()
    return {
        "open": open_count,
        "acked": acked_count,
        "closed": closed_count,
        "total": open_count + acked_count + closed_count,
    }


@app.get("/api/alarms")
@app.get("/alarms")
def list_alarms(
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    query = db.query(Alarm)
    if status:
        query = query.filter(Alarm.status == status)
    items = (
        query.order_by(Alarm.timestamp.desc(), Alarm.id.desc())
        .offset(max(offset, 0))
        .limit(max(1, min(limit, 300)))
        .all()
    )
    return [_alarm_dict(item) for item in items]


@app.patch("/api/alarms/{alarm_id}")
@app.patch("/alarms/{alarm_id}")
def update_alarm(alarm_id: int, payload: AlarmUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(Alarm, alarm_id)
    if not item:
        raise HTTPException(status_code=404, detail="Alarme introuvable.")
    item.status = payload.status
    if payload.cause is not None:
        item.cause = payload.cause
    if payload.comment is not None:
        item.comment = payload.comment
    db.add(item)
    db.commit()
    db.refresh(item)
    return _alarm_dict(item)


@app.post("/api/formats")
def create_format(payload: FormatCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if db.get(Format, payload.id):
        raise HTTPException(status_code=409, detail="Ce format existe déjà.")
    item = Format(**payload.model_dump(), is_active=True)
    db.add(item)
    db.flush()
    for parameter in db.query(Parameter).all():
        db.add(FormatSpec(parameter_id=parameter.id, format_id=item.id, simulation={}, guidance={}))
    _audit(db, "format", item.id, "create", _format_dict(item))
    db.commit()
    return _full_config(db)


@app.put("/api/formats/{format_id}")
def update_format(format_id: str, payload: FormatUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(Format, format_id)
    if not item:
        raise HTTPException(status_code=404, detail="Format introuvable.")
    for field in payload.model_fields_set:
        setattr(item, field, getattr(payload, field))
    db.add(item)
    db.flush()
    _audit(db, "format", item.id, "update", _format_dict(item))
    db.commit()
    return _full_config(db)


@app.post("/api/workstations")
def create_workstation(payload: WorkstationCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if db.get(Workstation, payload.id):
        raise HTTPException(status_code=409, detail="Ce poste existe déjà.")
    item = Workstation(**payload.model_dump(), is_active=True)
    db.add(item)
    _audit(db, "workstation", item.id, "create", payload.model_dump())
    db.commit()
    return _full_config(db)


@app.put("/api/workstations/{workstation_id}")
def update_workstation(workstation_id: str, payload: WorkstationUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(Workstation, workstation_id)
    if not item:
        raise HTTPException(status_code=404, detail="Poste introuvable.")
    for field in payload.model_fields_set:
        setattr(item, field, getattr(payload, field))
    db.add(item)
    db.flush()
    _audit(db, "workstation", item.id, "update", _workstation_dict(item))
    db.commit()
    return _full_config(db)


@app.post("/api/parameters")
def create_parameter(payload: ParameterCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if db.get(Parameter, payload.id):
        raise HTTPException(status_code=409, detail="Ce paramètre existe déjà.")
    if not db.get(Workstation, payload.workstation_id):
        raise HTTPException(status_code=404, detail="Poste introuvable.")
    parameter_fields = payload.model_dump(
        exclude={
            "target",
            "lower_spec",
            "upper_spec",
            "hard_lower_spec",
            "hard_upper_spec",
            "subgroup_size",
            "sample_frequency",
        }
    )
    item = Parameter(**parameter_fields, is_active=True)
    db.add(item)
    db.flush()
    spec_values = payload.model_dump(
        include={
            "target",
            "lower_spec",
            "upper_spec",
            "hard_lower_spec",
            "hard_upper_spec",
            "subgroup_size",
            "sample_frequency",
        }
    )
    for format_item in db.query(Format).all():
        db.add(FormatSpec(parameter_id=item.id, format_id=format_item.id, **spec_values, simulation={}, guidance={}))

    template_parameter = (
        db.query(Parameter)
        .filter(Parameter.id != item.id, Parameter.chart_type == item.chart_type)
        .order_by(Parameter.display_order)
        .first()
    )
    if template_parameter:
        for rule in db.query(DetectionRule).filter(DetectionRule.parameter_id == template_parameter.id).all():
            db.add(
                DetectionRule(
                    parameter_id=item.id,
                    rule_key=rule.rule_key,
                    label=rule.label,
                    enabled=rule.enabled,
                    threshold=rule.threshold,
                    severity=rule.severity,
                    settings=rule.settings or {},
                )
            )
    _audit(db, "parameter", item.id, "create", payload.model_dump())
    db.commit()
    return _full_config(db)


@app.put("/api/parameters/{parameter_id}")
def update_parameter(parameter_id: str, payload: ParameterUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(Parameter, parameter_id)
    if not item:
        raise HTTPException(status_code=404, detail="Paramètre introuvable.")
    if "workstation_id" in payload.model_fields_set and payload.workstation_id and not db.get(Workstation, payload.workstation_id):
        raise HTTPException(status_code=404, detail="Poste introuvable.")
    for field in payload.model_fields_set:
        setattr(item, field, getattr(payload, field))
    db.add(item)
    db.flush()
    _audit(db, "parameter", item.id, "update", _parameter_dict(item))
    db.commit()
    return _full_config(db)


@app.put("/api/specs/{spec_id}")
def update_spec(spec_id: int, payload: SpecUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    spec = db.get(FormatSpec, spec_id)
    if not spec:
        raise HTTPException(status_code=404, detail="Spécification introuvable.")
    for field in payload.model_fields_set:
        setattr(spec, field, getattr(payload, field))
    spec.version = (spec.version or 1) + 1
    db.add(spec)
    db.flush()
    _audit(db, "format_spec", str(spec.id), "update", _spec_dict(spec))
    db.commit()
    return _full_config(db)


@app.put("/api/rules/{rule_id}")
def update_rule(rule_id: int, payload: RuleUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = db.get(DetectionRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Règle introuvable.")
    for field in payload.model_fields_set:
        setattr(rule, field, getattr(payload, field))
    rule.version = (rule.version or 1) + 1
    db.add(rule)
    db.flush()
    _audit(db, "detection_rule", str(rule.id), "update", _rule_dict(rule))
    db.commit()
    return _full_config(db)


@app.post("/api/settings/active-format")
def set_active_format(payload: ActiveFormatUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.get(Format, payload.format_id):
        raise HTTPException(status_code=404, detail="Format introuvable.")
    previous_format = _setting_value(db, "active_format_id")
    _set_setting(db, "active_format_id", payload.format_id)
    _set_setting(db, "line_running", False)
    _set_setting(db, "format_started_at", _now_iso())
    reset_drifts()
    _audit(
        db,
        "line",
        "format_change",
        "change_format",
        {"previous_format_id": previous_format, "new_format_id": payload.format_id, "line_running": False},
    )
    db.commit()
    snapshot = _status_snapshot(db)
    db.commit()
    return snapshot


@app.post("/api/line/stop")
def stop_line(db: Session = Depends(get_db)) -> dict[str, Any]:
    _set_setting(db, "line_running", False)
    _audit(db, "line", "running_state", "stop", {"line_running": False})
    db.commit()
    snapshot = _status_snapshot(db)
    db.commit()
    return snapshot


@app.post("/api/line/start")
def start_line(db: Session = Depends(get_db)) -> dict[str, Any]:
    _set_setting(db, "line_running", True)
    if not _setting_value(db, "format_started_at"):
        _set_setting(db, "format_started_at", _now_iso())
    _audit(db, "line", "running_state", "start", {"line_running": True})
    db.commit()
    snapshot = _status_snapshot(db)
    db.commit()
    return snapshot


@app.post("/api/settings/data-mode")
def set_data_mode(payload: DataModeUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    _set_setting(db, "data_mode", payload.mode)
    db.commit()
    snapshot = _status_snapshot(db)
    db.commit()
    return snapshot


@app.post("/api/simulation/drifts")
def add_drift(payload: DriftCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.get(Parameter, payload.parameter_id):
        raise HTTPException(status_code=404, detail="Paramètre introuvable.")
    state = activate_drift(payload)
    return {"active_drifts": ACTIVE_DRIFTS, "created": state}


@app.post("/api/simulation/reset")
def clear_drift() -> dict[str, Any]:
    reset_drifts()
    return {"active_drifts": ACTIVE_DRIFTS}


@app.post("/api/simulation/tick")
def simulation_tick(db: Session = Depends(get_db)) -> dict[str, Any]:
    measurements = generate_cycle(db)
    db.commit()
    snapshot = _status_snapshot(db)
    db.commit()
    return {"created": len(measurements), "status": snapshot}


@app.post("/api/import/preview")
async def import_preview(file: UploadFile = File(...)) -> dict[str, Any]:
    text = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for index, row in enumerate(reader):
        if index >= 5:
            break
        rows.append(row)
    return {"filename": file.filename, "columns": reader.fieldnames or [], "sample_rows": rows}


def _parse_timestamp(value: Optional[str]) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    cleaned = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Horodatage invalide: {value}") from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _resolve_format(db: Session, row: dict[str, str], mapping: ImportMapping) -> Optional[Format]:
    if mapping.format_id and row.get(mapping.format_id):
        item = db.get(Format, row[mapping.format_id].strip())
        if item:
            return item
    if mapping.format_label and row.get(mapping.format_label):
        label = row[mapping.format_label].strip()
        return db.query(Format).filter(Format.label == label).one_or_none()
    return None


def _resolve_parameter(db: Session, row: dict[str, str], mapping: ImportMapping) -> Optional[Parameter]:
    if mapping.parameter_id and row.get(mapping.parameter_id):
        item = db.get(Parameter, row[mapping.parameter_id].strip())
        if item:
            return item
    if mapping.parameter_name and row.get(mapping.parameter_name):
        query = db.query(Parameter).filter(Parameter.name == row[mapping.parameter_name].strip())
        if mapping.workstation_id and row.get(mapping.workstation_id):
            query = query.filter(Parameter.workstation_id == row[mapping.workstation_id].strip())
        return query.first()
    return None


@app.post("/api/import/commit")
async def import_commit(
    mapping_json: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    mapping = ImportMapping(**json.loads(mapping_json))
    text = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    errors: list[dict[str, Any]] = []
    created = 0

    for row_number, row in enumerate(reader, start=2):
        try:
            format_item = _resolve_format(db, row, mapping)
            parameter = _resolve_parameter(db, row, mapping)
            if not format_item:
                raise ValueError("Format introuvable.")
            if not parameter:
                raise ValueError("Paramètre introuvable.")

            timestamp = _parse_timestamp(row.get(mapping.timestamp) if mapping.timestamp else None)
            value = None
            defect_count = None
            sample_size = None
            if parameter.kind == "attribute":
                if not mapping.defect_count:
                    raise ValueError("Colonne défauts requise pour un paramètre attribut.")
                defect_count = int(float(row[mapping.defect_count]))
                sample_size = int(float(row[mapping.sample_size])) if mapping.sample_size and row.get(mapping.sample_size) else 1
            else:
                if not mapping.value:
                    raise ValueError("Colonne valeur requise pour un paramètre variable.")
                value = float(row[mapping.value])
                sample_size = int(float(row[mapping.sample_size])) if mapping.sample_size and row.get(mapping.sample_size) else 1

            db.add(
                Measurement(
                    parameter_id=parameter.id,
                    format_id=format_item.id,
                    timestamp=timestamp,
                    value=value,
                    defect_count=defect_count,
                    sample_size=sample_size,
                    source="import_csv",
                    meta={"filename": file.filename},
                )
            )
            created += 1
        except Exception as exc:  # noqa: BLE001
            if len(errors) < 50:
                errors.append({"row": row_number, "error": str(exc), "data": row})

    if errors:
        db.rollback()
        return {"created": 0, "errors": errors, "valid": False}

    db.commit()
    return {"created": created, "errors": [], "valid": True}


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            with SessionLocal() as db:
                snapshot = _status_snapshot(db)
                db.commit()
                await websocket.send_json(snapshot)
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        return
