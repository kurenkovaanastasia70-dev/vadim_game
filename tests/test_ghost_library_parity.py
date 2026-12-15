"""Compare extracted decisions with the still-running Ghost FSM."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(ROOT / "agent_library" / "src"))
sys.path.insert(0, str(ROOT / "agent_library" / "examples"))

from autonomous_agents import AgentContext, AgentRuntime, Observation
from ghost import GhostState
from ghost_decisions import gameplay_policy
from tests import test_ghost_transition_contract as game_contract


class GhostLibraryParityTests(unittest.TestCase):
    def setUp(self):
        self.policy = gameplay_policy(idle_duration=30, patrol_duration=180)
        self.game_contract = game_contract.GhostTransitionContractTests()

    def assert_parity(self, state, timer, facts, *, same_room=False, distance=10,
                      roll=None, configure=None):
        ghost = self.game_contract.make_ghost(state, timer, same_room)
        ghost.get_distance_to_player = lambda _player: distance
        if configure is not None:
            configure(ghost)
        if roll is None:
            ghost.update_state(None, [])
        else:
            with patch("ghost.random.random", return_value=roll):
                ghost.update_state(None, [])
        result = AgentRuntime(self.policy, AgentContext(state.value, timer)).step(Observation(facts))
        self.assertEqual((result.context.state, result.context.steps_in_state),
                         (ghost.state.value, ghost.state_timer))

    def test_idle_patrol_chase_and_search_boundaries(self):
        self.assert_parity(GhostState.IDLE, 28, {"same_room": True}, same_room=True)
        self.assert_parity(GhostState.IDLE, 29, {"same_room": True}, same_room=True)
        self.assert_parity(GhostState.IDLE, 29, {"same_room": False})
        self.assert_parity(GhostState.PATROL, 0, {"same_room": True}, same_room=True)
        self.assert_parity(GhostState.CHASE, 0, {"same_room": False})
        self.assert_parity(GhostState.CHASE, 0, {"same_room": True, "target_far": True},
                           same_room=True, distance=700)
        self.assert_parity(GhostState.SEARCH, 179, {"same_room": True}, same_room=True)
        self.assert_parity(GhostState.SEARCH, 179, {"same_room": False})

    def test_patrol_random_branch_and_wander_timeout(self):
        self.assert_parity(GhostState.PATROL, 179,
                           {"same_room": False, "patrol_to_wander": True}, roll=0.1)
        self.assert_parity(GhostState.PATROL, 179,
                           {"same_room": False, "patrol_to_wander": False}, roll=0.9)
        self.assert_parity(GhostState.WANDER, 299, {"same_room": False}, roll=0.9)

    def test_invisibility_appearance_and_return(self):
        def due(ghost):
            ghost.invisibility_timer = 9
            ghost.time_until_invisible = 10
            ghost.invisible_duration_range = (5, 5)

        self.assert_parity(GhostState.PATROL, 0,
                           {"same_room": True, "invisibility_due": True},
                           same_room=True, configure=due)

        def appearing(ghost):
            ghost.invisibility_duration = 5
            ghost.spawn_animation = []

        self.assert_parity(GhostState.INVISIBLE, 4, {"appearance_due": True}, configure=appearing)
        self.assert_parity(GhostState.RETURN, 299, {"home_reached": False},
                           configure=lambda ghost: setattr(ghost, "home_room_id", 2))


if __name__ == "__main__":
    unittest.main()
