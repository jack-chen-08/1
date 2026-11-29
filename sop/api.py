"""REST 接口：表单定义维护 + 提交校验。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_session
from .deps import get_actor, get_objects, get_storage, get_taxonomy
from .models import SopForm, SopInstance, Submission
from .schema import FormSchema
from .validator import ValidationContext, errors_payload, validate_submission

router = APIRouter(prefix="/api/sop", tags=["sop-form"])


class FormCreate(BaseModel):
    form: FormSchema
    org_id: str = "org_demo"
    site_id: str = "site_demo"


class InstanceCreate(BaseModel):
    form_id: str
    org_id: str = "org_demo"
    site_id: str = "site_demo"


class SubmitPayload(BaseModel):
    payload: dict = Field(default_factory=dict)


def _load_form(db: Session, form_id: str) -> SopForm:
    row = db.get(SopForm, form_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "表单定义不存在")
    return row


@router.post("/forms", status_code=status.HTTP_201_CREATED)
def create_form(body: FormCreate, db: Session = Depends(get_session), actor: str = Depends(get_actor)) -> dict:
    dup = db.execute(
        select(SopForm).where(
            SopForm.form_code == body.form.form_code,
            SopForm.version == body.form.version,
            SopForm.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "同 form_code + version 已存在")
    row = SopForm(
        form_code=body.form.form_code,
        version=body.form.version,
        title=body.form.title,
        schema_json=body.form.model_dump(mode="json"),
        org_id=body.org_id,
        site_id=body.site_id,
        created_by=actor,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "form_code": row.form_code, "version": row.version}


@router.get("/forms")
def list_forms(form_code: str | None = Query(default=None), db: Session = Depends(get_session)) -> dict:
    stmt = select(SopForm).where(SopForm.deleted_at.is_(None))
    if form_code:
        stmt = stmt.where(SopForm.form_code == form_code)
    rows = db.execute(stmt.order_by(SopForm.form_code, SopForm.version)).scalars().all()
    return {"items": [{"id": r.id, "form_code": r.form_code, "version": r.version, "title": r.title} for r in rows]}


@router.get("/forms/{form_id}")
def get_form(form_id: str, db: Session = Depends(get_session)) -> dict:
    row = _load_form(db, form_id)
    return {"id": row.id, "schema": row.schema_json}


@router.post("/instances", status_code=status.HTTP_201_CREATED)
def create_instance(body: InstanceCreate, db: Session = Depends(get_session), actor: str = Depends(get_actor)) -> dict:
    _load_form(db, body.form_id)
    row = SopInstance(form_id=body.form_id, org_id=body.org_id, site_id=body.site_id, created_by=actor)
    db.add(row)
    db.commit()
    return {"id": row.id, "form_id": row.form_id, "status": row.status}


def _context(db: Session, instance_id: str, actor: str, taxonomy, objects, storage):
    inst = db.get(SopInstance, instance_id)
    if inst is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "SOP 实例不存在")
    return inst, ValidationContext(
        taxonomy=taxonomy, objects=objects, storage=storage,
        instance_id=inst.id, actor_id=actor,
    )


@router.post("/instances/{instance_id}/validate")
def validate_only(
    instance_id: str,
    body: SubmitPayload,
    db: Session = Depends(get_session),
    actor: str = Depends(get_actor),
    taxonomy=Depends(get_taxonomy),
    objects=Depends(get_objects),
    storage=Depends(get_storage),
):
    inst, ctx = _context(db, instance_id, actor, taxonomy, objects, storage)
    form = FormSchema.model_validate(_load_form(db, inst.form_id).schema_json)
    errors = validate_submission(form, body.payload, ctx)
    if errors:
        return JSONResponse(status_code=422, content=errors_payload(errors))
    return {"valid": True, "errors": []}


@router.post("/instances/{instance_id}/submit", status_code=status.HTTP_201_CREATED)
def submit(
    instance_id: str,
    body: SubmitPayload,
    db: Session = Depends(get_session),
    actor: str = Depends(get_actor),
    taxonomy=Depends(get_taxonomy),
    objects=Depends(get_objects),
    storage=Depends(get_storage),
):
    inst, ctx = _context(db, instance_id, actor, taxonomy, objects, storage)
    form_row = _load_form(db, inst.form_id)
    form = FormSchema.model_validate(form_row.schema_json)
    errors = validate_submission(form, body.payload, ctx)
    if errors:
        db.add(Submission(instance_id=inst.id, form_id=form_row.id, payload=body.payload,
                          valid=False, errors_json=[e.to_dict() for e in errors], created_by=actor))
        db.commit()
        return JSONResponse(status_code=422, content=errors_payload(errors))

    sub = Submission(instance_id=inst.id, form_id=form_row.id, payload=body.payload,
                     valid=True, errors_json=[], created_by=actor)
    db.add(sub)
    inst.status = "submitted"
    db.commit()
    return {"id": sub.id, "instance_id": inst.id, "status": inst.status}
