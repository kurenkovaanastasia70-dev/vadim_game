"""Portable library behavior, checked without importing Pygame."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples"))

from autonomous_agents import AgentContext, AgentRuntime, Decision, Observation, Rule, RulePolicy
from ghost_decisions import ghost_policy
from ticket_router import ticket_policy


class AutonomousAgentTests(unittest.TestCase):
    def test_idle_ghost_matches_existing_boundary(self):
        runtime = AgentRuntime(ghost_policy(), AgentContext("idle", 29))
        result = runtime.step(Observation({"same_room": True}))
        self.assertEqual((result.context.state, result.context.steps_in_state), ("chase", 0))
        self.assertEqual((result.decision.intent, result.decision.reason), ("pursue", "target_in_room"))

    def test_search_priority_and_timeout(self):
        policy = ghost_policy()
        found = AgentRuntime(policy, AgentContext("search", 179)).step(Observation({"same_room": True}))
        expired = AgentRuntime(policy, AgentContext("search", 179)).step(Observation({"same_room": False}))
        self.assertEqual(found.decision.state, "chase")
        self.assertEqual(expired.decision.state, "patrol")

    def test_ticket_example_has_no_game_fields(self):
        runtime = AgentRuntime(ticket_policy(), AgentContext("new"))
        waiting = runtime.step(Observation({"assignee_available": False}))
        assigned = runtime.step(Observation({"assignee_available": True}))
        self.assertEqual(waiting.decision, Decision("new", "wait", "no_rule"))
        self.assertEqual(waiting.context.steps_in_state, 1)
        self.assertEqual(assigned.decision, Decision("assigned", "assign", "assignee_available"))

    def test_first_matching_rule_wins(self):
        policy = RulePolicy([
            Rule("new", "urgent", "escalate", "urgent_first", "urgent"),
            Rule("new", "assigned", "assign", "available", "available"),
        ], "new")
        result = AgentRuntime(policy, AgentContext("new")).step(Observation({"urgent": True, "available": True}))
        self.assertEqual(result.decision.reason, "urgent_first")

    def test_same_input_repeats_same_decision(self):
        policy = ghost_policy()
        left = AgentRuntime(policy, AgentContext("chase")).step(Observation({"same_room": False}))
        right = AgentRuntime(policy, AgentContext("chase")).step(Observation({"same_room": False}))
        self.assertEqual(left, right)

    def test_invalid_facts_and_unknown_state_are_explicit_errors(self):
        with self.assertRaises(ValueError):
            Observation({"same_room": 1})
        with self.assertRaises(ValueError):
            AgentContext("idle", -1)
        with self.assertRaisesRegex(ValueError, "unknown state"):
            AgentRuntime(ghost_policy(), AgentContext("missing")).step(Observation())

    def test_observation_is_not_mutated_by_caller(self):
        facts = {"same_room": True}
        observation = Observation(facts)
        facts["same_room"] = False
        self.assertTrue(observation.facts["same_room"])
        with self.assertRaises(TypeError):
            observation.facts["same_room"] = False


if __name__ == "__main__":
    unittest.main()
