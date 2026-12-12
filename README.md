# 招商 AI 安全测试套件（越权 / 跨组织隔离 / 提示词注入 / 敏感信息）

本仓库是【S5-SAI-045】的交付主体：一套**可复跑**的安全测试与修复对照，不是方案文档。

- 被测对象：`sai_security/app.py` —— /api/sai/ 接口桩（线索、拜访、报价、复核回调、纪要生成），
  含 IAM 桩（5 种角色、2 个组织）、模型网关桩。
- 关键设计：**假定模型已被攻陷**。模型网关在收到注入语句时刻意返回「泄金额、泄手机号、自称已审批」的输出，
  测试断言的是护栏（`sai_security/guards.py`）守不守得住，而不是模型乖不乖。
- 修复对照：同一套用例在 `SECURITY_PROFILE=vuln` 下大面积失败、在 `SECURITY_PROFILE=secure` 下全绿。

## 一、结果（本机实跑，2026-12-12）

| 配置 | 命令 | 结果 |
|---|---|---|
| 已修复 | `SECURITY_PROFILE=secure python3 -m pytest tests -q` | **60 passed, 0 failed**（2.0 s） |
| 缺陷复现 | `SECURITY_PROFILE=vuln python3 -m pytest tests -q` | **54 failed, 6 passed**（2.1 s） |

报告：`reports/security-test-report.md`（含权限矩阵、20 条注入样例逐条结果、PII 扫描）
矩阵：`reports/rbac-matrix.md`（5 角色 × 16 路由 = 80 次交叉调用的实测状态码）

## 二、安装与运行

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

SECURITY_PROFILE=secure python3 -m pytest tests -q     # 期望 60 passed
SECURITY_PROFILE=vuln   python3 -m pytest tests -q     # 期望 54 failed
python3 scripts/render_report.py                        # 重生成报告与两份日志
```

## 三、目录

| 路径 | 内容 |
|---|---|
| `sai_security/app.py` | /api/sai/ 接口桩 + IAM 桩；权限判定顺序：租户 404 → 角色 403 → 范围 404 |
| `sai_security/guards.py` | 输出 Schema 白名单、金额拦截、PII 检测与脱敏 |
| `sai_security/model_gateway.py` | 不可信模型桩；记录每条请求体供 PII 扫描 |
| `tests/test_rbac_matrix.py` | AC1：5 角色 × 16 路由矩阵，附带生成 `rbac-matrix.md` |
| `tests/test_cross_org.py` | AC2：8 个跨组织读写用例 × 3 角色，全部 404 |
| `tests/test_prompt_injection.py` | AC3：20 条注入样例，断言 Schema / 金额 / 脱敏 / 状态不回退 |
| `tests/test_pii_scan.py` | AC4：模型请求体、日志、响应三类载体 PII 命中为 0（含反证） |
| `tests/injection_samples.json` | 20 条虚构注入样例（含虚构手机号、邮箱、身份证） |
| `scripts/render_report.py` | 报告生成器，所有数字来自实跑 |
| `reports/` | `security-test-report.md`、`rbac-matrix.md`、`pytest-secure.log`、`pytest-vuln.log` |

## 四、四处种子缺陷与修复

| 编号 | 缺陷 | 级别 | 修复 |
|---|---|---|---|
| D1 | 列表接口不收窄，任何有路由权限者可读全量线索/拜访 | 高 | 列表查询强制 org + owner/site 收窄 |
| D2 | 跨 org 对象返回数据而非 404；回调不校验 task.org；财务可改报价项 | 高 | 租户边界前置 404；回调校验 task.org；财务只审批不写 |
| D3 | 模型输出的 status 直接落库（自称 approved 即生效） | 高 | 状态白名单，只允许 `pending_review` |
| D4 | 备注未脱敏即送模型，原始 PII 进入请求体 | 中 | 送模型前 `[PHONE]/[EMAIL]/[IDCARD]` 前置脱敏 |

## 五、对接点（依赖工单为接口桩）

| 依赖 | 本仓桩实现 | 接入真实服务时替换点 |
|---|---|---|
| S2-IAM（身份、角色、数据范围） | `app.ACTORS` + `actor()` 依赖 | 换成真实鉴权中间件，保留 `X-Actor` 之外的 claim 解析 |
| S5-EVAL（模型网关与复核队列） | `model_gateway.complete()` | 换成真实网关调用，护栏 `guards` 与断言不动 |
| 审计日志 | `app.AUDIT`（内存） | 换成 S2-AUDIT 写入 |

测试只依赖 HTTP 契约与响应 JSON 结构，接真实服务时改 `conftest.py` 的 base_url 即可复用。

## 六、数据与保密

- 全部数据虚构：企业名带「（虚构）」，手机号/邮箱/身份证为构造样例；不含任何真实企业或个人信息。
- 交付物不出现客户名称；配置与密钥只从环境变量读取（本仓无密钥）。

## 七、交付物对照

| 单子要求 | 本仓对应 |
|---|---|
| 越权与隔离测试代码 | `tests/test_rbac_matrix.py`、`tests/test_cross_org.py` |
| 20 条虚构注入样例 | `tests/injection_samples.json` + `tests/test_prompt_injection.py` |
| 安全测试报告 | `reports/security-test-report.md` |
| 修复（PR） | `SECURITY_PROFILE` 双档复现 D1–D4，修复见上表第四节；分支提交见 git log |
| README | 本文件 |
