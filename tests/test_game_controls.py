import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from devtools.game_controls import GameControls
from devtools.developer_mode import DeveloperMode
from main_work import Game


class GameControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()

    def make_game(self):
        ghost = SimpleNamespace(ghost_kind="a", display_name="A")
        changes = []
        ghost.apply_debug_profile = lambda *args: changes.append(args)
        config = SimpleNamespace(
            profiles={"a": {}, "b": {}},
            get_profile=lambda name: {"display_name": name.upper()},
        )
        game = SimpleNamespace(
            player_hp=3,
            ghost_manager=SimpleNamespace(ghosts=[ghost], abilities_config=config),
            difficulty_config=lambda: {"ghost_speed_multiplier": 1.12},
        )
        return game, changes

    def test_controls_change_live_values_and_boundaries(self):
        controls = GameControls()
        game, changes = self.make_game()
        for _ in range(10):
            controls.apply("speed_up", game)
            controls.apply("hp_up", game)
        self.assertEqual(controls.speed_multiplier, 3.5)
        for _ in range(10):
            controls.apply("speed_up", game)
        self.assertEqual(controls.speed_multiplier, 4.0)
        self.assertEqual(game.player_hp, 5)
        controls.apply("ghost_next", game)
        self.assertEqual(changes[-1], ("b", {"display_name": "B"}, 1.12))
        controls.apply("free_shop", game)
        self.assertTrue(controls.free_shop)

    def test_modal_consumes_clicks_and_escape(self):
        controls = GameControls()
        game, _ = self.make_game()
        screen = pygame.Surface((1024, 768))
        controls.open = True
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0))
        self.assertTrue(controls.handle_event(click, screen, game))
        self.assertTrue(controls.open)
        escape = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
        self.assertTrue(controls.handle_event(escape, screen, game))
        self.assertFalse(controls.open)

    def test_sliders_drag_to_limits_and_toggle_stays_clickable(self):
        controls = GameControls()
        game, changes = self.make_game()
        screen = pygame.Surface((1024, 768))
        controls.open = True
        rects = controls.rects(screen)

        speed = rects["speed_slider"]
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=speed.midleft), screen, game)
        self.assertEqual(controls.speed_multiplier, 0.5)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEMOTION, pos=(screen.get_width(), speed.centery)), screen, game)
        self.assertEqual(controls.speed_multiplier, 4.0)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONUP, button=1, pos=speed.midright), screen, game)

        quarter_step = speed.left + round(speed.width * 3 / (len(controls.SPEEDS)-1))
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=(quarter_step, speed.centery)), screen, game)
        self.assertEqual(controls.speed_multiplier, 1.25)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONUP, button=1, pos=(quarter_step, speed.centery)), screen, game)

        hp = rects["hp_slider"]
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=hp.midleft), screen, game)
        self.assertEqual(game.player_hp, 1)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEMOTION, pos=hp.midright), screen, game)
        self.assertEqual(game.player_hp, 5)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONUP, button=1, pos=hp.midright), screen, game)

        ghost = rects["ghost_slider"]
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=ghost.midright), screen, game)
        self.assertEqual(changes[-1][0], "b")
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONUP, button=1, pos=ghost.midright), screen, game)

        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=rects["free_shop"].center), screen, game)
        self.assertTrue(controls.free_shop)
        controls.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=rects["immortal"].center), screen, game)
        self.assertTrue(controls.immortal)

    def test_immortality_blocks_contact_damage_until_developer_mode_is_disabled(self):
        mode = DeveloperMode()
        mode.enabled = True
        mode.controls.immortal = True
        events = []
        game = SimpleNamespace(
            developer_mode=mode, player_hp=1, hit_invincible_until=0,
            increase_ghost_activity=lambda *args: events.append("activity"),
            drain_sanity=lambda *args, **kwargs: events.append("sanity"),
            progress_event=lambda *args: events.append("hit"),
            enter_game_over=lambda: events.append("game_over"),
        )
        self.assertFalse(Game.take_ghost_hit(game, 1000))
        self.assertEqual(game.player_hp, 1)
        self.assertEqual(events, [])

        mode.enabled = False
        self.assertTrue(Game.take_ghost_hit(game, 1000))
        self.assertEqual(game.player_hp, 0)
        self.assertIn("game_over", events)

    def test_disabling_developer_mode_disables_speed_override(self):
        mode = DeveloperMode()
        mode.controls.speed_multiplier = 2.0
        self.assertEqual(mode.speed_multiplier, 1.0)
        mode.enabled = True
        self.assertEqual(mode.speed_multiplier, 2.0)

    def test_free_shop_uses_real_purchase_rules_without_spending_money(self):
        mode = DeveloperMode()
        mode.enabled = True
        mode.controls.free_shop = True
        item = object()
        manager = SimpleNamespace(
            item_type_from_name=lambda name: item,
            item_counts={item: 0},
            can_receive_item=lambda item_type: True,
            increase_count=lambda item_type: None,
        )
        game = SimpleNamespace(
            developer_mode=mode, inventory_manager=manager, player_money=0,
            inventory={}, progress_event=lambda *args: None,
        )
        self.assertTrue(Game.buy_item(game, "соль", 20))
        self.assertEqual(game.player_money, 0)
        self.assertTrue(game.inventory["соль"])


if __name__ == "__main__":
    unittest.main()
