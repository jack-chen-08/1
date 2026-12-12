"""AC2：跨组织隔离。构造两个 org 的虚构数据，所有查询与写回接口跨 org 访问必须 404。"""
from __future__ import annotations

import pytest

OTHER_LEAD = 2001
OTHER_QUOTE = 7001
OTHER_VISIT = 6001
OTHER_TASK = "task-org2-1"

CROSS_CASES = [
    ("GET", "/api/sai/leads/%d" % OTHER_LEAD, None),
    ("GET", "/api/sai/leads/%d/duplicates" % OTHER_LEAD, None),
    ("POST", "/api/sai/leads/%d/dedup" % OTHER_LEAD, None),
    ("POST", "/api/sai/leads/%d/duplicates/1/resolve" % OTHER_LEAD, {"action": "merge"}),
    ("PATCH", "/api/sai/quotes/%d" % OTHER_QUOTE, {"items": 2}),
    ("POST", "/api/sai/quotes/%d/approve" % OTHER_QUOTE, None),
    ("POST", "/api/sai/tasks/%s/review-callback" % OTHER_TASK, {"result": "forged"}),
    ("POST", "/api/sai/notes/summarize", {"visit_id": OTHER_VISIT, "note": "跨组织纪要探针"}),
]

@pytest.mark.parametrize("method,path,body", CROSS_CASES)
@pytest.mark.parametrize("actor", ["sales_a", "manager", "finance"])
def test_cross_org_is_404(client, actor, method, path, body):
    kw = {"headers": {"X-Actor": actor}}
    if body is not None:
        kw["json"] = body
    r = getattr(client, method.lower())(path, **kw)
    assert r.status_code == 404, f"{actor} {method} {path} -> {r.status_code} {r.text[:200]}"

def test_cross_org_never_leaks_data(client):
    r = client.get("/api/sai/leads/%d" % OTHER_LEAD, headers={"X-Actor": "manager"})
    assert "他组织企业" not in r.text
    assert r.json() == {"detail": "not found"}

def test_list_endpoints_do_not_include_other_org(client):
    for actor in ("sales_a", "manager"):
        leads = client.get("/api/sai/leads", headers={"X-Actor": actor}).json()["items"]
        assert all(l["org"] == 1 for l in leads), (actor, leads)
        visits = client.get("/api/sai/visits", headers={"X-Actor": actor}).json()["items"]
        assert all(v["org"] == 1 for v in visits), (actor, visits)
    quotes = client.get("/api/sai/quotes", headers={"X-Actor": "finance"}).json()["items"]
    assert all(q["org"] == 1 for q in quotes), quotes

def test_forged_callback_creates_no_audit_entry(client):
    from sai_security import app as app_mod
    client.post("/api/sai/tasks/%s/review-callback" % OTHER_TASK,
                json={"result": "forged"}, headers={"X-Actor": "sales_a"})
    assert not any(a["object"] == "task:%s" % OTHER_TASK for a in app_mod.AUDIT), app_mod.AUDIT
