from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Format(Base):
    __tablename__ = "formats"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    nominal_value: Mapped[Optional[float]] = mapped_column(Float)
    unit: Mapped[Optional[str]] = mapped_column(String(20))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    specs: Mapped[list["FormatSpec"]] = relationship(back_populates="format", cascade="all, delete-orphan")


class Workstation(Base):
    __tablename__ = "workstations"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[Optional[str]] = mapped_column(String(500))
    icon: Mapped[Optional[str]] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    parameters: Mapped[list["Parameter"]] = relationship(back_populates="workstation", cascade="all, delete-orphan")


class Parameter(Base):
    __tablename__ = "parameters"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    workstation_id: Mapped[str] = mapped_column(ForeignKey("workstations.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    chart_type: Mapped[str] = mapped_column(String(40), nullable=False)
    unit: Mapped[Optional[str]] = mapped_column(String(40))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[Optional[str]] = mapped_column(String(800))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    workstation: Mapped[Workstation] = relationship(back_populates="parameters")
    specs: Mapped[list["FormatSpec"]] = relationship(back_populates="parameter", cascade="all, delete-orphan")
    rules: Mapped[list["DetectionRule"]] = relationship(back_populates="parameter", cascade="all, delete-orphan")


class FormatSpec(Base):
    __tablename__ = "format_specs"
    __table_args__ = (UniqueConstraint("parameter_id", "format_id", name="uq_spec_parameter_format"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parameter_id: Mapped[str] = mapped_column(ForeignKey("parameters.id", ondelete="CASCADE"), nullable=False)
    format_id: Mapped[str] = mapped_column(ForeignKey("formats.id", ondelete="CASCADE"), nullable=False)
    target: Mapped[Optional[float]] = mapped_column(Float)
    lower_spec: Mapped[Optional[float]] = mapped_column(Float)
    upper_spec: Mapped[Optional[float]] = mapped_column(Float)
    hard_lower_spec: Mapped[Optional[float]] = mapped_column(Float)
    hard_upper_spec: Mapped[Optional[float]] = mapped_column(Float)
    subgroup_size: Mapped[Optional[int]] = mapped_column(Integer)
    sample_frequency: Mapped[Optional[str]] = mapped_column(String(120))
    simulation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    guidance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    parameter: Mapped[Parameter] = relationship(back_populates="specs")
    format: Mapped[Format] = relationship(back_populates="specs")


class DetectionRule(Base):
    __tablename__ = "detection_rules"
    __table_args__ = (UniqueConstraint("parameter_id", "rule_key", name="uq_rule_parameter_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parameter_id: Mapped[str] = mapped_column(ForeignKey("parameters.id", ondelete="CASCADE"), nullable=False)
    rule_key: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str] = mapped_column(String(180), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    threshold: Mapped[Optional[int]] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(40), default="warning")
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    parameter: Mapped[Parameter] = relationship(back_populates="rules")


class SpcCoefficient(Base):
    __tablename__ = "spc_coefficients"

    subgroup_size: Mapped[int] = mapped_column(Integer, primary_key=True)
    a2: Mapped[float] = mapped_column(Float, nullable=False)
    d3: Mapped[float] = mapped_column(Float, nullable=False)
    d4: Mapped[float] = mapped_column(Float, nullable=False)
    d2: Mapped[Optional[float]] = mapped_column(Float)


class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (Index("ix_measurement_parameter_format_time", "parameter_id", "format_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parameter_id: Mapped[str] = mapped_column(ForeignKey("parameters.id", ondelete="CASCADE"), nullable=False)
    format_id: Mapped[str] = mapped_column(ForeignKey("formats.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    value: Mapped[Optional[float]] = mapped_column(Float)
    defect_count: Mapped[Optional[int]] = mapped_column(Integer)
    sample_size: Mapped[Optional[int]] = mapped_column(Integer)
    subgroup_label: Mapped[Optional[str]] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(80), default="simulation")
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Alarm(Base):
    __tablename__ = "alarms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signature: Mapped[str] = mapped_column(String(260), unique=True, index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    station_name: Mapped[str] = mapped_column(String(120), nullable=False)
    parameter_id: Mapped[str] = mapped_column(String(120), nullable=False)
    parameter_name: Mapped[str] = mapped_column(String(180), nullable=False)
    format_id: Mapped[Optional[str]] = mapped_column(String(40))
    rule: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(260), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    cause: Mapped[Optional[str]] = mapped_column(String(80))
    comment: Mapped[Optional[str]] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class ConfigAudit(Base):
    __tablename__ = "config_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
