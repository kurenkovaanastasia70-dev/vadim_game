"""Student task: add two rules. The visual application already works."""

from autonomous_agents import Rule, RulePolicy


def make_policy() -> RulePolicy:
    # TODO 1: when state is "off" and fact "dark" is True,
    # move to "on" with intent "switch_on" and reason "it_is_dark".
    # TODO 2: when state is "on" and fact "dark" is False,
    # move to "off" with intent "switch_off" and reason "it_is_light".
    # Put the two Rule(...) objects into the list below.
    return RulePolicy([], initial_state="off")
