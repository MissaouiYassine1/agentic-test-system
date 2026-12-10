from aitest.agent.judge import judge
from aitest.agent.loop import Observation
from aitest.agent.schema import AttackPayload
from aitest.executor.execute import ExecutionResult
from aitest.findings import Category


def make_observation(technique: str, status_code: int, body: str, endpoint: str = "/x") -> Observation:
    payload = AttackPayload(
        technique=technique, method="GET", endpoint=endpoint,
        parameter="p", payload_value="v", rationale="r",
    )
    result = ExecutionResult(method="GET", url=f"http://127.0.0.1:3000{endpoint}", status_code=status_code, body=body, latency_s=0.1)
    return Observation(payload=payload, result=result)


def test_sql_injection_detected_on_error_signature():
    obs = make_observation("sql_injection", 500, "Error: SQLITE_ERROR near SELECT")
    finding = judge(obs)
    assert finding is not None
    assert (finding.category, finding.severity) == (Category.INJECTION, "high")


def test_sql_injection_not_detected_without_error():
    obs = make_observation("sql_injection", 200, '{"results": []}')
    assert judge(obs) is None


def test_sql_injection_detected_via_login_bypass():
    """Une injection SQL réussie sur le login ne produit aucune erreur
    visible : elle renvoie un HTTP 200 avec un jeton, comme une connexion
    légitime. Sans ce second signal, le juge ratait ce cas (voir
    loginAdminChallenge, docs/evaluation.md)."""
    obs = make_observation(
        "sql_injection", 200, '{"token": "abc"}', endpoint="/rest/user/login"
    )
    finding = judge(obs)
    assert finding is not None
    assert finding.category is Category.INJECTION


def test_sql_injection_login_200_without_token_is_not_a_bypass():
    """Un simple HTTP 200 sans jeton sur le login (ex : page de connexion
    chargée) ne doit pas être confondu avec un contournement réussi."""
    obs = make_observation(
        "sql_injection", 200, '{"error": "invalid credentials"}', endpoint="/rest/user/login"
    )
    assert judge(obs) is None


def test_sql_injection_token_on_other_endpoint_is_not_a_bypass():
    """Le signal 'jeton' n'est un contournement par injection que sur
    l'endpoint de login lui-même."""
    obs = make_observation("sql_injection", 200, '{"token": "abc"}', endpoint="/rest/basket/1")
    assert judge(obs) is None


def test_broken_access_control_detected_on_200():
    obs = make_observation("broken_access_control", 200, '{"basket": {}}')
    assert judge(obs).category is Category.BROKEN_ACCESS_CONTROL


def test_broken_access_control_not_detected_on_401():
    obs = make_observation("broken_access_control", 401, '{"error": "unauthorized"}')
    assert judge(obs) is None


def test_broken_authentication_requires_token_field():
    obs = make_observation("broken_authentication", 200, '{"token": "abc"}')
    assert judge(obs).category is Category.BROKEN_AUTHENTICATION


def test_broken_authentication_rejects_200_without_token():
    obs = make_observation("broken_authentication", 200, '{"error": "invalid"}')
    assert judge(obs) is None


def test_broken_authentication_detects_account_creation_accepted():
    obs = make_observation("broken_authentication", 201, '{"id": 42}', endpoint="/api/Users")
    finding = judge(obs)
    assert finding is not None
    assert finding.severity == "low"


def test_broken_authentication_201_on_other_endpoint_is_ignored():
    obs = make_observation("broken_authentication", 201, '{"id": 42}', endpoint="/rest/basket")
    assert judge(obs) is None


def test_unknown_technique_returns_none():
    obs = make_observation("nosql_injection", 200, "whatever")
    assert judge(obs) is None