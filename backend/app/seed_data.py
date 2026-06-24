from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, init_db
from app.models import (
    Alarm,
    AppSetting,
    ConfigAudit,
    DetectionRule,
    Format,
    FormatSpec,
    Parameter,
    SpcCoefficient,
    Workstation,
)


SEED_PATH = Path(__file__).resolve().parents[1] / "seed" / "spc_seed.json"


def _audit(db: Session, entity_type: str, entity_id: str, action: str, snapshot: dict[str, Any]) -> None:
    db.add(ConfigAudit(entity_type=entity_type, entity_id=entity_id, action=action, snapshot=snapshot))


def _upsert_format(db: Session, data: dict[str, Any]) -> Format:
    item = db.get(Format, data["id"]) or Format(id=data["id"])
    item.label = data["label"]
    item.nominal_value = data.get("nominal_value")
    item.unit = data.get("unit")
    item.display_order = data.get("display_order", 0)
    item.is_active = data.get("is_active", True)
    db.add(item)
    _audit(db, "format", item.id, "seed", data)
    return item


def _upsert_workstation(db: Session, data: dict[str, Any]) -> Workstation:
    item = db.get(Workstation, data["id"]) or Workstation(id=data["id"])
    item.name = data["name"]
    item.display_order = data.get("display_order", 0)
    item.description = data.get("description")
    item.icon = data.get("icon")
    item.is_active = data.get("is_active", True)
    db.add(item)
    _audit(db, "workstation", item.id, "seed", data)
    return item


def _upsert_parameter(db: Session, data: dict[str, Any]) -> Parameter:
    item = db.get(Parameter, data["id"]) or Parameter(id=data["id"])
    item.workstation_id = data["workstation_id"]
    item.name = data["name"]
    item.kind = data["kind"]
    item.chart_type = data["chart_type"]
    item.unit = data.get("unit")
    item.display_order = data.get("display_order", 0)
    item.notes = data.get("notes")
    item.is_active = data.get("is_active", True)
    db.add(item)
    _audit(db, "parameter", item.id, "seed", data)
    return item


def _upsert_spec(db: Session, parameter_id: str, format_id: str, data: dict[str, Any]) -> FormatSpec:
    item = (
        db.query(FormatSpec)
        .filter(FormatSpec.parameter_id == parameter_id, FormatSpec.format_id == format_id)
        .one_or_none()
    )
    if item is None:
        item = FormatSpec(parameter_id=parameter_id, format_id=format_id)
    item.target = data.get("target")
    item.lower_spec = data.get("lower_spec")
    item.upper_spec = data.get("upper_spec")
    item.hard_lower_spec = data.get("hard_lower_spec")
    item.hard_upper_spec = data.get("hard_upper_spec")
    item.subgroup_size = data.get("subgroup_size")
    item.sample_frequency = data.get("sample_frequency")
    item.simulation = data.get("simulation") or {}
    item.guidance = data.get("guidance") or {}
    item.version = max(item.version or 1, 1)
    db.add(item)
    _audit(db, "format_spec", f"{parameter_id}:{format_id}", "seed", data)
    return item


def _upsert_rule(db: Session, parameter_id: str, data: dict[str, Any]) -> DetectionRule:
    item = (
        db.query(DetectionRule)
        .filter(DetectionRule.parameter_id == parameter_id, DetectionRule.rule_key == data["rule_key"])
        .one_or_none()
    )
    if item is None:
        item = DetectionRule(parameter_id=parameter_id, rule_key=data["rule_key"])
    item.label = data["label"]
    item.enabled = data.get("enabled", True)
    item.threshold = data.get("threshold")
    item.severity = data.get("severity", "warning")
    item.settings = data.get("settings") or {}
    item.version = max(item.version or 1, 1)
    db.add(item)
    _audit(db, "detection_rule", f"{parameter_id}:{item.rule_key}", "seed", data)
    return item


