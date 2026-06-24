from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import AppSetting, FormatSpec, Measurement, Parameter
from app.schemas import DriftCreate


ACTIVE_DRIFTS: dict[str, dict[str, Any]] = {}


def _setting_value(db: Session, key: str, fallback: Any = None) -> Any:
    setting = db.get(AppSetting, key)
    return setting.value.get("value") if setting and setting.value else fallback


def activate_drift(payload: DriftCreate) -> dict[str, Any]:
    state = payload.model_dump()
    state["age"] = 0
    state["remaining_points"] = max(1, payload.duration_points)
    ACTIVE_DRIFTS[payload.parameter_id] = state
    return state


def reset_drifts() -> None:
    ACTIVE_DRIFTS.clear()


def _estimated_sigma(spec: FormatSpec, baseline: float) -> float:
    if spec.lower_spec is not None and spec.upper_spec is not None:
        return max((spec.upper_spec - spec.lower_spec) / 12, 0.0001)
    if spec.lower_spec is not None and spec.target is not None:
        return max((spec.target - spec.lower_spec) / 6, 0.0001)
    if spec.upper_spec is not None and spec.target is not None:
        return max((spec.upper_spec - spec.target) / 6, 0.0001)
    return max(abs(baseline) * 0.01, 0.1)


def _apply_variable_drift(parameter_id: str, baseline: float, sigma: float) -> tuple[float, float, dict[str, Any]]:
    state = ACTIVE_DRIFTS.get(parameter_id)
    if not state:
        return baseline, sigma, {}

    drift_type = state["drift_type"]
    direction = 1 if state.get("direction", 1) >= 0 else -1
    severity = float(state.get("severity", 1.0))
    remaining = int(state.get("remaining_points", 1))
    age = int(state.get("age", 0)) + 1
    duration = max(age + remaining - 1, 1)
    progress = min(age / duration, 1)
    adjusted_baseline = baseline
    adjusted_sigma = sigma

    if drift_type in {"mean_drift", "viscosity_pressure_drift", "wear"}:
        adjusted_baseline += direction * severity * sigma * 3 * progress
    elif drift_type == "step":
        adjusted_baseline += direction * severity * sigma * 4
    elif drift_type == "dispersion":
        adjusted_sigma *= max(1.0, severity)
    elif drift_type == "outlier":
        adjusted_baseline += direction * severity * sigma * 8
        state["remaining_points"] = 1

    state["age"] = age
    state["remaining_points"] = remaining - 1
    if state["remaining_points"] <= 0:
        ACTIVE_DRIFTS.pop(parameter_id, None)

    return adjusted_baseline, adjusted_sigma, {"drift": drift_type, "drift_age": age}


def _apply_attribute_drift(parameter_id: str, rate: float) -> tuple[float, dict[str, Any]]:
    state = ACTIVE_DRIFTS.get(parameter_id)
    if not state:
        return rate, {}

    drift_type = state["drift_type"]
    severity = float(state.get("severity", 1.0))
    remaining = int(state.get("remaining_points", 1))
    age = int(state.get("age", 0)) + 1
    adjusted_rate = rate

    if drift_type in {"attribute_spike", "step", "mean_drift"}:
        adjusted_rate = min(0.95, rate + 0.03 * severity)
    elif drift_type == "dispersion":
        adjusted_rate = min(0.95, rate * max(1.0, severity * 4))
    elif drift_type == "outlier":
        adjusted_rate = min(0.95, rate + 0.25 * severity)
        state["remaining_points"] = 1

    state["age"] = age
    state["remaining_points"] = remaining - 1
    if state["remaining_points"] <= 0:
        ACTIVE_DRIFTS.pop(parameter_id, None)

    return adjusted_rate, {"drift": drift_type, "drift_age": age}


def _binomial(sample_size: int, probability: float) -> int:
    return sum(1 for _ in range(sample_size) if random.random() < probability)


def _variable_sigma(spec: FormatSpec, sim: dict[str, Any], baseline: float) -> float:
    return float(sim.get("sigma") or _estimated_sigma(spec, baseline))


def _add_variable_measurement(
    db: Session,
    parameter: Parameter,
    format_id: str,
    timestamp: datetime,
    value: float,
    meta: dict[str, Any],
) -> Measurement:
    measurement = Measurement(
        parameter_id=parameter.id,
        format_id=format_id,
        timestamp=timestamp,
        value=value,
        sample_size=1,
        source="simulation",
        meta=meta,
    )
    db.add(measurement)
    return measurement


def _physical_groups(db: Session, specs: list[FormatSpec]) -> dict[str, dict[str, tuple[FormatSpec, Parameter]]]:
    groups: dict[str, dict[str, tuple[FormatSpec, Parameter]]] = {}
    for spec in specs:
        parameter = db.get(Parameter, spec.parameter_id)
        if not parameter or parameter.kind != "variable":
            continue
        sim = spec.simulation or {}
        group_key = sim.get("model_group")
        role = sim.get("physical_role")
        if group_key and role:
            groups.setdefault(str(group_key), {})[str(role)] = (spec, parameter)
    return groups


