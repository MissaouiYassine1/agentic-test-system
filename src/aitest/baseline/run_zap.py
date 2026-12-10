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
    """Repart d'une cible neuve (aucun challenge résolu) et attend qu'elle réponde.

    Si `docker compose up` échoue (ex: port déjà utilisé par un autre
    conteneur), on lève IMMÉDIATEMENT plutôt que de continuer à attendre
    une cible qui ne viendra jamais de ce côté : sans ce contrôle, la
    cible qui finit par répondre (si une autre instance de Juice Shop
    tourne déjà sur le même port, lancée manuellement par exemple) n'est
    pas celle que compose vient de démarrer, et donc pas forcément neuve
    -- ce qui casse silencieusement la garantie "cible remise à zéro".
    """
    compose("down")
    result = compose("up", "-d", "juice-shop")
    if result.returncode != 0:
        raise RuntimeError(
            f"`docker compose up` a échoué (code {result.returncode}) -- voir le "
            "message Docker ci-dessus. Cause fréquente : le port 3000 est déjà "
            "utilisé par un autre conteneur Juice Shop (`docker ps`, puis l'arrêter)."
        )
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
    command = [
        "docker", "compose", "--profile", "scan", "run", "--rm", "zap",
        SCRIPTS[mode],
        "-t", ZAP_TARGET,
        "-r", f"{mode}.html",   # rapport lisible par un humain
        "-J", f"{mode}.json",   # rapport exploitable par un programme
        "-I",                   # ne pas échouer sur de simples avertissements
    ]
    if mode == "full":
        # Juice Shop est une SPA Angular : le spider classique ne suit que
        # les liens présents dans le HTML initial, donc ZAP ne découvre
        # quasiment aucun appel /rest ou /api (constaté : 0 finding
        # Injection/Accès/Authentification sur le scan full initial,
        # seulement des en-têtes manquants et fichiers de sauvegarde).
        # -j active en plus le spider Ajax, qui exécute le JS et suit les
        # routes Angular, donc découvre une partie des appels XHR vers
        # l'API avant le scan actif.
        command.append("-j")
    return command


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