from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sop.objects import ObjectStore, RefObject  # noqa: E402
from sop.schema import FieldSpec, FieldType, FormSchema, ObjectRefType, OptionSource  # noqa: E402
from sop.storage import FileStore, StoredFile  # noqa: E402
from sop.taxonomy import DictEntry, TaxonomyStore  # noqa: E402
from sop.validator import ValidationContext  # noqa: E402


@pytest.fixture()
def taxonomy() -> TaxonomyStore:
    tax = TaxonomyStore()
    tax.add("industry", DictEntry("mfg", "制造业"))
    tax.add("industry", DictEntry("retail", "零售"))
    tax.add("industry", DictEntry("mining", "采矿（已停用）", status="disabled"))
    return tax


@pytest.fixture()
def objects() -> ObjectStore:
    return ObjectStore([
        RefObject("company", "c_001", "示范科技"),
        RefObject("company", "c_secret", "不可见企业", visible_to={"u_other"}),
        RefObject("contact", "p_001", "张三"),
    ])


@pytest.fixture()
def storage() -> FileStore:
    return FileStore([
        StoredFile("inst/att-1.pdf", "inst-1"),
        StoredFile("inst/att-other.pdf", "inst-2"),
    ])


@pytest.fixture()
def ctx(taxonomy, objects, storage) -> ValidationContext:
    return ValidationContext(taxonomy=taxonomy, objects=objects, storage=storage,
                             instance_id="inst-1", actor_id="u_demo")


@pytest.fixture()
def form_all_types() -> FormSchema:
    """10 种字段类型各一个。"""
    return FormSchema(
        form_code="sop_step_output",
        version=1,
        title="SOP 步骤输出",
        fields=[
            FieldSpec(key="title", type=FieldType.text, label="标题", required=True, maxLength=20),
            FieldSpec(key="note", type=FieldType.textarea, label="备注", max=50),
            FieldSpec(key="amount", type=FieldType.number, label="金额（分）", min=0, max=1000000),
            FieldSpec(key="due_date", type=FieldType.date, label="截止日"),
            FieldSpec(key="met_at", type=FieldType.datetime, label="会面时间"),
            FieldSpec(key="industry", type=FieldType.select, label="行业",
                      options_source=OptionSource(kind="taxonomy", dict_code="industry")),
            FieldSpec(key="interests", type=FieldType.multiselect, label="兴趣",
                      options_source=OptionSource(kind="static", options=[
                          {"value": "ai", "label": "人工智能"},
                          {"value": "esg", "label": "ESG"},
                          {"value": "old", "label": "旧选项", "disabled": True},
                      ])),
            FieldSpec(key="contract", type=FieldType.attachment, label="合同附件"),
            FieldSpec(key="company", type=FieldType.object_ref, label="关联企业",
                      object_type=ObjectRefType.company),
            FieldSpec(key="need_follow", type=FieldType.boolean, label="需跟进"),
        ],
    )
