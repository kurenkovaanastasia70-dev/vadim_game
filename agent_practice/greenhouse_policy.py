"""Готовая политика теплицы для сравнения с решением ученика."""

from autonomous_agents import NumberCondition, Rule, RulePolicy


def make_policy() -> RulePolicy:
    """Выбирает намерение; полив выполняет приложение greenhouse.py."""
    return RulePolicy(
        [
            Rule(
                "ожидание", "полив", "полить", "почва_сухая",
                fact="tank_full",
                number_conditions={"moisture": NumberCondition("lte", 30)},
            ),
            Rule(
                "ожидание", "нет_воды", "пополнить_бак", "бак_пуст",
                fact="tank_full", expected=False,
                number_conditions={"moisture": NumberCondition("lte", 30)},
            ),
            Rule(
                "полив", "ожидание", "wait", "полив_успешен",
                outcome_succeeded=True, outcome_intent="полить",
            ),
            Rule(
                "полив", "нет_воды", "пополнить_бак", "полив_не_удался",
                outcome_succeeded=False, outcome_intent="полить",
            ),
            Rule("нет_воды", "ожидание", "wait", "бак_пополнен", fact="tank_full"),
        ],
        initial_state="ожидание",
    )
