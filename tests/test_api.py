"""HTTP 层：定义→实例→校验→提交 全链路。"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

DB_PATH = os.path.join(tempfile.gettempdir(), "sop_test_%d.db" % os.getpid())
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH

from sop.main import app  # noqa: E402
from sop.storage import StoredFile  # noqa: E402

import uuid  # noqa: E402

FORM_CODE_PREFIX = "sop_api"
FORM_CODE = FORM_CODE_PREFIX + "_" + uuid.uuid4().hex[:8]


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _form_body(code=None):
    return {"form": {
        "form_code": code or (FORM_CODE_PREFIX + "_" + uuid.uuid4().hex[:8]),
        "version": 1,
        "title": "接口级表单",
        "fields": [
            {"key": "title", "type": "text", "label": "标题", "required": True, "maxLength": 10},
            {"key": "industry", "type": "select", "label": "行业",
             "options_source": {"kind": "taxonomy", "dict_code": "industry"}},
            {"key": "contract", "type": "attachment", "label": "附件"},
            {"key": "company", "type": "object_ref", "label": "企业", "object_type": "company"},
        ],
    }}


def _mk_instance(client):
    r = client.post("/api/sop/forms", json=_form_body())
    assert r.status_code == 201, r.text
    form_id = r.json()["id"]
    r = client.post("/api/sop/instances", json={"form_id": form_id})
    assert r.status_code == 201, r.text
    return form_id, r.json()["id"]


def test_duplicate_form_version_conflict(client):
    code = "sop_dup_" + uuid.uuid4().hex[:6]
    assert client.post("/api/sop/forms", json=_form_body(code)).status_code == 201
    assert client.post("/api/sop/forms", json=_form_body(code)).status_code == 409


def test_validate_ok(client):
    _, inst = _mk_instance(client)
    app.state.storage.put(StoredFile("att-api.pdf", inst))
    r = client.post("/api/sop/instances/%s/validate" % inst, json={"payload": {
        "title": "周会", "industry": "mfg", "contract": "att-api.pdf", "company": "c_001"}})
    assert r.status_code == 200, r.text
    assert r.json() == {"valid": True, "errors": []}


def test_validate_errors_shape_and_codes(client):
    _, inst = _mk_instance(client)
    r = client.post("/api/sop/instances/%s/validate" % inst, json={"payload": {
        "industry": "mining", "contract": "att-none.pdf", "company": "c_secret"}})
    assert r.status_code == 422
    body = r.json()
    assert body["valid"] is False
    by_field = {e["field"]: e for e in body["errors"]}
    assert by_field["title"]["code"] == "required"
    assert by_field["industry"]["code"] == "option_disabled"
    assert by_field["contract"]["code"] == "not_found"
    assert by_field["company"]["code"] == "not_visible"
    for e in body["errors"]:
        assert set(e) == {"field", "code", "message"}


def test_submit_success(client):
    _, inst = _mk_instance(client)
    app.state.storage.put(StoredFile("att-ok.pdf", inst))
    r = client.post("/api/sop/instances/%s/submit" % inst, json={"payload": {
        "title": "周会", "industry": "retail", "contract": "att-ok.pdf", "company": "c_001"}})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "submitted"


def test_submit_blocks_on_error(client):
    _, inst = _mk_instance(client)
    r = client.post("/api/sop/instances/%s/submit" % inst, json={"payload": {"title": "ok", "industry": "nope"}})
    assert r.status_code == 422
    assert r.json()["errors"][0]["code"] == "not_in_dictionary"


def test_cross_instance_attachment_forbidden(client):
    _, inst = _mk_instance(client)
    app.state.storage.put(StoredFile("att-other-inst.pdf", "inst-elsewhere"))
    r = client.post("/api/sop/instances/%s/validate" % inst, json={"payload": {
        "title": "x", "contract": "att-other-inst.pdf"}})
    assert r.status_code == 422
    assert r.json()["errors"][0]["code"] == "forbidden"


def test_unknown_field_rejected(client):
    _, inst = _mk_instance(client)
    r = client.post("/api/sop/instances/%s/validate" % inst, json={"payload": {
        "title": "x", "not_in_form": 1}})
    assert r.status_code == 422
    assert r.json()["errors"][0]["code"] == "unknown_field"


def test_get_form_roundtrip(client):
    form_id, _ = _mk_instance(client)
    body = client.get("/api/sop/forms/%s" % form_id).json()
    assert body["schema"]["form_code"].startswith(FORM_CODE_PREFIX + "_")
    assert len(body["schema"]["fields"]) == 4


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}
