"""A second domain using the same library without game concepts."""

from autonomous_agents import AgentContext, AgentRuntime, Observation, Rule, RulePolicy


def ticket_policy() -> RulePolicy:
    return RulePolicy(
        [Rule("new", "assigned", "assign", "assignee_available", "assignee_available")],
        initial_state="new",
    )


if __name__ == "__main__":
    agent = AgentRuntime(ticket_policy(), AgentContext("new"))
    print(agent.step(Observation({"assignee_available": False})).decision)
    print(agent.step(Observation({"assignee_available": True})).decision)
