"""Guard game effects while the ghost's decisions come from AgentRuntime."""

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from ghost import GhostState
from tests import test_ghost_transition_contract as contract


class GhostAgentIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = contract.GhostTransitionContractTests()

    def test_runtime_keeps_context_across_frames(self):
        ghost = self.fixture.make_ghost(GhostState.IDLE, 28, same_room=True)
        ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.IDLE, 29))
        runtime = ghost.agent_runtime
        ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.CHASE, 0))
        self.assertIs(ghost.agent_runtime, runtime)
        self.assertEqual(ghost.agent_runtime.context.state, "chase")

    def test_external_hunt_state_is_used_on_next_frame(self):
        ghost = self.fixture.make_ghost(GhostState.IDLE, 29, same_room=False)
        ghost.update_state(None, [])
        self.assertEqual(ghost.state, GhostState.PATROL)
        ghost.state = GhostState.CHASE
        ghost.state_timer = 0
        ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.SEARCH, 0))
        self.assertEqual(ghost.agent_runtime.context.state, "search")

    def test_disappearance_preempts_chase_and_appearance_restores_sprite(self):
        ghost = self.fixture.make_ghost(GhostState.PATROL, same_room=True)
        ghost.sprite = Mock()
        ghost.base_alpha = 180
        ghost.invisibility_timer = 9
        ghost.time_until_invisible = 10
        ghost.invisible_duration_range = (5, 5)
        ghost.is_first_appearance = False
        ghost.appear_freeze_timer = 0
        with patch("ghost_agent_adapter.random.randint", side_effect=[5, 1800]):
            ghost.update_state(None, [])
            self.assertEqual((ghost.state, ghost.state_timer), (GhostState.INVISIBLE, 0))
            self.assertEqual(ghost.invisibility_duration, 5)
            ghost.sprite.set_alpha.assert_called_with(0)
            for _ in range(5):
                ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.IDLE, 0))
        self.assertTrue(ghost.is_frozen_after_appear)
        self.assertEqual(ghost.invisibility_timer, 0)
        ghost.sprite.set_alpha.assert_called_with(180)

    def test_spawn_pause_advances_timer_without_choosing_rule(self):
        ghost = self.fixture.make_ghost(GhostState.PATROL, 179, same_room=False)
        ghost.is_playing_spawn = True
        ghost.spawn_animation_timer = 0
        ghost.spawn_animation_speed = 100
        ghost.spawn_animation_frame = 0
        ghost.spawn_animation = [object(), object()]
        with patch("ghost_agent_adapter.pygame.time.get_ticks", return_value=0):
            ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.PATROL, 180))
        self.assertFalse(hasattr(ghost, "agent_runtime"))
        ghost.is_playing_spawn = False
        with patch("ghost_agent_adapter.random.random", return_value=0.9):
            ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.IDLE, 0))

    def test_first_appearance_starts_spawn_and_keeps_freeze(self):
        ghost = self.fixture.make_ghost(GhostState.INVISIBLE, 2)
        ghost.sprite = Mock()
        ghost.base_alpha = 180
        ghost.initial_appear_time = 3
        ghost.is_first_appearance = True
        ghost.invisible_duration_range = (5, 5)
        ghost.spawn_animation = [object(), object()]
        ghost.spawn_animation_frame = 1
        ghost.is_playing_spawn = False
        ghost.appear_freeze_timer = 9
        with patch("ghost_agent_adapter.random.randint", side_effect=[1800, 5]), \
                patch("ghost_agent_adapter.pygame.time.get_ticks", return_value=123):
            ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.IDLE, 0))
        self.assertTrue(ghost.is_playing_spawn)
        self.assertTrue(ghost.is_frozen_after_appear)
        self.assertFalse(ghost.is_first_appearance)
        self.assertEqual(ghost.spawn_animation_frame, 0)
        self.assertEqual(ghost.spawn_animation_timer, 123)
        self.assertEqual(ghost.invisibility_duration, 5)
        self.assertEqual(ghost.appear_freeze_timer, 0)
        ghost.sprite.set_alpha.assert_not_called()

    def test_far_target_updates_home_and_patrol_points(self):
        ghost = self.fixture.make_ghost(GhostState.CHASE, same_room=True)
        ghost.get_distance_to_player = lambda _player: 700
        ghost.get_current_room_id = lambda: 3
        ghost._generate_smart_patrol_points = Mock()
        ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.PATROL, 0))
        self.assertEqual(ghost.home_room_id, 3)
        ghost._generate_smart_patrol_points.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
