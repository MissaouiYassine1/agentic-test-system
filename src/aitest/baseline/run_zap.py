"""Lance un scan ZAP contre Juice Shop via Docker Compose.

Usage :  python -m aitest.baseline.run_zap [baseline|full]

- baseline : exploration + analyse passive (aucune attaque), rapide.
- full     : ajoute un scan actif (envoie de vraies charges utiles).
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

# Adresse de la cible vue depuis la machine hôte (readiness, oracle).
HOST_URL = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
# Adresse vue par ZAP : nom interne au réseau Docker Compose, non joignable
# de l'extérieur. C'est la seule cible que ZAP reçoit.
ZAP_TARGET = "http://juice-shop:3000"

REPORT_DIR = Path("runs/zap")
SCRIPTS = {
    "baseline": "zap-baseline.py",
    "full": "zap-full-scan.py",
}


def compose(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", *args], check=False)


def reset_target(timeout_s: int = 90) -> None:
    """Repart d'une cible neuve (aucun challenge résolu) et attend qu'elle réponde."""
    compose("down")
    compose("up", "-d", "juice-shop")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            url = f"{HOST_URL}/rest/admin/application-version"
            if httpx.get(url, timeout=3).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    raise RuntimeError("La cible ne répond pas après le redémarrage.")


def build_command(mode: str) -> list[str]:
    return [
        "docker", "compose", "--profile", "scan", "run", "--rm", "zap",
        SCRIPTS[mode],
        "-t", ZAP_TARGET,
        "-r", f"{mode}.html",   # rapport lisible par un humain
        "-J", f"{mode}.json",   # rapport exploitable par un programme
        "-I",                   # ne pas échouer sur de simples avertissements
    ]


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "baseline"
    if mode not in SCRIPTS:
        print(f"Mode inconnu : {mode}. Choix : {', '.join(SCRIPTS)}")
        return 2

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    reset_target()

    started = time.monotonic()
    result = subprocess.run(build_command(mode), check=False)
    duration = time.monotonic() - started

    report = REPORT_DIR / f"{mode}.json"
    print(f"Scan '{mode}' terminé en {duration:.0f} s (code ZAP : {result.returncode})")
    if not report.exists():
        print(f"Rapport introuvable : {report}")
        return 1
    print(f"Rapports dans {REPORT_DIR}/ ({mode}.html, {mode}.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))