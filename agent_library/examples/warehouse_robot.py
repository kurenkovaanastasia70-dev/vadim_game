"""Supervisory decisions for a warehouse robot; no motors or ROS required.

A real adapter would turn sensor messages into these facts and would send
intent requests to a navigation/docking system after checking safety rules.
"""

from autonomous_agents import (
    ActionOutcome, AgentContext, AgentDebugger, AgentRuntime, NumberCondition,
    Observation, Rule, RulePolicy,
)


def robot_policy() -> RulePolicy:
    return RulePolicy(
        [
            Rule("idle", "returning_to_dock", "request_docking", "battery_low", "battery_low"),
            Rule("idle", "returning_to_dock", "request_docking", "battery_at_or_below_20",
                 number_conditions={"battery_percent": NumberCondition("lte", 20)}),
            Rule("idle", "delivering", "request_delivery", "task_available", "task_available"),
            Rule("delivering", "returning_to_dock", "request_docking", "battery_low", "battery_low"),
            Rule("delivering", "blocked", "pause_navigation", "delivery_request_failed",
                 outcome_succeeded=False, outcome_intent="request_delivery"),
            Rule("delivering", "blocked", "pause_navigation", "obstacle_detected", "obstacle"),
            Rule("delivering", "idle", "report_delivery", "delivery_done", "delivery_done"),
            Rule("blocked", "returning_to_dock", "request_docking", "battery_low", "battery_low"),
            Rule("blocked", "delivering", "resume_navigation", "path_clear", "path_clear"),
            Rule("returning_to_dock", "charging", "begin_charging", "dock_reached", "dock_reached"),
            Rule("charging", "idle", "stop_charging", "charged", "charged"),
        ],
        initial_state="idle",
    )


if __name__ == "__main__":
    debugger = AgentDebugger()
    robot = AgentRuntime(robot_policy(), AgentContext("idle"), debugger, agent_id="warehouse_robot")
    for facts in (
        {"task_available": True},
        {"obstacle": True},
        {"path_clear": True},
        {"battery_low": True},
        {"dock_reached": True},
        {"charged": True},
    ):
        result = robot.step(Observation(facts))
        print(f"{result.context.state}: {result.decision.intent} ({result.decision.reason})")
    print("history:")
    for event in debugger.events("warehouse_robot"):
        print(f"#{event.sequence} {event.old_state} -> {event.new_state}: {event.reason}")
    low_battery = AgentRuntime(robot_policy(), AgentContext("idle"))
    print(low_battery.step(Observation(values={"battery_percent": 15})).decision)
    failed_request = AgentRuntime(robot_policy(), AgentContext("idle"))
    failed_request.step(Observation({"task_available": True}))
    result = failed_request.step(Observation(
        outcome=ActionOutcome("request_delivery", False, "navigation_rejected")
    ))
    print(result.decision, "after execution failed")