def _generate_filling_physics_group(
    db: Session,
    active_format_id: str,
    now: datetime,
    roles: dict[str, tuple[FormatSpec, Parameter]],
) -> tuple[list[Measurement], set[int]]:
    required_roles = {"volume", "pressure", "viscosity_index"}
    if not required_roles.issubset(roles):
        return [], set()

    volume_spec, volume_parameter = roles["volume"]
    pressure_spec, pressure_parameter = roles["pressure"]
    viscosity_spec, viscosity_parameter = roles["viscosity_index"]

    volume_sim = volume_spec.simulation or {}
    pressure_sim = pressure_spec.simulation or {}
    viscosity_sim = viscosity_spec.simulation or {}

    volume_target = float(volume_spec.target if volume_spec.target is not None else volume_sim.get("baseline", 1.0))
    pressure_reference = float(volume_sim.get("pressure_reference") or pressure_sim.get("baseline") or pressure_spec.target or 1.0)
    viscosity_reference = float(volume_sim.get("viscosity_reference") or viscosity_sim.get("baseline") or viscosity_spec.target or 1.0)
    compensation_gain = float(volume_sim.get("pressure_compensation_gain", 0.0))

    viscosity_baseline = float(viscosity_sim.get("baseline", viscosity_spec.target or 1.0))
    viscosity_sigma = _variable_sigma(viscosity_spec, viscosity_sim, viscosity_baseline)
    viscosity_adjusted, viscosity_sigma, viscosity_meta = _apply_variable_drift(
        viscosity_parameter.id,
        viscosity_baseline,
        viscosity_sigma,
    )
    volume_drift = ACTIVE_DRIFTS.get(volume_parameter.id)
    if volume_drift and volume_drift.get("drift_type") == "viscosity_pressure_drift":
        viscosity_adjusted, viscosity_sigma, inherited_meta = _apply_variable_drift(
            volume_parameter.id,
            viscosity_adjusted,
            viscosity_sigma,
        )
        viscosity_meta.update(inherited_meta)
        viscosity_meta["drift_source_parameter_id"] = volume_parameter.id

    viscosity_value = max(0.2, random.gauss(viscosity_adjusted, viscosity_sigma))

    pressure_baseline = pressure_reference * (1 + compensation_gain * ((viscosity_value / viscosity_reference) - 1))
    pressure_sigma = _variable_sigma(pressure_spec, pressure_sim, pressure_reference)
    pressure_adjusted, pressure_sigma, pressure_meta = _apply_variable_drift(
        pressure_parameter.id,
        pressure_baseline,
        pressure_sigma,
    )
    pressure_value = max(0.05, random.gauss(pressure_adjusted, pressure_sigma))

    calculated_volume = volume_target * (pressure_value / pressure_reference) / (viscosity_value / viscosity_reference)
    volume_sigma = _variable_sigma(volume_spec, volume_sim, volume_target)
    volume_adjusted, volume_sigma, volume_meta = _apply_variable_drift(
        volume_parameter.id,
        calculated_volume,
        volume_sigma,
    )
    volume_value = random.gauss(volume_adjusted, volume_sigma)

    common_meta = {
        "model_group": volume_sim.get("model_group"),
        "model": "timed_pump_pressure_viscosity",
        "formula": "V ~= nominal * (pression / pression_ref) / (viscosite / viscosite_ref)",
        "pressure_reference": pressure_reference,
        "viscosity_reference": viscosity_reference,
        "pressure_compensation_gain": compensation_gain,
    }
    measurements = [
        _add_variable_measurement(
            db,
            volume_parameter,
            active_format_id,
            now,
            volume_value,
            {**common_meta, **volume_meta, "pressure_bar": round(pressure_value, 4), "viscosity_index": round(viscosity_value, 4)},
        ),
        _add_variable_measurement(
            db,
            pressure_parameter,
            active_format_id,
            now,
            pressure_value,
            {**common_meta, **pressure_meta, "viscosity_index": round(viscosity_value, 4)},
        ),
        _add_variable_measurement(
            db,
            viscosity_parameter,
            active_format_id,
            now,
            viscosity_value,
            {**common_meta, **viscosity_meta, "pressure_bar": round(pressure_value, 4)},
        ),
    ]
    return measurements, {volume_spec.id, pressure_spec.id, viscosity_spec.id}


def generate_cycle(db: Session, format_id: Optional[str] = None) -> list[Measurement]:
    active_format_id = format_id or _setting_value(db, "active_format_id")
    if not active_format_id:
        return []

    specs = (
        db.query(FormatSpec)
        .join(Parameter, FormatSpec.parameter_id == Parameter.id)
        .filter(FormatSpec.format_id == active_format_id, Parameter.is_active.is_(True))
        .order_by(Parameter.workstation_id, Parameter.display_order)
        .all()
    )
    now = datetime.now(timezone.utc)
    measurements: list[Measurement] = []
    processed_spec_ids: set[int] = set()

    for roles in _physical_groups(db, specs).values():
        group_measurements, group_spec_ids = _generate_filling_physics_group(db, active_format_id, now, roles)
        measurements.extend(group_measurements)
        processed_spec_ids.update(group_spec_ids)

    for spec in specs:
        if spec.id in processed_spec_ids:
            continue
        parameter = db.get(Parameter, spec.parameter_id)
        if not parameter:
            continue
        sim = spec.simulation or {}
        if parameter.kind == "attribute":
            sample_size = int(sim.get("sample_size") or spec.subgroup_size or 1)
            base_rate = float(sim.get("defect_rate", 0.001))
            rate, meta = _apply_attribute_drift(parameter.id, base_rate)
            measurement = Measurement(
                parameter_id=parameter.id,
                format_id=active_format_id,
                timestamp=now,
                defect_count=_binomial(sample_size, rate),
                sample_size=sample_size,
                source="simulation",
                meta=meta,
            )
        else:
            baseline = float(sim.get("baseline", spec.target if spec.target is not None else 0.0))
            sigma = _variable_sigma(spec, sim, baseline)
            adjusted_baseline, adjusted_sigma, meta = _apply_variable_drift(parameter.id, baseline, sigma)
            measurement = _add_variable_measurement(
                db,
                parameter,
                active_format_id,
                now,
                random.gauss(adjusted_baseline, adjusted_sigma),
                meta,
            )
        measurements.append(measurement)

    db.flush()
    return measurements
