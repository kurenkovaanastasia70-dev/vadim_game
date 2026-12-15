"""Run repeatable game and robot experiments without importing Pygame."""

from autonomous_agents import (
    AgentContext, Expectation, Observation, Rule, RulePolicy, Scenario, compare_policies,
    result_to_json, run_scenario, summarize_trace, trace_to_csv,
)
from ghost_decisions import gameplay_policy
from warehouse_robot import robot_policy


def ghost_experiment():
    scenario = Scenario(
        "ghost loses and finds player",
        AgentContext("chase"),
        (
            Observation({"same_room": False}),
            Observation({"same_room": False}),
            Observation({"same_room": True}),
        ),
        (
            Expectation(state="search", reason="target_left_room"),
            Expectation(state="search", intent="wait"),
            Expectation(state="chase", reason="target_found"),
        ),
    )
    return run_scenario(gameplay_policy(idle_duration=30, patrol_duration=180),
                        scenario, agent_id="ghost")


if __name__ == "__main__":
    ghost = ghost_experiment()
    print(result_to_json(ghost))
    print("CSV trace:")
    print(trace_to_csv(ghost.steps))

    robot_scenario = Scenario(
        "low battery outranks a new task", AgentContext("idle"),
        (Observation({"battery_low": True, "task_available": True}),),
        (Expectation(state="returning_to_dock", reason="battery_low"),),
    )
    task_first = RulePolicy([
        Rule("idle", "delivering", "request_delivery", "task_available", "task_available"),
        Rule("idle", "returning_to_dock", "request_docking", "battery_low", "battery_low"),
    ], "idle")
    comparison = compare_policies(robot_policy(), task_first, robot_scenario)
    print("Different decisions on steps:", comparison.differing_steps)
    print("Battery-first result passed:", comparison.left.passed)
    print("Task-first result passed:", comparison.right.passed)
    print("Robot metrics:", summarize_trace(comparison.left.steps).to_dict())
