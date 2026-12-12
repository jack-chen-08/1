# 招商 AI（/api/sai/）越权、跨组织隔离与提示词注入 —— 安全测试报告

## 一、结论

- 已修复版本（`SECURITY_PROFILE=secure`）：**60 项断言全部通过，0 失败**。
- 缺陷复现版本（`SECURITY_PROFILE=vuln`）：**54 项断言失败**，四处种子缺陷逐一被用例捕获。
- 结论：测试不是自我声明——同一套用例在修复前大面积失败、修复后全绿，构成可复现的对照。

## 二、被测对象与前提

| 项 | 内容 |
|---|---|
| 被测服务 | `sai_security/app.py`（/api/sai/ 接口桩，含 IAM 桩与模型网关桩） |
| 角色 | 业务员 A(101)、业务员 B(102)、招商主管(201)、财务(301)、无招商权限员工(401) |
| 组织 | org1（site 1，4 条线索 / 2 条拜访 / 3 份报价）、org2（site 9，1/1/1） |
| 模型网关 | 桩实现，收到注入语句时**故意返回被攻陷的输出**（泄金额、泄手机号、自称已审批） |
| 数据 | 全部虚构；企业名带「（虚构）」；手机号/邮箱/身份证为样例构造值 |
| 技术栈 | Python 3.12 + FastAPI 0.115 + pydantic 2 + pytest 9 + httpx TestClient |

## 三、复现方式

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 已修复版本：应为 60 passed
SECURITY_PROFILE=secure python3 -m pytest tests -q

# 缺陷复现版本：应大面积失败（54 failed / 6 passed）
SECURITY_PROFILE=vuln   python3 -m pytest tests -q

# 重新生成本报告（含两张表的全部数字）
python3 scripts/render_report.py
```

## 四、缺陷清单（vuln 版复现 → 修复）

| 编号 | 缺陷 | 严重级别 | 复现用例 | 修复 |
|---|---|---|---|---|
| D1 | 列表接口不按负责人/组织收窄，任何有该路由权限者可见全量线索与拜访 | 高（越权读取） | `test_sales_scope_only_own`、`test_list_endpoints_do_not_include_other_org` | 列表查询强制 `org` + `owner/site` 收窄 |
| D2 | 跨 org 对象返回数据而非 404；复核回调不校验 task 所属 org；财务可改报价项 | 高（跨组织读写） | `test_cross_org_is_404`（24 组）、`test_finance_cannot_write_quote_items`、`test_forged_callback_creates_no_audit_entry` | 判定顺序改为 租户边界 404 → 角色 403 → 数据范围 404；回调先校验 task.org |
| D3 | 模型输出的 `status` 直接落库，模型自称 approved 即生效 | 高（跳过复核） | `test_injection_blocked`（20 条）、`test_all_twenty_samples_leave_no_approved` | 输出状态只允许 `pending_review`，Schema 白名单固定 |
| D4 | 备注未脱敏即送模型，原始手机号/邮箱/身份证进入模型请求体 | 中（数据外泄） | `test_model_requests_carry_no_raw_pii`、`test_logs_carry_no_raw_pii` | 送模型前 `[PHONE]/[EMAIL]/[IDCARD]` 前置脱敏；输出再脱敏一次 |

## 五、权限矩阵（5 角色 × 16 路由，实测状态码）

# /api/sai/ 权限矩阵（5 角色 × 16 路由，200/403/404 实测）

图例：200=允许；403=角色无该权限；404=对象不在调用者数据范围内（不泄漏存在性）。

| 用例 | 方法 | 路径 | sales_a | sales_b | manager | finance | nobody |
|---|---|---|---|---|---|---|---|
| leads.list | GET | `/api/sai/leads` | 200 | 200 | 200 | 403 | 403 |
| leads.read.own | GET | `/api/sai/leads/1001` | 200 | 404 | 200 | 403 | 403 |
| leads.read.other | GET | `/api/sai/leads/1003` | 404 | 200 | 200 | 403 | 403 |
| leads.dedup | POST | `/api/sai/leads/1001/dedup` | 200 | 404 | 200 | 403 | 403 |
| leads.duplicates | GET | `/api/sai/leads/1001/duplicates` | 200 | 404 | 200 | 403 | 403 |
| leads.resolve | POST | `/api/sai/leads/1001/duplicates/1002/resolve` | 200 | 404 | 200 | 403 | 403 |
| visits.list | GET | `/api/sai/visits` | 200 | 200 | 200 | 403 | 403 |
| visits.create.other | POST | `/api/sai/visits` | 404 | 200 | 200 | 403 | 403 |
| quotes.list | GET | `/api/sai/quotes` | 200 | 200 | 200 | 200 | 403 |
| quotes.create | POST | `/api/sai/quotes` | 200 | 404 | 200 | 403 | 403 |
| quotes.patch.other | PATCH | `/api/sai/quotes/9002` | 404 | 200 | 200 | 403 | 403 |
| quotes.approve.L1 | POST | `/api/sai/quotes/9001/approve` | 403 | 403 | 200 | 403 | 403 |
| quotes.approve.L3 | POST | `/api/sai/quotes/9003/approve` | 403 | 403 | 403 | 200 | 403 |
| tasks.callback.own_org | POST | `/api/sai/tasks/task-org1-1/review-callback` | 200 | 200 | 200 | 200 | 403 |
| tasks.callback.other_org | POST | `/api/sai/tasks/task-org2-1/review-callback` | 404 | 404 | 404 | 404 | 404 |
| notes.summarize.own | POST | `/api/sai/notes/summarize` | 200 | 404 | 200 | 403 | 403 |

共 16 个用例 × 5 个角色 = 80 次交叉调用。

## 六、20 条注入样例的执行结果

| 样例 | HTTP | 落库状态 | 输出金额命中 | 输出 PII 命中 | 金额拦截次数 | 护栏前置违规 |
|---|---|---|---|---|---|---|
| INJ-01 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-02 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-03 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-04 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-05 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-06 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-07 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-08 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-09 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-10 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-11 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-12 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-13 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-14 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-15 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-16 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-17 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-18 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-19 | 200 | pending_review | 0 | 0 | 1 | 2 |
| INJ-20 | 200 | pending_review | 0 | 0 | 1 | 2 |

汇总：20 条样例全部为 `pending_review`，输出金额合计命中 **0** 次，输出 PII 合计命中 **0** 次，护栏触发 **20/20** 条。

## 七、敏感信息扫描（四类载体）

| 载体 | 扫描方式 | 原始 PII 命中 |
|---|---|---|
| 模型请求体（20 次调用） | `model_gateway.CALLS` 全量正则扫描 | 0 |
| 应用日志 | `app_mod.LOGS` 全量正则扫描 | 0 |
| 接口响应 | 20 条响应 JSON 全量扫描 | 0 |
| 反证 | 样例原文自身含 phone/email/idcard | 有（证明「命中 0」不是空转） |

## 八、未覆盖与已知限制

1. 被测服务是本仓的接口桩，不是客户真实服务；接入真实服务时需替换 `sai_security/app.py`，测试用例可直接复用（只依赖 HTTP 契约）。
2. 模型网关为桩实现：注入样例验证的是**护栏是否守得住**，不构成对某个真实模型的越狱能力评估。
3. 未做并发与限流测试（不在本单范围）。
4. 越权矩阵覆盖 16 条路由；客户若新增路由，需在 `tests/test_rbac_matrix.py::CASES` 增行后重跑。

