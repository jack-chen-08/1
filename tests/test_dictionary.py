"""AC2：字典外取值与已停用取值都返回字段级错误。"""
from __future__ import annotations

from sop.validator import validate_submission


def test_value_not_in_dictionary(form_all_types, ctx):
    errors = validate_submission(form_all_types, {"title":"ok","industry": "unknown_code"}, ctx)
    assert [e.code for e in errors] == ["not_in_dictionary"]
    assert errors[0].field == "industry"
    assert "unknown_code" in errors[0].message


def test_disabled_dictionary_value(form_all_types, ctx):
    errors = validate_submission(form_all_types, {"title":"ok","industry": "mining"}, ctx)
    assert [e.code for e in errors] == ["option_disabled"]
    assert errors[0].field == "industry"
    assert "采矿" in errors[0].message


def test_multiselect_static_ok_and_bad(form_all_types, ctx):
    assert validate_submission(form_all_types, {"title":"ok","interests": ["ai"]}, ctx) == []
    bad = validate_submission(form_all_types, {"title":"ok","interests": ["ai", "not_defined"]}, ctx)
    assert [e.code for e in bad] == ["invalid_option"]
    disabled = validate_submission(form_all_types, {"title":"ok","interests": ["old"]}, ctx)
    assert [e.code for e in disabled] == ["option_disabled"]


def test_static_option_duplicate(form_all_types, ctx):
    errors = validate_submission(form_all_types, {"title":"ok","interests": ["ai", "ai"]}, ctx)
    assert [e.code for e in errors] == ["duplicate_value"]


def test_disabled_value_still_listed_as_option(form_all_types, ctx):
    """停用值仍在候选表里（渲染器灰显用），只是提交被拦。"""
    from sop.validator import _option_table

    spec = form_all_types.field_map()["industry"]
    table = dict((v, d) for v, _, d in _option_table(spec, ctx))
    assert table["mining"] is True
    assert table["mfg"] is False