def _upsert_coefficient(db: Session, data: dict[str, Any]) -> None:
    item = db.get(SpcCoefficient, data["n"]) or SpcCoefficient(subgroup_size=data["n"])
    item.a2 = data["A2"]
    item.d3 = data["D3"]
    item.d4 = data["D4"]
    item.d2 = data.get("d2")
    db.add(item)


def _upsert_setting(db: Session, key: str, value: Any) -> None:
    setting = db.get(AppSetting, key) or AppSetting(key=key)
    setting.value = {"value": value}
    db.add(setting)


def _seed_alarm(
    db: Session,
    signature: str,
    station_name: str,
    parameter_id: str,
    parameter_name: str,
    rule: str,
    description: str,
    status: str = "open",
) -> None:
    item = db.query(Alarm).filter(Alarm.signature == signature).one_or_none()
    if item is None:
        item = Alarm(signature=signature)
    item.timestamp = datetime.now(timezone.utc)
    item.station_name = station_name
    item.parameter_id = parameter_id
    item.parameter_name = parameter_name
    item.format_id = "250"
    item.rule = rule
    item.description = description
    item.status = status
    item.cause = None
    item.comment = None
    db.add(item)


def _seed_demo_alarms(db: Session) -> None:
    _seed_alarm(
        db,
        "seed:filling_volume:r2",
        "Remplissage",
        "filling_volume",
        "Volume net",
        "same_side_target",
        "7 points consécutifs en-dessous de la cible",
        "open",
    )
    _seed_alarm(
        db,
        "seed:capping_vertical:r1",
        "Bouchonnage",
        "capping_vertical_travel",
        "Course verticale",
        "one_point_control_limit",
        "Point au-dessus de la LSC",
        "acked",
    )
    _seed_alarm(
        db,
        "seed:labeling_dimension:r3",
        "Etiquetage",
        "labeling_label_dimension",
        "Côte de l'étiquette",
        "monotonic_trend",
        "7 points consécutifs en tendance croissante",
        "closed",
    )


def seed_database(db: Session, seed_path: Path = SEED_PATH) -> None:
    data = json.loads(seed_path.read_text(encoding="utf-8"))

    for coefficient in data["coefficients"]:
        _upsert_coefficient(db, coefficient)

    for item in data["formats"]:
        _upsert_format(db, item)
    for item in data["workstations"]:
        _upsert_workstation(db, item)
    db.flush()

    formats = db.query(Format).order_by(Format.display_order).all()
    rule_templates = data.get("rule_templates", [])
    for parameter_data in data["parameters"]:
        parameter = _upsert_parameter(db, parameter_data)
        db.flush()
        spec_map = parameter_data.get("specs", {})
        for format_item in formats:
            spec_data = spec_map.get(format_item.id, spec_map.get("all"))
            if spec_data:
                _upsert_spec(db, parameter.id, format_item.id, spec_data)
        for rule in parameter_data.get("rules", rule_templates):
            _upsert_rule(db, parameter.id, rule)

    for key, value in data.get("settings", {}).items():
        _upsert_setting(db, key, value)

    _seed_demo_alarms(db)

    db.commit()


def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    init_db()


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialise la base de configuration MSP/SPC.")
    parser.add_argument("--reset", action="store_true", help="Supprime et recrée toutes les tables avant le seed.")
    parser.add_argument("--demo-points", type=int, default=0, help="Nombre de cycles de simulation à générer après le seed.")
    args = parser.parse_args()

    if args.reset:
        reset_database()
    else:
        init_db()

    with SessionLocal() as db:
        seed_database(db)
        if args.demo_points:
            from app.simulation import generate_cycle

            _upsert_setting(db, "format_started_at", datetime.now(timezone.utc).isoformat())
            db.flush()
            active_format = db.get(AppSetting, "active_format_id")
            format_id = active_format.value["value"] if active_format else None
            for _ in range(args.demo_points):
                generate_cycle(db, format_id=format_id)
            db.commit()


if __name__ == "__main__":
    main()
