"""Completed light-switch policy used by the lamp visualization."""

from autonomous_agents import Rule, RulePolicy


def make_policy() -> RulePolicy:
    return RulePolicy(
        [
            Rule("off", "on", "switch_on", "it_is_dark", fact="dark"),
            Rule("on", "off", "switch_off", "it_is_light", fact="dark", expected=False),
        ],
        initial_state="off",
    )
