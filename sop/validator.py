"""服务端校验器：字段级错误 {field, code, message}。

错误码字典（对外稳定，前端渲染器按 code 决定提示文案）：
    required / invalid_type / unknown_field
    too_short / too_long / below_min / above_max / invalid_format
    not_in_dictionary / option_disabled / invalid_option / duplicate_value
    not_found / not_visible / forbidden
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any

from .objects import ObjectStore
from .schema import FieldSpec, FieldType, FormSchema
from .storage import FileStore
from .taxonomy import TaxonomyStore

MISSING = object()
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class FieldError:
    field: str
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"field": self.field, "code": self.code, "message": self.message}


class ValidationContext:
    """一次校验所需的全部外部依赖。"""

    def __init__(self, taxonomy=None, objects=None, storage=None, instance_id="", actor_id=""):
        self.taxonomy = taxonomy or TaxonomyStore()
        self.objects = objects or ObjectStore()
        self.storage = storage or FileStore()
        self.instance_id = instance_id
        self.actor_id = actor_id


def validate_submission(form, payload, ctx=None, *, strict_unknown=True):
    """整表校验。返回空列表表示通过；否则一次给出全部字段错误（不短路）。"""
    ctx = ctx or ValidationContext()
    if not isinstance(payload, dict):
        return [FieldError("", "invalid_type", "提交内容必须是对象")]

    errors = []
    known = form.field_map()
    if strict_unknown:
        for key in payload:
            if key not in known:
                errors.append(FieldError(str(key), "unknown_field", "字段不在表单定义中"))

    for spec in form.fields:
        errors.extend(_validate_one(spec, payload.get(spec.key, MISSING), ctx))
    return errors


def _is_empty(raw) -> bool:
    if raw is MISSING or raw is None:
        return True
    if isinstance(raw, str) and raw.strip() == "":
        return True
    if isinstance(raw, (list, dict)) and len(raw) == 0:
        return True
    return False


def _validate_one(spec, raw, ctx):
    if _is_empty(raw):
        if spec.required:
            return [FieldError(spec.key, "required", "必填字段未填写")]
        return []

    t = spec.type
    if t in (FieldType.text, FieldType.textarea):
        return _check_text(spec, raw)
    if t is FieldType.number:
        return _check_number(spec, raw)
    if t is FieldType.date:
        return _check_date(spec, raw)
    if t is FieldType.datetime:
        return _check_datetime(spec, raw)
    if t is FieldType.boolean:
        return _check_boolean(spec, raw)
    if t is FieldType.select:
        return _check_select(spec, raw, ctx)
    if t is FieldType.multiselect:
        return _check_multiselect(spec, raw, ctx)
    if t is FieldType.attachment:
        return _check_attachment(spec, raw, ctx)
    if t is FieldType.object_ref:
        return _check_object_ref(spec, raw, ctx)
    return [FieldError(spec.key, "invalid_type", "未知字段类型 %s" % t)]


def _check_text(spec, raw):
    if not isinstance(raw, str):
        return [FieldError(spec.key, "invalid_type", "应为字符串")]
    lower, upper = spec.length_bounds()
    n = len(raw)
    if lower is not None and n < lower:
        return [FieldError(spec.key, "too_short", "长度不得少于 %d 个字符" % lower)]
    if upper is not None and n > upper:
        return [FieldError(spec.key, "too_long", "长度不得超过 %d 个字符" % upper)]
    return []


def _check_number(spec, raw):
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return [FieldError(spec.key, "invalid_type", "应为数值")]
    if spec.min is not None and raw < spec.min:
        return [FieldError(spec.key, "below_min", "不得小于 %s" % _fmt(spec.min))]
    if spec.max is not None and raw > spec.max:
        return [FieldError(spec.key, "above_max", "不得大于 %s" % _fmt(spec.max))]
    return []


def _check_date(spec, raw):
    if not isinstance(raw, str) or not _DATE_RE.match(raw):
        return [FieldError(spec.key, "invalid_format", "日期格式应为 YYYY-MM-DD")]
    try:
        dt.date.fromisoformat(raw)
    except ValueError:
        return [FieldError(spec.key, "invalid_format", "日期不存在：%s" % raw)]
    return []


def _check_datetime(spec, raw):
    if not isinstance(raw, str) or not raw:
        return [FieldError(spec.key, "invalid_format", "时间格式应为 ISO 8601")]
    text = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        dt.datetime.fromisoformat(text)
    except ValueError:
        return [FieldError(spec.key, "invalid_format",
                           "时间格式应为 ISO 8601，如 2026-01-01T09:30:00+08:00")]
    return []


def _check_boolean(spec, raw):
    if not isinstance(raw, bool):
        return [FieldError(spec.key, "invalid_type", "应为布尔值")]
    return []


def _option_table(spec, ctx):
    """把 options_source 归一成 [(value, label, disabled)]。"""
    src = spec.options_source
    if src is None:
        return []
    if src.kind == "static":
        return [
            (str(o.get("value")), str(o.get("label", o.get("value"))), bool(o.get("disabled")))
            for o in (src.options or [])
        ]
    entries = ctx.taxonomy.entries(src.dict_code or "", parent=src.parent)
    return [(e.value, e.label, e.disabled) for e in entries]


def _lookup(spec, value, ctx):
    table = _option_table(spec, ctx)
    hit = next((row for row in table if row[0] == str(value)), None)
    src = spec.options_source
    assert src is not None
    if hit is None:
        if src.kind == "taxonomy":
            return FieldError(spec.key, "not_in_dictionary",
                              "取值 %s 不在字典 %s 内" % (value, src.dict_code))
        return FieldError(spec.key, "invalid_option", "取值 %s 不在可选范围内" % value)
    if hit[2]:
        return FieldError(spec.key, "option_disabled", "选项「%s」已停用" % hit[1])
    return None


def _check_select(spec, raw, ctx):
    if isinstance(raw, (list, dict)):
        return [FieldError(spec.key, "invalid_type", "单选项应为标量值")]
    err = _lookup(spec, raw, ctx)
    return [err] if err else []


def _check_multiselect(spec, raw, ctx):
    if not isinstance(raw, list):
        return [FieldError(spec.key, "invalid_type", "多选项应为数组")]
    seen = set()
    errs = []
    for item in raw:
        if isinstance(item, (list, dict)):
            errs.append(FieldError(spec.key, "invalid_type", "多选项元素应为标量值"))
            continue
        key = str(item)
        if key in seen:
            errs.append(FieldError(spec.key, "duplicate_value", "选项 %s 重复提交" % key))
            continue
        seen.add(key)
        err = _lookup(spec, item, ctx)
        if err:
            errs.append(err)
    return errs


def _check_attachment(spec, raw, ctx):
    if not isinstance(raw, str):
        return [FieldError(spec.key, "invalid_type", "附件应为对象存储文件键（字符串）")]
    f = ctx.storage.get(raw)
    if f is None:
        return [FieldError(spec.key, "not_found", "附件不存在：%s" % raw)]
    if ctx.instance_id and f.instance_id != ctx.instance_id:
        return [FieldError(spec.key, "forbidden", "附件不属于当前实例")]
    return []


def _check_object_ref(spec, raw, ctx):
    if isinstance(raw, (list, dict)):
        return [FieldError(spec.key, "invalid_type", "引用应为对象 id")]
    obj_type = spec.object_type.value if spec.object_type else ""
    obj = ctx.objects.get(obj_type, str(raw))
    if obj is None:
        return [FieldError(spec.key, "not_found", "%s 不存在：%s" % (obj_type, raw))]
    if ctx.actor_id and not ctx.objects.is_visible(obj_type, str(raw), ctx.actor_id):
        return [FieldError(spec.key, "not_visible", "执行人无权访问该 %s" % obj_type)]
    return []


def _fmt(v):
    return str(int(v)) if float(v).is_integer() else str(v)


def errors_payload(errors):
    """统一的 422 响应体。"""
    return {"valid": False, "errors": [e.to_dict() for e in errors]}
