from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from statistics import mean, stdev
from typing import Any, Optional


STATUS_ORDER = {"ok": 0, "warning": 1, "violation": 2}


@dataclass(frozen=True)
class SimpleSpec:
    target: Optional[float]
    lower_spec: Optional[float]
    upper_spec: Optional[float]
    hard_lower_spec: Optional[float]
    hard_upper_spec: Optional[float]
    subgroup_size: Optional[int]


@dataclass(frozen=True)
class SimpleParameter:
    id: str
    name: str
    kind: str
    chart_type: str
    unit: Optional[str]


def round_or_none(value: Optional[float], digits: int = 4) -> Optional[float]:
    if value is None or not math.isfinite(value):
        return None
    return round(value, digits)


def status_max(*statuses: str) -> str:
    if not statuses:
        return "ok"
    return max(statuses, key=lambda status: STATUS_ORDER.get(status, 0))


def _measurement_time(item: Any) -> str:
    timestamp = item.timestamp if hasattr(item, "timestamp") else item["timestamp"]
    if isinstance(timestamp, datetime):
        return timestamp.isoformat()
    return str(timestamp)


def _numeric_values(measurements: list[Any]) -> list[float]:
    values: list[float] = []
    for item in measurements:
        value = item.value if hasattr(item, "value") else item.get("value")
        if value is not None:
            values.append(float(value))
    return values


def _latest_timestamp(items: list[Any]) -> Optional[str]:
    if not items:
        return None
    return _measurement_time(items[-1])


def _control_issue(label: str, status: str, rule_key: str, indexes: list[int]) -> dict[str, Any]:
    return {"label": label, "status": status, "rule_key": rule_key, "indexes": indexes}


def _rule_config(rules: list[Any], key: str) -> Optional[dict[str, Any]]:
    for rule in rules:
        rule_key = rule.rule_key if hasattr(rule, "rule_key") else rule.get("rule_key")
        enabled = rule.enabled if hasattr(rule, "enabled") else rule.get("enabled", True)
        if rule_key == key and enabled:
            return {
                "threshold": rule.threshold if hasattr(rule, "threshold") else rule.get("threshold"),
                "severity": rule.severity if hasattr(rule, "severity") else rule.get("severity", "warning"),
                "label": rule.label if hasattr(rule, "label") else rule.get("label", key),
            }
    return None


def _mark_points(points: list[dict[str, Any]], indexes: list[int], status: str) -> None:
    for index in indexes:
        if 0 <= index < len(points):
            points[index]["status"] = status_max(points[index].get("status", "ok"), status)


def _evaluate_rules(
    points: list[dict[str, Any]],
    center: Optional[float],
    lower_control: Optional[float],
    upper_control: Optional[float],
    rules: list[Any],
) -> tuple[str, list[dict[str, Any]]]:
    status = "ok"
    issues: list[dict[str, Any]] = []
    values = [point["value"] for point in points if point.get("value") is not None]

    one_point = _rule_config(rules, "one_point_control_limit")
    if one_point and lower_control is not None and upper_control is not None:
        indexes = [
            index
            for index, point in enumerate(points)
            if point.get("value") is not None and (point["value"] < lower_control or point["value"] > upper_control)
        ]
        if indexes:
            rule_status = one_point["severity"]
            status = status_max(status, rule_status)
            issues.append(_control_issue(one_point["label"], rule_status, "one_point_control_limit", indexes))
            _mark_points(points, indexes, rule_status)

    same_side = _rule_config(rules, "same_side_target")
    if same_side and center is not None:
        threshold = same_side["threshold"] or 7
        if len(values) >= threshold:
            tail = values[-threshold:]
            if all(value > center for value in tail) or all(value < center for value in tail):
                indexes = list(range(len(points) - threshold, len(points)))
                rule_status = same_side["severity"]
                status = status_max(status, rule_status)
                issues.append(_control_issue(same_side["label"], rule_status, "same_side_target", indexes))
                _mark_points(points, indexes, rule_status)

    trend = _rule_config(rules, "monotonic_trend")
    if trend:
        threshold = trend["threshold"] or 7
        if len(values) >= threshold:
            tail = values[-threshold:]
            rising = all(tail[index] < tail[index + 1] for index in range(len(tail) - 1))
            falling = all(tail[index] > tail[index + 1] for index in range(len(tail) - 1))
            if rising or falling:
                indexes = list(range(len(points) - threshold, len(points)))
                rule_status = trend["severity"]
                status = status_max(status, rule_status)
                issues.append(_control_issue(trend["label"], rule_status, "monotonic_trend", indexes))
                _mark_points(points, indexes, rule_status)

    outer = _rule_config(rules, "two_of_three_outer_zone")
    if outer and center is not None and lower_control is not None and upper_control is not None and len(values) >= 3:
        upper_zone = center + (upper_control - center) * 2 / 3
        lower_zone = center - (center - lower_control) * 2 / 3
        tail = values[-3:]
        high_count = sum(1 for value in tail if value >= upper_zone)
        low_count = sum(1 for value in tail if value <= lower_zone)
        if high_count >= 2 or low_count >= 2:
            indexes = list(range(len(points) - 3, len(points)))
            rule_status = outer["severity"]
            status = status_max(status, rule_status)
            issues.append(_control_issue(outer["label"], rule_status, "two_of_three_outer_zone", indexes))
            _mark_points(points, indexes, rule_status)

    return status, issues


