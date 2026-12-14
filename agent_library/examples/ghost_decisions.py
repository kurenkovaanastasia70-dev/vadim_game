"""Selected game FSM rules, rewritten with the portable agent contract."""

from autonomous_agents import AgentContext, AgentRuntime, Observation, Rule, RulePolicy


def ghost_policy() -> RulePolicy:
    return RulePolicy(
        [
            Rule("idle", "chase", "pursue", "target_in_room", "same_room", after_steps=30),
            Rule("idle", "patrol", "patrol", "idle_expired", "same_room", False, 30),
            Rule("patrol", "chase", "pursue", "target_in_room", "same_room"),
            Rule("chase", "search", "search", "target_left_room", "same_room", False),
            Rule("chase", "patrol", "patrol", "target_too_far", "target_far"),
            Rule("search", "chase", "pursue", "target_found", "same_room"),
            Rule("search", "patrol", "patrol", "search_timeout", "same_room", False, 180),
        ],
        initial_state="idle",
    )


def gameplay_policy(*, idle_duration: int, patrol_duration: int) -> RulePolicy:
    """Game FSM decisions with random outcomes and timers supplied by the game.

    The application still handles invisibility animation, movement, room changes,
    and the random draw for ``patrol_to_wander``.
    """

    if type(idle_duration) is not int or idle_duration < 0:
        raise ValueError("idle_duration must be a non-negative integer")
    if type(patrol_duration) is not int or patrol_duration < 0:
        raise ValueError("patrol_duration must be a non-negative integer")
    rules = [
        Rule(state, "invisible", "hide", "invisibility_due", "invisibility_due")
        for state in ("idle", "patrol", "wander", "chase", "search", "return")
    ]
    rules.extend([
        Rule("invisible", "idle", "appear", "appearance_due", "appearance_due"),
        Rule("idle", "chase", "pursue", "target_in_room", "same_room", after_steps=idle_duration),
        Rule("idle", "patrol", "patrol", "idle_expired", "same_room", False, idle_duration),
        Rule("patrol", "chase", "pursue", "target_in_room", "same_room"),
        Rule("patrol", "wander", "wander", "patrol_draw_wander", "patrol_to_wander", True,
             patrol_duration, {"same_room": False}),
        Rule("patrol", "idle", "rest", "patrol_draw_rest", "patrol_to_wander", False,
             patrol_duration, {"same_room": False}),
        Rule("wander", "chase", "pursue", "target_in_room", "same_room"),
        Rule("wander", "patrol", "patrol", "wander_timeout", "same_room", False, 300),
        Rule("chase", "search", "search", "target_left_room", "same_room", False),
        Rule("chase", "patrol", "patrol", "target_too_far", "target_far", True,
             0, {"same_room": True}),
        Rule("search", "chase", "pursue", "target_found", "same_room"),
        Rule("search", "patrol", "patrol", "search_timeout", "same_room", False, 180),
        Rule("return", "patrol", "patrol", "home_reached", "home_reached"),
        Rule("return", "patrol", "patrol", "return_timeout", after_steps=300),
    ])
    return RulePolicy(rules, initial_state="idle")


if __name__ == "__main__":
    agent = AgentRuntime(ghost_policy(), AgentContext("idle", 29))
    result = agent.step(Observation({"same_room": True}))
    print(result.decision)  # The game would turn "pursue" into movement.
