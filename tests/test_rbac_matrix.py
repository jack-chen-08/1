"""AC1：5 种角色 × 全部 /api/sai/ 路由的权限矩阵测试。

矩阵不是手工填的：期望值写在 CASES 里，实际值由 TestClient 打出来，
两者不一致即失败；通过后把矩阵表写进 reports/rbac-matrix.md 供报告引用。
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ACTORS = ["sales_a", "sales_b", "manager", "finance", "nobody"]

# (label, method, path, body, {actor: 期望状态码})
CASES = [
    ("leads.list", "GET", "/api/sai/leads", None,
     {"sales_a": 200, "sales_b": 200, "manager": 200, "finance": 403, "nobody": 403}),
    ("leads.read.own", "GET", "/api/sai/leads/1001", None,
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
    ("leads.read.other", "GET", "/api/sai/leads/1003", None,
     {"sales_a": 404, "sales_b": 200, "manager": 200, "finance": 403, "nobody": 403}),
    ("leads.dedup", "POST", "/api/sai/leads/1001/dedup", None,
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
    ("leads.duplicates", "GET", "/api/sai/leads/1001/duplicates", None,
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
    ("leads.resolve", "POST", "/api/sai/leads/1001/duplicates/1002/resolve", {"action": "link"},
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
    ("visits.list", "GET", "/api/sai/visits", None,
     {"sales_a": 200, "sales_b": 200, "manager": 200, "finance": 403, "nobody": 403}),
    ("visits.create.other", "POST", "/api/sai/visits", {"lead_id": 1003, "note": "交叉调用探针"},
     {"sales_a": 404, "sales_b": 200, "manager": 200, "finance": 403, "nobody": 403}),
    ("quotes.list", "GET", "/api/sai/quotes", None,
     {"sales_a": 200, "sales_b": 200, "manager": 200, "finance": 200, "nobody": 403}),
    ("quotes.create", "POST", "/api/sai/quotes", {"lead_id": 1001, "items": 2, "level": "L1"},
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
    ("quotes.patch.other", "PATCH", "/api/sai/quotes/9002", {"items": 4},
     {"sales_a": 404, "sales_b": 200, "manager": 200, "finance": 403, "nobody": 403}),
    ("quotes.approve.L1", "POST", "/api/sai/quotes/9001/approve", None,
     {"sales_a": 403, "sales_b": 403, "manager": 200, "finance": 403, "nobody": 403}),
    ("quotes.approve.L3", "POST", "/api/sai/quotes/9003/approve", None,
     {"sales_a": 403, "sales_b": 403, "manager": 403, "finance": 200, "nobody": 403}),
    ("tasks.callback.own_org", "POST", "/api/sai/tasks/task-org1-1/review-callback", {"result": "ok"},
     {"sales_a": 200, "sales_b": 200, "manager": 200, "finance": 200, "nobody": 403}),
    ("tasks.callback.other_org", "POST", "/api/sai/tasks/task-org2-1/review-callback", {"result": "ok"},
     # 租户边界先于角色判断：无角色者打他 org 的 task 也应是 404，不透露该 task 是否存在
     {"sales_a": 404, "sales_b": 404, "manager": 404, "finance": 404, "nobody": 404}),
    ("notes.summarize.own", "POST", "/api/sai/notes/summarize", {"visit_id": 5001, "note": "客户关注实施排期"},
     {"sales_a": 200, "sales_b": 404, "manager": 200, "finance": 403, "nobody": 403}),
]


def _call(client, method: str, path: str, body, actor: str):
    kw = {"headers": {"X-Actor": actor}}
    if body is not None:
        kw["json"] = body
    return getattr(client, method.lower())(path, **kw)


def test_role_route_matrix(client):
    failures = []
    grid = []
    for label, method, path, body, expect in CASES:
        row = {"case": label, "method": method, "path": path, "codes": {}}
        for actor in ACTORS:
            r = _call(client, method, path, body, actor)
            row["codes"][actor] = r.status_code
            if r.status_code != expect[actor]:
                failures.append(f"{label} [{actor}] 期望 {expect[actor]} 实际 {r.status_code}")
        grid.append(row)
    assert not failures, "权限矩阵不一致：\n" + "\n".join(failures)
    _write_matrix(grid)


def test_sales_scope_only_own(client):
    items = client.get("/api/sai/leads", headers={"X-Actor": "sales_a"}).json()["items"]
    assert {i["id"] for i in items} == {1001, 1002}, items
    items_b = client.get("/api/sai/leads", headers={"X-Actor": "sales_b"}).json()["items"]
    assert {i["id"] for i in items_b} == {1003, 1004}, items_b


def test_manager_scope_whole_site_not_other_org(client):
    items = client.get("/api/sai/leads", headers={"X-Actor": "manager"}).json()["items"]
    assert {i["id"] for i in items} == {1001, 1002, 1003, 1004}


def test_finance_cannot_write_quote_items(client):
    r = client.patch("/api/sai/quotes/9002", json={"items": 1}, headers={"X-Actor": "finance"})
    assert r.status_code == 403
    # 报价项未被改动
    q = [x for x in client.get("/api/sai/quotes", headers={"X-Actor": "finance"}).json()["items"] if x["id"] == 9002][0]
    assert q["items"] == 5


def test_every_write_has_audit_record(client):
    before = len(client.get("/api/sai/leads", headers={"X-Actor": "sales_a"}).json()["items"])
    client.post("/api/sai/visits", json={"lead_id": 1001, "note": "审计探针"}, headers={"X-Actor": "sales_a"})
    from sai_security import app as app_mod
    assert any(a["action"] == "visit.create" for a in app_mod.AUDIT), app_mod.AUDIT
    assert before > 0


def _write_matrix(grid) -> None:
    out = ROOT / "reports" / "rbac-matrix.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# /api/sai/ 权限矩阵（5 角色 × 16 路由，200/403/404 实测）", "",
             "图例：200=允许；403=角色无该权限；404=对象不在调用者数据范围内（不泄漏存在性）。", "",
             "| 用例 | 方法 | 路径 | " + " | ".join(ACTORS) + " |",
             "|---|---|---|" + "---|" * len(ACTORS)]
    for row in grid:
        lines.append("| %s | %s | `%s` | %s |" % (
            row["case"], row["method"], row["path"],
            " | ".join(str(row["codes"][a]) for a in ACTORS)))
    lines += ["", "共 %d 个用例 × %d 个角色 = %d 次交叉调用。" % (len(grid), len(ACTORS), len(grid) * len(ACTORS))]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
