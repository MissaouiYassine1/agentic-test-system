from aitest.agent.targets import TECHNIQUE_TARGETS, format_targets


def test_every_technique_has_at_least_one_target():
    for technique, targets in TECHNIQUE_TARGETS.items():
        assert len(targets) >= 1, f"{technique} n'a aucune cible"


def test_format_targets_includes_parameter_only_when_present():
    rendered = format_targets(TECHNIQUE_TARGETS["broken_access_control"])
    assert "(paramètre : id)" in rendered
    assert "/api/Feedbacks —" in rendered  # pas de "(paramètre : )" vide