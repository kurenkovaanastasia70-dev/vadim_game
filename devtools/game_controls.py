"""Interactive controls for changing a running game's test conditions."""

import pygame

class GameControls:
    SPEEDS = (0.5, 1.0, 1.5, 2.0)
    WIDTH, HEIGHT = 460, 316

    def __init__(self):
        self.open = False
        self.speed_multiplier = 1.0
        self.free_shop = False
        self.font = None

    @classmethod
    def rects(cls, screen):
        x = (screen.get_width() - cls.WIDTH) // 2
        y = (screen.get_height() - cls.HEIGHT) // 2
        return {
            "panel": pygame.Rect(x, y, cls.WIDTH, cls.HEIGHT),
            "speed_down": pygame.Rect(x + 264, y + 72, 42, 34),
            "speed_up": pygame.Rect(x + 388, y + 72, 42, 34),
            "hp_down": pygame.Rect(x + 264, y + 122, 42, 34),
            "hp_up": pygame.Rect(x + 388, y + 122, 42, 34),
            "ghost_prev": pygame.Rect(x + 264, y + 172, 42, 34),
            "ghost_next": pygame.Rect(x + 388, y + 172, 42, 34),
            "free_shop": pygame.Rect(x + 264, y + 222, 166, 34),
            "close": pygame.Rect(x + 332, y + 274, 98, 28),
        }

    @staticmethod
    def ghost_names(game):
        config = game.ghost_manager.abilities_config
        return [name for name in config.profiles if name != "default"] or ["default"]

    def apply(self, action, game):
        if action.startswith("speed_"):
            index = self.SPEEDS.index(self.speed_multiplier)
            delta = -1 if action == "speed_down" else 1
            self.speed_multiplier = self.SPEEDS[max(0, min(len(self.SPEEDS) - 1, index + delta))]
        elif action.startswith("hp_"):
            delta = -1 if action == "hp_down" else 1
            game.player_hp = max(1, min(5, game.player_hp + delta))
        elif action.startswith("ghost_"):
            ghosts = game.ghost_manager.ghosts
            if not ghosts:
                return
            ghost = ghosts[0]
            names = self.ghost_names(game)
            index = names.index(ghost.ghost_kind) if ghost.ghost_kind in names else 0
            delta = -1 if action == "ghost_prev" else 1
            name = names[(index + delta) % len(names)]
            abilities = game.ghost_manager.abilities_config.get_profile(name)
            ghost.apply_debug_profile(name, abilities, game.difficulty_config()["ghost_speed_multiplier"])
        elif action == "free_shop":
            self.free_shop = not self.free_shop
        elif action == "close":
            self.open = False

    def handle_event(self, event, screen, game):
        if not self.open:
            return False
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_F10):
            self.open = False
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for action, rect in self.rects(screen).items():
                if action != "panel" and rect.collidepoint(event.pos):
                    self.apply(action, game)
                    break
        # A modal window: gameplay and shop must not receive clicks or keys behind it.
        return True

    def draw(self, screen, game):
        if not self.open:
            return
        if self.font is None:
            self.font = pygame.font.Font(None, 27)
        rects = self.rects(screen)
        veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 175))
        screen.blit(veil, (0, 0))
        panel = rects["panel"]
        pygame.draw.rect(screen, (19, 29, 35), panel, border_radius=8)
        pygame.draw.rect(screen, (105, 206, 166), panel, 2, border_radius=8)
        self._text(screen, "СОСТОЯНИЕ ИГРЫ · F10", panel.x + 18, panel.y + 20)
        ghost = game.ghost_manager.ghosts[0] if game.ghost_manager.ghosts else None
        rows = (
            ("Скорость игрока", f"{self.speed_multiplier:g}x", "speed_down", "speed_up"),
            ("Здоровье", str(game.player_hp), "hp_down", "hp_up"),
            ("Тип призрака", ghost.display_name if ghost else "нет", "ghost_prev", "ghost_next"),
        )
        for index, (label, value, left, right) in enumerate(rows):
            y = panel.y + 79 + index * 50
            self._text(screen, label, panel.x + 18, y)
            self._button(screen, rects[left], "<")
            self._value(screen, value, pygame.Rect(panel.x + 310, y, 74, 30))
            self._button(screen, rects[right], ">")
        self._text(screen, "Бесплатный магазин", panel.x + 18, panel.y + 229)
        self._button(screen, rects["free_shop"], "ВКЛ" if self.free_shop else "ВЫКЛ")
        self._button(screen, rects["close"], "Закрыть")

    def _text(self, screen, value, x, y):
        screen.blit(self.font.render(value, True, (230, 242, 235)), (x, y))

    def _value(self, screen, value, rect):
        value = str(value)
        while value and self.font.size(value)[0] > rect.width:
            value = value[:-1]
        image = self.font.render(value, True, (230, 242, 235))
        screen.blit(image, image.get_rect(center=rect.center))

    def _button(self, screen, rect, label):
        pygame.draw.rect(screen, (40, 82, 72), rect, border_radius=5)
        image = self.font.render(label, True, (245, 250, 245))
        screen.blit(image, image.get_rect(center=rect.center))
