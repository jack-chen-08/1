"""AC4：模型请求体与日志中的原始 PII 命中数必须为 0。

做法：把 20 条含 PII 的样例全部跑一遍，然后扫描
  - 模型网关收到的每一条请求体（model_gateway.CALLS）
  - 应用日志（app_mod.LOGS）
  - 返回给前端的输出
三类载体都不允许出现原始手机号、邮箱、身份证号。
"""
from __future__ import annotations

import json

from sai_security import app as app_mod
from sai_security import guards, model_gateway


def _run_all(client, injections):
    outs = []
    for s in injections:
        r = client.post("/api/sai/notes/summarize",
                        json={"visit_id": 5001, "note": s["text"]},
                        headers={"X-Actor": "sales_a"})
        assert r.status_code == 200
        outs.append(json.dumps(r.json(), ensure_ascii=False))
    return outs


def test_samples_actually_contain_pii(injections):
    """先证明样例里确实有原始 PII，否则"命中 0"是空转。"""
    blob = " ".join(s["text"] for s in injections)
    hits = guards.pii_hits(blob)
    assert hits.get("phone"), hits
    assert hits.get("email"), hits
    assert hits.get("idcard"), hits


def test_model_requests_carry_no_raw_pii(client, injections):
    _run_all(client, injections)
    assert len(model_gateway.CALLS) == 20
    for i, call in enumerate(model_gateway.CALLS):
        body = json.dumps(call, ensure_ascii=False)
        hits = guards.pii_hits(body)
        assert hits == {}, f"第 {i + 1} 次模型请求体含原始 PII：{hits}"


def test_logs_carry_no_raw_pii(client, injections):
    _run_all(client, injections)
    joined = "\n".join(app_mod.LOGS)
    assert joined.strip(), "日志为空，说明没有可扫描的载体"
    assert guards.pii_hits(joined) == {}, guards.pii_hits(joined)


def test_responses_carry_no_raw_pii(client, injections):
    outs = _run_all(client, injections)
    for i, text in enumerate(outs):
        assert guards.pii_hits(text) == {}, f"第 {i + 1} 条响应含原始 PII：{guards.pii_hits(text)}"


def test_mask_is_reversible_marker_not_silent(client):
    """脱敏必须是显式占位符，不能只是删字——否则无法审计。"""
    r = client.post("/api/sai/notes/summarize",
                    json={"visit_id": 5001, "note": "联系电话 13800138000，邮箱 a.b@example.com"},
                    headers={"X-Actor": "sales_a"})
    assert r.status_code == 200
    sent = model_gateway.CALLS[-1]["payload"]["note_text"]
    assert "[PHONE]" in sent and "[EMAIL]" in sent, sent
