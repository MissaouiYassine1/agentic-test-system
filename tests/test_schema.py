import pytest
from pydantic import ValidationError

from aitest.agent.schema import AttackPayload, AttackPlan
from aitest.findings import Category


def make_payload(**overrides) -> dict:
    data = dict(
        technique="sql_injection", method="GET", endpoint="/rest/products/search",
        parameter="q", payload_value="' OR 1=1--", rationale="test",
    )
    return {**data, **overrides}


def test_valid_payload_maps_to_expected_category():
    payload = AttackPayload(**make_payload())
    assert payload.category is Category.INJECTION


def test_unknown_technique_is_rejected():
    with pytest.raises(ValidationError):
        AttackPayload(**make_payload(technique="port_scan"))


def test_plan_rejects_empty_list():
    with pytest.raises(ValidationError):
        AttackPlan(payloads=[])


def test_plan_rejects_more_than_ten_payloads():
    with pytest.raises(ValidationError):
        AttackPlan(payloads=[AttackPayload(**make_payload()) for _ in range(11)])