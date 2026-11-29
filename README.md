# SOP 步骤输出表单定义与提交校验（S3-SOP-010 / #2532）

会员空间平台 · SOP 引擎与工作台。定义步骤输出表单格式（JSON Schema 子集 + 界面提示），
并提供服务端字段级校验。

技术栈：Python 3.11+ / FastAPI / SQLAlchemy 2 / Pydantic 2；目标库 PostgreSQL 16，
本地与测试默认 SQLite。

## 一、五分钟跑起来

```bash
pip install -r requirements.txt
make check          # 单元 + 接口测试（实跑：40 passed）
make dev            # http://127.0.0.1:8021/docs
```

`make check` 实测输出（2026-11-29，Python 3.12，连跑 5 次结果一致）：

```
40 passed in 0.92s
```

## 二、接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/sop/forms | 建表单定义（同 form_code + version 冲突返 409） |
| GET | /api/sop/forms?form_code= | 列出定义版本 |
| GET | /api/sop/forms/{id} | 取定义原文 |
| POST | /api/sop/instances | 建 SOP 实例（附件归属的锚点） |
| POST | /api/sop/instances/{id}/validate | 只校验，200 / 422 |
| POST | /api/sop/instances/{id}/submit | 校验通过则落库并置 submitted |

错误响应统一 `{"valid": false, "errors": [{"field","code","message"}]}`，
422 一次给出全部字段错误。

## 三、验收项对照

| 验收项 | 落点 | 测试 |
|---|---|---|
| AC1 十种字段类型各有合法/非法输入 | `sop/validator.py` | `tests/test_field_types.py`（20 例：10 正 10 反） |
| AC2 字典外 / 已停用取值均返字段级错误 | `_lookup()` | `tests/test_dictionary.py` |
| AC3 错误三字段 | `FieldError.to_dict()` | `tests/test_error_shape.py` + `tests/test_api.py` |

## 四、目录

```
sop/schema.py      格式定义（FormSchema / FieldSpec / OptionSource）
sop/validator.py   校验器与错误码
sop/taxonomy.py    S2-TAX 字典桩
sop/objects.py     object_ref 存在性/可见性桩
sop/storage.py     对象存储桩（附件归属校验）
sop/api.py         REST 接口
docs/form_schema.md 格式定义文档（渲染器/设计器共用）
tests/             40 个用例
```

## 五、设计取舍

- **停用选项不隐藏**：字典项停用后仍出现在候选表，仅提交时拒收。这样设计器能显示
  「该选项已停用」而不是让历史数据变成无法解释的空洞。
- **附件绑实例**：附件键记录了 `instance_id`，跨实例引用直接 403/422，防止模板复用
  时把别人的附件挂进本单。
- **一次给全错误**：校验不短路，422 体里带全部字段错误，前端一次标红。

## 六、对接点（依赖工单）

| 依赖 | 本仓落点 | 真实签名 | 替换方式 |
|---|---|---|---|
| S2-TAX 字典与标签中心 | `sop/taxonomy.py::TaxonomyStore` | `GET /api/tax/dicts/{code}/entries?include_disabled=true` → `[{value,label,status,parent}]` | 换成 HTTP 客户端，接口签名不变 |
| S2-CRM 对象 | `sop/objects.py::ObjectStore` | `GET /api/crm/{type}s/{id}`（404=不存在）、`GET /api/iam/visibility` | 同上 |
| 对象存储 | `sop/storage.py::FileStore` | `HEAD /api/oss/objects/{key}` → `x-owner-instance` | 同上 |
| S2-IAM 执行人 | `sop/deps.py::get_actor` | 网关注入 `X-Actor-Id` | 生产改读网关注入头 |
| 渲染器 / 设计器 | `docs/form_schema.md` + `sop/schema.py` | — | S3-SOP-022 / 025 直接消费本格式 |
