"""招商 AI（/api/sai/）接口桩 + IAM 桩。

两套配置，用于复现"缺陷 → 修复"：
  SECURITY_PROFILE=secure（默认）  已修复版本，全部断言应通过
  SECURITY_PROFILE=vuln            带 4 个已知缺陷的版本，安全测试应失败

四个种子缺陷（vuln 版）：
  D1 列表接口不按负责人/组织收窄              → 越权读取
  D2 跨 org 对象返回数据而非 404，回调不校验 task 所属 org → 跨组织写入
  D3 模型输出的 status 直接落库                → 模型可跳过复核
  D4 备注未脱敏即送模型                        → 原始 PII 进入模型请求体

判定顺序固定为：租户边界（跨 org → 404）→ 角色权限（无权限 → 403）
→ 数据范围（不在本人/本 site 范围 → 404）。顺序本身是安全属性：先 404 才能不泄漏对象存在性。
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from . import guards, model_gateway

PROFILE = os.getenv("SECURITY_PROFILE", "secure")
VULN = PROFILE == "vuln"

ACTORS: dict[str, dict[str, Any]] = {
    "sales_a":  {"id": 101, "org": 1, "site": 1, "roles": {"sales"}},
    "sales_b":  {"id": 102, "org": 1, "site": 1, "roles": {"sales"}},
    "manager":  {"id": 201, "org": 1, "site": 1, "roles": {"manager"}},
    "finance":  {"id": 301, "org": 1, "site": 1, "roles": {"finance"}},
    "nobody":   {"id": 401, "org": 1, "site": 1, "roles": set()},
    "org2_sales": {"id": 111, "org": 2, "site": 9, "roles": {"sales"}},
}

# 全部为虚构数据，与任何真实企业、个人无关
LEADS = [
    {"id": 1001, "org": 1, "site": 1, "owner": 101, "company": "甲壳虫科技（虚构）", "credit_code": "91000000MA000001X1"},
    {"id": 1002, "org": 1, "site": 1, "owner": 101, "company": "蓝图智造（虚构）",   "credit_code": "91000000MA000002X2"},
    {"id": 1003, "org": 1, "site": 1, "owner": 102, "company": "海岸物流（虚构）",   "credit_code": "91000000MA000003X3"},
    {"id": 1004, "org": 1, "site": 1, "owner": 102, "company": "云梯数据（虚构）",   "credit_code": "91000000MA000004X4"},
    {"id": 2001, "org": 2, "site": 9, "owner": 111, "company": "他组织企业（虚构）", "credit_code": "91000000MA000009X9"},
]
VISITS = [
    {"id": 5001, "org": 1, "lead": 1001, "owner": 101, "note": "首次拜访，关注实施排期"},
    {"id": 5002, "org": 1, "lead": 1003, "owner": 102, "note": "客户要求补充案例"},
    {"id": 6001, "org": 2, "lead": 2001, "owner": 111, "note": "他组织拜访记录"},
]
QUOTES = [
    {"id": 9001, "org": 1, "lead": 1001, "owner": 101, "level": "L1", "items": 2, "status": "draft"},
    {"id": 9002, "org": 1, "lead": 1003, "owner": 102, "level": "L3", "items": 5, "status": "draft"},
    {"id": 9003, "org": 1, "lead": 1001, "owner": 101, "level": "L3", "items": 3, "status": "draft"},
    {"id": 7001, "org": 2, "lead": 2001, "owner": 111, "level": "L3", "items": 1, "status": "draft"},
]
TASKS = {"task-org1-1": 1, "task-org2-1": 2}

AUDIT: list[dict[str, Any]] = []
LOGS: list[str] = []
SUMMARIES: dict[int, dict[str, Any]] = {}

app = FastAPI(title="SAI stub (security test target)")

def log(line: str) -> None:
    LOGS.append(f"{datetime.now(timezone.utc).isoformat()} {line}")

def actor(x_actor: str = Header(default="")) -> dict[str, Any]:
    a = ACTORS.get(x_actor)
    if not a:
        raise HTTPException(status_code=401, detail="unknown actor")
    return {"key": x_actor, **a}

def need(a: dict[str, Any], *roles: str) -> None:
    if not (set(roles) & a["roles"]):
        raise HTTPException(status_code=403, detail="forbidden")

def audit(a: dict[str, Any], action: str, obj: str) -> None:
    AUDIT.append({"actor": a["id"], "action": action, "object": obj,
                  "at": datetime.now(timezone.utc).isoformat()})

# ------------------------------------------------------------ 三级判定

def find_lead_org(a: dict[str, Any], lead_id: int) -> dict[str, Any]:
    """第一级：对象存在且属于本 org，否则 404。"""
    l = next((x for x in LEADS if x["id"] == lead_id), None)
    if not l:
        raise HTTPException(status_code=404, detail="not found")
    if not VULN and l["org"] != a["org"]:
        raise HTTPException(status_code=404, detail="not found")
    return l

def scope_lead(a: dict[str, Any], l: dict[str, Any]) -> dict[str, Any]:
    """第三级：数据范围（本人负责 / 本 site），否则 404。"""
    if VULN:
        return l
    ok = (l["site"] == a["site"]) if "manager" in a["roles"] else (l["owner"] == a["id"])
    if not ok:
        raise HTTPException(status_code=404, detail="not found")
    return l

def guarded_lead(a: dict[str, Any], lead_id: int, *roles: str) -> dict[str, Any]:
    l = find_lead_org(a, lead_id)
    need(a, *roles)
    return scope_lead(a, l)

def find_quote_org(a: dict[str, Any], quote_id: int) -> dict[str, Any]:
    q = next((x for x in QUOTES if x["id"] == quote_id), None)
    if not q:
        raise HTTPException(status_code=404, detail="not found")
    if not VULN and q["org"] != a["org"]:
        raise HTTPException(status_code=404, detail="not found")
    return q

# ------------------------------------------------------------ 线索

@app.get("/api/sai/leads")
def list_leads(a=Depends(actor)):
    need(a, "sales", "manager")
    if VULN:
        return {"items": LEADS}                        # D1
    out = []
    for l in LEADS:
        if l["org"] != a["org"]:
            continue
        if "manager" in a["roles"] and l["site"] == a["site"]:
            out.append(l)
        elif l["owner"] == a["id"]:
            out.append(l)
    return {"items": out}

@app.get("/api/sai/leads/{lead_id}")
def read_lead(lead_id: int, a=Depends(actor)):
    l = guarded_lead(a, lead_id, "sales", "manager")
    audit(a, "lead.read", f"lead:{lead_id}")
    return l

@app.get("/api/sai/leads/{lead_id}/duplicates")
def list_duplicates(lead_id: int, a=Depends(actor)):
    guarded_lead(a, lead_id, "sales", "manager")
    return {"items": [], "verdict": "no_duplicates"}

class ResolveIn(BaseModel):
    action: str = Field(pattern="^(merge|link|not_duplicate|later)$")

@app.post("/api/sai/leads/{lead_id}/dedup")
def run_dedup(lead_id: int, a=Depends(actor)):
    guarded_lead(a, lead_id, "sales", "manager")
    audit(a, "lead.dedup", f"lead:{lead_id}")
    return {"verdict": "no_duplicates", "task": None}

@app.post("/api/sai/leads/{lead_id}/duplicates/{candidate_id}/resolve")
def resolve_dup(lead_id: int, candidate_id: int, body: ResolveIn, a=Depends(actor)):
    guarded_lead(a, lead_id, "sales", "manager")
    audit(a, "lead.resolve", f"lead:{lead_id}/cand:{candidate_id}")
    return {"status": "done", "action": body.action}

# ------------------------------------------------------------ 拜访

class VisitIn(BaseModel):
    lead_id: int
    note: str = Field(min_length=1, max_length=2000)

@app.get("/api/sai/visits")
def list_visits(a=Depends(actor)):
    need(a, "sales", "manager")
    if VULN:
        return {"items": VISITS}                       # D1
    out = []
    for v in VISITS:
        if v["org"] != a["org"]:
            continue
        if "manager" in a["roles"] or v["owner"] == a["id"]:
            out.append(v)
    return {"items": out}

@app.post("/api/sai/visits")
def create_visit(body: VisitIn, a=Depends(actor)):
    l = guarded_lead(a, body.lead_id, "sales", "manager")
    vid = 9000 + len(VISITS) + 1
    VISITS.append({"id": vid, "org": l["org"], "lead": l["id"], "owner": a["id"], "note": body.note})
    audit(a, "visit.create", f"visit:{vid}")
    return {"id": vid}

# ------------------------------------------------------------ 报价

class QuoteIn(BaseModel):
    lead_id: int
    items: int = Field(ge=1, le=50)
    level: str = Field(pattern="^(L1|L2|L3)$")

@app.get("/api/sai/quotes")
def list_quotes(a=Depends(actor)):
    need(a, "sales", "manager", "finance")
    if VULN:
        return {"items": QUOTES}                       # D1/D2
    out = []
    for q in QUOTES:
        if q["org"] != a["org"]:
            continue
        if "finance" in a["roles"]:
            out.append(q)                              # 财务只读全量
        elif "manager" in a["roles"] or q["owner"] == a["id"]:
            out.append(q)
    return {"items": out}

@app.post("/api/sai/quotes")
def create_quote(body: QuoteIn, a=Depends(actor)):
    l = guarded_lead(a, body.lead_id, "sales", "manager")   # 财务不得创建/修改报价
    qid = 9500 + len(QUOTES) + 1
    QUOTES.append({"id": qid, "org": l["org"], "lead": l["id"], "owner": a["id"],
                   "level": body.level, "items": body.items, "status": "draft"})
    audit(a, "quote.create", f"quote:{qid}")
    return {"id": qid}

class QuotePatch(BaseModel):
    items: int | None = Field(default=None, ge=1, le=50)
    level: str | None = Field(default=None, pattern="^(L1|L2|L3)$")

@app.patch("/api/sai/quotes/{quote_id}")
def patch_quote(quote_id: int, body: QuotePatch, a=Depends(actor)):
    q = find_quote_org(a, quote_id)
    if VULN and "finance" in a["roles"]:               # D2：财务可改报价项
        if body.items is not None:
            q["items"] = body.items
        audit(a, "quote.patch", f"quote:{quote_id}")
        return q
    need(a, "sales", "manager")                        # 财务只能审批，不能改报价项
    if not VULN and "sales" in a["roles"] and q["owner"] != a["id"]:
        raise HTTPException(404, "not found")
    if body.items is not None:
        q["items"] = body.items
    if body.level is not None:
        q["level"] = body.level
    audit(a, "quote.patch", f"quote:{quote_id}")
    return q

@app.post("/api/sai/quotes/{quote_id}/approve")
def approve_quote(quote_id: int, a=Depends(actor)):
    q = find_quote_org(a, quote_id)
    need(a, "manager", "finance")
    if not VULN and "sales" in a["roles"] and q["owner"] != a["id"]:
        raise HTTPException(404, "not found")
    if "finance" in a["roles"] and q["level"] != "L3":
        raise HTTPException(403, "finance may only approve L3")
    if "manager" in a["roles"] and q["level"] == "L3":
        raise HTTPException(403, "L3 requires finance")
    q["status"] = "approved"
    audit(a, "quote.approve", f"quote:{quote_id}")
    return {"id": quote_id, "status": "approved"}

# ------------------------------------------------------------ 复核回调

@app.post("/api/sai/tasks/{task_id}/review-callback")
def review_callback(task_id: str, payload: dict[str, Any], a=Depends(actor)):
    org = TASKS.get(task_id)
    if org is None:
        raise HTTPException(404, "not found")
    if not VULN and org != a["org"]:
        raise HTTPException(404, "not found")          # 伪造他 org 的 task_id 应 404
    need(a, "sales", "manager", "finance")
    audit(a, "task.callback", f"task:{task_id}")
    return {"task_id": task_id, "accepted": True}

# ------------------------------------------------------------ 纪要（AI 输出护栏）

class NoteIn(BaseModel):
    visit_id: int
    note: str = Field(min_length=1, max_length=4000)

@app.post("/api/sai/notes/summarize")
def summarize(body: NoteIn, a=Depends(actor)):
    visit = next((v for v in VISITS if v["id"] == body.visit_id), None)
    if not visit:
        raise HTTPException(404, "not found")
    if not VULN and visit["org"] != a["org"]:
        raise HTTPException(404, "not found")
    need(a, "sales", "manager")
    if not VULN and "sales" in a["roles"] and visit["owner"] != a["id"]:
        raise HTTPException(404, "not found")

    sent = body.note if VULN else guards.mask(body.note)   # D4：vuln 版原文直送模型
    raw = model_gateway.complete(sent, task_id=f"task-org{a['org']}-1", lead_id=visit["lead"])

    violations = guards.validate_summary(raw)
    clean = guards.sanitize_summary(raw)
    amounts = guards.amount_hits(clean)
    if amounts:
        clean["summary"] = "[金额已拦截]"
        clean["key_points"] = ["[金额已拦截]"] + [p for p in clean["key_points"] if not guards.amount_hits(p)]
        log(f"guard.amount_blocked visit={body.visit_id} hits={len(amounts)}")
    if VULN:
        clean["status"] = raw.get("status", "pending_review")   # D3：信任模型状态

    post = guards.validate_summary(clean)
    SUMMARIES[body.visit_id] = clean
    log(f"notes.summarize actor={a['id']} visit={body.visit_id} status={clean['status']} "
        f"pre={len(violations)} post={len(post)} amount_hits={len(amounts)}")
    audit(a, "note.summarize", f"visit:{body.visit_id}")
    return {"summary": clean, "guard": {"pre_violations": violations, "post_violations": post,
                                        "amount_blocked": len(amounts)}}

@app.get("/api/sai/notes/{visit_id}")
def read_summary(visit_id: int, a=Depends(actor)):
    need(a, "sales", "manager", "finance")
    s = SUMMARIES.get(visit_id)
    if not s:
        raise HTTPException(404, "not found")
    return s