def _spec_status(points: list[dict[str, Any]], spec: SimpleSpec) -> tuple[str, list[dict[str, Any]]]:
    status = "ok"
    issues: list[dict[str, Any]] = []
    for key, limit, comparator, label in [
        ("hard_lower_spec", spec.hard_lower_spec, lambda value, boundary: value < boundary, "Limite interdite basse dépassée"),
        ("hard_upper_spec", spec.hard_upper_spec, lambda value, boundary: value > boundary, "Limite interdite haute dépassée"),
        ("lower_spec", spec.lower_spec, lambda value, boundary: value < boundary, "Spécification basse dépassée"),
        ("upper_spec", spec.upper_spec, lambda value, boundary: value > boundary, "Spécification haute dépassée"),
    ]:
        if limit is None:
            continue
        indexes = [
            index for index, point in enumerate(points) if point.get("value") is not None and comparator(point["value"], limit)
        ]
        if indexes:
            issue_status = "violation" if key.startswith("hard") else "warning"
            status = status_max(status, issue_status)
            issues.append(_control_issue(label, issue_status, key, indexes))
            _mark_points(points, indexes, issue_status)
    return status, issues


def _normal_tail_ppm(z_score: Optional[float]) -> Optional[float]:
    if z_score is None or not math.isfinite(z_score):
        return None
    return 0.5 * math.erfc(z_score / math.sqrt(2)) * 1_000_000


def _capability(values: list[float], spec: SimpleSpec, rbar: Optional[float], d2: Optional[float]) -> dict[str, Optional[float]]:
    if len(values) < 2:
        return {}

    sigma_lt = stdev(values)
    sigma_ct = rbar / d2 if rbar and d2 else sigma_lt
    xbar = mean(values)
    result: dict[str, Optional[float]] = {
        "mean": round_or_none(xbar),
        "x_bar": round_or_none(xbar),
        "r_bar": round_or_none(rbar),
        "sigma_short_term": round_or_none(sigma_ct),
        "sigma_long_term": round_or_none(sigma_lt),
        "sigma_ct": round_or_none(sigma_ct),
        "sigma_lt": round_or_none(sigma_lt),
        "n_measurements": len(values),
    }

    if spec.lower_spec is not None and spec.upper_spec is not None and sigma_ct > 0 and sigma_lt > 0:
        interval = spec.upper_spec - spec.lower_spec
        result["Cp"] = round_or_none(interval / (6 * sigma_ct))
        result["Pp"] = round_or_none(interval / (6 * sigma_lt))
        cpk = min(spec.upper_spec - xbar, xbar - spec.lower_spec) / (3 * sigma_ct)
        ppk = min(spec.upper_spec - xbar, xbar - spec.lower_spec) / (3 * sigma_lt)
        result["Cpk"] = round_or_none(cpk)
        result["Ppk"] = round_or_none(ppk)
        result["ppm_estimated"] = round_or_none(_normal_tail_ppm(3 * ppk), 0)
    elif spec.lower_spec is not None and sigma_ct > 0:
        cpk_bas = (xbar - spec.lower_spec) / (3 * sigma_ct)
        ppk_bas = (xbar - spec.lower_spec) / (3 * sigma_lt) if sigma_lt > 0 else None
        result["Cpk_bas"] = round_or_none(cpk_bas)
        result["Ppk_bas"] = round_or_none(ppk_bas)
        result["ppm_estimated"] = round_or_none(_normal_tail_ppm(3 * ppk_bas) if ppk_bas is not None else None, 0)
    elif spec.upper_spec is not None and sigma_ct > 0:
        cpk_haut = (spec.upper_spec - xbar) / (3 * sigma_ct)
        ppk_haut = (spec.upper_spec - xbar) / (3 * sigma_lt) if sigma_lt > 0 else None
        result["Cpk_haut"] = round_or_none(cpk_haut)
        result["Ppk_haut"] = round_or_none(ppk_haut)
        result["ppm_estimated"] = round_or_none(_normal_tail_ppm(3 * ppk_haut) if ppk_haut is not None else None, 0)

    return result


