"""State transitions for the in-game ghost."""

from autonomous_agents import NumberCondition, Rule, RulePolicy


def ghost_policy(*, idle_duration: int, patrol_duration: int) -> RulePolicy:
    rules = []
    for state in ("idle", "patrol", "wander", "chase", "search", "return"):
        rules.append(Rule(state, "invisible", "hide", "invisibility_due", fact="invisibility_due"))
    rules += [
        Rule("invisible", "idle", "appear", "appearance_due", fact="appearance_due"),
        Rule("idle", "chase", "pursue", "target_in_room",
             fact="same_room", after_steps=idle_duration),
        Rule("idle", "patrol", "patrol", "idle_expired",
             fact="same_room", expected=False, after_steps=idle_duration),
        Rule("patrol", "chase", "pursue", "target_in_room", fact="same_room"),
        Rule("patrol", "wander", "wander", "patrol_draw_wander",
             fact="patrol_to_wander", after_steps=patrol_duration,
             all_facts={"same_room": False}),
        Rule("patrol", "idle", "rest", "patrol_draw_rest",
             fact="patrol_to_wander", expected=False, after_steps=patrol_duration,
             all_facts={"same_room": False}),
        Rule("wander", "chase", "pursue", "target_in_room", fact="same_room"),
        Rule("wander", "patrol", "patrol", "wander_timeout",
             fact="same_room", expected=False, after_steps=300),
        Rule("chase", "search", "search", "target_left_room",
             fact="same_room", expected=False),
        Rule("chase", "patrol", "patrol", "target_too_far",
             fact="same_room", number_conditions={
                 "distance_to_player": NumberCondition("gt", 600),
             }),
        Rule("search", "chase", "pursue", "target_found", fact="same_room"),
        Rule("search", "patrol", "patrol", "search_timeout",
             fact="same_room", expected=False, after_steps=180),
        Rule("return", "patrol", "patrol", "home_reached", fact="home_reached"),
        Rule("return", "patrol", "patrol", "return_timeout", after_steps=300),
    ]
    return RulePolicy(rules, initial_state="invisible")
