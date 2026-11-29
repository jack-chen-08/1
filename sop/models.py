"""持久化模型：表单定义、SOP 实例、提交记录。

业务表统一字段（工单《统一技术约定》）：id(UUID)、org_id、site_id、
created_at、created_by、updated_at、deleted_at（软删除）。
"""
from __future__ import annotations

import uuid

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)


class SopForm(TimestampMixin, Base):
    __tablename__ = "sop_form"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    form_code: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(200))
    schema_json: Mapped[dict] = mapped_column(JSON)


class SopInstance(TimestampMixin, Base):
    __tablename__ = "sop_instance"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    form_id: Mapped[str] = mapped_column(String(36), ForeignKey("sop_form.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft")


class Submission(TimestampMixin, Base):
    __tablename__ = "sop_submission"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    instance_id: Mapped[str] = mapped_column(String(36), ForeignKey("sop_instance.id"), index=True)
    form_id: Mapped[str] = mapped_column(String(36), ForeignKey("sop_form.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    valid: Mapped[bool] = mapped_column(Boolean, default=False)
    errors_json: Mapped[list] = mapped_column(JSON, default=list)