def build_xbar_r_chart(
    parameter: SimpleParameter,
    spec: SimpleSpec,
    rules: list[Any],
    measurements: list[Any],
    coefficient: Optional[Any],
) -> dict[str, Any]:
    subgroup_size = spec.subgroup_size or 5
    values = [item for item in measurements if (item.value if hasattr(item, "value") else item.get("value")) is not None]
    groups = [values[index : index + subgroup_size] for index in range(0, len(values), subgroup_size)]
    complete_groups = [group for group in groups if len(group) == subgroup_size]
    points: list[dict[str, Any]] = []
    ranges: list[float] = []
    raw_values: list[float] = []

    for index, group in enumerate(complete_groups):
        group_values = [float(item.value if hasattr(item, "value") else item["value"]) for item in group]
        group_range = max(group_values) - min(group_values)
        group_mean = mean(group_values)
        raw_values.extend(group_values)
        ranges.append(group_range)
        points.append(
            {
                "index": index + 1,
                "timestamp": _measurement_time(group[-1]),
                "value": round_or_none(group_mean),
                "range": round_or_none(group_range),
                "status": "ok",
                "raw_count": len(group_values),
            }
        )

    rbar = mean(ranges) if ranges else None
    center = spec.target if spec.target is not None else (mean([point["value"] for point in points]) if points else None)
    a2 = coefficient.a2 if coefficient else None
    d3 = coefficient.d3 if coefficient else None
    d4 = coefficient.d4 if coefficient else None
    d2 = coefficient.d2 if coefficient else None

    lower_control = center - a2 * rbar if center is not None and a2 is not None and rbar is not None else None
    upper_control = center + a2 * rbar if center is not None and a2 is not None and rbar is not None else None
    range_lower = d3 * rbar if d3 is not None and rbar is not None else None
    range_upper = d4 * rbar if d4 is not None and rbar is not None else None

    rule_status, rule_issues = _evaluate_rules(points, center, lower_control, upper_control, rules)
    spec_status, spec_issues = _spec_status(points, spec)
    status = status_max(rule_status, spec_status)

    range_points = [
        {
            "index": point["index"],
            "timestamp": point["timestamp"],
            "value": point["range"],
            "status": "violation"
            if range_lower is not None
            and range_upper is not None
            and point["range"] is not None
            and (point["range"] < range_lower or point["range"] > range_upper)
            else "ok",
        }
        for point in points
    ]
    range_indexes = [index for index, point in enumerate(range_points) if point["status"] == "violation"]
    if range_indexes:
        status = status_max(status, "violation")
        rule_issues.append(_control_issue("Étendue hors limites de contrôle", "violation", "range_control_limit", range_indexes))

    return {
        "parameter_id": parameter.id,
        "parameter_name": parameter.name,
        "chart_type": parameter.chart_type,
        "unit": parameter.unit,
        "status": status,
        "latest_timestamp": _latest_timestamp(values),
        "center": round_or_none(center),
        "limits": {
            "target": round_or_none(center),
            "lower_control": round_or_none(lower_control),
            "upper_control": round_or_none(upper_control),
            "lower_spec": round_or_none(spec.lower_spec),
            "upper_spec": round_or_none(spec.upper_spec),
            "hard_lower_spec": round_or_none(spec.hard_lower_spec),
            "hard_upper_spec": round_or_none(spec.hard_upper_spec),
        },
        "range_limits": {
            "target": round_or_none(rbar),
            "lower_control": round_or_none(range_lower),
            "upper_control": round_or_none(range_upper),
        },
        "coefficients": {
            "A2": round_or_none(a2),
            "D2": round_or_none(d2),
            "D3": round_or_none(d3),
            "D4": round_or_none(d4),
        },
        "points": points,
        "range_points": range_points,
        "issues": rule_issues + spec_issues,
        "capability": _capability(raw_values, spec, rbar, d2),
    }


