"""Готовая политика лампы для сравнения с решением ученика."""

from autonomous_agents import Rule, RulePolicy


def make_policy() -> RulePolicy:
    return RulePolicy(
        [
            Rule("выключена", "включена", "включить", "стало_темно", fact="dark"),
            Rule("включена", "выключена", "выключить", "стало_светло", fact="dark", expected=False),
        ],
        initial_state="выключена",
    )
