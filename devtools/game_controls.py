"""Developer menu for changing the current game session."""

import pygame


class GameControls:
    SPEEDS = tuple(step / 4 for step in range(2, 17))
    WIDTH, HEIGHT = 680, 720
    BACK = (13, 23, 30)
    CARD = (29, 43, 50)
    TEXT = (237, 247, 243)
    MUTED = (158, 183, 180)
    ACCENT = (111, 226, 180)

    def __init__(self):
        self.open = False
        self.speed_multiplier = 1.0
        self.free_shop = False
        self.immortal = False
        self.dragging = None
        self.fonts = {}

    @classmethod
    def scale(cls, screen):
        return min(1.0, (screen.get_width() - 24) / cls.WIDTH,
                   (screen.get_height() - 24) / cls.HEIGHT)

    @classmethod
    def rects(cls, screen):
        scale = cls.scale(screen)
        width, height = round(cls.WIDTH * scale), round(cls.HEIGHT * scale)
        x = (screen.get_width() - width) // 2
        y = (screen.get_height() - height) // 2

        def rect(left, top, w, h):
            return pygame.Rect(x + round(left * scale), y + round(top * scale),
                               round(w * scale), round(h * scale))

        return {
            "panel": pygame.Rect(x, y, width, height),
            "speed_card": rect(24, 102, 632, 102),
            "hp_card": rect(24, 212, 632, 102),
            "ghost_card": rect(24, 322, 632, 102),
            "level_card": rect(24, 432, 632, 92),
            "free_card": rect(24, 532, 632, 136),
            "speed_slider": rect(50, 174, 580, 22),
            "hp_slider": rect(50, 284, 580, 22),
            "ghost_slider": rect(50, 394, 580, 22),
            "level_prev": rect(390, 451, 42, 42),
            "level_next": rect(588, 451, 42, 42),
            "free_shop": rect(536, 544, 94, 42),
            "immortal": rect(536, 612, 94, 42),
            "close": rect(530, 675, 126, 35),
        }

    @staticmethod
    def ghost_names(game):
        profiles = game.ghost_manager.abilities_config.profiles
        return [name for name in profiles if name != "default"] or ["default"]

    def _set_ghost(self, game, name):
        ghost = game.ghost_manager.ghosts[0]
        abilities = game.ghost_manager.abilities_config.get_profile(name)
        ghost.apply_debug_profile(
            name, abilities, game.difficulty_config()["ghost_speed_multiplier"])

    def apply(self, action, game):
        if action.startswith("speed_"):
            index = self.SPEEDS.index(self.speed_multiplier)
            delta = -1 if action == "speed_down" else 1
            self.speed_multiplier = self.SPEEDS[max(0, min(len(self.SPEEDS)-1, index+delta))]
        elif action.startswith("hp_"):
            game.player_hp = max(1, min(5, game.player_hp + (-1 if action == "hp_down" else 1)))
        elif action.startswith("ghost_"):
            ghosts = game.ghost_manager.ghosts
            if not ghosts:
                return
            names = self.ghost_names(game)
            index = names.index(ghosts[0].ghost_kind) if ghosts[0].ghost_kind in names else 0
            name = names[(index + (-1 if action == "ghost_prev" else 1)) % len(names)]
            self._set_ghost(game, name)
        elif action == "free_shop":
            self.free_shop = not self.free_shop
        elif action == "immortal":
            self.immortal = not self.immortal
        elif action in ("level_prev", "level_next"):
            levels = game.available_developer_levels()
            current = next(
                (index for index, row in enumerate(levels)
                 if row["id"] == game.current_level_id), -1)
            target = current + (-1 if action == "level_prev" else 1)
            if 0 <= target < len(levels):
                game.switch_developer_level(levels[target]["id"])
        elif action == "close":
            self.open = False
            self.dragging = None

    def _set_slider(self, action, pos, rect, game):
        fraction = max(0.0, min(1.0, (pos[0] - rect.left) / max(1, rect.width)))
        if action == "speed_slider":
            self.speed_multiplier = self.SPEEDS[round(fraction * (len(self.SPEEDS)-1))]
        elif action == "hp_slider":
            game.player_hp = 1 + round(fraction * 4)
        elif action == "ghost_slider" and game.ghost_manager.ghosts:
            names = self.ghost_names(game)
            name = names[round(fraction * (len(names)-1))]
            if game.ghost_manager.ghosts[0].ghost_kind != name:
                self._set_ghost(game, name)

    def handle_event(self, event, screen, game):
        if not self.open:
            return False
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_F10):
            self.open = False
            self.dragging = None
            return True
        rects = self.rects(screen)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for action in ("speed_slider", "hp_slider", "ghost_slider"):
                hit = rects[action].inflate(round(24 * self.scale(screen)),
                                            round(18 * self.scale(screen)))
                if hit.collidepoint(event.pos):
                    self.dragging = action
                    self._set_slider(action, event.pos, rects[action], game)
                    break
            else:
                for action in ("level_prev", "level_next", "free_shop", "immortal", "close"):
                    if rects[action].collidepoint(event.pos):
                        self.apply(action, game)
                        break
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._set_slider(self.dragging, event.pos, rects[self.dragging], game)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = None
        return True

    def _font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = pygame.font.SysFont("arial,dejavusans", size, bold=bold)
        return self.fonts[key]

    def _text(self, screen, value, x, y, size, color=None, bold=False):
        image = self._font(size, bold).render(str(value), True, color or self.TEXT)
        screen.blit(image, (x, y))

    def _fit_right(self, screen, value, rect, size):
        while size > 12 and self._font(size, True).size(str(value))[0] > rect.width:
            size -= 1
        image = self._font(size, True).render(str(value), True, self.TEXT)
        screen.blit(image, image.get_rect(midright=(rect.right, rect.centery)))

    def _slider(self, screen, rect, fraction, scale, stops):
        cy = rect.centery
        radius = max(5, round(9 * scale))
        track = pygame.Rect(rect.left, cy - max(2, round(3*scale)),
                            rect.width, max(4, round(6*scale)))
        pygame.draw.rect(screen, (63, 83, 87), track, border_radius=3)
        knob_x = rect.left + round(fraction * rect.width)
        fill = pygame.Rect(track.left, track.top, max(0, knob_x-track.left), track.height)
        if fill.width:
            pygame.draw.rect(screen, self.ACCENT, fill, border_radius=3)
        for index in range(stops):
            dot_x = rect.left + round(rect.width * index / max(1, stops-1))
            pygame.draw.circle(screen, (134, 161, 156), (dot_x, cy), max(2, round(3*scale)))
        pygame.draw.circle(screen, (12, 38, 36), (knob_x, cy), radius+3)
        pygame.draw.circle(screen, self.ACCENT, (knob_x, cy), radius)
        pygame.draw.circle(screen, self.TEXT, (knob_x, cy), max(2, round(3*scale)))

    def draw(self, screen, game):
        if not self.open:
            return
        rects = self.rects(screen)
        scale = self.scale(screen)
        panel = rects["panel"]
        x, y = panel.topleft

        def px(value):
            return round(value * scale)

        def text(value, left, top, size, color=None, bold=False):
            self._text(screen, value, x+px(left), y+px(top), max(12, px(size)), color, bold)

        veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        veil.fill((3, 10, 14, 205))
        screen.blit(veil, (0, 0))
        pygame.draw.rect(screen, (3, 12, 16), panel.move(0, px(8)), border_radius=px(20))
        pygame.draw.rect(screen, self.BACK, panel, border_radius=px(20))
        pygame.draw.rect(screen, (76, 134, 119), panel, max(1, px(2)), border_radius=px(20))
        pygame.draw.rect(screen, self.ACCENT,
                         pygame.Rect(x+px(24), y+px(25), px(5), px(54)), border_radius=px(3))
        text("РЕЖИМ РАЗРАБОТЧИКА", 42, 24, 29, bold=True)
        text("Меняйте параметры текущей игры  •  F10 или Esc — закрыть", 43, 62, 18, self.MUTED)

        ghost = game.ghost_manager.ghosts[0] if game.ghost_manager.ghosts else None
        names = self.ghost_names(game)
        ghost_index = names.index(ghost.ghost_kind) if ghost and ghost.ghost_kind in names else 0
        rows = (
            ("speed_card", "СКОРОСТЬ ИГРОКА", "От 0,5× до 4× · шаг 0,25×",
             f"{self.speed_multiplier:g}×", "speed_slider",
             self.SPEEDS.index(self.speed_multiplier)/(len(self.SPEEDS)-1), len(self.SPEEDS)),
            ("hp_card", "ЗДОРОВЬЕ", "Очки здоровья персонажа",
             f"{game.player_hp} / 5", "hp_slider", (game.player_hp-1)/4, 5),
            ("ghost_card", "ТИП ПРИЗРАКА", f"Профиль {ghost_index+1} из {len(names)}",
             ghost.display_name if ghost else "Нет призрака", "ghost_slider",
             ghost_index/max(1, len(names)-1), len(names)),
        )
        for card_key, label, description, value, slider_key, fraction, stops in rows:
            card = rects[card_key]
            pygame.draw.rect(screen, self.CARD, card, border_radius=px(12))
            pygame.draw.rect(screen, (47, 69, 72), card, max(1, px(1)), border_radius=px(12))
            self._text(screen, label, card.left+px(20), card.top+px(12),
                       max(12, px(18)), self.ACCENT, True)
            self._text(screen, description, card.left+px(20), card.top+px(41),
                       max(12, px(17)), self.MUTED)
            value_rect = pygame.Rect(card.right-px(295), card.top+px(12), px(275), px(30))
            self._fit_right(screen, value, value_rect, max(14, px(22)))
            self._slider(screen, rects[slider_key], fraction, scale, stops)

        levels = game.available_developer_levels()
        level_index = next(
            (index for index, row in enumerate(levels)
             if row["id"] == game.current_level_id), -1)
        level_card = rects["level_card"]
        pygame.draw.rect(screen, self.CARD, level_card, border_radius=px(12))
        pygame.draw.rect(screen, (47, 69, 72), level_card,
                         max(1, px(1)), border_radius=px(12))
        text("УРОВЕНЬ", 44, 444, 18, self.ACCENT, True)
        text(f"Доступно уровней: {len(levels)}", 44, 473, 17, self.MUTED)
        level_name = levels[level_index].get("name", "Уровень") if level_index >= 0 else "Нет уровня"
        self._fit_right(screen, level_name,
                        pygame.Rect(x+px(442), y+px(453), px(136), px(38)),
                        max(14, px(19)))
        for action, symbol, enabled in (
            ("level_prev", "‹", level_index > 0),
            ("level_next", "›", level_index + 1 < len(levels)),
        ):
            button = rects[action]
            pygame.draw.rect(screen, (46, 99, 79) if enabled else (48, 65, 69),
                             button, border_radius=px(9))
            image = self._font(max(18, px(32)), True).render(
                symbol, True, self.TEXT if enabled else self.MUTED)
            screen.blit(image, image.get_rect(center=button.center))

        free_card = rects["free_card"]
        pygame.draw.rect(screen, self.CARD, free_card, border_radius=px(12))
        pygame.draw.rect(screen, (47, 69, 72), free_card, max(1, px(1)), border_radius=px(12))
        pygame.draw.line(screen, (55, 78, 80),
                         (free_card.left+px(20), free_card.top+px(67)),
                         (free_card.right-px(20), free_card.top+px(67)), max(1, px(1)))
        for action, label, description, top, value in (
            ("free_shop", "БЕСПЛАТНЫЙ МАГАЗИН", "Покупки без списания денег", 544, self.free_shop),
            ("immortal", "БЕССМЕРТИЕ", "Призрак не отнимает HP", 612, self.immortal),
        ):
            text(label, 44, top, 18, self.ACCENT, True)
            text(description, 44, top+27, 17, self.MUTED)
            toggle = rects[action]
            pygame.draw.rect(screen, (53, 141, 110) if value else (64, 82, 87),
                             toggle, border_radius=toggle.height//2)
            pygame.draw.circle(screen, self.TEXT,
                               (toggle.right-toggle.height//2 if value
                                else toggle.left+toggle.height//2, toggle.centery),
                               max(4, toggle.height//2-px(5)))
            text("ВКЛ" if value else "ВЫКЛ", 466, top+11, 17,
                 self.ACCENT if value else self.MUTED, True)

        text("Уровни с файлами доступны для выбора", 26, 685, 16, self.MUTED)
        close = rects["close"]
        pygame.draw.rect(screen, (49, 90, 79), close, border_radius=px(8))
        pygame.draw.rect(screen, (85, 154, 128), close, max(1, px(1)), border_radius=px(8))
        image = self._font(max(12, px(18)), True).render("Закрыть", True, self.TEXT)
        screen.blit(image, image.get_rect(center=close.center))
