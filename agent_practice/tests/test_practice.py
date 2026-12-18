"""Meaningful checks for both lesson policies without opening GUI windows."""

import unittest

from autonomous_agents import AgentContext, AgentRuntime, Observation

from agent_practice.greenhouse import Greenhouse
from agent_practice.lamp_solution import make_policy as lamp_policy


class GreenhouseTests(unittest.TestCase):
    def test_watering_result_returns_agent_to_idle(self) -> None:
        greenhouse = Greenhouse()
        greenhouse.moisture = 20
        first = greenhouse.step()
        self.assertEqual(first.decision.intent, "water")
        self.assertEqual(greenhouse.moisture, 45)
        self.assertEqual(greenhouse.agent.context.state, "watering")
        second = greenhouse.step()
        self.assertEqual(second.decision.reason, "watering_succeeded")
        self.assertEqual(greenhouse.agent.context.state, "idle")

    def test_empty_tank_blocks_then_refill_unblocks(self) -> None:
        greenhouse = Greenhouse()
        greenhouse.moisture = 20
        greenhouse.tank_full = False
        self.assertEqual(greenhouse.step().decision.intent, "refill")
        self.assertEqual(greenhouse.agent.context.state, "blocked")
        greenhouse.tank_full = True
        self.assertEqual(greenhouse.step().decision.reason, "tank_refilled")
        self.assertEqual(greenhouse.agent.context.state, "idle")


class LampSolutionTests(unittest.TestCase):
    def test_darkness_turns_lamp_on_and_daylight_turns_it_off(self) -> None:
        agent = AgentRuntime(lamp_policy(), AgentContext("off"))
        self.assertEqual(agent.step(Observation({"dark": True})).decision.intent, "switch_on")
        self.assertEqual(agent.step(Observation({"dark": True})).decision.intent, "wait")
        self.assertEqual(agent.step(Observation({"dark": False})).decision.intent, "switch_off")


if __name__ == "__main__":
    unittest.main()
