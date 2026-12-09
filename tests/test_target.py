"""Tests de la cible : périmètre (unitaire) et disponibilité (intégration)."""

import json
import os
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
GROUND_TRUTH = (
    Path(__file__).resolve().parents[1] / "data" / "ground_truth" / "challenges.json"
)


def test_target_url_is_local_only():
    """Règle de périmètre n°1 : on ne vise que la machine locale."""
    host = urlparse(BASE_URL).hostname
    assert host in {"127.0.0.1", "localhost"}


def test_ground_truth_file_is_valid():
    assert GROUND_TRUTH.exists(), (
        f"{GROUND_TRUTH} est absent : il doit être versionné dans git "
        "(git add -f data/ground_truth/challenges.json)."
    )
    data = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    assert data["juice_shop_version"]
    assert len(data["challenges"]) > 0
    assert all(c["category"] in data["categories_in_scope"] for c in data["challenges"])


@pytest.mark.integration
def test_target_is_up():
    response = httpx.get(f"{BASE_URL}/rest/admin/application-version", timeout=5)
    assert response.status_code == 200
    assert "version" in response.json()


@pytest.mark.integration
def test_ground_truth_matches_running_version():
    """La vérité terrain a été extraite de la version qui tourne actuellement."""
    data = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    response = httpx.get(f"{BASE_URL}/rest/admin/application-version", timeout=5)
    assert response.json()["version"] == data["juice_shop_version"]