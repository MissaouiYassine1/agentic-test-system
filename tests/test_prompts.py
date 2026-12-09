"""Les templates de prompts (linéaires et ReAct) exposent les bons placeholders
et restent synchronisés entre eux (une technique = une entrée dans chaque dict)."""

from aitest.agent.prompts import REACT_TECHNIQUE_PROMPTS, TECHNIQUE_PROMPTS


def test_linear_and_react_cover_the_same_techniques():
    assert set(TECHNIQUE_PROMPTS) == set(REACT_TECHNIQUE_PROMPTS)


def test_each_template_declares_its_own_technique():
    for key, template in {**TECHNIQUE_PROMPTS, **REACT_TECHNIQUE_PROMPTS}.items():
        assert template.technique == key


def test_linear_user_template_only_needs_targets():
    for template in TECHNIQUE_PROMPTS.values():
        rendered = template.user_template.format(targets="- GET /x")
        assert "{targets}" not in rendered and "{" not in rendered


def test_react_user_template_needs_targets_and_history():
    for template in REACT_TECHNIQUE_PROMPTS.values():
        rendered = template.user_template.format(targets="- GET /x", history="(aucune)")
        assert "{" not in rendered
        assert "Historique" in template.user_template


def test_react_system_prompts_mention_both_actions():
    for template in REACT_TECHNIQUE_PROMPTS.values():
        assert 'action="attack"' in template.system
        assert 'action="finish"' in template.system


def test_react_prompts_are_versioned_like_linear_ones():
    for template in REACT_TECHNIQUE_PROMPTS.values():
        assert template.version >= 1
        assert template.rationale.strip()