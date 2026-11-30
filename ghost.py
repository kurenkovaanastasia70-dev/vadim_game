"""
Модуль для работы с приведениями в игре.
FSM система движения основана на определении комнат по стенам.
Включает A* алгоритм для поиска кратчайшего пути.
"""
import pygame
import random
import math
import os
import csv
from urllib.request import urlopen
from configparser import ConfigParser
from enum import Enum
from constants import TILE_SIZE, SCREEN_WIDTH, SCREEN_HEIGHT, MAP_SCALE, FPS
from project_paths import SPRITE_PARTS_DIR
import heapq

GHOST_SIZE = int(TILE_SIZE * MAP_SCALE)
GHOST_SPEED_SCALE = MAP_SCALE
GHOST_HITBOX_RATIO = 0.55
ITEM_THROW_MIN_TICKS = 12 * 60
ITEM_THROW_MAX_TICKS = 28 * 60
EMF_EMISSION_TICKS = 20 * FPS
EMF_LEVEL5_CHANCE = 1 / 3


def resolve_emf_level(base_level, has_emf_evidence, roll=None):
    """Upgrade an interaction/throw emission to evidence-level EMF 5."""
    base_level = max(1, min(4, int(base_level)))
    if not has_emf_evidence or base_level not in (2, 3):
        return base_level
    chance_roll = random.random() if roll is None else float(roll)
    return 5 if chance_roll < EMF_LEVEL5_CHANCE else base_level


def _to_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on", "да"}


def _to_float(value, default=0.0):
    if value is None:
        return default
    try:
        return float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return default


class GhostAbilitiesConfig:
    """Читает ghost_abilities.ini: профили ghost_* (скорости, флаги движения, улики/ЭМП и т.д.)."""

    BOOL_KEYS = (
        "can_fly",
        "can_walk",
        "can_phase_walls",
        "can_teleport",
        "amp",
        "ultraviolet",
        "ghostorb",
        "radio",
        "freezing_temperature",
    )
    FLOAT_KEYS = ("speed", "patrol_speed", "chase_speed", "search_speed", "activity_gain")
    _sheet_cache = {}

    DEFAULTS = {
        "display_name": "",
        "can_fly": False,
        "can_walk": True,
        "can_phase_walls": False,
        "can_teleport": False,
        "speed": 3.0,
        "patrol_speed": 2.0,
        "chase_speed": 2.0,
        "search_speed": 2.0,
        "amp": False,
        "ultraviolet": False,
        "ghostorb": False,
        "radio": False,
        "freezing_temperature": False,
        "activity_gain": 1.0
    }

    def __init__(self, ini_path=None):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.ini_path = ini_path or os.path.join(base_dir, "ghost_abilities.ini")
        self.csv_url = os.environ.get("GOOGLE_SHEETS_GHOSTS_CSV_URL", "").strip() or (
            "https://docs.google.com/spreadsheets/d/1h6GmS5lo8OAdio3G6YBksXhG-gwmHDOitfSzZsxWdBA/gviz/tq?tqx=out:csv&gid=0"
        )
        self.parser = ConfigParser()
        self.profiles = {"default": self.DEFAULTS.copy()}
        if not self._load_sheet():
            self._load()

    def _load_sheet(self):
        """Load a published Google Sheets CSV (columns: profile + profile fields)."""
        if not self.csv_url:
            return False
        try:
            if self.csv_url not in self._sheet_cache:
                with urlopen(self.csv_url, timeout=5) as response:
                    self._sheet_cache[self.csv_url] = response.read().decode("utf-8-sig")
            text = self._sheet_cache[self.csv_url]
            rows = csv.DictReader(text.splitlines())
            profiles = {"default": self.DEFAULTS.copy()}
            for row in rows:
                name = (row.get("profile") or row.get("id") or "").strip()
                if name.startswith("ghost_"):
                    name = name[6:]
                if not name:
                    continue
                parsed = self.DEFAULTS.copy()
                for key in self.BOOL_KEYS:
                    if row.get(key, "").strip():
                        parsed[key] = _to_bool(row[key], self.DEFAULTS[key])
                for key in self.FLOAT_KEYS:
                    if row.get(key, "").strip():
                        parsed[key] = _to_float(row[key], self.DEFAULTS[key])
                parsed["display_name"] = (row.get("display_name") or "").strip()
                profiles[name] = parsed
            if len(profiles) <= 1:
                return False
            self.profiles = profiles
            print(f"[GhostConfig] Загружены профили призраков из Google Sheets: {len(profiles) - 1}")
            return True
        except Exception as exc:
            self._sheet_cache[self.csv_url] = ""
            print(f"[GhostConfig] Google Sheets недоступна ({exc}); использую локальный INI")
            return False

    def _parse_section(self, section):
        profile = self.DEFAULTS.copy()
        for key in self.BOOL_KEYS:
            if self.parser.has_option(section, key):
                profile[key] = _to_bool(self.parser.get(section, key), self.DEFAULTS[key])
        for key in self.FLOAT_KEYS:
            if self.parser.has_option(section, key):
                profile[key] = _to_float(self.parser.get(section, key), self.DEFAULTS[key])
        if self.parser.has_option(section, "display_name"):
            profile["display_name"] = self.parser.get(section, "display_name", fallback="").strip()
        return profile

    def _load(self):
        if not os.path.isfile(self.ini_path):
            print(f"[GhostConfig] INI не найден: {self.ini_path}. Используются значения по умолчанию.")
            return
        self.parser.read(self.ini_path, encoding="utf-8")
        for section in self.parser.sections():
            if not section.startswith("ghost_"):
                continue
            profile_name = section.replace("ghost_", "", 1).strip()
            if not profile_name:
                continue
            self.profiles[profile_name] = self._parse_section(section)

    def get_profile(self, profile_name):
        base = self.profiles.get("default", self.DEFAULTS.copy()).copy()
        specific = self.profiles.get(profile_name, {})
        base.update(specific)
        return base

    def random_profile_name(self, exclude=None):
        """Случайный профиль из INI; секция ghost_default только база для merge и не выбирается."""
        names = [k for k in self.profiles.keys() if k in JOURNAL_LIST_PROFILE_IDS]
        if not names:
            names = [k for k in self.profiles.keys() if k != "default"]
        alternatives = [name for name in names if name != exclude]
        if alternatives:
            names = alternatives
        return random.choice(names) if names else "default"


# Улики и наблюдаемые признаки, которые уже есть в ghost_abilities.ini. ghostorb в данных профиля есть, но
# отдельного объекта «шар» в сцене нет — в журнал не выводим, чтобы не вводить в заблуждение.
EVIDENCE_PROFILE_KEYS = ("amp", "ultraviolet", "radio", "freezing_temperature", "can_walk", "can_fly")


def filter_profiles_by_evidence(abilities_config, marked):
    """
    Фильтрует типы призраков по состоянию улик.
    marked: dict ключ -> bool|str.
      - True / "confirmed"  -> улика должна быть True в профиле.
      - False / "unknown"   -> улика не влияет.
      - "excluded"          -> улика должна быть False в профиле.
    """
    out = []
    for name in abilities_config.profiles:
        if name == "default":
            continue
        prof = abilities_config.get_profile(name)
        ok = True
        for k in EVIDENCE_PROFILE_KEYS:
            state = marked.get(k, "unknown")
            if state is True:
                state = "confirmed"
            elif state is False:
                state = "unknown"

            if state == "confirmed" and not prof.get(k):
                ok = False
                break
            if state == "excluded" and prof.get(k):
                ok = False
                break
        if ok:
            out.append(name)
    return sorted(out)


# В ghost_abilities.ini полно описаны ghost_1…ghost_7; ghost_8… — заготовки «Тип N», не показывать в журнале.
JOURNAL_LIST_PROFILE_IDS = frozenset({"1", "2", "3", "4", "5", "6", "7"})


def filter_journal_suspects(abilities_config, marked):
    """Как filter_profiles_by_evidence, но только для типов из INI с полноценной таблицей (1–7)."""
    return [n for n in filter_profiles_by_evidence(abilities_config, marked) if n in JOURNAL_LIST_PROFILE_IDS]


