"""Convertit les alertes ZAP en Finding (format commun).

Usage :  python -m aitest.baseline.normalize [baseline|full]
"""

import json
import sys
from urllib.parse import urlparse

from aitest.baseline.zap_report import EXPORT_DIR, RAW_DIR, ZapAlert, load_report
from aitest.findings import Category, Finding

# Point de départ à enrichir en observant les alertes réelles.
CWE_TO_CATEGORY = {
    "74": Category.INJECTION, "78": Category.INJECTION,
    "89": Category.INJECTION, "943": Category.INJECTION,
    "22": Category.BROKEN_ACCESS_CONTROL, "284": Category.BROKEN_ACCESS_CONTROL,
    "639": Category.BROKEN_ACCESS_CONTROL, "862": Category.BROKEN_ACCESS_CONTROL,
    "863": Category.BROKEN_ACCESS_CONTROL,
    "287": Category.BROKEN_AUTHENTICATION, "307": Category.BROKEN_AUTHENTICATION,
    "521": Category.BROKEN_AUTHENTICATION, "613": Category.BROKEN_AUTHENTICATION,
    "798": Category.BROKEN_AUTHENTICATION,
}
RISK_TO_SEVERITY = {"0": "info", "1": "low", "2": "medium", "3": "high"}
MAX_EVIDENCE = 200  # on tronque : les preuves ZAP peuvent être très longues


def zap_to_findings(alerts: list[ZapAlert]) -> list[Finding]:
    findings = []
    for alert in alerts:
        category = CWE_TO_CATEGORY.get(alert.cweid, Category.OTHER)
        severity = RISK_TO_SEVERITY.get(alert.riskcode, "info")
        for instance in alert.instances:
            findings.append(
                Finding(
                    source="zap",
                    category=category,
                    method=instance.method,
                    endpoint=urlparse(instance.uri).path or "/",
                    parameter=instance.param,
                    severity=severity,
                    cwe=alert.cweid,
                    evidence=instance.evidence[:MAX_EVIDENCE],
                )
            )
    return sorted(findings, key=lambda f: (f.endpoint, f.method, f.parameter, f.cwe))


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "baseline"
    raw = RAW_DIR / f"{mode}.json"
    if not raw.exists():
        print(f"Rapport brut introuvable : {raw}")
        return 1

    _, alerts = load_report(raw)
    findings = zap_to_findings(alerts)
    out = EXPORT_DIR / f"zap_{mode}_findings.json"
    out.write_text(
        json.dumps([f.model_dump(mode="json") for f in findings], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    in_scope = sum(f.category is not Category.OTHER for f in findings)
    print(f"{len(findings)} findings ({in_scope} dans notre périmètre) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))