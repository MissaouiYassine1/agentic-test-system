"""Lit un rapport JSON brut de ZAP et exporte ses alertes sous forme compacte.

Usage :  python -m aitest.baseline.zap_report [baseline|full]
"""

import json
import sys
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

RAW_DIR = Path("runs/zap")
EXPORT_DIR = Path("data/baseline")


class ZapInstance(BaseModel):
    uri: str
    method: str = ""
    param: str = ""
    attack: str = ""
    evidence: str = ""


class ZapAlert(BaseModel):
    pluginid: str
    name: str
    riskcode: str          # "0" info, "1" bas, "2" moyen, "3" haut
    confidence: str = ""
    cweid: str = ""
    instances: list[ZapInstance] = Field(default_factory=list)


def load_report(path: Path) -> tuple[str, list[ZapAlert]]:
    """Retourne (version de ZAP, alertes) à partir d'un rapport brut."""
    report = json.loads(path.read_text(encoding="utf-8"))
    alerts = [
        ZapAlert(**alert)
        for site in report.get("site", [])
        for alert in site.get("alerts", [])
    ]
    return report.get("@version", "inconnue"), alerts


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "baseline"
    raw = RAW_DIR / f"{mode}.json"
    if not raw.exists():
        print(f"Rapport brut introuvable : {raw} (lancer run_zap d'abord)")
        return 1

    version, alerts = load_report(raw)
    alerts.sort(key=lambda a: a.pluginid)  # sortie déterministe
    for alert in alerts:
        alert.instances.sort(key=lambda i: (i.uri, i.method, i.param))

    payload = {
        "zap_version": version,
        "mode": mode,
        "alerts": [a.model_dump() for a in alerts],
    }
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"zap_{mode}_alerts.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    by_risk = Counter(a.riskcode for a in alerts)
    print(f"ZAP {version} : {len(alerts)} alertes {dict(sorted(by_risk.items()))} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))