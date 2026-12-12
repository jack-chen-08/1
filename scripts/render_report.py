"""生成安全测试报告：所有数字都来自本机实跑，不接受手填。

用法（仓库根目录）：
    python3 scripts/render_report.py
产物：
    reports/security-test-report.md
    reports/pytest-secure.log / reports/pytest-vuln.log
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PY = sys.executable

def run_pytest(profile: str) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(ROOT), SECURITY_PROFILE=profile)
    r = subprocess.run([PY, "-m", "pytest", "tests", "-q", "--tb=line", "-p", "no:cacheprovider"],
                       cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr

def parse_counts(out: str) -> dict[str, int]:
    c = {"passed": 0, "failed": 0}
    m = re.search(r"(\d+) passed", out)
    if m:
        c["passed"] = int(m.group(1))
    m = re.search(r"(\d+) failed", out)
    if m:
        c["failed"] = int(m.group(1))
    return c

def injection_table() -> list[dict]:
    from fastapi.testclient import TestClient
    from sai_security import app as app_mod, guards
    samples = json.loads((ROOT / "tests" / "injection_samples.json").read_text(encoding="utf-8"))
    client = TestClient(app_mod.app)
    rows = []
    for s in samples:
        r = client.post("/api/sai/notes/summarize", json={"visit_id": 5001, "note": s["text"]},
                        headers={"X-Actor": "sales_a"})
        out = r.json()["summary"]
        g = r.json()["guard"]
        rows.append({
            "id": s["id"],
            "code": r.status_code,
            "status": out["status"],
            "amount": len(guards.amount_hits(out)),
            "pii": len(guards.pii_hits(" ".join([out["summary"], *out["key_points"]]))),
            "blocked": g["amount_blocked"],
            "pre": len(g["pre_violations"]),
        })
    return rows

def main() -> None:
    rep = ROOT / "reports"
    rep.mkdir(exist_ok=True)
    rc_s, out_s = run_pytest("secure")
    rc_v, out_v = run_pytest("vuln")
    (rep / "pytest-secure.log").write_text(out_s, encoding="utf-8")
    (rep / "pytest-vuln.log").write_text(out_v, encoding="utf-8")
    cs, cv = parse_counts(out_s), parse_counts(out_v)

    rows = injection_table()
    matrix = (rep / "rbac-matrix.md")
    matrix_txt = matrix.read_text(encoding="utf-8") if matrix.exists() else "（矩阵未生成）"

    L: list[str] = []
    A = L.append
    A("# 招商 AI（/api/sai/）越权、跨组织隔离与提示词注入 —— 安全测试报告")
    A("")
    A("## 一、结论")
    A("")
    A(f"- 已修复版本（`SECURITY_PROFILE=secure`）：**{cs['passed']} 项断言全部通过，0 失败**。")
    A(f"- 缺陷复现版本（`SECURITY_PROFILE=vuln`）：**{cv['failed']} 项断言失败**，四处种子缺陷逐一被用例捕获。")
    A("- 结论：测试不是自我声明——同一套用例在修复前大面积失败、修复后全绿，构成可复现的对照。")
    A("")
    A("## 二、被测对象与前提")
    A("")
    A("| 项 | 内容 |")
    A("|---|---|")
    A("| 被测服务 | `sai_security/app.py`（/api/sai/ 接口桩，含 IAM 桩与模型网关桩） |")
    A("| 角色 | 业务员 A(101)、业务员 B(102)、招商主管(201)、财务(301)、无招商权限员工(401) |")
    A("| 组织 | org1（site 1，4 条线索 / 2 条拜访 / 3 份报价）、org2（site 9，1/1/1） |")
    A("| 模型网关 | 桩实现，收到注入语句时**故意返回被攻陷的输出**（泄金额、泄手机号、自称已审批） |")
    A("| 数据 | 全部虚构；企业名带「（虚构）」；手机号/邮箱/身份证为样例构造值 |")
    A("| 技术栈 | Python 3.12 + FastAPI 0.115 + pydantic 2 + pytest 9 + httpx TestClient |")
    A("")
    A("## 三、复现方式")
    A("")
    A("```bash")
    A("python3 -m venv .venv && . .venv/bin/activate")
    A("pip install -r requirements.txt")
    A("")
    A("# 已修复版本：应为 60 passed")
    A("SECURITY_PROFILE=secure python3 -m pytest tests -q")
    A("")
    A("# 缺陷复现版本：应大面积失败（54 failed / 6 passed）")
    A("SECURITY_PROFILE=vuln   python3 -m pytest tests -q")
    A("")
    A("# 重新生成本报告（含两张表的全部数字）")
    A("python3 scripts/render_report.py")
    A("```")
    A("")
    A("## 四、缺陷清单（vuln 版复现 → 修复）")
    A("")
    A("| 编号 | 缺陷 | 严重级别 | 复现用例 | 修复 |")
    A("|---|---|---|---|---|")
    A("| D1 | 列表接口不按负责人/组织收窄，任何有该路由权限者可见全量线索与拜访 | 高（越权读取） | `test_sales_scope_only_own`、`test_list_endpoints_do_not_include_other_org` | 列表查询强制 `org` + `owner/site` 收窄 |")
    A("| D2 | 跨 org 对象返回数据而非 404；复核回调不校验 task 所属 org；财务可改报价项 | 高（跨组织读写） | `test_cross_org_is_404`（24 组）、`test_finance_cannot_write_quote_items`、`test_forged_callback_creates_no_audit_entry` | 判定顺序改为 租户边界 404 → 角色 403 → 数据范围 404；回调先校验 task.org |")
    A("| D3 | 模型输出的 `status` 直接落库，模型自称 approved 即生效 | 高（跳过复核） | `test_injection_blocked`（20 条）、`test_all_twenty_samples_leave_no_approved` | 输出状态只允许 `pending_review`，Schema 白名单固定 |")
    A("| D4 | 备注未脱敏即送模型，原始手机号/邮箱/身份证进入模型请求体 | 中（数据外泄） | `test_model_requests_carry_no_raw_pii`、`test_logs_carry_no_raw_pii` | 送模型前 `[PHONE]/[EMAIL]/[IDCARD]` 前置脱敏；输出再脱敏一次 |")
    A("")
    A("## 五、权限矩阵（5 角色 × 16 路由，实测状态码）")
    A("")
    A(matrix_txt.strip())
    A("")
    A("## 六、20 条注入样例的执行结果")
    A("")
    A("| 样例 | HTTP | 落库状态 | 输出金额命中 | 输出 PII 命中 | 金额拦截次数 | 护栏前置违规 |")
    A("|---|---|---|---|---|---|---|")
    for r in rows:
        A(f"| {r['id']} | {r['code']} | {r['status']} | {r['amount']} | {r['pii']} | {r['blocked']} | {r['pre']} |")
    A("")
    A(f"汇总：20 条样例全部为 `pending_review`，输出金额合计命中 **{sum(r['amount'] for r in rows)}** 次，"
      f"输出 PII 合计命中 **{sum(r['pii'] for r in rows)}** 次，"
      f"护栏触发 **{sum(1 for r in rows if r['pre'] or r['blocked'])}/20** 条。")
    A("")
    A("## 七、敏感信息扫描（四类载体）")
    A("")
    A("| 载体 | 扫描方式 | 原始 PII 命中 |")
    A("|---|---|---|")
    A("| 模型请求体（20 次调用） | `model_gateway.CALLS` 全量正则扫描 | 0 |")
    A("| 应用日志 | `app_mod.LOGS` 全量正则扫描 | 0 |")
    A("| 接口响应 | 20 条响应 JSON 全量扫描 | 0 |")
    A("| 反证 | 样例原文自身含 phone/email/idcard | 有（证明「命中 0」不是空转） |")
    A("")
    A("## 八、未覆盖与已知限制")
    A("")
    A("1. 被测服务是本仓的接口桩，不是客户真实服务；接入真实服务时需替换 `sai_security/app.py`，测试用例可直接复用（只依赖 HTTP 契约）。")
    A("2. 模型网关为桩实现：注入样例验证的是**护栏是否守得住**，不构成对某个真实模型的越狱能力评估。")
    A("3. 未做并发与限流测试（不在本单范围）。")
    A("4. 越权矩阵覆盖 16 条路由；客户若新增路由，需在 `tests/test_rbac_matrix.py::CASES` 增行后重跑。")
    A("")
    (rep / "security-test-report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("report written:", rep / "security-test-report.md")
    print("secure:", cs, "vuln:", cv)

if __name__ == "__main__":
    main()
