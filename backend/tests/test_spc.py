from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.spc import build_chart


@dataclass
class Parameter:
    id: str
    name: str
    kind: str
    chart_type: str
    unit: str | None = None


@dataclass
class Spec:
    target: float | None
    lower_spec: float | None
    upper_spec: float | None
    hard_lower_spec: float | None
    hard_upper_spec: float | None
    subgroup_size: int | None


@dataclass
class Rule:
    rule_key: str
    label: str
    enabled: bool = True
    threshold: int | None = None
    severity: str = "warning"


@dataclass
class Coefficient:
    a2: float
    d3: float
    d4: float
    d2: float


@dataclass
class Measurement:
    value: float | None = None
    defect_count: int | None = None
    sample_size: int | None = None
    timestamp: datetime = datetime.now(timezone.utc)


def test_xbar_r_limits_use_course_coefficients() -> None:
    parameter = Parameter("volume", "Volume", "variable", "Xbar_R", "mL")
    spec = Spec(target=10, lower_spec=8, upper_spec=12, hard_lower_spec=None, hard_upper_spec=None, subgroup_size=5)
    coefficient = Coefficient(a2=0.58, d3=0, d4=2.11, d2=2.326)
    values = [10, 11, 9, 10, 10, 12, 11, 10, 11, 11]
    measurements = [Measurement(value=value) for value in values]

    chart = build_chart(parameter, spec, [], measurements, coefficient)

    assert chart["limits"]["lower_control"] == 8.84
    assert chart["limits"]["upper_control"] == 11.16
    assert chart["range_limits"]["upper_control"] == 4.22
    assert chart["points"][0]["value"] == 10
    assert chart["points"][1]["range"] == 2


def test_lower_only_capability_for_filling() -> None:
    parameter = Parameter("volume", "Volume", "variable", "Xbar_R", "mL")
    spec = Spec(target=100, lower_spec=95.5, upper_spec=None, hard_lower_spec=91, hard_upper_spec=None, subgroup_size=5)
    coefficient = Coefficient(a2=0.58, d3=0, d4=2.11, d2=2.326)
    values = [100, 101, 99, 100, 100, 101, 100, 99, 100, 100]
    measurements = [Measurement(value=value) for value in values]

    chart = build_chart(parameter, spec, [], measurements, coefficient)

    assert "Cpk_bas" in chart["capability"]
    assert "Cpk" not in chart["capability"]


def test_same_side_rule_is_configurable() -> None:
    parameter = Parameter("pressure", "Pression", "variable", "trend", "bar")
    spec = Spec(target=2, lower_spec=None, upper_spec=None, hard_lower_spec=None, hard_upper_spec=None, subgroup_size=1)
    rules = [Rule("same_side_target", "Même côté", threshold=4, severity="warning")]
    measurements = [Measurement(value=value) for value in [2.1, 2.2, 2.3, 2.4]]

    chart = build_chart(parameter, spec, rules, measurements)

    assert chart["status"] == "warning"
    assert chart["issues"][0]["rule_key"] == "same_side_target"


def test_p_chart_limits_use_historical_pbar() -> None:
    parameter = Parameter("label_presence", "Présence étiquette", "attribute", "p")
    spec = Spec(target=0, lower_spec=None, upper_spec=None, hard_lower_spec=None, hard_upper_spec=None, subgroup_size=100)
    measurements = [
        Measurement(defect_count=1, sample_size=100),
        Measurement(defect_count=0, sample_size=100),
    ]

    chart = build_chart(parameter, spec, [], measurements)

    assert chart["center"] == 0.005
    assert chart["limits"]["lower_control"] == 0
    assert chart["limits"]["upper_control"] == 0.0262
