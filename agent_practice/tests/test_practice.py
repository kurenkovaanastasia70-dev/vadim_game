"""Meaningful checks for both lesson policies without opening GUI windows."""

import unittest

from autonomous_agents import AgentContext, AgentRuntime, Observation

from agent_practice.greenhouse import Greenhouse
from agent_practice.lamp_policy import make_policy as lamp_policy


class GreenhouseTests(unittest.TestCase):
    def test_watering_result_returns_agent_to_waiting(self) -> None:
        greenhouse = Greenhouse()
        greenhouse.moisture = 20
        first = greenhouse.step()
        self.assertEqual(first.decision.intent, "полить")
        self.assertEqual(greenhouse.moisture, 45)
        self.assertEqual(greenhouse.agent.context.state, "полив")
        second = greenhouse.step()
        self.assertEqual(second.decision.reason, "полив_успешен")
        self.assertEqual(greenhouse.agent.context.state, "ожидание")

    def test_empty_tank_blocks_then_refill_unblocks(self) -> None:
        greenhouse = Greenhouse()
        greenhouse.moisture = 20
        greenhouse.tank_full = False
        self.assertEqual(greenhouse.step().decision.intent, "пополнить_бак")
        self.assertEqual(greenhouse.agent.context.state, "нет_воды")
        greenhouse.tank_full = True
        self.assertEqual(greenhouse.step().decision.reason, "бак_пополнен")
        self.assertEqual(greenhouse.agent.context.state, "ожидание")


class LampPolicyTests(unittest.TestCase):
    def test_darkness_turns_lamp_on_and_daylight_turns_it_off(self) -> None:
        agent = AgentRuntime(lamp_policy(), AgentContext("выключена"))
        self.assertEqual(agent.step(Observation({"dark": True})).decision.intent, "включить")
        self.assertEqual(agent.step(Observation({"dark": True})).decision.intent, "wait")
        self.assertEqual(agent.step(Observation({"dark": False})).decision.intent, "выключить")


if __name__ == "__main__":
    unittest.main()
