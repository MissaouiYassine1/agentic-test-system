"""Le scanner ne doit viser que la cible prévue (règle de périmètre n°1)."""

import subprocess
from urllib.parse import urlparse

import pytest

from aitest.baseline import run_zap
from aitest.baseline.run_zap import SCRIPTS, ZAP_TARGET, build_command


@pytest.mark.parametrize("mode", SCRIPTS)
def test_zap_only_targets_juice_shop(mode):
    urls = [arg for arg in build_command(mode) if arg.startswith("http")]
    assert urls == [ZAP_TARGET]
    assert urlparse(ZAP_TARGET).hostname == "juice-shop"


def test_reset_target_fails_loudly_when_compose_up_fails(monkeypatch):
    """Sans ce contrôle, un `docker compose up` qui échoue (port déjà pris par un
    autre conteneur Juice Shop, par exemple) passe inaperçu si quelque chose
    d'autre répond sur ce port : la cible "remise à zéro" n'en serait pas une."""

    def fake_compose(*args):
        if args[0] == "up":
            return subprocess.CompletedProcess(args, returncode=1)
        return subprocess.CompletedProcess(args, returncode=0)

    monkeypatch.setattr(run_zap, "compose", fake_compose)

    with pytest.raises(RuntimeError, match="docker compose up"):
        run_zap.reset_target()


def test_reset_target_waits_for_readiness_when_compose_up_succeeds(monkeypatch):
    monkeypatch.setattr(
        run_zap, "compose", lambda *args: subprocess.CompletedProcess(args, returncode=0)
    )
    monkeypatch.setattr(
        run_zap.httpx, "get",
        lambda url, timeout=3: type("R", (), {"status_code": 200})(),
    )

    run_zap.reset_target(timeout_s=5)  # ne doit pas lever