class Node:
    """Узел для A* алгоритма"""
    def __init__(self, x, y, g_cost=0, h_cost=0, parent=None):
        self.x = x
        self.y = y
        self.g_cost = g_cost  # Стоимость от старта
        self.h_cost = h_cost  # Эвристическая стоимость до цели
        self.f_cost = g_cost + h_cost  # Общая стоимость
        self.parent = parent
    
    def __lt__(self, other):
        return self.f_cost < other.f_cost
    
    def __eq__(self, other):
        return self.x == other.x and self.y == other.y

class AStar:
    """A* алгоритм для поиска пути"""
    def __init__(self, grid_size=16):
        self.grid_size = grid_size
    
    def heuristic(self, node, goal):
        """Манхэттенское расстояние как эвристика"""
        return abs(node.x - goal.x) + abs(node.y - goal.y)
    
    def get_neighbors(self, node, walls, level_hitboxes, screen_width, screen_height):
        """Получает соседние узлы"""
        neighbors = []
        directions = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1)]
        
        for dx, dy in directions:
            new_x = node.x + dx * self.grid_size
            new_y = node.y + dy * self.grid_size
            
            # Проверяем границы экрана
            if (new_x < 0 or new_x >= screen_width or 
                new_y < 0 or new_y >= screen_height):
                continue
            
            # Проверяем коллизии со стенами И хитбоксами
            # Используем размер приведения для проверки коллизий
            test_rect = pygame.Rect(new_x - GHOST_SIZE // 2, new_y - GHOST_SIZE // 2,
                                  GHOST_SIZE, GHOST_SIZE)
            collision = False
            
            # Проверяем стены
            for wall_rect, _ in walls:
                if test_rect.colliderect(wall_rect):
                    collision = True
                    break
            
            # Проверяем хитбоксы
            if not collision:
                for hitbox_rect in level_hitboxes:
                    if test_rect.colliderect(hitbox_rect):
                        collision = True
                        break
            
            if not collision:
                # Диагональное движение стоит больше
                cost = 14 if abs(dx) + abs(dy) == 2 else 10
                neighbors.append(Node(new_x, new_y, cost, 0))
        
        return neighbors
    
    def find_path(self, start_pos, goal_pos, walls, level_hitboxes=None, screen_width=SCREEN_WIDTH, screen_height=SCREEN_HEIGHT):
        """Находит путь от start_pos до goal_pos"""
        if level_hitboxes is None:
            level_hitboxes = []
            
        # Привязываем к сетке
        start_x = (start_pos[0] // self.grid_size) * self.grid_size
        start_y = (start_pos[1] // self.grid_size) * self.grid_size
        goal_x = (goal_pos[0] // self.grid_size) * self.grid_size
        goal_y = (goal_pos[1] // self.grid_size) * self.grid_size
        
        start_node = Node(start_x, start_y)
        goal_node = Node(goal_x, goal_y)
        
        open_list = []
        closed_set = set()
        
        heapq.heappush(open_list, start_node)
        
        max_iterations = 1000  # Ограничение для производительности
        iterations = 0
        
        while open_list and iterations < max_iterations:
            iterations += 1
            current = heapq.heappop(open_list)
            
            if current == goal_node:
                # Восстанавливаем путь
                path = []
                while current:
                    path.append((current.x, current.y))
                    current = current.parent
                return path[::-1]  # Возвращаем в правильном порядке
            
            closed_set.add((current.x, current.y))
            
            for neighbor in self.get_neighbors(current, walls, level_hitboxes, screen_width, screen_height):
                if (neighbor.x, neighbor.y) in closed_set:
                    continue
                
                neighbor.g_cost = current.g_cost + neighbor.g_cost
                neighbor.h_cost = self.heuristic(neighbor, goal_node)
                neighbor.f_cost = neighbor.g_cost + neighbor.h_cost
                neighbor.parent = current
                
                # Проверяем, есть ли уже лучший путь к этому узлу
                better_path_exists = False
                for open_node in open_list:
                    if (open_node.x == neighbor.x and open_node.y == neighbor.y and 
                        open_node.g_cost <= neighbor.g_cost):
                        better_path_exists = True
                        break
                
                if not better_path_exists:
                    heapq.heappush(open_list, neighbor)
        
        return []  # Путь не найден

class GhostState(Enum):
    """Состояния приведения"""
    IDLE = "idle"           # Бездействие
    PATROL = "patrol"       # Патрулирование
    WANDER = "wander"       # Блуждание между комнатами
    SEARCH = "search"       # Поиск игрока
    CHASE = "chase"         # Преследование игрока
    RETURN = "return"       # Возврат домой
    INVISIBLE = "invisible" # Невидимость (исчезновение)

class Room:
    """Простое представление области/комнаты"""
    def __init__(self, x, y, width, height, room_id):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.room_id = room_id
        self.rect = pygame.Rect(x, y, width, height)
    
    def contains_point(self, x, y):
        """Проверяет, находится ли точка в области"""
        return self.rect.collidepoint(x, y)
    
    def get_random_point(self, margin=None):
        """Возвращает случайную точку внутри области"""
        m = int(30 * MAP_SCALE) if margin is None else margin
        return (
            random.randint(self.x + m, self.x + self.width - m),
            random.randint(self.y + m, self.y + self.height - m)
        )
    
    def get_center(self):
        """Возвращает центр области"""
        return (self.x + self.width // 2, self.y + self.height // 2)

class Ghost:
    def __init__(self, x, y, ghost_sprite, rooms, home_room_id=0, abilities=None, ghost_kind="default"):
        self.x = x
        self.y = y
        self.rect = pygame.Rect(x, y, GHOST_SIZE, GHOST_SIZE)
        self.sprite = ghost_sprite
        self.rooms = rooms
        self.home_room_id = home_room_id
        self.ghost_kind = ghost_kind
        # Пример: значения из INI записываем на экземпляр (урок «чтение конфига»).
        # Поведение призрака от них пока не зависит — следующий этап.
        abilities = abilities or {}
        self.can_fly = abilities.get("can_fly", False)
        self.can_walk = abilities.get("can_walk", True)
        self.can_phase_walls = abilities.get("can_phase_walls", False)
        self.can_teleport = abilities.get("can_teleport", False)
        self.display_name = (abilities.get("display_name") or "").strip() or ghost_kind
        self.amp = abilities.get("amp", False)
        self.ultraviolet = abilities.get("ultraviolet", False)
        self.ghostorb = abilities.get("ghostorb", False)
        self.radio = abilities.get("radio", False)
        self.freezing_temperature = abilities.get("freezing_temperature", False)
        self.activity_gain = _to_float(abilities.get("activity_gain"), 1.0)
        self.aggression = 10  # 0..100, обновляется в update()
        
        # FSM состояние - НАЧИНАЕМ НЕВИДИМЫМ
        self.state = GhostState.INVISIBLE
        self.state_timer = 0
        
        # Параметры движения (из ghost_abilities.ini / профиля)
        self.base_speed = _to_float(abilities.get("speed"), 3.0) * GHOST_SPEED_SCALE
        self.base_patrol_speed = _to_float(abilities.get("patrol_speed"), 2.0) * GHOST_SPEED_SCALE
        self.base_chase_speed = _to_float(abilities.get("chase_speed"), 2.0) * GHOST_SPEED_SCALE
        self.base_search_speed = _to_float(abilities.get("search_speed"), 2.0) * GHOST_SPEED_SCALE
        self.set_difficulty_speed_multiplier(1.0)
        # A* алгоритм
        self.astar = AStar(grid_size=32)  # Увеличено с 16 до 32 для ускорения
        self.current_path = []
        self.path_index = 0
        self.last_footprint_pos = self.rect.center
        
        # Целевая точка
        self.target_x = None
        self.target_y = None
        
        # Улучшенное патрулирование
        self.patrol_points = []
        self.current_patrol_index = 0
        self.patrol_rooms = []  # Комнаты для патрулирования
        self.patrol_change_timer = 0
        self._generate_smart_patrol_points()
        
        # Таймеры (сокращенные для быстрого тестирования)
        self.idle_duration = random.randint(30, 90)  # 0.5-1.5 секунды
        self.patrol_duration = random.randint(180, 360)  # 3-6 секунд
        self.room_change_duration = random.randint(300, 600)  # 5-10 секунд
        
        # Таймеры для исчезновения/появления (в кадрах, 60 FPS)
        self.invisibility_timer = 0  # Таймер до следующего исчезновения
        self.invisibility_duration = 0  # Длительность текущего исчезновения
        
        # НАЧАЛЬНОЕ ПОЯВЛЕНИЕ: 30-90 секунд после старта уровня
        self.initial_appear_time = random.randint(30 * 60, 90 * 60)  # 30-90 секунд
        self.is_first_appearance = True  # Флаг первого появления
        
        # После первого появления: 30-60 секунд до исчезновения
        self.time_until_invisible = random.randint(2 * 60, 5 * 60)
        self.invisible_duration_range = (2 * 60, 5 * 60)  # 15-30 секунд невидимости
        self.item_throw_timer = random.randint(ITEM_THROW_MIN_TICKS, ITEM_THROW_MAX_TICKS)
        
        # Пауза после появления (приведение стоит на месте ~1 секунду)
        self.appear_freeze_timer = 0
        self.appear_freeze_duration = 60  # 1 секунда при 60 FPS
        self.is_frozen_after_appear = False
        
        # Прозрачность для эффекта призрачности
        self.alpha = random.randint(150, 200)
        self.base_alpha = self.alpha  # Сохраняем базовую прозрачность
        # Начинаем полностью невидимым
        if self.sprite:
            self.sprite.set_alpha(0)
        
        # Анимация спавна
        self.spawn_animation = None
        self.spawn_animation_frame = 0
        self.spawn_animation_timer = 0
        self.spawn_animation_speed = 300  # мс между кадрами (25 кадров × 300мс = 7.5 сек)
        self.is_playing_spawn = False
        self._load_spawn_animation()

    def set_difficulty_speed_multiplier(self, multiplier):
        self.speed = self.base_speed * multiplier
        self.patrol_speed = self.base_patrol_speed * multiplier
        self.chase_speed = self.base_chase_speed * multiplier
        self.search_speed = self.base_search_speed * multiplier

    def apply_debug_profile(self, ghost_kind, abilities, multiplier=1.0):
        """Change the live ghost's type without moving it or resetting its FSM."""
        self.ghost_kind = ghost_kind
        self.display_name = (abilities.get("display_name") or "").strip() or ghost_kind
        for key in ("can_fly", "can_walk", "can_phase_walls", "can_teleport",
                    "amp", "ultraviolet", "ghostorb", "radio", "freezing_temperature"):
            setattr(self, key, bool(abilities.get(key, False)))
        self.activity_gain = _to_float(abilities.get("activity_gain"), 1.0)
        self.base_speed = _to_float(abilities.get("speed"), 3.0) * GHOST_SPEED_SCALE
        self.base_patrol_speed = _to_float(abilities.get("patrol_speed"), 2.0) * GHOST_SPEED_SCALE
        self.base_chase_speed = _to_float(abilities.get("chase_speed"), 2.0) * GHOST_SPEED_SCALE
        self.base_search_speed = _to_float(abilities.get("search_speed"), 2.0) * GHOST_SPEED_SCALE
        self.set_difficulty_speed_multiplier(multiplier)
    
    def _load_spawn_animation(self):
        """Загрузка анимации спавна из GIF"""
        from PIL import Image
        
        self.spawn_animation = []
        gif_path = SPRITE_PARTS_DIR / "spawn.gif"
        # Извлекаем все кадры GIF внутри контекстного менеджера, чтобы не
        # оставлять файловый дескриптор открытым после создания спрайтов.
        with Image.open(gif_path) as gif:
            try:
                while True:
                    # Конвертируем кадр в RGBA и масштабируем до размера призрака
                    frame = gif.convert("RGBA").resize((GHOST_SIZE, GHOST_SIZE), Image.Resampling.LANCZOS)

                    # Конвертируем PIL Image в Pygame Surface
                    pygame_surface = pygame.image.fromstring(frame.tobytes(), frame.size, frame.mode)
                    self.spawn_animation.append(pygame_surface)

                    # Переходим к следующему кадру
                    gif.seek(gif.tell() + 1)
            except EOFError:
                pass  # Достигли конца GIF
    
    def _generate_smart_patrol_points(self):
        """Генерирует умные точки патрулирования в разных комнатах"""
        if not self.rooms:
            return
        
        # Определяем комнаты для патрулирования
        self.patrol_rooms = []
        
        # Всегда включаем домашнюю комнату
        if self.home_room_id < len(self.rooms):
            self.patrol_rooms.append(self.home_room_id)
        
        # Добавляем другие комнаты для разнообразия
        available_rooms = list(range(len(self.rooms)))
        if self.home_room_id in available_rooms:
            available_rooms.remove(self.home_room_id)
        
        random.shuffle(available_rooms)
        self.patrol_rooms.extend(available_rooms)
        
        # Генерируем точки для каждой комнаты
        self.patrol_points = []
        for room_id in self.patrol_rooms:
            if room_id < len(self.rooms):
                room = self.rooms[room_id]
                # 2-4 точки на комнату
                num_points = random.randint(2, 4)
                for _ in range(num_points):
                    point = room.get_random_point()
                    self.patrol_points.append(point)
        
    
    
    def get_current_room_id(self):
        """Определяет, в какой области находится приведение"""
        ghost_center = self.rect.center
        for i, room in enumerate(self.rooms):
            if room.contains_point(ghost_center[0], ghost_center[1]):
                return i
        return -1  # Не в области
    
    def get_player_room_id(self, player_rect):
        """Определяет, в какой области находится игрок"""
        player_center = player_rect.center
        for i, room in enumerate(self.rooms):
            if room.contains_point(player_center[0], player_center[1]):
                return i
        return -1  # Не в области
    
    def is_same_room_as_player(self, player_rect):
        """Проверяет, находятся ли приведение и игрок в одной области"""
        ghost_room = self.get_current_room_id()
        player_room = self.get_player_room_id(player_rect)
        return ghost_room != -1 and ghost_room == player_room
    
    def get_distance_to_player(self, player_rect):
        """Возвращает расстояние до игрока"""
        ghost_center = self.rect.center
        player_center = player_rect.center
        return math.sqrt((ghost_center[0] - player_center[0]) ** 2 + 
                        (ghost_center[1] - player_center[1]) ** 2)
    
    def get_damage_rect(self):
        size = max(12, int(min(self.rect.width, self.rect.height) * GHOST_HITBOX_RATIO))
        damage_rect = pygame.Rect(0, 0, size, size)
        damage_rect.center = self.rect.center
        return damage_rect
    
    
    def set_target_with_pathfinding(
        self,
        target_x,
        target_y,
        walls,
        level_hitboxes,
        world_width=SCREEN_WIDTH,
        world_height=SCREEN_HEIGHT,
    ):
        """Устанавливает цель с использованием A* для поиска пути"""
        start_pos = (self.rect.centerx, self.rect.centery)
        goal_pos = (target_x, target_y)
        
        path = self.astar.find_path(
            start_pos,
            goal_pos,
            walls,
            level_hitboxes,
            screen_width=world_width,
            screen_height=world_height,
        )
        
        if path and len(path) > 1:
            self.current_path = path
            self.path_index = 1  # Начинаем с первой точки (0 - это текущая позиция)
            self.target_x, self.target_y = self.current_path[self.path_index]
            return True
        else:
            # Если путь не найден, двигаемся напрямую
            self.current_path = []
            self.path_index = 0
            self.target_x = target_x
            self.target_y = target_y
            return False
    
    def move_along_path(self, speed=None, walls=None, level_hitboxes=None, projector_zones=None):
        """Движение по найденному пути. projector_zones — призрак не заходит в эти круги."""
        if walls is None:
            walls = []
        if level_hitboxes is None:
            level_hitboxes = []
        pz = projector_zones or []
        if not self.current_path or self.path_index >= len(self.current_path):
            return self.move_towards_target(speed, walls, level_hitboxes, pz)
        
        if speed is None:
            speed = self.speed
        
        # Двигаемся к текущей точке пути
        current_target = self.current_path[self.path_index]
        dx = current_target[0] - self.rect.centerx
        dy = current_target[1] - self.rect.centery
        distance = math.sqrt(dx * dx + dy * dy)
        
        if distance < speed:
            # Достигли текущей точки — проверяем, не внутри стены ли она
            old_x, old_y = self.rect.centerx, self.rect.centery
            self.rect.centerx = current_target[0]
            self.rect.centery = current_target[1]
            if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
                self.rect.centerx, self.rect.centery = old_x, old_y
                self.current_path = []
                self.path_index = 0
                self.target_x = self.target_y = None
                return False
            self.x, self.y = self.rect.x, self.rect.y
            self.path_index += 1
            if self.path_index >= len(self.current_path):
                self.current_path = []
                self.path_index = 0
                return True
            self.target_x, self.target_y = self.current_path[self.path_index]
            return False
        
        # Двигаемся по осям отдельно — меньше шанс пройти сквозь стену
        dx = (dx / distance) * speed
        dy = (dy / distance) * speed
        
        old_x, old_y = self.rect.centerx, self.rect.centery
        self.rect.centerx += dx
        if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
            self.rect.centerx = old_x
        self.rect.centery += dy
        if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
            self.rect.centery = old_y
        self.x, self.y = self.rect.x, self.rect.y
        return False
    
    def _in_projector_zone(self, zones):
        """Точка rect.center внутри любого круга (cx, cy, radius)?"""
        for cx, cy, r in zones:
            dx = self.rect.centerx - cx
            dy = self.rect.centery - cy
            if dx*dx + dy*dy <= r*r:
                return True
        return False
    
    def _intersects_any_wall(self, walls):
        for wall_rect, _ in walls:
            if self.rect.colliderect(wall_rect):
                return True
        return False
    
    def _intersects_any_hitbox(self, hitboxes):
        for h in hitboxes:
            if self.rect.colliderect(h):
                return True
        return False

    def move_towards_target(self, speed=None, walls=None, level_hitboxes=None, projector_zones=None):
        """Движение к целевой точке (простое, без A*)"""
        if walls is None:
            walls = []
        if level_hitboxes is None:
            level_hitboxes = []
        pz = projector_zones or []
        if self.target_x is None or self.target_y is None:
            return False
        
        if speed is None:
            speed = self.speed
        
        # Вычисляем направление
        dx = self.target_x - self.rect.centerx
        dy = self.target_y - self.rect.centery
        distance = math.sqrt(dx * dx + dy * dy)
        
        if distance < speed:
            old_x, old_y = self.rect.centerx, self.rect.centery
            self.rect.centerx = self.target_x
            self.rect.centery = self.target_y
            if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
                self.rect.centerx, self.rect.centery = old_x, old_y
            self.x, self.y = self.rect.x, self.rect.y
            return True
        
        dx = (dx / distance) * speed
        dy = (dy / distance) * speed
        old_x, old_y = self.rect.centerx, self.rect.centery
        self.rect.centerx += dx
        if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
            self.rect.centerx = old_x
        self.rect.centery += dy
        if self._intersects_any_wall(walls) or self._intersects_any_hitbox(level_hitboxes) or self._in_projector_zone(pz):
            self.rect.centery = old_y
        self.x = self.rect.x
        self.y = self.rect.y
        return False
    
    def update_state(self, player_rect, walls, debug_mode=False):
        """Обновляет состояние FSM с подробным логированием"""
        previous_state = self.state
        self.state_timer += 1
        current_room = self.get_current_room_id()
        distance_to_player = self.get_distance_to_player(player_rect)
        same_room_as_player = self.is_same_room_as_player(player_rect)
        
        # Обработка анимации спавна
        if self.is_playing_spawn:
            current_time = pygame.time.get_ticks()
            if current_time - self.spawn_animation_timer >= self.spawn_animation_speed:
                self.spawn_animation_timer = current_time
                self.spawn_animation_frame += 1
                if self.spawn_animation_frame >= len(self.spawn_animation):
                    self.is_playing_spawn = False
                    self.spawn_animation_frame = 0
                    if self.sprite:
                        self.sprite.set_alpha(self.base_alpha)
            return
        
        # Обработка паузы после появления (приведение стоит на месте)
        if self.is_frozen_after_appear:
            self.appear_freeze_timer += 1
            if self.appear_freeze_timer >= self.appear_freeze_duration:
                self.is_frozen_after_appear = False
                self.appear_freeze_timer = 0
            return
        
        # Обработка механизма исчезновения/появления
        if self.state != GhostState.INVISIBLE:
            self.invisibility_timer += 1
            if self.invisibility_timer >= self.time_until_invisible:
                # Время исчезнуть
                self.state = GhostState.INVISIBLE
                self.state_timer = 0
                self.invisibility_duration = random.randint(*self.invisible_duration_range)
                if debug_mode:
                    print(f"[FSM] {previous_state.value} -> INVISIBLE: Приведение исчезает на {self.invisibility_duration // 60} секунд")
                # Делаем полностью невидимым
                if self.sprite:
                    self.sprite.set_alpha(0)
        else:
            # Мы в состоянии невидимости
            # Определяем время до появления
            if self.is_first_appearance:
                # Первое появление: ждём 30-90 секунд
                appear_time = self.initial_appear_time
            else:
                # Последующие появления: ждём invisibility_duration
                appear_time = self.invisibility_duration
            
            if self.state_timer >= appear_time:
                # Появляемся!
                self.state = GhostState.IDLE  # Начинаем с IDLE, чтобы стоять на месте
                self.state_timer = 0
                self.invisibility_timer = 0
                self.time_until_invisible = random.randint(30 * 60, 60 * 60)
                
                # Включаем паузу после появления (~1 секунда)
                self.is_frozen_after_appear = True
                self.appear_freeze_timer = 0
                
                # Если это было первое появление, отмечаем
                if self.is_first_appearance:
                    self.is_first_appearance = False
                    self.invisibility_duration = random.randint(*self.invisible_duration_range)
                    
                    # ЗАПУСКАЕМ АНИМАЦИЮ СПАВНА при первом появлении
                    if self.spawn_animation:
                        self.is_playing_spawn = True
                        self.spawn_animation_frame = 0
                        self.spawn_animation_timer = pygame.time.get_ticks()
                else:
                    if debug_mode:
                        print(f"[FSM] INVISIBLE -> IDLE: Приведение вернулось, стоит на месте 1 сек, следующее исчезновение через {self.time_until_invisible // 60} секунд")
                
                if not self.is_playing_spawn and self.sprite:
                    self.sprite.set_alpha(self.base_alpha)
                return
        
        # Отладочная информация каждые 180 кадров (3 секунды)
        if debug_mode and self.state_timer % 180 == 0:
            player_room = self.get_player_room_id(player_rect)
            print(f"[FSM Debug] State={self.state.value}, GhostRoom={current_room}, HomeRoom={self.home_room_id}, PlayerRoom={player_room}, SameRoom={same_room_as_player}, Distance={distance_to_player:.1f}px, Timer={self.state_timer}")
        
        # Упрощенная машина состояний
        
        if self.state == GhostState.IDLE:
            if self.state_timer >= self.idle_duration:
                if same_room_as_player:
                    self.state = GhostState.CHASE
                    self.state_timer = 0
                    if debug_mode:
                        print(f"[FSM] IDLE -> CHASE: Игрок в той же комнате ({current_room}), начинаем погоню")
                else:
                    self.state = GhostState.PATROL
                    self.state_timer = 0
                    if debug_mode:
                        print(f"[FSM] IDLE -> PATROL: Игрок в другой комнате (Ghost={current_room}, Player={self.get_player_room_id(player_rect)}), начинаем патруль")
        
        elif self.state == GhostState.PATROL:
            if same_room_as_player:
                self.state = GhostState.CHASE
                self.state_timer = 0
                if debug_mode:
                    print(f"[FSM] PATROL -> CHASE: Обнаружен игрок в той же комнате ({current_room}), расстояние {distance_to_player:.1f}px")
            elif self.state_timer >= self.patrol_duration:
                # Иногда переходим в другую комнату
                if random.random() < 0.3:  # 30% шанс сменить комнату
                    self.state = GhostState.WANDER
                    self.state_timer = 0
                    if debug_mode:
                        print(f"[FSM] PATROL -> WANDER: Патруль завершен, переходим в другую комнату (текущая={current_room})")
                else:
                    self.state = GhostState.IDLE
                    self.state_timer = 0
                    if debug_mode:
                        print(f"[FSM] PATROL -> IDLE: Патруль завершен, отдыхаем")
        
        elif self.state == GhostState.WANDER:
            if same_room_as_player:
                self.state = GhostState.CHASE
                self.state_timer = 0
                if debug_mode:
                    print(f"[FSM] WANDER -> CHASE: Во время блуждания обнаружен игрок в комнате {current_room}")
            elif self.state_timer >= 300:  # 5 секунд блуждания
                # Остаемся в текущей комнате и начинаем патрулировать
                self.state = GhostState.PATROL
                self.state_timer = 0
                # Иногда обновляем домашнюю комнату на текущую
                new_home = self.get_current_room_id()
                if new_home != -1 and random.random() < 0.6:  # 60% шанс остаться
                    old_home = self.home_room_id
                    self.home_room_id = new_home
                    self._generate_smart_patrol_points()
                    if debug_mode:
                        print(f"[FSM] WANDER -> PATROL: Блуждание завершено, остаемся в комнате {new_home} (было {old_home})")
                else:
                    if debug_mode:
                        print(f"[FSM] WANDER -> PATROL: Блуждание завершено, возвращаемся к патрулю в комнате {self.home_room_id}")
        
        elif self.state == GhostState.CHASE:
            if not same_room_as_player:
                self.state = GhostState.SEARCH
                self.state_timer = 0
                if debug_mode:
                    player_room = self.get_player_room_id(player_rect)
                    print(f"[FSM] CHASE -> SEARCH: Игрок ушел в другую комнату (Ghost={current_room}, Player={player_room}), ищем")
            elif distance_to_player > 600:  # Увеличена дистанция для более длинной погони
                # Остаемся в текущей комнате и патрулируем
                self.state = GhostState.PATROL
                self.state_timer = 0
                # Обновляем домашнюю комнату на текущую
                new_home = self.get_current_room_id()
                if new_home != -1:
                    old_home = self.home_room_id
                    self.home_room_id = new_home
                    self._generate_smart_patrol_points()
                    if debug_mode:
                        print(f"[FSM] CHASE -> PATROL: Игрок слишком далеко ({distance_to_player:.1f}px > 600px), патрулируем в комнате {new_home} (было {old_home})")
                else:
                    if debug_mode:
                        print(f"[FSM] CHASE -> PATROL: Игрок слишком далеко ({distance_to_player:.1f}px > 600px), патрулируем")
        
        elif self.state == GhostState.SEARCH:
            if same_room_as_player:
                self.state = GhostState.CHASE
                self.state_timer = 0
                if debug_mode:
                    print(f"[FSM] SEARCH -> CHASE: Найден игрок в комнате {current_room}, возобновляем погоню")
            elif self.state_timer >= 180:  # 3 секунды поиска
                # Остаемся в текущей комнате и патрулируем
                self.state = GhostState.PATROL
                self.state_timer = 0
                # Обновляем домашнюю комнату на текущую
                new_home = self.get_current_room_id()
                if new_home != -1:
                    old_home = self.home_room_id
                    self.home_room_id = new_home
                    self._generate_smart_patrol_points()
                    if debug_mode:
                        print(f"[FSM] SEARCH -> PATROL: Поиск завершен (3 сек), патрулируем в комнате {new_home} (было {old_home})")
                else:
                    if debug_mode:
                        print(f"[FSM] SEARCH -> PATROL: Поиск завершен (3 сек), патрулируем")
        
        elif self.state == GhostState.RETURN:
            # Возвращаемся домой (редко используется)
            if current_room == self.home_room_id:
                self.state = GhostState.PATROL
                self.state_timer = 0
                if debug_mode:
                    print(f"[FSM] RETURN -> PATROL: Вернулись домой в комнату {self.home_room_id}")
            elif self.state_timer >= 300:  # 5 секунд на возврат
                # Если долго не можем вернуться, остаемся где есть
                self.state = GhostState.PATROL
                self.state_timer = 0
                new_home = self.get_current_room_id()
                if new_home != -1:
                    old_home = self.home_room_id
                    self.home_room_id = new_home
                    self._generate_smart_patrol_points()
                    if debug_mode:
                        print(f"[FSM] RETURN -> PATROL: Не смогли вернуться домой за 5 сек, остаемся в комнате {new_home} (было {old_home})")
    
    def update_movement(
        self,
        player_rect,
        walls,
        level_hitboxes,
        projector_zones=None,
        world_width=SCREEN_WIDTH,
        world_height=SCREEN_HEIGHT,
    ):
        """Обновляет движение в зависимости от состояния. projector_zones — призраки не заходят в эти круги."""
        pz = projector_zones or []
        if self.state == GhostState.INVISIBLE:
            return
        if self.is_frozen_after_appear or self.is_playing_spawn:
            return
        
        if self.state == GhostState.IDLE:
            # Стоим на месте
            pass
        
        elif self.state == GhostState.PATROL:
            # Умное патрулирование с A*
            self.patrol_change_timer += 1
            
            if self.patrol_points:
                if self.target_x is None or self.target_y is None:
                    target_point = self.patrol_points[self.current_patrol_index]
                    self.set_target_with_pathfinding(
                        target_point[0],
                        target_point[1],
                        walls,
                        level_hitboxes,
                        world_width,
                        world_height,
                    )
                
                if self.move_along_path(self.patrol_speed, walls, level_hitboxes, pz):
                    # Достигли точки, переходим к следующей
                    self.current_patrol_index = (self.current_patrol_index + 1) % len(self.patrol_points)
                    
                    # Периодически меняем маршрут патрулирования
                    if self.patrol_change_timer >= self.room_change_duration:
                        self.patrol_change_timer = 0
                        self._generate_smart_patrol_points()
                        self.current_patrol_index = 0  # Сбрасываем индекс
                    
                    if self.current_patrol_index < len(self.patrol_points):
                        next_point = self.patrol_points[self.current_patrol_index]
                        self.set_target_with_pathfinding(
                            next_point[0],
                            next_point[1],
                            walls,
                            level_hitboxes,
                            world_width,
                            world_height,
                        )
            else:
                self._generate_smart_patrol_points()
        
        elif self.state == GhostState.WANDER:
            # Блуждание между комнатами с A*
            if (self.target_x is None or self.target_y is None):
                # Выбираем случайную комнату для исследования
                available_rooms = list(range(len(self.rooms)))
                if len(available_rooms) > 1:
                    # Убираем текущую комнату из выбора иногда
                    current_room_id = self.get_current_room_id()
                    if current_room_id != -1 and random.random() < 0.7:  # 70% шанс пойти в другую комнату
                        available_rooms.remove(current_room_id)
                
                target_room_id = random.choice(available_rooms)
                target_room = self.rooms[target_room_id]
                wander_point = target_room.get_random_point()
                self.set_target_with_pathfinding(
                    wander_point[0],
                    wander_point[1],
                    walls,
                    level_hitboxes,
                    world_width,
                    world_height,
                )
            
            if self.move_along_path(self.speed * 0.8, walls, level_hitboxes, pz):
                # Достигли цели, выбираем новую
                self.target_x = None
                self.target_y = None
                self.current_path = []
        
        elif self.state == GhostState.SEARCH:
            # Движемся к игроку с A*
            player_pos = (player_rect.centerx, player_rect.centery)
            if (self.target_x != player_pos[0] or self.target_y != player_pos[1]):
                self.set_target_with_pathfinding(
                    player_pos[0],
                    player_pos[1],
                    walls,
                    level_hitboxes,
                    world_width,
                    world_height,
                )
            self.move_along_path(self.search_speed, walls, level_hitboxes, pz)
        
        elif self.state == GhostState.CHASE:
            # Быстро преследуем игрока с A*
            player_pos = (player_rect.centerx, player_rect.centery)
            # Обновляем путь чаще для более точного преследования
            if (self.target_x is None or self.target_y is None or 
                abs(self.target_x - player_pos[0]) > 50 or 
                abs(self.target_y - player_pos[1]) > 50):
                self.set_target_with_pathfinding(
                    player_pos[0],
                    player_pos[1],
                    walls,
                    level_hitboxes,
                    world_width,
                    world_height,
                )
            self.move_along_path(self.chase_speed, walls, level_hitboxes, pz)
        
        elif self.state == GhostState.RETURN:
            # Возвращаемся в домашнюю область с A*
            if self.home_room_id < len(self.rooms):
                home_room = self.rooms[self.home_room_id]
                home_center = home_room.get_center()
                if (self.target_x != home_center[0] or self.target_y != home_center[1]):
                    self.set_target_with_pathfinding(
                        home_center[0],
                        home_center[1],
                        walls,
                        level_hitboxes,
                        world_width,
                        world_height,
                    )
                self.move_along_path(self.speed * 1.2, walls, level_hitboxes, pz)

    
    
    def update(
        self,
        player_rect,
        walls,
        level_hitboxes,
        debug_mode=False,
        projector_zones=None,
        world_width=SCREEN_WIDTH,
        world_height=SCREEN_HEIGHT,
    ):
        """Обновляет приведение с FSM"""
        self.update_state(player_rect, walls, debug_mode)
        pz = projector_zones or []
        self.update_movement(
            player_rect,
            walls,
            level_hitboxes,
            pz,
            world_width=world_width,
            world_height=world_height,
        )
        
        # Проверяем коллизии со стенами и хитбоксами
        self._check_wall_collisions(walls)
        self._check_hitbox_collisions(level_hitboxes)
        self._update_aggression(player_rect)

    def _update_aggression(self, player_rect):
        """Обновляет условный уровень агрессии призрака (для радиоприемника)."""
        state_base = {
            GhostState.INVISIBLE: 5,
            GhostState.IDLE: 20,
            GhostState.PATROL: 35,
            GhostState.WANDER: 45,
            GhostState.SEARCH: 60,
            GhostState.CHASE: 85,
            GhostState.RETURN: 40,
        }
        base = state_base.get(self.state, 25)
        distance = self.get_distance_to_player(player_rect)
        proximity_bonus = max(0, int((350 - min(distance, 350)) / 6))
        noise = random.randint(-4, 4)
        self.aggression = max(0, min(100, base + proximity_bonus + noise))
    
    def _check_wall_collisions(self, walls):
        """Проверка коллизий со стенами. Цикл, пока не выйдем из всех стен."""
        for _ in range(5):
            collided = False
            for wall_rect, _ in walls:
                if self.rect.colliderect(wall_rect):
                    overlap_left = self.rect.right - wall_rect.left
                    overlap_right = wall_rect.right - self.rect.left
                    overlap_top = self.rect.bottom - wall_rect.top
                    overlap_bottom = wall_rect.bottom - self.rect.top
                    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)
                    if min_overlap == overlap_left:
                        self.rect.right = wall_rect.left
                    elif min_overlap == overlap_right:
                        self.rect.left = wall_rect.right
                    elif min_overlap == overlap_top:
                        self.rect.bottom = wall_rect.top
                    else:
                        self.rect.top = wall_rect.bottom
                    self.x, self.y = self.rect.x, self.rect.y
                    self.current_path = []
                    self.path_index = 0
                    self.target_x = self.target_y = None
                    collided = True
                    break
            if not collided:
                break
    
    def _check_hitbox_collisions(self, level_hitboxes):
        """Проверка коллизий с хитбоксами. Цикл до полного выхода."""
        for _ in range(5):
            collided = False
            for hitbox_rect in level_hitboxes:
                if self.rect.colliderect(hitbox_rect):
                    overlap_left = self.rect.right - hitbox_rect.left
                    overlap_right = hitbox_rect.right - self.rect.left
                    overlap_top = self.rect.bottom - hitbox_rect.top
                    overlap_bottom = hitbox_rect.bottom - self.rect.top
                    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)
                    if min_overlap == overlap_left:
                        self.rect.right = hitbox_rect.left
                    elif min_overlap == overlap_right:
                        self.rect.left = hitbox_rect.right
                    elif min_overlap == overlap_top:
                        self.rect.bottom = hitbox_rect.top
                    else:
                        self.rect.top = hitbox_rect.bottom
                    self.x, self.y = self.rect.x, self.rect.y
                    self.current_path = []
                    self.path_index = 0
                    self.target_x = self.target_y = None
                    collided = True
                    break
            if not collided:
                break
    
    def draw(self, screen, camera_x=0, camera_y=0):
        """Отрисовывает приведение"""
        if self.is_playing_spawn and self.spawn_animation:
            if 0 <= self.spawn_animation_frame < len(self.spawn_animation):
                frame = self.spawn_animation[self.spawn_animation_frame]
                screen.blit(frame, (self.rect.x - camera_x, self.rect.y - camera_y))
            return
        
        if self.state == GhostState.INVISIBLE:
            return
        
        if self.sprite:
            screen.blit(self.sprite, (self.rect.x - camera_x, self.rect.y - camera_y))


class GhostManager:
    def __init__(self):
        self.ghosts = []
        self.ghost_sprite = None
        self.max_ghosts = 1  # Всегда только одно приведение
        self.rooms = []
        self.debug_mode = False
        self.abilities_config = GhostAbilitiesConfig()
        self.footprints = []  # [{"x": int, "y": int, "ttl": int}]
        self.footprint_sprites = None
        self.emf_hotspot = None  # {"x": int, "y": int, "level": int, "ttl": int}
        self.last_throw_event = None

    def load_ghost_sprite(self):
        """Загружает спрайт приведения"""
        import assets
        self.ghost_sprite = assets.load_ghost_sprite()

    def load_footprint_sprites(self):
        if self.footprint_sprites is None:
            import assets
            self.footprint_sprites = assets.load_footprint_sprites()
        return self.footprint_sprites
    
    def create_rooms_from_level_data(self, level_data):
        """Создает комнаты из данных уровня (JSON).
        
        Если в level_data есть "rooms", использует их.
        Иначе создает одну большую комнату по умолчанию.
        """
        self.rooms = []
        
        if level_data and "rooms" in level_data and level_data["rooms"]:
            # Читаем комнаты из JSON
            for room_data in level_data["rooms"]:
                room = Room(
                    room_data["x"],
                    room_data["y"],
                    room_data["width"],
                    room_data["height"],
                    room_data.get("room_id", len(self.rooms))
                )
                self.rooms.append(room)
            print(f"Загружено {len(self.rooms)} комнат из уровня")
        else:
            # Fallback: создаем одну большую комнату
            self.rooms.append(
                Room(
                    int(50 * MAP_SCALE),
                    int(100 * MAP_SCALE),
                    int((SCREEN_WIDTH - 100) * MAP_SCALE),
                    int((SCREEN_HEIGHT - 150) * MAP_SCALE),
                    0,
                )
            )
            print("Комнаты не найдены в уровне, создана одна большая комната по умолчанию")
        
    
    def spawn_ghosts_from_level(
        self,
        ghost_spawns,
        walls,
        level_hitboxes,
        level_data=None,
        excluded_ghost_kind=None,
    ):
        """Спавнит одно приведение из данных уровня с FSM. Тип призрака — случайный профиль из ghost_abilities.ini."""
        self.ghosts.clear()
        self.footprints.clear()
        self.emf_hotspot = None
        self.last_throw_event = None
        
        if not self.ghost_sprite:
            self.load_ghost_sprite()
        
        # Создаем комнаты из данных уровня (если есть) или по умолчанию
        self.create_rooms_from_level_data(level_data)
        
        if not ghost_spawns or not self.ghost_sprite:
            print("Нет доступных спавнов или спрайта приведения")
            return
        
        # Всегда спавним только одно приведение
        selected_spawn = random.choice(ghost_spawns)
        spawn_x, spawn_y = selected_spawn
        
        # Определяем домашнюю область для приведения
        home_room_id = 0
        for i, room in enumerate(self.rooms):
            if room.contains_point(spawn_x, spawn_y):
                home_room_id = i
                break
        
        ghost_kind = self.abilities_config.random_profile_name(exclude=excluded_ghost_kind)
        abilities = self.abilities_config.get_profile(ghost_kind)
        ghost = Ghost(
            spawn_x,
            spawn_y,
            self.ghost_sprite.copy(),
            self.rooms,
            home_room_id,
            abilities=abilities,
            ghost_kind=ghost_kind,
        )
        self.ghosts.append(ghost)
        
        print(
            f"Заспавнено 1 приведение [{ghost.display_name}] (профиль {ghost_kind}) на ({spawn_x}, {spawn_y}). "
            f"Скорости: {ghost.speed}/{ghost.patrol_speed}/{ghost.chase_speed}/{ghost.search_speed}. "
            f"Множитель активности: {ghost.activity_gain}. "
            f"Флаги: fly={ghost.can_fly}, walk={ghost.can_walk}, phase={ghost.can_phase_walls}, tp={ghost.can_teleport}; "
            f"улики: amp={ghost.amp}, uv={ghost.ultraviolet}, orb={ghost.ghostorb}, radio={ghost.radio}."
        )

    def serialize_runtime_state(self):
        if not self.ghosts:
            return None
        ghost = self.ghosts[0]
        item_throw_timer = getattr(ghost, "item_throw_timer", None)
        if item_throw_timer is None:
            item_throw_timer = random.randint(ITEM_THROW_MIN_TICKS, ITEM_THROW_MAX_TICKS)
        return {
            "ghost_kind": ghost.ghost_kind,
            "x": int(ghost.rect.x),
            "y": int(ghost.rect.y),
            "center_x": int(ghost.rect.centerx),
            "center_y": int(ghost.rect.centery),
            "home_room_id": int(ghost.home_room_id),
            "state": ghost.state.value,
            "state_timer": int(ghost.state_timer),
            "target_x": ghost.target_x,
            "target_y": ghost.target_y,
            "current_patrol_index": int(ghost.current_patrol_index),
            "invisibility_timer": int(ghost.invisibility_timer),
            "invisibility_duration": int(ghost.invisibility_duration),
            "initial_appear_time": int(ghost.initial_appear_time),
            "is_first_appearance": bool(ghost.is_first_appearance),
            "time_until_invisible": int(ghost.time_until_invisible),
            "item_throw_timer": int(item_throw_timer),
            "appear_freeze_timer": int(ghost.appear_freeze_timer),
            "is_frozen_after_appear": bool(ghost.is_frozen_after_appear),
            "alpha": int(ghost.alpha),
            "base_alpha": int(ghost.base_alpha),
        }

    def restore_runtime_state(self, data):
        if not isinstance(data, dict) or not self.rooms or not self.ghost_sprite:
            return False

        def safe_int(value, default=0):
            try:
                return int(value)
            except (TypeError, ValueError):
                return default

        ghost_kind = data.get("ghost_kind") or "default"
        abilities = self.abilities_config.get_profile(ghost_kind)
        try:
            center_x = data.get("center_x")
            center_y = data.get("center_y")
            if center_x is not None and center_y is not None:
                x = safe_int(center_x) - GHOST_SIZE // 2
                y = safe_int(center_y) - GHOST_SIZE // 2
            else:
                x = safe_int(data.get("x", 0))
                y = safe_int(data.get("y", 0))
            home_room_id = safe_int(data.get("home_room_id", 0))
            if home_room_id < 0 or home_room_id >= len(self.rooms):
                home_room_id = 0
            ghost = Ghost(
                x,
                y,
                self.ghost_sprite.copy(),
                self.rooms,
                home_room_id,
                abilities=abilities,
                ghost_kind=ghost_kind,
            )
        except (TypeError, ValueError):
            return False
        try:
            ghost.state = GhostState(data.get("state", GhostState.INVISIBLE.value))
        except ValueError:
            ghost.state = GhostState.INVISIBLE
        ghost.state_timer = max(0, safe_int(data.get("state_timer"), ghost.state_timer))
        ghost.target_x = data.get("target_x")
        ghost.target_y = data.get("target_y")
        ghost.current_patrol_index = max(0, safe_int(data.get("current_patrol_index"), 0))
        ghost.invisibility_timer = max(0, safe_int(data.get("invisibility_timer"), ghost.invisibility_timer))
        ghost.invisibility_duration = max(0, safe_int(data.get("invisibility_duration"), ghost.invisibility_duration))
        ghost.initial_appear_time = max(0, safe_int(data.get("initial_appear_time"), ghost.initial_appear_time))
        ghost.is_first_appearance = bool(data.get("is_first_appearance", ghost.is_first_appearance))
        ghost.time_until_invisible = max(1, safe_int(data.get("time_until_invisible"), ghost.time_until_invisible))
        ghost.item_throw_timer = max(1, safe_int(data.get("item_throw_timer"), ghost.item_throw_timer))
        ghost.appear_freeze_timer = max(0, safe_int(data.get("appear_freeze_timer"), ghost.appear_freeze_timer))
        ghost.is_frozen_after_appear = bool(data.get("is_frozen_after_appear", ghost.is_frozen_after_appear))
        ghost.alpha = max(0, min(255, safe_int(data.get("alpha"), ghost.alpha)))
        ghost.base_alpha = max(0, min(255, safe_int(data.get("base_alpha"), ghost.base_alpha)))
        ghost.last_footprint_pos = ghost.rect.center
        ghost.is_playing_spawn = False
        ghost.spawn_animation_frame = 0
        if ghost.sprite:
            ghost.sprite.set_alpha(0 if ghost.state == GhostState.INVISIBLE else ghost.base_alpha)

        self.ghosts = [ghost]
        return True
    
    def update(
        self,
        player_rect,
        walls,
        level_hitboxes,
        projector_zones=None,
        dropped_items=None,
        world_width=SCREEN_WIDTH,
        world_height=SCREEN_HEIGHT,
    ):
        """Обновляет всех приведений с FSM. projector_zones: [(cx, cy, radius), ...] — зоны, куда призраки не заходят."""
        pz = projector_zones or []
        for ghost in self.ghosts:
            ghost.update(
                player_rect,
                walls,
                level_hitboxes,
                self.debug_mode,
                projector_zones=pz,
                world_width=world_width,
                world_height=world_height,
            )
            self._update_ghost_abilities_runtime(ghost)
            self._maybe_throw_dropped_items(ghost, dropped_items or [], level_hitboxes)
        self._tick_runtime_effects()

    def begin_hunt(self, player_rect):
        """Make the ghost visible and enter pursuit when the hunt starts."""
        for ghost in self.ghosts:
            ghost.state = GhostState.CHASE
            ghost.state_timer = 0
            ghost.invisibility_timer = 0
            ghost.is_frozen_after_appear = False
            ghost.is_playing_spawn = False
            ghost.target_x = player_rect.centerx
            ghost.target_y = player_rect.centery
            if ghost.sprite:
                ghost.sprite.set_alpha(ghost.base_alpha)

    def _random_point_for_dropped_item(self, room, dropped_item, level_hitboxes):
        margin = max(getattr(dropped_item, "radius", 24) + 8, int(24 * MAP_SCALE))
        if room.width <= margin * 2 or room.height <= margin * 2:
            return room.get_center()

        radius = getattr(dropped_item, "radius", 24)
        for _ in range(30):
            x, y = room.get_random_point(margin=margin)
            test_rect = pygame.Rect(0, 0, radius * 2, radius * 2)
            test_rect.center = (x, y)
            if any(test_rect.colliderect(hitbox) for hitbox in level_hitboxes):
                continue
            return x, y
        return room.get_center()

    def _maybe_throw_dropped_items(self, ghost, dropped_items, level_hitboxes):
        """Призрак иногда разбрасывает предметы, лежащие в его текущей комнате."""
        if not dropped_items or ghost.state == GhostState.INVISIBLE:
            return 0
        if ghost.is_playing_spawn or ghost.is_frozen_after_appear:
            return 0

        ghost.item_throw_timer = max(0, getattr(ghost, "item_throw_timer", 1) - 1)
        if ghost.item_throw_timer > 0:
            return 0

        room_id = ghost.get_current_room_id()
        if room_id < 0 or room_id >= len(ghost.rooms):
            ghost.item_throw_timer = random.randint(2 * 60, 4 * 60)
            return 0

        room = ghost.rooms[room_id]
        room_items = [
            item for item in dropped_items
            if room.rect.collidepoint(item.rect.center)
            and not getattr(item, "throw_active", False)
            and not getattr(item, "throw_pending", False)
        ]
        if not room_items:
            # Короткий retry, чтобы не ждать ещё 12-28 сек в пустой комнате.
            ghost.item_throw_timer = random.randint(2 * 60, 4 * 60)
            return 0

        ghost.item_throw_timer = random.randint(ITEM_THROW_MIN_TICKS, ITEM_THROW_MAX_TICKS)
        random.shuffle(room_items)
        throw_count = min(len(room_items), random.randint(1, 3))
        last_position = None
        for index, dropped in enumerate(room_items[:throw_count]):
            x, y = self._random_point_for_dropped_item(room, dropped, level_hitboxes)
            delay_ms = index * random.randint(45, 90)
            if hasattr(dropped, "start_throw"):
                dropped.start_throw(x, y, delay_ms=delay_ms)
            elif hasattr(dropped, "move_to"):
                dropped.move_to(x, y)
            else:
                dropped.x, dropped.y = int(x), int(y)
                dropped.rect.center = (dropped.x, dropped.y)
            last_position = (int(x), int(y))

        if last_position:
            event_level = resolve_emf_level(3, ghost.amp)
            self.emf_hotspot = {
                "x": last_position[0],
                "y": last_position[1],
                "level": event_level,
                "ttl": EMF_EMISSION_TICKS,
            }
            self.last_throw_event = {
                "room_id": room_id,
                "count": throw_count,
                "x": last_position[0],
                "y": last_position[1],
                "emf_level": event_level,
            }
        return throw_count

    def _update_ghost_abilities_runtime(self, ghost):
        """Генерирует runtime-события: следы и ЭМП-всплески."""
        if ghost.state == GhostState.INVISIBLE:
            ghost.last_footprint_pos = ghost.rect.center
            return

        # УФ-следы оставляют только ходящие призраки с ultraviolet-уликой.
        if ghost.can_walk and ghost.ultraviolet:
            last_x, last_y = getattr(ghost, "last_footprint_pos", ghost.rect.center)
            moved = math.hypot(ghost.rect.centerx - last_x, ghost.rect.centery - last_y)
            step = max(20, int(TILE_SIZE * MAP_SCALE * 0.35))
        else:
            moved = 0
            step = 1

        if moved >= step:
            ttl = random.randint(7 * 60, 14 * 60)
            dx = ghost.rect.centerx - last_x
            dy = ghost.rect.centery - last_y
            angle = -math.degrees(math.atan2(dy, dx)) if dx or dy else random.randrange(0, 360)
            self.footprints.append(
                {
                    "x": int(ghost.rect.centerx + random.randint(-10, 10)),
                    "y": int(ghost.rect.centery + random.randint(-10, 10)),
                    "ttl": ttl,
                    "ttl_start": ttl,
                    "sprite_index": random.randrange(0, max(1, len(self.load_footprint_sprites()))),
                    "angle": angle,
                    "room_id": ghost.get_current_room_id(),
                }
            )
            ghost.last_footprint_pos = ghost.rect.center

        # ЭМП: взаимодействие/бросок/проявление в зависимости от состояния.
        event_level = None
        if ghost.state in (GhostState.IDLE, GhostState.PATROL) and random.random() < 0.008:
            event_level = 2  # взаимодействие
        elif ghost.state in (GhostState.WANDER, GhostState.SEARCH) and random.random() < 0.010:
            event_level = 2  # взаимодействие; уровень 3 создаёт реальный бросок предмета
        elif ghost.state == GhostState.CHASE and random.random() < 0.012:
            event_level = 4  # проявление

        if event_level is not None:
            # В Phasmophobia только излучения 2 и 3 могут стать уликой ЭМП-5.
            event_level = resolve_emf_level(event_level, ghost.amp)
            self.emf_hotspot = {
                "x": int(ghost.rect.centerx),
                "y": int(ghost.rect.centery),
                "level": event_level,
                "ttl": EMF_EMISSION_TICKS,
            }

    def _tick_runtime_effects(self):
        """Старение следов и ЭМП-событий."""
        for mark in self.footprints:
            mark["ttl"] -= 1
        self.footprints = [m for m in self.footprints if m["ttl"] > 0]

        if self.emf_hotspot:
            self.emf_hotspot["ttl"] -= 1
            if self.emf_hotspot["ttl"] <= 0:
                self.emf_hotspot = None

    def ask_radio(self, player_rect):
        """Ответ радиоприемника. Возвращает (ok, text)."""
        if not self.ghosts:
            return False, "Радио: тишина."
        ghost = self.ghosts[0]
        if not ghost.radio:
            return False, "Радио: ответа нет."

        current_room = ghost.get_current_room_id()
        player_room = ghost.get_player_room_id(player_rect)
        room_hint = "рядом с тобой" if current_room == player_room else f"в комнате {current_room}"

        if ghost.aggression >= 75:
            mood = "очень агрессивен"
        elif ghost.aggression >= 45:
            mood = "насторожен"
        else:
            mood = "спокоен"

        phrases = [
            f"Радио: «Я {room_hint}...»",
            f"Радио: «Состояние: {mood}.»",
            f"Радио: «Слышу тебя... {room_hint}.»",
        ]
        return True, random.choice(phrases)

    def scan_emf(self, player_rect, radius=220, interference=False):
        """Скан ЭМП рядом с игроком. Возвращает (level, text)."""
        level = 1
        px, py = player_rect.centerx, player_rect.centery
        if interference and self.ghosts:
            ghost = self.ghosts[0]
            dist = math.hypot(ghost.rect.centerx - px, ghost.rect.centery - py)
            if ghost.state != GhostState.INVISIBLE and dist <= radius:
                level = random.randint(1, 4)
                return level, f"ЭМП: помехи охоты, случайный уровень {level}."
        if self.emf_hotspot:
            dx = self.emf_hotspot["x"] - px
            dy = self.emf_hotspot["y"] - py
            if math.hypot(dx, dy) <= radius:
                level = max(level, int(self.emf_hotspot["level"]))
        descriptions = {
            1: "ЭМП: уровень 1 (фон).",
            2: "ЭМП: уровень 2 (взаимодействие).",
            3: "ЭМП: уровень 3 (бросок предмета).",
            4: "ЭМП: уровень 4 (проявление).",
            5: "ЭМП: уровень 5 — улика! Отметь её в журнале.",
        }
        return level, descriptions.get(level, "ЭМП: уровень 1.")

    def draw_footprints(self, screen, uv_enabled=False, camera_x=0, camera_y=0):
        """Рисует следы. В УФ-режиме контраст выше."""
        if not uv_enabled or not self.footprints:
            return
        sprites = self.load_footprint_sprites()
        for mark in self.footprints:
            sprite = sprites[mark.get("sprite_index", 0) % len(sprites)].copy()
            ttl_start = max(1, int(mark.get("ttl_start", mark.get("ttl", 1))))
            alpha = max(80, min(255, int(230 * mark.get("ttl", ttl_start) / ttl_start)))
            sprite.set_alpha(alpha)
            rotated = pygame.transform.rotate(sprite, mark.get("angle", 0))
            rect = rotated.get_rect(center=(mark["x"] - camera_x, mark["y"] - camera_y))
            screen.blit(rotated, rect)
    
    def draw(self, screen, camera_x=0, camera_y=0):
        """Отрисовывает всех приведений и (в debug-режиме) комнаты."""
        # Сначала — приведения
        for ghost in self.ghosts:
            ghost.draw(screen, camera_x=camera_x, camera_y=camera_y)

        # Режим отладки комнат
        if self.debug_mode and self.rooms:
            # Полупрозрачный слой для отрисовки комнат
            debug_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            font = pygame.font.Font(None, 24)

            for room in self.rooms:
                # Полупрозрачная заливка комнаты
                color_fill = (0, 255, 0, 40)   # мягкий зелёный
                color_border = (0, 200, 0, 180)
                room_screen_rect = room.rect.move(-camera_x, -camera_y)
                pygame.draw.rect(debug_surface, color_fill, room_screen_rect)
                pygame.draw.rect(debug_surface, color_border, room_screen_rect, 2)

                # Подпись номера комнаты в центре
                label = font.render(str(room.room_id), True, (255, 255, 255))
                label_rect = label.get_rect(center=room_screen_rect.center)
                debug_surface.blit(label, label_rect)

            # Выводим слой поверх экрана
            screen.blit(debug_surface, (0, 0))
    
    def check_player_collision(self, player_rect):
        """Visible ghost contact can damage the player, even outside a hunt."""
        for ghost in self.ghosts:
            # Не считаем коллизию если:
            # - Приведение невидимо
            # - Приведение только появилось и стоит на месте (1 секунда паузы)
            if ghost.state == GhostState.INVISIBLE:
                continue
            if ghost.is_frozen_after_appear:
                continue
            if ghost.get_damage_rect().colliderect(player_rect):
                return True
        return False
    
    def toggle_debug(self):
        """Переключает режим отладки для приведений"""
        self.debug_mode = not self.debug_mode
        state = "ВКЛ" if self.debug_mode else "ВЫКЛ"
        print(f"[Ghost Debug] Режим отладки: {state}")
    
