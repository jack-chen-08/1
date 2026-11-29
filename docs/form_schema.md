# 步骤输出表单格式定义 v1（S3-SOP-010）

本文件是 S3-SOP-022（渲染器）与 S3-SOP-025（表单设计器）共用的**唯一格式说明**，
机器可读定义见 `sop/schema.py` 中的 `FormSchema` / `FieldSpec` / `OptionSource`。

## 一、整体结构

```json
{"form_code": "sop_step_output", "version": 1, "title": "SOP 步骤输出",
 "description": "可选", "ui": {"layout": "two-column"}, "fields": []}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| form_code | `^[a-z][a-z0-9_]{1,63}$` | 是 | 与 version 联合唯一 |
| version | 正整数 | 是 | 定义变更即升版本 |
| title | 字符串 | 是 | 表单标题 |
| description | 字符串 | 否 | 表单级说明 |
| fields | 数组（≥1） | 是 | key 不得重复 |
| ui | 对象 | 否 | 表单级界面提示 |

## 二、字段定义

```json
{"key": "industry", "type": "select", "label": "行业", "required": true,
 "options_source": {"kind": "taxonomy", "dict_code": "industry"},
 "ui": {"widget": "select", "placeholder": "请选择行业", "section": "基本信息"}}
```

| 字段 | 适用类型 | 说明 |
|---|---|---|
| key | 全部 | 允许点号分段，如 `cargo.weight` |
| type | 全部 | 见第三节十种 |
| label | 全部 | 界面标签，非空 |
| required | 全部 | 缺省 false；空串/空数组视为未填 |
| min / max | number | 数值上下界 |
| min / max / maxLength | text、textarea | 长度界，max 与 maxLength 取更严者 |
| options_source | select、multiselect | 必填，见第四节 |
| object_type | object_ref | company / contact / activity / opportunity |
| ui | 全部 | widget、placeholder、help、section |

## 三、十种字段类型

| type | 提交值 | 校验要点 | 错误码 |
|---|---|---|---|
| text | 字符串 | 长度界 | too_short / too_long |
| textarea | 字符串 | 长度界 | too_short / too_long |
| number | 数值（非布尔） | min / max | below_min / above_max |
| date | `YYYY-MM-DD` | 格式 + 日期存在性 | invalid_format |
| datetime | ISO 8601 | 格式 | invalid_format |
| select | 标量 | 候选集内且未停用 | not_in_dictionary / option_disabled / invalid_option |
| multiselect | 标量数组 | 逐项同上 + 去重 | 同上 + duplicate_value |
| attachment | 对象存储文件键 | 存在且属于本实例 | not_found / forbidden |
| object_ref | 对象 id | 存在且执行人可见 | not_found / not_visible |
| boolean | 布尔 | 严格布尔 | invalid_type |

## 四、候选值来源（options_source）

- **static**：`{"kind":"static","options":[{"value":"ai","label":"人工智能","disabled":false}]}`
- **taxonomy**：`{"kind":"taxonomy","dict_code":"industry","parent":"可选父级"}`
  取 S2-TAX 字典条目；`status=disabled` 的条目**仍保留在候选中**但提交报
  `option_disabled`——渲染器据此灰显而非隐藏，避免存量数据变成幽灵值。

## 五、错误响应

```json
{"valid": false,
 "errors": [{"field": "industry", "code": "option_disabled", "message": "选项「采矿（已停用）」已停用"}]}
```

`field` 恒非空；`code` 取自第三节错误码；`message` 可直接展示。
整表校验**一次返回全部字段错误**、不短路，前端可一次性标红。
