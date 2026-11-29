"""AC3：错误响应格式为 field、code、message 三个字段。"""
from __future__ import annotations

from sop.validator import errors_payload, validate_submission


def test_error_has_exactly_three_keys(form_all_types, ctx):
    errors = validate_submission(form_all_types, {"title":"ok","industry": "nope", "amount": "x"}, ctx)
    assert len(errors) == 2
    for e in errors:
        d = e.to_dict()
        assert set(d) == {"field", "code", "message"}
        assert all(isinstance(v, str) and v for v in d.values())


def test_errors_payload_shape(form_all_types, ctx):
    payload = errors_payload(validate_submission(form_all_types, {"title": 12345}, ctx))
    assert payload["valid"] is False
    assert isinstance(payload["errors"], list)
    assert set(payload["errors"][0]) == {"field", "code", "message"}


def test_valid_payload_has_no_errors(form_all_types, ctx):
    assert validate_submission(form_all_types, {"title": "ok", "amount": 100}, ctx) == []


def test_all_errors_returned_not_short_circuit(form_all_types, ctx):
    errors = validate_submission(
        form_all_types,
        {"title": "ok", "industry": "nope", "amount": "x", "due_date": "bad", "need_follow": "yes"},
        ctx,
    )
    assert {e.field for e in errors} == {"industry", "amount", "due_date", "need_follow"}
