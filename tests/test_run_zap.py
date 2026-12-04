"""Le scanner ne doit viser que la cible prévue (règle de périmètre n°1)."""

from urllib.parse import urlparse

import pytest

from aitest.baseline.run_zap import SCRIPTS, ZAP_TARGET, build_command


@pytest.mark.parametrize("mode", SCRIPTS)
def test_zap_only_targets_juice_shop(mode):
    urls = [arg for arg in build_command(mode) if arg.startswith("http")]
    assert urls == [ZAP_TARGET]
    assert urlparse(ZAP_TARGET).hostname == "juice-shop"