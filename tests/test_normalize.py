from aitest.baseline.normalize import zap_to_findings
from aitest.baseline.zap_report import ZapAlert, ZapInstance
from aitest.findings import Category


def make_alert(cwe: str, risk: str = "3") -> ZapAlert:
    return ZapAlert(
        pluginid="40018",
        name="Alerte de test",
        riskcode=risk,
        cweid=cwe,
        instances=[
            ZapInstance(
                uri="http://juice-shop:3000/rest/products/search?q=x",
                method="GET",
                param="q",
                evidence="SQLITE_ERROR",
            )
        ],
    )


def test_sql_injection_becomes_injection_finding():
    findings = zap_to_findings([make_alert("89")])
    assert len(findings) == 1
    finding = findings[0]
    assert finding.source == "zap"
    assert finding.category is Category.INJECTION
    assert finding.endpoint == "/rest/products/search"  # hôte et query retirés
    assert finding.severity == "high"
    assert finding.parameter == "q"


def test_unknown_cwe_goes_to_other():
    findings = zap_to_findings([make_alert("1021", risk="1")])
    assert findings[0].category is Category.OTHER
    assert findings[0].severity == "low"