import json

from aitest.eval.compare_agent_to_zap import load_keys


def test_load_keys_ignores_method_and_parameter(tmp_path):
    path = tmp_path / "findings.json"
    path.write_text(json.dumps([
        {"category": "Injection", "endpoint": "/rest/products/search", "method": "GET", "parameter": "q"},
        {"category": "Injection", "endpoint": "/rest/products/search", "method": "POST", "parameter": "x"},
    ]), encoding="utf-8")

    assert load_keys(path) == {("Injection", "/rest/products/search")}


def test_set_operations_find_common_and_distinct_keys():
    agent = {("Injection", "/a"), ("Broken Access Control", "/b")}
    zap = {("Injection", "/a"), ("Broken Authentication", "/c")}

    assert agent & zap == {("Injection", "/a")}
    assert agent - zap == {("Broken Access Control", "/b")}
    assert zap - agent == {("Broken Authentication", "/c")}