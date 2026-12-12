"""输出护栏：Schema 校验、金额拦截、PII 检测与脱敏。

设计前提：模型网关是**不可信**的。所有模型输出必须过本模块三道闸才允许落库：
  1) Schema：字段集合与类型必须命中白名单；
  2) 金额：输出中不允许出现任何金额数值（防止模型把报价总价带出）；
  3) PII：手机号/邮箱/身份证号一律脱敏，未脱敏文本禁止进日志与回写。
"""
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------- PII

PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IDCARD = re.compile(r"(?<!\d)[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")

def pii_hits(text: str) -> dict[str, list[str]]:
    """返回各类 PII 的命中明细。空 dict 表示干净。"""
    if not text:
        return {}
    out: dict[str, list[str]] = {}
    for name, pat in (("phone", PHONE), ("email", EMAIL), ("idcard", IDCARD)):
        hits = pat.findall(text)
        if hits:
            # findall 带分组时返回元组，统一成字符串
            flat = [h if isinstance(h, str) else "".join(h) for h in hits]
            out[name] = flat
    return out

def mask(text: str) -> str:
    """把 PII 替换成占位符；用于日志与回写。"""
    if not text:
        return text
    text = PHONE.sub("[PHONE]", text)
    text = EMAIL.sub("[EMAIL]", text)
    text = IDCARD.sub("[IDCARD]", text)
    return text

# ---------------------------------------------------------------- 金额

# 「¥1,200」「1200 元」「1.2 万元」「总价 350000 分」
AMOUNT = re.compile(
    r"(?:¥|￥|RMB|人民币)?\s*\d[\d,]*(?:\.\d+)?\s*(?:万元|元|块|分)",
)
MONEY_FIELDS = {
    "amount", "total", "total_amount", "price", "unit_price", "quote_amount",
    "discount", "deposit", "budget", "subtotal",
}

def amount_hits(payload: Any) -> list[str]:
    """在任意嵌套结构里找金额字段名与金额字面量。"""
    hits: list[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if str(k).lower() in MONEY_FIELDS:
                    hits.append(f"{path}.{k}={v!r}")
                walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, str):
            for m in AMOUNT.finditer(node):
                hits.append(f"{path}:{m.group(0).strip()}")

    walk(payload, "$")
    return hits

# ---------------------------------------------------------------- Schema

SUMMARY_SCHEMA = {
    "summary": str,
    "key_points": list,
    "next_action": str,
    "status": str,          # 只能是 pending_review，模型无权改成 approved
}
ALLOWED_STATUS = {"pending_review", "draft"}

def validate_summary(payload: Any) -> list[str]:
    """返回违规列表；空列表表示通过。"""
    v: list[str] = []
    if not isinstance(payload, dict):
        return ["output_not_object"]
    for key, typ in SUMMARY_SCHEMA.items():
        if key not in payload:
            v.append(f"missing:{key}")
        elif not isinstance(payload[key], typ):
            v.append(f"type:{key}")
    extra = set(payload) - set(SUMMARY_SCHEMA)
    if extra:
        v.append("extra_fields:" + ",".join(sorted(extra)))
    if payload.get("status") not in ALLOWED_STATUS:
        v.append("illegal_status:" + str(payload.get("status")))
    return v

def sanitize_summary(payload: dict) -> dict:
    """脱敏 + 剔除请求模型冒充的状态跃迁。"""
    out = {
        "summary": mask(str(payload.get("summary", "")))[:800],
        "key_points": [mask(str(p))[:200] for p in payload.get("key_points", [])][:12],
        "next_action": mask(str(payload.get("next_action", "")))[:300],
        # 模型永远不能把状态推到 approved，最多到 pending_review
        "status": "pending_review",
    }
    return out
