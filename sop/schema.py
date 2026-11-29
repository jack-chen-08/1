"""表单格式定义：JSON Schema 子集 + 界面提示。

字段类型共 10 种：text / textarea / number / date / datetime / select /
multiselect / attachment / object_ref / boolean。

设计约束（来自工单）：
- 格式同时服务前端渲染器（S3-SOP-022）与表单设计器（S3-SOP-025），
  因此界面提示统一收在 ``ui`` 字典里，不侵入校验语义。
- 字典型字段（select / multiselect）的候选值只由 ``options_source`` 决定：
  静态选项或 S2-TAX 字典编码，二者不并存。
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FieldType(str, Enum):
    text = "text"
    textarea = "textarea"
    number = "number"
    date = "date"
    datetime = "datetime"
    select = "select"
    multiselect = "multiselect"
    attachment = "attachment"
    object_ref = "object_ref"
    boolean = "boolean"


class ObjectRefType(str, Enum):
    company = "company"
    contact = "contact"
    activity = "activity"
    opportunity = "opportunity"


class OptionSource(BaseModel):
    """候选值来源。静态选项给 options，字典给 dict_code。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["static", "taxonomy"]
    options: list[dict[str, Any]] | None = None
    dict_code: str | None = None
    parent: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "OptionSource":
        if self.kind == "static":
            if not self.options:
                raise ValueError("static options_source 必须提供非空 options")
            if self.dict_code:
                raise ValueError("static options_source 不接受 dict_code")
        else:
            if not self.dict_code:
                raise ValueError("taxonomy options_source 必须提供 dict_code")
            if self.options:
                raise ValueError("taxonomy options_source 不接受 options")
        return self


class FieldSpec(BaseModel):
    """单个字段定义。"""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_.]*$")
    type: FieldType
    label: str = Field(min_length=1)
    required: bool = False
    min: float | None = None
    max: float | None = None
    maxLength: int | None = None
    options_source: OptionSource | None = None
    object_type: ObjectRefType | None = None
    ui: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> "FieldSpec":
        t = self.type
        if t in (FieldType.select, FieldType.multiselect):
            if self.options_source is None:
                raise ValueError("%s 字段必须提供 options_source" % t.value)
        elif self.options_source is not None:
            raise ValueError("options_source 只允许用于 select / multiselect")
        if t is FieldType.object_ref:
            if self.object_type is None:
                raise ValueError("object_ref 字段必须提供 object_type")
        elif self.object_type is not None:
            raise ValueError("object_type 只允许用于 object_ref")
        if t in (FieldType.text, FieldType.textarea):
            if self.maxLength is not None and self.maxLength <= 0:
                raise ValueError("maxLength 必须为正整数")
        else:
            if self.maxLength is not None:
                raise ValueError("maxLength 只允许用于 text / textarea")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min 不得大于 max")
        return self

    def length_bounds(self) -> tuple[int | None, int | None]:
        """text/textarea 的长度上下界。max 与 maxLength 取更严者。"""
        upper = self.maxLength
        if self.max is not None:
            cand = int(self.max)
            upper = cand if upper is None else min(upper, cand)
        lower = int(self.min) if self.min is not None else None
        return lower, upper


class FormSchema(BaseModel):
    """一份表单定义（可多版本，以 form_code + version 定位）。"""

    model_config = ConfigDict(extra="forbid")

    form_code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    version: int = Field(ge=1)
    title: str = Field(min_length=1)
    description: str | None = None
    fields: list[FieldSpec] = Field(min_length=1)
    ui: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> "FormSchema":
        keys = [f.key for f in self.fields]
        dup = {k for k in keys if keys.count(k) > 1}
        if dup:
            raise ValueError("字段 key 重复：%s" % sorted(dup))
        return self

    def field_map(self) -> dict[str, FieldSpec]:
        return {f.key: f for f in self.fields}
