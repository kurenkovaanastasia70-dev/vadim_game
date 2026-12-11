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


if __name__ == "__main__":
    agent = AgentRuntime(ghost_policy(), AgentContext("idle", 29))
    result = agent.step(Observation({"same_room": True}))
    print(result.decision)  # The game would turn "pursue" into movement.
