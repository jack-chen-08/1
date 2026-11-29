"""AC1：10 种字段类型各有合法与非法输入测试。"""
from __future__ import annotations

import pytest

from sop.validator import validate_submission

CASES = {
    "title": ("正常标题", 12345),
    "note": ("一行备注", ["不是字符串"]),
    "amount": (50000, "50000"),
    "due_date": ("2026-12-31", "2026-13-01"),
    "met_at": ("2026-12-31T09:30:00+08:00", "昨天下午"),
    "industry": ("mfg", ["mfg"]),
    "interests": (["ai", "esg"], "ai"),
    "contract": ("inst/att-1.pdf", "inst/missing.pdf"),
    "company": ("c_001", ["c_001"]),
    "need_follow": (True, "yes"),
}


def _payload(key, value):
    """必填的 title 先垫上，保证每次只测一个字段。"""
    body = {} if key == "title" else {"title": "垫底标题"}
    body[key] = value
    return body


@pytest.mark.parametrize("key", sorted(CASES))
def test_each_type_legal_input_passes(form_all_types, ctx, key):
    value, _ = CASES[key]
    errors = validate_submission(form_all_types, _payload(key, value), ctx)
    assert errors == [], "合法输入不应报错：%s -> %s" % (key, errors)


@pytest.mark.parametrize("key", sorted(CASES))
def test_each_type_illegal_input_rejected(form_all_types, ctx, key):
    _, bad = CASES[key]
    errors = validate_submission(form_all_types, _payload(key, bad), ctx)
    assert len(errors) == 1, "非法输入必须报 1 条错误：%s -> %s" % (key, errors)
    assert errors[0].field == key


def test_bounds_errors(form_all_types, ctx):
    assert validate_submission(form_all_types, {"title": "x" * 21}, ctx)[0].code == "too_long"
    assert validate_submission(form_all_types, {"title": "ok", "amount": -1}, ctx)[0].code == "below_min"
    assert validate_submission(form_all_types, {"title": "ok", "amount": 2000000}, ctx)[0].code == "above_max"


def test_all_ten_types_covered(form_all_types):
    assert len(form_all_types.fields) == 10
    assert len({f.type for f in form_all_types.fields}) == 10
