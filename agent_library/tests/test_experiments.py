"""Meaningful checks for replay, persistence, reports, and game-derived rules."""

import csv
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples"))

from autonomous_agents import (
    ActionOutcome, AgentContext, AgentDebugger, AgentRuntime, AgentSnapshot, Expectation,
    NumberCondition, Observation, Rule, RulePolicy, Scenario, compare_policies, events_to_csv, events_to_json,
    result_to_json, run_scenario, summarize_by_agent, summarize_trace,
    trace_to_csv, trace_to_json,
)
from ghost_decisions import gameplay_policy
from warehouse_robot import robot_policy


class ExperimentTests(unittest.TestCase):
    def test_numeric_thresholds_handle_boundary_missing_values_and_validation(self):
        policy = RulePolicy([
            Rule("idle", "dock", "request_docking", "low_battery",
                 number_conditions={"battery_percent": NumberCondition("lte", 20)}),
        ], "idle")
        self.assertEqual(AgentRuntime(policy, AgentContext("idle")).step(
            Observation(values={"battery_percent": 20})).decision.state, "dock")
        for values in ({"battery_percent": 20.1}, {}):
            self.assertEqual(AgentRuntime(policy, AgentContext("idle")).step(
                Observation(values=values)).decision.intent, "wait")
        with self.assertRaises(ValueError):
            Observation(values={"battery_percent": float("nan")})
        with self.assertRaises(ValueError):
            Observation(values={"battery_percent": True})

    def test_failed_action_changes_next_decision_and_is_exported(self):
        debugger = AgentDebugger()
        runtime = AgentRuntime(robot_policy(), AgentContext("idle"), debugger, "robot")
        first = runtime.step(Observation({"task_available": True}))
        self.assertEqual(first.decision.intent, "request_delivery")
        outcome = ActionOutcome(first.decision.intent, False, "navigation_rejected")
        second = runtime.step(Observation(values={"battery_percent": 50}, outcome=outcome))
        self.assertEqual((second.decision.state, second.decision.reason),
                         ("blocked", "delivery_request_failed"))
        self.assertEqual(debugger.steps("robot")[1].outcome, outcome)
        exported = json.loads(trace_to_json(debugger.steps("robot")))
        self.assertEqual(exported[1]["outcome"]["reason"], "navigation_rejected")
        self.assertEqual(exported[1]["values"], {"battery_percent": 50})
        rows = list(csv.DictReader(io.StringIO(trace_to_csv(debugger.steps("robot")))))
        self.assertEqual(json.loads(rows[1]["outcome"])["succeeded"], False)
        # Feedback applies only when explicitly supplied with an observation.
        self.assertEqual(runtime.step(Observation()).decision.intent, "wait")

    def test_compound_rule_requires_all_facts_and_copies_conditions(self):
        conditions = {"same_room": False}
        rule = Rule("patrol", "wander", "wander", "draw", "patrol_to_wander", True, 5, conditions)
        conditions["same_room"] = True
        policy = RulePolicy([rule], "patrol")
        before = AgentRuntime(policy, AgentContext("patrol", 4))
        self.assertEqual(before.step(Observation({"patrol_to_wander": True})).decision.intent, "wait")
        result = AgentRuntime(policy, AgentContext("patrol", 4)).step(
            Observation({"same_room": False, "patrol_to_wander": True})
        )
        self.assertEqual((result.context.state, result.decision.reason), ("wander", "draw"))
        with self.assertRaises(TypeError):
            rule.all_facts["same_room"] = True

    def test_snapshot_json_round_trip_preserves_search_timeout(self):
        policy = gameplay_policy(idle_duration=30, patrol_duration=180)
        original = AgentRuntime(policy, AgentContext("search", 179), agent_id="ghost")
        saved = json.loads(json.dumps(original.snapshot().to_dict()))
        restored = AgentRuntime(policy, AgentContext("idle"), agent_id="ghost")
        restored.restore(AgentSnapshot.from_dict(saved))
        self.assertEqual(original.step(Observation({"same_room": False})),
                         restored.step(Observation({"same_room": False})))
        self.assertEqual(restored.context, AgentContext("patrol", 0))
        with self.assertRaises(ValueError):
            AgentSnapshot.from_dict({**saved, "version": 2})
        with self.assertRaises(ValueError):
            AgentRuntime(policy, AgentContext("idle"), agent_id="other").restore(
                AgentSnapshot.from_dict(saved)
            )

    def test_trace_records_waits_and_transitions_without_mutating_inputs(self):
        debugger = AgentDebugger(max_events=2)
        runtime = AgentRuntime(gameplay_policy(idle_duration=2, patrol_duration=180),
                               AgentContext("idle"), debugger, "ghost")
        facts = {"same_room": True}
        runtime.step(Observation(facts))
        facts["same_room"] = False
        runtime.step(Observation({"same_room": True}))
        runtime.step(Observation({"same_room": False}))
        self.assertEqual([step.sequence for step in debugger.steps("ghost")], [2, 3])
        self.assertEqual(debugger.steps("ghost")[0].observation["same_room"], True)
        self.assertEqual([step.decision.reason for step in debugger.steps("ghost")],
                         ["target_in_room", "target_left_room"])
        self.assertEqual(len(debugger.events("ghost")), 2)

    def test_scenario_runs_checks_and_explains_mismatch(self):
        scenario = Scenario(
            "robot obstacle and recovery", AgentContext("idle"),
            (Observation({"task_available": True}), Observation({"obstacle": True}),
             Observation({"path_clear": True})),
            (Expectation(state="delivering", intent="request_delivery"),
             Expectation(state="blocked", reason="obstacle_detected"),
             Expectation(state="delivering", reason="path_clear")),
        )
        result = run_scenario(robot_policy(), scenario, agent_id="robot")
        self.assertTrue(result.passed)
        self.assertEqual(len(result.steps), 3)
        self.assertEqual([event.reason for event in result.transitions],
                         ["task_available", "obstacle_detected", "path_clear"])
        wrong = Scenario("wrong expectation", AgentContext("idle"), scenario.observations[:1],
                         (Expectation(state="charging"),))
        report = run_scenario(robot_policy(), wrong)
        self.assertFalse(report.passed)
        self.assertIn("step 1: state: expected 'charging'", report.failures[0])

    def test_policy_comparison_uses_same_inputs_and_finds_divergence(self):
        scenario = Scenario("two priorities", AgentContext("idle"),
                            (Observation({"task_available": True, "battery_low": True}),))
        safe = robot_policy()
        unsafe = RulePolicy([
            Rule("idle", "delivering", "request_delivery", "task_available", "task_available"),
            Rule("idle", "returning_to_dock", "request_docking", "battery_low", "battery_low"),
        ], "idle")
        comparison = compare_policies(safe, unsafe, scenario)
        self.assertEqual(comparison.differing_steps, (1,))
        self.assertEqual(comparison.left.results[0].decision.reason, "battery_low")
        self.assertEqual(comparison.right.results[0].decision.reason, "task_available")
        self.assertEqual(comparison.left.steps[0].observation,
                         comparison.right.steps[0].observation)

    def test_metrics_and_reports_cover_every_decision(self):
        scenario = Scenario("ticket", AgentContext("new"),
                            (Observation({"available": False}), Observation({"available": True})))
        policy = RulePolicy([Rule("new", "assigned", "assign", "available", "available")], "new")
        result = run_scenario(policy, scenario)
        metrics = summarize_trace(result.steps)
        self.assertEqual(metrics.to_dict(), {
            "steps": 2, "transitions": 1, "steps_by_state": {"new": 2},
            "decisions_by_reason": {"available": 1, "no_rule": 1},
            "intents": {"assign": 1, "wait": 1}, "reversals": 0,
        })
        self.assertEqual(len(json.loads(trace_to_json(result.steps))), 2)
        rows = list(csv.DictReader(io.StringIO(trace_to_csv(result.steps))))
        self.assertEqual(rows[1]["reason"], "available")
        self.assertEqual(json.loads(rows[1]["observation"]), {"available": True})
        report = json.loads(result_to_json(result))
        self.assertTrue(report["passed"])
        self.assertEqual(report["metrics"]["transitions"], 1)

    def test_metrics_separate_agents_and_detect_reversal(self):
        debugger = AgentDebugger()
        policy = RulePolicy([
            Rule("a", "b", "go", "go", "go"),
            Rule("b", "a", "back", "back", "back"),
        ], "a")
        first = AgentRuntime(policy, AgentContext("a"), debugger, "first")
        second = AgentRuntime(policy, AgentContext("a"), debugger, "second")
        first.step(Observation({"go": True}))
        second.step(Observation({"go": True}))
        first.step(Observation({"back": True}))
        metrics = summarize_by_agent(debugger.steps())
        self.assertEqual(metrics["first"].reversals, 1)
        self.assertEqual(metrics["first"].steps, 2)
        self.assertEqual(metrics["second"].steps, 1)

    def test_external_events_are_bounded_and_exportable(self):
        debugger = AgentDebugger(max_events=2)
        context = {"attempt": 1, "ok": False}
        first_event = debugger.log_event(agent="robot", name="action_failed", context=context)
        context["attempt"] = 99
        self.assertEqual(first_event.context["attempt"], 1)
        debugger.log_event(agent="robot", name="retry")
        debugger.log_event(agent="ticket", name="assigned")
        self.assertEqual([event.sequence for event in debugger.logs()], [2, 3])
        self.assertEqual(debugger.logs("robot")[0].name, "retry")
        self.assertEqual(json.loads(events_to_json(debugger.logs()))[0]["name"], "retry")
        self.assertEqual(len(list(csv.DictReader(io.StringIO(events_to_csv(debugger.logs()))))), 2)
        with self.assertRaises(ValueError):
            debugger.log_event(agent="robot", name="bad", context={"distance": float("nan")})

    def test_game_derived_policy_covers_wander_invisibility_and_priority(self):
        policy = gameplay_policy(idle_duration=30, patrol_duration=180)
        wander = AgentRuntime(policy, AgentContext("patrol", 179)).step(
            Observation({"same_room": False, "patrol_to_wander": True})
        )
        self.assertEqual((wander.context.state, wander.decision.reason),
                         ("wander", "patrol_draw_wander"))
        rest = AgentRuntime(policy, AgentContext("patrol", 179)).step(
            Observation({"same_room": False, "patrol_to_wander": False})
        )
        self.assertEqual(rest.context.state, "idle")
        hide = AgentRuntime(policy, AgentContext("patrol")).step(
            Observation({"same_room": True, "invisibility_due": True})
        )
        self.assertEqual((hide.context.state, hide.decision.intent), ("invisible", "hide"))
        appear = AgentRuntime(policy, AgentContext("invisible")).step(
            Observation({"appearance_due": True})
        )
        self.assertEqual((appear.context.state, appear.decision.intent), ("idle", "appear"))
        found = AgentRuntime(policy, AgentContext("search", 179)).step(
            Observation({"same_room": True})
        )
        self.assertEqual(found.context.state, "chase")


if __name__ == "__main__":
    unittest.main()
