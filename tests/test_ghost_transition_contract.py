"""Baseline for selected Ghost FSM transitions before extracting a library."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from ghost import Ghost, GhostState


class GhostTransitionContractTests(unittest.TestCase):
    def make_ghost(self, state, timer=0, same_room=False):
        # update_state only needs these fields for the six deterministic paths.
        # Bypassing __init__ avoids sprites, map generation and random durations.
        ghost = Ghost.__new__(Ghost)
        ghost.state = state
        ghost.state_timer = timer
        ghost.idle_duration = 30
        ghost.patrol_duration = 180
        ghost.is_playing_spawn = False
        ghost.is_frozen_after_appear = False
        ghost.invisibility_timer = 0
        ghost.time_until_invisible = 10_000
        ghost.is_first_appearance = False
        ghost.sprite = None
        ghost.home_room_id = 1
        ghost.get_current_room_id = lambda: 1
        ghost.get_distance_to_player = lambda _player: 10
        ghost.is_same_room_as_player = lambda _player: same_room
        ghost.get_player_room_id = lambda _player: 1 if same_room else 2
        ghost._generate_smart_patrol_points = lambda: None
        return ghost

    def assert_transition(self, initial, timer, same_room, expected):
        ghost = self.make_ghost(initial, timer, same_room)
        ghost.update_state(None, [])
        self.assertEqual(ghost.state, expected)
        self.assertEqual(ghost.state_timer, 0)

    def test_idle_discovers_target_at_duration_boundary(self):
        self.assert_transition(GhostState.IDLE, 29, True, GhostState.CHASE)

    def test_idle_without_target_starts_patrol(self):
        self.assert_transition(GhostState.IDLE, 29, False, GhostState.PATROL)

    def test_idle_before_boundary_keeps_state_and_advances_timer(self):
        ghost = self.make_ghost(GhostState.IDLE, 28, True)
        ghost.update_state(None, [])
        self.assertEqual((ghost.state, ghost.state_timer), (GhostState.IDLE, 29))

    def test_patrol_discovers_target(self):
        self.assert_transition(GhostState.PATROL, 0, True, GhostState.CHASE)

    def test_chase_loses_target(self):
        self.assert_transition(GhostState.CHASE, 0, False, GhostState.SEARCH)

    def test_search_rediscovers_target_even_on_timeout(self):
        self.assert_transition(GhostState.SEARCH, 179, True, GhostState.CHASE)

    def test_search_times_out_after_180_frames(self):
        self.assert_transition(GhostState.SEARCH, 179, False, GhostState.PATROL)


if __name__ == "__main__":
    unittest.main()