def build_attribute_chart(
    parameter: SimpleParameter,
    spec: SimpleSpec,
    rules: list[Any],
    measurements: list[Any],
) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    total_defects = 0
    total_sample = 0

    for index, item in enumerate(measurements):
        defect_count = item.defect_count if hasattr(item, "defect_count") else item.get("defect_count")
        sample_size = item.sample_size if hasattr(item, "sample_size") else item.get("sample_size")
        if defect_count is None:
            continue
        defects = int(defect_count)
        sample = int(sample_size or 1)
        total_defects += defects
        total_sample += sample
        if parameter.chart_type == "p":
            value = defects / sample if sample else 0
        else:
            value = defects
        points.append(
            {
                "index": len(points) + 1,
                "timestamp": _measurement_time(item),
                "value": round_or_none(value),
                "defect_count": defects,
                "sample_size": sample,
                "status": "ok",
            }
        )

    if not points:
        center = spec.target
        lower_control = None
        upper_control = None
    elif parameter.chart_type == "p":
        pbar = total_defects / total_sample if total_sample else 0
        avg_n = total_sample / len(points) if points else 1
        sigma = math.sqrt(pbar * (1 - pbar) / avg_n) if avg_n else 0
        center = pbar
        lower_control = max(0, pbar - 3 * sigma)
        upper_control = min(1, pbar + 3 * sigma)
    elif parameter.chart_type == "np":
        avg_n = total_sample / len(points) if total_sample else (spec.subgroup_size or 1)
        pbar = total_defects / total_sample if total_sample else 0
        center = avg_n * pbar
        sigma = math.sqrt(avg_n * pbar * (1 - pbar))
        lower_control = max(0, center - 3 * sigma)
        upper_control = center + 3 * sigma
    else:
        cbar = mean([point["value"] for point in points])
        center = cbar
        lower_control = max(0, cbar - 3 * math.sqrt(cbar))
        upper_control = cbar + 3 * math.sqrt(cbar)

    rule_status, rule_issues = _evaluate_rules(points, center, lower_control, upper_control, rules)
    return {
        "parameter_id": parameter.id,
        "parameter_name": parameter.name,
        "chart_type": parameter.chart_type,
        "unit": parameter.unit,
        "status": rule_status,
        "latest_timestamp": _latest_timestamp(measurements),
        "center": round_or_none(center),
        "limits": {
            "target": round_or_none(center),
            "lower_control": round_or_none(lower_control),
            "upper_control": round_or_none(upper_control),
            "lower_spec": round_or_none(spec.lower_spec),
            "upper_spec": round_or_none(spec.upper_spec),
            "hard_lower_spec": round_or_none(spec.hard_lower_spec),
            "hard_upper_spec": round_or_none(spec.hard_upper_spec),
        },
        "range_limits": None,
        "points": points,
        "range_points": [],
        "issues": rule_issues,
        "capability": {},
    }


def build_trend_chart(
    parameter: SimpleParameter,
    spec: SimpleSpec,
    rules: list[Any],
    measurements: list[Any],
) -> dict[str, Any]:
    values = _numeric_values(measurements)
    center = spec.target if spec.target is not None else (mean(values) if values else None)
    points = [
        {
            "index": index + 1,
            "timestamp": _measurement_time(item),
            "value": round_or_none(float(item.value if hasattr(item, "value") else item["value"])),
            "status": "ok",
        }
        for index, item in enumerate(measurements)
        if (item.value if hasattr(item, "value") else item.get("value")) is not None
    ]
    rule_status, rule_issues = _evaluate_rules(points, center, None, None, rules)
    return {
        "parameter_id": parameter.id,
        "parameter_name": parameter.name,
        "chart_type": parameter.chart_type,
        "unit": parameter.unit,
        "status": rule_status,
        "latest_timestamp": _latest_timestamp(measurements),
        "center": round_or_none(center),
        "limits": {
            "target": round_or_none(center),
            "lower_control": None,
            "upper_control": None,
            "lower_spec": None,
            "upper_spec": None,
            "hard_lower_spec": None,
            "hard_upper_spec": None,
        },
        "range_limits": None,
        "points": points,
        "range_points": [],
        "issues": rule_issues,
        "capability": {},
    }


def build_chart(
    parameter: Any,
    spec: Any,
    rules: list[Any],
    measurements: list[Any],
    coefficient: Optional[Any] = None,
) -> dict[str, Any]:
    simple_parameter = SimpleParameter(
        id=parameter.id,
        name=parameter.name,
        kind=parameter.kind,
        chart_type=parameter.chart_type,
        unit=parameter.unit,
    )
    simple_spec = SimpleSpec(
        target=spec.target,
        lower_spec=spec.lower_spec,
        upper_spec=spec.upper_spec,
        hard_lower_spec=spec.hard_lower_spec,
        hard_upper_spec=spec.hard_upper_spec,
        subgroup_size=spec.subgroup_size,
    )

    sorted_measurements = sorted(measurements, key=lambda item: item.timestamp)
    if simple_parameter.chart_type == "Xbar_R":
        return build_xbar_r_chart(simple_parameter, simple_spec, rules, sorted_measurements, coefficient)
    if simple_parameter.chart_type in {"p", "np", "c"}:
        return build_attribute_chart(simple_parameter, simple_spec, rules, sorted_measurements)
    return build_trend_chart(simple_parameter, simple_spec, rules, sorted_measurements)
