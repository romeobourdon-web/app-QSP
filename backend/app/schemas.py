from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class FormatCreate(BaseModel):
    id: str
    label: str
    nominal_value: Optional[float] = None
    unit: Optional[str] = None
    display_order: int = 0


class FormatUpdate(BaseModel):
    label: Optional[str] = None
    nominal_value: Optional[float] = None
    unit: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


class WorkstationCreate(BaseModel):
    id: str
    name: str
    display_order: int = 0
    description: Optional[str] = None
    icon: Optional[str] = None


class WorkstationUpdate(BaseModel):
    name: Optional[str] = None
    display_order: Optional[int] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    is_active: Optional[bool] = None


class ParameterCreate(BaseModel):
    id: str
    workstation_id: str
    name: str
    kind: str = Field(pattern="^(variable|attribute)$")
    chart_type: str
    unit: Optional[str] = None
    display_order: int = 0
    notes: Optional[str] = None
    target: Optional[float] = None
    lower_spec: Optional[float] = None
    upper_spec: Optional[float] = None
    hard_lower_spec: Optional[float] = None
    hard_upper_spec: Optional[float] = None
    subgroup_size: Optional[int] = None
    sample_frequency: Optional[str] = None


class ParameterUpdate(BaseModel):
    workstation_id: Optional[str] = None
    name: Optional[str] = None
    kind: Optional[str] = Field(default=None, pattern="^(variable|attribute)$")
    chart_type: Optional[str] = None
    unit: Optional[str] = None
    display_order: Optional[int] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class SpecUpdate(BaseModel):
    target: Optional[float] = None
    lower_spec: Optional[float] = None
    upper_spec: Optional[float] = None
    hard_lower_spec: Optional[float] = None
    hard_upper_spec: Optional[float] = None
    subgroup_size: Optional[int] = None
    sample_frequency: Optional[str] = None
    simulation: Optional[dict[str, Any]] = None
    guidance: Optional[dict[str, Any]] = None


class RuleUpdate(BaseModel):
    enabled: Optional[bool] = None
    threshold: Optional[int] = None
    severity: Optional[str] = None
    settings: Optional[dict[str, Any]] = None


class AlarmUpdate(BaseModel):
    status: str = Field(pattern="^(acked|closed)$")
    cause: Optional[str] = None
    comment: Optional[str] = None


class ActiveFormatUpdate(BaseModel):
    format_id: str


class DataModeUpdate(BaseModel):
    mode: str = Field(pattern="^(simulation|import)$")


class DriftCreate(BaseModel):
    parameter_id: str
    drift_type: str
    severity: float = 1.0
    direction: int = 1
    duration_points: int = 20


class ImportMapping(BaseModel):
    timestamp: Optional[str] = None
    format_id: Optional[str] = None
    format_label: Optional[str] = None
    workstation_id: Optional[str] = None
    parameter_id: Optional[str] = None
    parameter_name: Optional[str] = None
    value: Optional[str] = None
    defect_count: Optional[str] = None
    sample_size: Optional[str] = None
