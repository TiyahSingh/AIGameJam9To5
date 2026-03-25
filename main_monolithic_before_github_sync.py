from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pygame


Vec2 = Tuple[int, int]


class Tile(Enum):
    EMPTY = 0
    WALL = 1
    DESK = 2
    STALL = 3
    TABLE = 4
    CAR = 5
    CONE = 6
    GOAL_A = 7
    GOAL_B = 8


DIRS: dict[str, Vec2] = {
    "UP": (0, -1),
    "DOWN": (0, 1),
    "LEFT": (-1, 0),
    "RIGHT": (1, 0),
}

DIR_LIST: List[Vec2] = [DIRS["UP"], DIRS["DOWN"], DIRS["LEFT"], DIRS["RIGHT"]]


def add(p: Vec2, d: Vec2) -> Vec2:
    return (p[0] + d[0], p[1] + d[1])


def manhattan(a: Vec2, b: Vec2) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


ASSET_ROOT = Path(__file__).resolve().parent / "GameArtImages"


class AssetManager:
    def __init__(self) -> None:
        self._cache: Dict[str, pygame.Surface] = {}
        self._scaled_cache: Dict[Tuple[str, int, int], pygame.Surface] = {}

    def load(self, rel_path: str) -> pygame.Surface:
        if rel_path in self._cache:
            return self._cache[rel_path]
        path = ASSET_ROOT / rel_path
        surf = pygame.image.load(str(path))
        # Only convert after a display surface exists.
        if pygame.display.get_surface() is not None:
            try:
                surf = surf.convert_alpha()
            except pygame.error:
                surf = surf.convert()
        self._cache[rel_path] = surf
        return surf

    def scaled(self, rel_path: str, size: Tuple[int, int]) -> pygame.Surface:
        key = (rel_path, size[0], size[1])
        if key in self._scaled_cache:
            return self._scaled_cache[key]
        base = self.load(rel_path)
        scaled = pygame.transform.smoothscale(base, size)
        self._scaled_cache[key] = scaled
        return scaled

    def fit(self, rel_path: str, box: Tuple[int, int]) -> pygame.Surface:
        """
        Scale an image to fit within box (w,h) preserving aspect ratio.
        """
        base = self.load(rel_path)
        bw, bh = box
        if bw <= 0 or bh <= 0:
            return base
        w, h = base.get_width(), base.get_height()
        if w == 0 or h == 0:
            return base
        s = min(bw / w, bh / h)
        tw, th = max(1, int(w * s)), max(1, int(h * s))
        return pygame.transform.smoothscale(base, (tw, th))


@dataclass(frozen=True)
class ThemeConfig:
    theme: str
    character_a: str
    character_b: str
    obstacle_tiles: Tuple[Tile, ...]  # tiles that count toward the "max 3 obstacles" rule
    obstacle_sprites: Tuple[str, ...]  # theme-correct obstacle images (use distinct per obstacle)
    goal_a_sprite: str
    goal_b_sprite: str
    floor_color: Tuple[int, int, int]


class GameScreen(Enum):
    START = 0
    PLAY = 1
    PAUSE = 2
    COMPLETE = 3
    SETTINGS = 4
    CONTROLS = 5
    RULES = 6


@dataclass
class Button:
    key: str
    image_path: str
    rect: pygame.Rect

    def draw(self, screen: pygame.Surface, assets: AssetManager) -> None:
        img = assets.fit(self.image_path, (self.rect.w, self.rect.h))
        # Center the fitted image within the rect.
        dst = img.get_rect(center=self.rect.center)
        screen.blit(img, dst.topleft)

    def hit(self, pos: Tuple[int, int]) -> bool:
        return self.rect.collidepoint(pos)


@dataclass
class Slider:
    key: str
    rect: pygame.Rect
    value: float  # 0..1
    color_left: Tuple[int, int, int]
    color_right: Tuple[int, int, int]
    knob_color: Tuple[int, int, int] = (20, 20, 24)
    knob_radius: int = 10
    dragging: bool = False

    def set_from_pos(self, x: int) -> None:
        t = (x - self.rect.x) / max(1, self.rect.w)
        self.value = max(0.0, min(1.0, float(t)))

    def knob_center(self) -> Tuple[int, int]:
        kx = int(self.rect.x + self.value * self.rect.w)
        ky = int(self.rect.centery)
        return (kx, ky)

    def hit(self, pos: Tuple[int, int]) -> bool:
        # Make hitbox a bit taller for easier dragging
        return self.rect.inflate(0, 18).collidepoint(pos)

    def draw(self, screen: pygame.Surface) -> None:
        r = self.rect
        left_w = int(r.w * self.value)
        left = pygame.Rect(r.x, r.y, left_w, r.h)
        right = pygame.Rect(r.x + left_w, r.y, r.w - left_w, r.h)
        pygame.draw.rect(screen, self.color_right, right, border_radius=r.h // 2)
        pygame.draw.rect(screen, self.color_left, left, border_radius=r.h // 2)
        pygame.draw.rect(screen, (35, 45, 58), r, 2, border_radius=r.h // 2)
        pygame.draw.circle(screen, self.knob_color, self.knob_center(), self.knob_radius)


@dataclass(frozen=True)
class Character:
    id: str  # "A" or "B"
    start: Vec2
    pos: Vec2

    def reset(self) -> "Character":
        return Character(id=self.id, start=self.start, pos=self.start)

    def with_pos(self, pos: Vec2) -> "Character":
        return Character(id=self.id, start=self.start, pos=pos)


class Grid:
    """
    Grid is a 2D tile map indexed as (x, y), where x increases right, y increases down.
    """

    def __init__(self, tiles: List[List[Tile]]):
        if not tiles or not tiles[0]:
            raise ValueError("Grid tiles cannot be empty.")
        width = len(tiles[0])
        if any(len(row) != width for row in tiles):
            raise ValueError("All grid rows must have the same width.")
        self._tiles = tiles
        self.width = width
        self.height = len(tiles)

    @staticmethod
    def from_ascii(lines: Iterable[str]) -> "Grid":
        """
        Legend:
          . = empty
          # = wall
          D = desk (blocked)
          S = stall (blocked)
          T = table/counter (blocked)
          X = car (blocked)
          o = cone (blocked)
          a = goal for A
          b = goal for B
        Start positions are not encoded here (kept separately for clarity).
        """
        legend = {
            ".": Tile.EMPTY,
            "#": Tile.WALL,
            "D": Tile.DESK,
            "S": Tile.STALL,
            "T": Tile.TABLE,
            "X": Tile.CAR,
            "o": Tile.CONE,
            "a": Tile.GOAL_A,
            "b": Tile.GOAL_B,
        }
        rows: List[List[Tile]] = []
        for raw in lines:
            line = raw.rstrip("\n")
            if not line:
                continue
            row: List[Tile] = []
            for ch in line:
                t = legend.get(ch)
                if t is None:
                    raise ValueError(f"Unknown tile char: {ch!r}")
                row.append(t)
            rows.append(row)
        return Grid(rows)

    def in_bounds(self, p: Vec2) -> bool:
        x, y = p
        return 0 <= x < self.width and 0 <= y < self.height

    def tile_at(self, p: Vec2) -> Tile:
        x, y = p
        return self._tiles[y][x]

    def is_blocked(self, p: Vec2) -> bool:
        return self.tile_at(p) in {
            Tile.WALL,
            Tile.DESK,
            Tile.STALL,
            Tile.TABLE,
            Tile.CAR,
            Tile.CONE,
        }

    def is_goal_for(self, char_id: str, p: Vec2) -> bool:
        t = self.tile_at(p)
        return (char_id == "A" and t == Tile.GOAL_A) or (char_id == "B" and t == Tile.GOAL_B)


@dataclass(frozen=True)
class MoveResult:
    a: Character
    b: Character
    did_fail: bool
    did_win: bool


def resolve_move(grid: Grid, a: Character, b: Character, direction: Vec2) -> MoveResult:
    """
    Applies one step of movement using the authoritative rules:
    - Both characters respond to one input.
    - If either goes off-grid: fail (reset handled by caller).
    - Blocking is independent per character.
    - Characters cannot overlap; if overlap would occur, both stay.
    """
    next_a = add(a.pos, direction)
    next_b = add(b.pos, direction)

    # Off-grid is a fail condition. (Even if one would be blocked; off-grid occurs before blocking.)
    if not grid.in_bounds(next_a) or not grid.in_bounds(next_b):
        return MoveResult(a=a, b=b, did_fail=True, did_win=False)

    if grid.is_blocked(next_a):
        next_a = a.pos
    if grid.is_blocked(next_b):
        next_b = b.pos

    if next_a == next_b:
        next_a = a.pos
        next_b = b.pos

    new_a = a.with_pos(next_a)
    new_b = b.with_pos(next_b)
    did_win = grid.is_goal_for("A", new_a.pos) and grid.is_goal_for("B", new_b.pos)
    return MoveResult(a=new_a, b=new_b, did_fail=False, did_win=did_win)


class Game:
    def __init__(self, grid: Grid, start_a: Vec2, start_b: Vec2, theme: str, level_name: str = "Level"):
        self.grid = grid
        self.theme = theme
        self.level_name = level_name
        self.a = Character(id="A", start=start_a, pos=start_a)
        self.b = Character(id="B", start=start_b, pos=start_b)
        self.move_count = 0
        self.status: str = "PLAYING"  # PLAYING | WON
        self.obstacle_sprite_map: Dict[Vec2, str] = {}

        self._validate_level()

    def _validate_level(self) -> None:
        if not self.grid.in_bounds(self.a.pos) or not self.grid.in_bounds(self.b.pos):
            raise ValueError("Start positions must be inside the grid.")
        if self.a.pos == self.b.pos:
            raise ValueError("Start positions cannot overlap.")
        if self.grid.is_blocked(self.a.pos) or self.grid.is_blocked(self.b.pos):
            raise ValueError("Start positions cannot be on blocked tiles.")

        # Obstacle rule enforcement: max 3 obstacles per level (excluding WALL and goals),
        # and obstacle sprites must be unique per level.
        obstacle_positions: List[Vec2] = []
        for y in range(self.grid.height):
            for x in range(self.grid.width):
                t = self.grid.tile_at((x, y))
                if t in (Tile.DESK, Tile.STALL, Tile.TABLE, Tile.CAR, Tile.CONE):
                    obstacle_positions.append((x, y))
        if len(obstacle_positions) > 3:
            raise ValueError(f"Level has {len(obstacle_positions)} obstacles; maximum is 3.")

    def reset(self) -> None:
        self.a = self.a.reset()
        self.b = self.b.reset()
        self.move_count = 0
        self.status = "PLAYING"

    def load_level(self, grid: Grid, start_a: Vec2, start_b: Vec2, theme: str, level_name: str) -> None:
        self.grid = grid
        self.theme = theme
        self.level_name = level_name
        self.a = Character(id="A", start=start_a, pos=start_a)
        self.b = Character(id="B", start=start_b, pos=start_b)
        self.move_count = 0
        self.status = "PLAYING"
        self.obstacle_sprite_map = {}
        self._validate_level()

    def step(self, direction: Vec2) -> None:
        if self.status != "PLAYING":
            return

        result = resolve_move(self.grid, self.a, self.b, direction)
        if result.did_fail:
            self.reset()
            return

        self.a = result.a
        self.b = result.b
        self.move_count += 1

        if result.did_win:
            self.status = "WON"


def direction_from_key(key: int) -> Optional[Vec2]:
    if key in (pygame.K_w, pygame.K_UP):
        return DIRS["UP"]
    if key in (pygame.K_s, pygame.K_DOWN):
        return DIRS["DOWN"]
    if key in (pygame.K_a, pygame.K_LEFT):
        return DIRS["LEFT"]
    if key in (pygame.K_d, pygame.K_RIGHT):
        return DIRS["RIGHT"]
    return None


def direction_from_click(a_pos: Vec2, clicked_cell: Vec2) -> Optional[Vec2]:
    """
    Converts a clicked grid cell into a single movement direction based on a reference position.

    Rule:
    - If |dx| > |dy|, move horizontally toward the click.
    - Otherwise, move vertically toward the click.
    - Clicking the reference tile produces no move.
    """
    dx = clicked_cell[0] - a_pos[0]
    dy = clicked_cell[1] - a_pos[1]
    if dx == 0 and dy == 0:
        return None

    if abs(dx) > abs(dy):
        return DIRS["RIGHT"] if dx > 0 else DIRS["LEFT"]
    return DIRS["DOWN"] if dy > 0 else DIRS["UP"]


def reference_pos_for_click(a_pos: Vec2, b_pos: Vec2, clicked_cell: Vec2) -> Vec2:
    """
    Decide whether the click should be interpreted relative to A or B.

    - If you click on a character's tile, that character is used as the reference.
    - If you click on a tile exactly 1 step away from a character (Manhattan distance == 1),
      use that character as the reference (so "adjacent clicks" always do the expected move).
    - Otherwise, use whichever character is closer (Manhattan distance).
    """
    if clicked_cell == a_pos:
        return a_pos
    if clicked_cell == b_pos:
        return b_pos

    da = abs(clicked_cell[0] - a_pos[0]) + abs(clicked_cell[1] - a_pos[1])
    db = abs(clicked_cell[0] - b_pos[0]) + abs(clicked_cell[1] - b_pos[1])

    if da == 1 and db != 1:
        return a_pos
    if db == 1 and da != 1:
        return b_pos

    return a_pos if da <= db else b_pos


@dataclass(frozen=True)
class Level:
    theme: str
    name: str
    grid_lines: Tuple[str, ...]
    start_a: Vec2
    start_b: Vec2
    par_moves: int = 18

    def build_grid(self) -> Grid:
        return Grid.from_ascii(self.grid_lines)


def goal_positions(grid: Grid) -> Tuple[Vec2, Vec2]:
    goal_a: Optional[Vec2] = None
    goal_b: Optional[Vec2] = None
    for y in range(grid.height):
        for x in range(grid.width):
            t = grid.tile_at((x, y))
            if t == Tile.GOAL_A:
                goal_a = (x, y)
            elif t == Tile.GOAL_B:
                goal_b = (x, y)
    if goal_a is None or goal_b is None:
        raise ValueError("Grid must contain both GOAL_A and GOAL_B tiles.")
    return goal_a, goal_b


def is_win_state(grid: Grid, a_pos: Vec2, b_pos: Vec2) -> bool:
    return grid.is_goal_for("A", a_pos) and grid.is_goal_for("B", b_pos)


def bfs_solve(grid: Grid, start_a: Vec2, start_b: Vec2, max_states: int = 200_000) -> Optional[List[Vec2]]:
    """
    BFS over (A_pos, B_pos) using the same movement resolver.
    Discards off-grid fail moves.
    Returns a list of direction vectors if solvable, else None.
    """
    start = (start_a, start_b)
    if start_a == start_b:
        return None
    if not grid.in_bounds(start_a) or not grid.in_bounds(start_b):
        return None
    if grid.is_blocked(start_a) or grid.is_blocked(start_b):
        return None

    q = deque([start])
    prev: Dict[Tuple[Vec2, Vec2], Tuple[Tuple[Vec2, Vec2], Vec2]] = {}
    seen = {start}

    while q:
        a_pos, b_pos = q.popleft()
        if is_win_state(grid, a_pos, b_pos):
            # reconstruct
            path: List[Vec2] = []
            cur = (a_pos, b_pos)
            while cur != start:
                cur_prev, d = prev[cur]
                path.append(d)
                cur = cur_prev
            path.reverse()
            return path

        if len(seen) >= max_states:
            return None

        a_char = Character(id="A", start=start_a, pos=a_pos)
        b_char = Character(id="B", start=start_b, pos=b_pos)
        for d in DIR_LIST:
            res = resolve_move(grid, a_char, b_char, d)
            if res.did_fail:
                continue
            nxt = (res.a.pos, res.b.pos)
            if nxt[0] == nxt[1]:
                continue
            if nxt not in seen:
                seen.add(nxt)
                prev[nxt] = ((a_pos, b_pos), d)
                q.append(nxt)

    return None


def path_has_desync(grid: Grid, start_a: Vec2, start_b: Vec2, path: List[Vec2]) -> bool:
    """
    True if the path includes at least one step where exactly one character moved.
    """
    a = Character(id="A", start=start_a, pos=start_a)
    b = Character(id="B", start=start_b, pos=start_b)
    for d in path:
        res = resolve_move(grid, a, b, d)
        if res.did_fail:
            return False
        moved_a = res.a.pos != a.pos
        moved_b = res.b.pos != b.pos
        if moved_a != moved_b:
            return True
        a, b = res.a, res.b
    return False


def obstacle_for_theme(theme: str) -> Tile:
    return {
        "Elevator": Tile.WALL,
        "Office": Tile.DESK,
        "Bathroom": Tile.STALL,
        "Break Room": Tile.TABLE,
        "Parking Lot": Tile.CAR,
    }.get(theme, Tile.WALL)


def generate_level_for_theme(theme: str, seed: Optional[int] = None) -> Tuple[Grid, Vec2, Vec2, str]:
    """
    Solution-path-first generator:
    - Simulate a valid path on an initially empty grid.
    - Introduce planned blockers (obstacles) along that path to force at least one desync step.
    - Place goals at the final positions from the simulated path.
    - Validate solvable (BFS) and desync present.
    """
    rng = random.Random(seed)

    size_by_theme = {
        "Elevator": (8, 8),
        "Office": (12, 9),
        "Bathroom": (11, 9),
        "Break Room": (11, 8),
        "Parking Lot": (13, 8),
    }
    w, h = size_by_theme.get(theme, (10, 8))

    def empty_tiles() -> List[List[Tile]]:
        return [[Tile.EMPTY for _ in range(w)] for _ in range(h)]

    def rand_cell() -> Vec2:
        return (rng.randrange(0, w), rng.randrange(0, h))

    # Pick non-overlapping starts, somewhat separated.
    start_a = rand_cell()
    start_b = rand_cell()
    tries = 0
    while (start_a == start_b or manhattan(start_a, start_b) < (w + h) // 4) and tries < 500:
        start_a = rand_cell()
        start_b = rand_cell()
        tries += 1
    if start_a == start_b:
        start_b = ((start_a[0] + 1) % w, start_a[1])

    # Plan a path with explicit "block events" to force desync.
    # Keep obstacle count <= 3 (unique positions); no extra random obstacles.
    max_attempts = 250
    for _ in range(max_attempts):
        tiles = empty_tiles()
        planned_blocks: List[Tuple[Vec2, Tile]] = []

        a = Character(id="A", start=start_a, pos=start_a)
        b = Character(id="B", start=start_b, pos=start_b)

        steps = rng.randint(14, 26)
        desync_planned = False

        for _step in range(steps):
            d = rng.choice(DIR_LIST)

            # Decide if we want a planned block this step.
            # Keep it rare and ensure it's feasible (in-bounds and not overlapping).
            want_block = rng.random() < 0.25
            block_target: Optional[str] = None
            if want_block and not desync_planned:
                block_target = rng.choice(["A", "B"])

            next_a = add(a.pos, d)
            next_b = add(b.pos, d)

            if not (0 <= next_a[0] < w and 0 <= next_a[1] < h and 0 <= next_b[0] < w and 0 <= next_b[1] < h):
                continue

            # If blocking one char, mark the blocker placement.
            obstacle_tile = obstacle_for_theme(theme)
            if block_target == "A":
                if len(planned_blocks) < 3 and tiles[next_a[1]][next_a[0]] == Tile.EMPTY:
                    planned_blocks.append((next_a, obstacle_tile))
                    tiles[next_a[1]][next_a[0]] = obstacle_tile
                    next_a = a.pos
                    desync_planned = True
            elif block_target == "B":
                if len(planned_blocks) < 3 and tiles[next_b[1]][next_b[0]] == Tile.EMPTY:
                    planned_blocks.append((next_b, obstacle_tile))
                    tiles[next_b[1]][next_b[0]] = obstacle_tile
                    next_b = b.pos
                    desync_planned = True

            # Apply overlap rule as per resolver: both stay.
            if next_a == next_b:
                next_a = a.pos
                next_b = b.pos

            a = a.with_pos(next_a)
            b = b.with_pos(next_b)

        # Place goals at final positions; ensure they don't overlap or sit on obstacles.
        if a.pos == b.pos:
            continue
        if tiles[a.pos[1]][a.pos[0]] != Tile.EMPTY:
            continue
        if tiles[b.pos[1]][b.pos[0]] != Tile.EMPTY:
            continue

        tiles[a.pos[1]][a.pos[0]] = Tile.GOAL_A
        tiles[b.pos[1]][b.pos[0]] = Tile.GOAL_B

        grid = Grid(tiles)

        # Validate solvable and requires desync.
        sol = bfs_solve(grid, start_a, start_b)
        if sol is None:
            continue
        if not path_has_desync(grid, start_a, start_b, sol):
            continue

        name = f"{theme} — Generated (seed={seed if seed is not None else 'random'})"
        return grid, start_a, start_b, name

    # Fallback: should be rare; return a simple empty solvable level.
    tiles = empty_tiles()
    tiles[start_a[1]][start_a[0]] = Tile.EMPTY
    tiles[start_b[1]][start_b[0]] = Tile.EMPTY
    goal_a = ((start_a[0] + w // 2) % w, (start_a[1] + h // 3) % h)
    goal_b = ((start_b[0] + w // 3) % w, (start_b[1] + h // 2) % h)
    if goal_a == goal_b:
        goal_b = ((goal_b[0] + 1) % w, goal_b[1])
    tiles[goal_a[1]][goal_a[0]] = Tile.GOAL_A
    tiles[goal_b[1]][goal_b[0]] = Tile.GOAL_B
    return Grid(tiles), start_a, start_b, f"{theme} — Generated (fallback)"


def main() -> None:
    pygame.init()
    pygame.display.set_caption("9 to 5 (prototype)")

    assets = AssetManager()

    # Cool, professional office palette base
    PALETTE_BG = (16, 22, 30)
    PALETTE_PANEL = (22, 30, 40)
    PALETTE_PANEL_EDGE = (45, 58, 72)
    PALETTE_TEXT = (230, 238, 245)

    # Settings state
    brightness = 0.15  # 0..1 overlay darkness (lower is brighter)
    volume = 0.85  # 0..1
    muted = False
    settings_drag: Optional[str] = None

    theme_configs: Dict[str, ThemeConfig] = {
        "Elevator": ThemeConfig(
            theme="Elevator",
            character_a="Elevator Level Characters/Character 1 Elevator.png",
            character_b="Elevator Level Characters/Character 2 Elevator.jpg",
            obstacle_tiles=(),  # elevator uses walls/panels; don't count as "obstacles" for the 3-obstacle rule
            obstacle_sprites=(),
            goal_a_sprite="Elevator Level Characters/Goal Location Elevator Floor 1.png",
            goal_b_sprite="Elevator Level Characters/Goal Location Elevator Floor 2.png",
            floor_color=(214, 214, 224),
        ),
        "Office": ThemeConfig(
            theme="Office",
            character_a="Usual Characters/Character 1.png",
            character_b="Usual Characters/Character 2.png",
            obstacle_tiles=(Tile.DESK,),
            obstacle_sprites=(
                "Office Levels/Obstacle Desk .jpg",
                "Office Levels/Obstacle Double Desks.png",
                "Office Levels/Obstacle Plant.jpg",
            ),
            goal_a_sprite="Office Levels/Goal Location Desk 2.jpg",
            goal_b_sprite="Office Levels/Goal Location Cabinet.jpg",
            floor_color=(218, 212, 198),
        ),
        "Bathroom": ThemeConfig(
            theme="Bathroom",
            character_a="Usual Characters/Character 1.png",
            character_b="Usual Characters/Character 2.png",
            obstacle_tiles=(Tile.STALL,),
            obstacle_sprites=(
                "Bathroom Levels/Obstacle Lockers.png",
                "Bathroom Levels/Obstacle Lockers 2.png",
                "Bathroom Levels/Obstacle Paper Towel.png",
            ),
            goal_a_sprite="Bathroom Levels/Goal Location Toilet 1.png",
            goal_b_sprite="Bathroom Levels/Goal Location Basin.png",
            floor_color=(205, 216, 220),
        ),
        "Break Room": ThemeConfig(
            theme="Break Room",
            character_a="Usual Characters/Character 1.png",
            character_b="Usual Characters/Character 2.png",
            obstacle_tiles=(Tile.TABLE,),
            obstacle_sprites=(
                "Breakroom Levels/Obstacle large table.jpg",
                "Breakroom Levels/Obstacle Seating.jpg",
                "Breakroom Levels/Obstacle Shelf.jpg",
            ),
            goal_a_sprite="Breakroom Levels/Goal Location Microwave.png",
            goal_b_sprite="Breakroom Levels/Goal Location Fridge.png",
            floor_color=(221, 210, 196),
        ),
        "Parking Lot": ThemeConfig(
            theme="Parking Lot",
            character_a="Usual Characters/Character 1.png",
            character_b="Usual Characters/Character 2.png",
            obstacle_tiles=(Tile.CAR, Tile.CONE),
            obstacle_sprites=(
                "Parking Lot Levels/Obstacle Boom Car.jpg",
                "Parking Lot Levels/Obstacle Barrier.png",
                "Parking Lot Levels/Obstacle Cones.png",
            ),
            goal_a_sprite="Parking Lot Levels/Goal Location Car 1.png",
            goal_b_sprite="Parking Lot Levels/Goal Location Bicycle.jpg",
            floor_color=(88, 90, 98),
        ),
    }

    def cfg_for(theme: str) -> ThemeConfig:
        return theme_configs.get(theme, theme_configs["Office"])

    def rebuild_obstacle_sprite_map() -> None:
        """
        Assign up to 3 unique, theme-correct obstacle images for the current level.
        """
        cfg = cfg_for(game.theme)
        positions: List[Vec2] = []
        for y in range(game.grid.height):
            for x in range(game.grid.width):
                if game.grid.tile_at((x, y)) in cfg.obstacle_tiles:
                    positions.append((x, y))

        # Enforce max 3
        if len(positions) > 3:
            positions = positions[:3]

        # Pick distinct images (no repeats within the level)
        choices = list(cfg.obstacle_sprites)
        rng = random.Random(hash(game.level_name) & 0xFFFFFFFF)
        rng.shuffle(choices)
        if len(choices) < len(positions):
            # If we don't have enough distinct images, truncate obstacle count
            positions = positions[: len(choices)]

        game.obstacle_sprite_map = {pos: choices[i] for i, pos in enumerate(positions)}

    # Backgrounds / screens (mockup-aligned)
    start_bg = assets.load("Backrounds & Menus/Start Screen.png")
    settings_bg = assets.load("Backrounds & Menus/Settings Menu Background.png")
    rules_bg = assets.load("Backrounds & Menus/Rules Menu Background.png")
    controls_bg = assets.load("Backrounds & Menus/Controls Menu Background.png")
    pause_bg = assets.load("Backrounds & Menus/Pause Menu Background.png")

    # UI buttons
    UI_BTN = {
        "play": "UI and Buttons/Play Button.png",
        "settings": "UI and Buttons/Settings Button.png",
        "controls": "UI and Buttons/Controls Button.png",
        "rules": "UI and Buttons/Rules Button.png",
        "quit": "UI and Buttons/Quit Game Button.png",
        "menu": "UI and Buttons/Menu Button.png",
        "home": "UI and Buttons/Home Button.png",
        "back": "UI and Buttons/Back Button.png",
        "close": "UI and Buttons/Close Game Button.png",
        "volume_on": "UI and Buttons/Volume On Button.png",
        "volume_off": "UI and Buttons/Volume Off Button.png",
    }

    levels: List[Level] = [
        Level(
            theme="Elevator",
            name="Up and Down",
            grid_lines=(
                "########",
                "#......#",
                "#......#",
                "#..a...#",
                "#......#",
                "#...b..#",
                "#......#",
                "########",
            ),
            start_a=(1, 1),
            start_b=(6, 6),
            par_moves=16,
        ),
        Level(
            theme="Office",
            name="Desk Maze",
            grid_lines=(
                "############",
                "#.........a#",
                "#..D.......#",
                "#..........#",
                "#.....D....#",
                "#..........#",
                "#.......D..#",
                "#b...D.....#",
                "############",
            ),
            start_a=(1, 1),
            start_b=(1, 7),
            par_moves=20,
        ),
        Level(
            theme="Bathroom",
            name="Stalls",
            grid_lines=(
                "###########",
                "#.........#",
                "#..S...Sa.#",
                "#.........#",
                "#.........#",
                "#....S....#",
                "#.........#",
                "#..b......#",
                "###########",
            ),
            start_a=(1, 4),
            start_b=(3, 7),
            par_moves=18,
        ),
        Level(
            theme="Break Room",
            name="Tables",
            grid_lines=(
                "###########",
                "#.........#",
                "#....T....#",
                "#....T..a.#",
                "#.........#",
                "#..T......#",
                "#..b......#",
                "###########",
            ),
            start_a=(1, 1),
            start_b=(3, 6),
            par_moves=18,
        ),
        Level(
            theme="Parking Lot",
            name="Cars and Cones",
            grid_lines=(
                "#############",
                "#..X.....o..#",
                "#.........X.a#",
                "#...........#",
                "#...........#",
                "#...........#",
                "#b..........#",
                "#############",
            ),
            start_a=(1, 3),
            start_b=(1, 6),
            par_moves=22,
        ),
    ]

    current_level_idx = 0
    lvl0 = levels[current_level_idx]
    game = Game(
        grid=lvl0.build_grid(),
        start_a=lvl0.start_a,
        start_b=lvl0.start_b,
        theme=lvl0.theme,
        level_name=f"{lvl0.theme} — {lvl0.name}",
    )
    rebuild_obstacle_sprite_map()

    screen = pygame.display.set_mode((960, 840))
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 24)

    screen_state = GameScreen.START
    last_play_state = GameScreen.PLAY
    level_completed_idx: Optional[int] = None

    def compute_play_layout() -> Dict[str, object]:
        """
        Computes a fit-to-window layout so the full grid + UI are always in frame.
        """
        padding = 18
        ui_h = 170
        avail_w = screen.get_width() - padding * 2
        avail_h = screen.get_height() - padding * 2 - ui_h
        ts = max(16, min(avail_w // game.grid.width, avail_h // game.grid.height))
        grid_w = game.grid.width * ts
        grid_h = game.grid.height * ts
        gx = (screen.get_width() - grid_w) // 2
        gy = padding
        ui_y = gy + grid_h + 12
        return {"tile": ts, "grid": pygame.Rect(gx, gy, grid_w, grid_h), "ui": pygame.Rect(padding, ui_y, screen.get_width() - padding * 2, ui_h), "padding": padding}

    def cell_rect(x: int, y: int, layout: Dict[str, object]) -> pygame.Rect:
        ts = int(layout["tile"])
        grid_rect: pygame.Rect = layout["grid"]  # type: ignore[assignment]
        return pygame.Rect(grid_rect.x + x * ts, grid_rect.y + y * ts, ts, ts)

    def cell_from_screen(pos_px: Tuple[int, int]) -> Optional[Vec2]:
        layout = compute_play_layout()
        grid_rect: pygame.Rect = layout["grid"]  # type: ignore[assignment]
        if not grid_rect.collidepoint(pos_px):
            return None
        ts = int(layout["tile"])
        x = (pos_px[0] - grid_rect.x) // ts
        y = (pos_px[1] - grid_rect.y) // ts
        if 0 <= x < game.grid.width and 0 <= y < game.grid.height:
            return (int(x), int(y))
        return None

    def scale_blit_fullscreen(bg: pygame.Surface) -> None:
        img = pygame.transform.smoothscale(bg, (screen.get_width(), screen.get_height()))
        screen.blit(img, (0, 0))

    def start_buttons() -> List[Button]:
        # Placement based on the mockup proportions of the start screen.
        w, h = screen.get_width(), screen.get_height()
        # Big play button centered lower-middle; other buttons bottom corners/edges.
        return [
            Button("play", UI_BTN["play"], pygame.Rect(w * 0.43, h * 0.60, w * 0.14, h * 0.14)),
            Button("controls", UI_BTN["controls"], pygame.Rect(w * 0.03, h * 0.82, w * 0.14, h * 0.14)),
            Button("rules", UI_BTN["rules"], pygame.Rect(w * 0.20, h * 0.82, w * 0.14, h * 0.14)),
            Button("settings", UI_BTN["settings"], pygame.Rect(w * 0.83, h * 0.82, w * 0.14, h * 0.14)),
            Button("quit", UI_BTN["quit"], pygame.Rect(w * 0.66, h * 0.82, w * 0.14, h * 0.14)),
            Button("close", UI_BTN["close"], pygame.Rect(w * 0.90, h * 0.03, w * 0.08, h * 0.08)),
        ]

    def overlay_back_button() -> Button:
        w, h = screen.get_width(), screen.get_height()
        return Button("back", UI_BTN["back"], pygame.Rect(w * 0.03, h * 0.03, w * 0.10, h * 0.10))

    def settings_layout() -> Tuple[List[Button], List[Slider]]:
        """
        Matches the Settings mockup:
        - Top row: volume slider, brightness slider
        - Bottom row: back (left), rules/help (center), play/close (right)
        """
        w, h = screen.get_width(), screen.get_height()
        # Sliders placed to mimic mockup proportions
        slider_w = int(w * 0.55)
        slider_h = int(h * 0.045)
        sx = int(w * 0.30)
        vol_y = int(h * 0.30)
        bri_y = int(h * 0.47)
        sliders = [
            Slider("volume", pygame.Rect(sx, vol_y, slider_w, slider_h), volume, (190, 70, 70), (235, 230, 220)),
            Slider("brightness", pygame.Rect(sx, bri_y, slider_w, slider_h), 1.0 - brightness, (70, 120, 170), (235, 230, 220)),
        ]

        back = Button("back", UI_BTN["back"], pygame.Rect(int(w * 0.17), int(h * 0.62), int(w * 0.10), int(w * 0.10)))
        rules = Button("rules", UI_BTN["rules"], pygame.Rect(int(w * 0.43), int(h * 0.60), int(w * 0.12), int(w * 0.12)))
        play = Button("resume", UI_BTN["play"], pygame.Rect(int(w * 0.69), int(h * 0.62), int(w * 0.10), int(w * 0.10)))
        vol_btn_path = UI_BTN["volume_off"] if muted else UI_BTN["volume_on"]
        vol_btn = Button("toggle_mute", vol_btn_path, pygame.Rect(int(w * 0.16), int(h * 0.26), int(w * 0.10), int(w * 0.10)))
        sun_btn = Button("brightness_icon", UI_BTN["settings"], pygame.Rect(int(w * 0.16), int(h * 0.43), int(w * 0.10), int(w * 0.10)))

        return [back, rules, play, vol_btn, sun_btn], sliders

    def pause_buttons(layout: Dict[str, object]) -> List[Button]:
        ui_rect: pygame.Rect = layout["ui"]  # type: ignore[assignment]
        # Menu mockup-like clusters
        btn = 72
        return [
            Button("resume", UI_BTN["play"], pygame.Rect((screen.get_width() - btn) // 2, ui_rect.y - 10, btn, btn)),
            Button("home", UI_BTN["home"], pygame.Rect(ui_rect.x + 12, ui_rect.y + 14, 64, 64)),
            Button("quit", UI_BTN["quit"], pygame.Rect(ui_rect.right - 12 - 72, ui_rect.y + 10, 72, 72)),
        ]

    def play_buttons(layout: Dict[str, object]) -> List[Button]:
        ui_rect: pygame.Rect = layout["ui"]  # type: ignore[assignment]
        return [
            Button("menu", UI_BTN["menu"], pygame.Rect(ui_rect.x + 12, ui_rect.y + 14, 64, 64)),
            Button("home", UI_BTN["home"], pygame.Rect(ui_rect.x + 90, ui_rect.y + 14, 64, 64)),
            Button("quit", UI_BTN["quit"], pygame.Rect(ui_rect.right - 12 - 72, ui_rect.y + 10, 72, 72)),
        ]

    def star_rating(moves: int, par: int) -> int:
        if moves <= par:
            return 3
        if moves <= par + 3:
            return 2
        return 1

    star_img_3 = assets.load("UI and Buttons/star rating.png")
    star_img_2 = assets.load("UI and Buttons/Half Star.png")
    star_img_1 = assets.load("UI and Buttons/Zero star.png")

    def complete_buttons() -> List[Button]:
        w, h = screen.get_width(), screen.get_height()
        return [
            Button("next", UI_BTN["play"], pygame.Rect(w * 0.58, h * 0.75, w * 0.14, h * 0.14)),
            Button("replay", UI_BTN["home"], pygame.Rect(w * 0.28, h * 0.75, w * 0.14, h * 0.14)),
            Button("quit", UI_BTN["quit"], pygame.Rect(w * 0.78, h * 0.75, w * 0.14, h * 0.14)),
        ]

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if screen_state == GameScreen.PLAY:
                        screen_state = GameScreen.PAUSE
                    elif screen_state in (GameScreen.PAUSE, GameScreen.SETTINGS, GameScreen.CONTROLS, GameScreen.RULES, GameScreen.COMPLETE):
                        screen_state = GameScreen.START
                    else:
                        running = False
                elif event.key == pygame.K_r:
                    game.reset()
                elif event.key == pygame.K_g:
                    theme = levels[current_level_idx].theme
                    grid_g, sa_g, sb_g, name_g = generate_level_for_theme(theme=theme)
                    game.load_level(grid=grid_g, start_a=sa_g, start_b=sb_g, theme=theme, level_name=name_g)
                    rebuild_obstacle_sprite_map()
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5):
                    current_level_idx = {
                        pygame.K_1: 0,
                        pygame.K_2: 1,
                        pygame.K_3: 2,
                        pygame.K_4: 3,
                        pygame.K_5: 4,
                    }[event.key]
                    lvl = levels[current_level_idx]
                    game.load_level(
                        grid=lvl.build_grid(),
                        start_a=lvl.start_a,
                        start_b=lvl.start_b,
                        theme=lvl.theme,
                        level_name=f"{lvl.theme} — {lvl.name}",
                    )
                    rebuild_obstacle_sprite_map()
                else:
                    if screen_state == GameScreen.PLAY:
                        d = direction_from_key(event.key)
                        if d is not None:
                            game.step(d)
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1:
                # Some touchpads/mice can be inconsistent about down vs up events,
                # so treat either as a "click" and convert it into a single step.
                pos = getattr(event, "pos", pygame.mouse.get_pos())
                if screen_state == GameScreen.START:
                    for b in start_buttons():
                        if b.hit(pos):
                            if b.key == "play":
                                screen_state = GameScreen.PLAY
                            elif b.key == "settings":
                                screen_state = GameScreen.SETTINGS
                            elif b.key == "controls":
                                screen_state = GameScreen.CONTROLS
                            elif b.key == "rules":
                                screen_state = GameScreen.RULES
                            elif b.key in ("quit", "close"):
                                running = False
                            break
                elif screen_state == GameScreen.SETTINGS:
                    buttons, sliders = settings_layout()
                    # Buttons
                    for b in buttons:
                        if b.hit(pos):
                            if b.key == "back":
                                screen_state = GameScreen.START
                            elif b.key == "rules":
                                screen_state = GameScreen.RULES
                            elif b.key == "resume":
                                screen_state = GameScreen.PLAY
                            elif b.key == "toggle_mute":
                                muted = not muted
                            break
                    # Sliders (start drag)
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        for s in sliders:
                            if s.hit(pos):
                                s.dragging = True
                                s.set_from_pos(pos[0])
                    if event.type == pygame.MOUSEBUTTONUP:
                        for s in sliders:
                            s.dragging = False

                    # Apply values back to state (brightness inverted)
                    for s in sliders:
                        if s.key == "volume":
                            volume = s.value
                        elif s.key == "brightness":
                            brightness = 1.0 - s.value
                elif screen_state in (GameScreen.CONTROLS, GameScreen.RULES):
                    back = overlay_back_button()
                    if back.hit(pos):
                        screen_state = GameScreen.START
                elif screen_state == GameScreen.COMPLETE:
                    for b in complete_buttons():
                        if b.hit(pos):
                            if b.key == "next":
                                current_level_idx = (current_level_idx + 1) % len(levels)
                                lvl = levels[current_level_idx]
                                game.load_level(grid=lvl.build_grid(), start_a=lvl.start_a, start_b=lvl.start_b, theme=lvl.theme, level_name=f"{lvl.theme} — {lvl.name}")
                                rebuild_obstacle_sprite_map()
                                screen_state = GameScreen.PLAY
                            elif b.key == "replay":
                                game.reset()
                                screen_state = GameScreen.PLAY
                            elif b.key == "quit":
                                running = False
                            break
                else:
                    layout = compute_play_layout()
                    if screen_state == GameScreen.PAUSE:
                        for b in pause_buttons(layout):
                            if b.hit(pos):
                                if b.key == "resume":
                                    screen_state = GameScreen.PLAY
                                elif b.key == "home":
                                    game.reset()
                                    screen_state = GameScreen.PLAY
                                elif b.key == "quit":
                                    running = False
                                break
                    else:
                        # PLAY
                        for b in play_buttons(layout):
                            if b.hit(pos):
                                if b.key == "menu":
                                    screen_state = GameScreen.PAUSE
                                elif b.key == "home":
                                    game.reset()
                                elif b.key == "quit":
                                    running = False
                                break
                        else:
                            cell = cell_from_screen(pos)
                            if cell is not None:
                                ref = reference_pos_for_click(game.a.pos, game.b.pos, cell)
                                d = direction_from_click(ref, cell)
                                if d is not None:
                                    game.step(d)

        screen.fill(PALETTE_BG)

        # Auto transition to complete screen when a level is won
        if screen_state == GameScreen.PLAY and game.status == "WON":
            level_completed_idx = current_level_idx
            screen_state = GameScreen.COMPLETE

        if screen_state == GameScreen.START:
            scale_blit_fullscreen(start_bg)
            for b in start_buttons():
                b.draw(screen, assets)
        elif screen_state == GameScreen.SETTINGS:
            scale_blit_fullscreen(settings_bg)
            buttons, sliders = settings_layout()
            for s in sliders:
                s.draw(screen)
            for b in buttons:
                b.draw(screen, assets)
        elif screen_state == GameScreen.RULES:
            scale_blit_fullscreen(rules_bg)
            overlay_back_button().draw(screen, assets)
        elif screen_state == GameScreen.CONTROLS:
            scale_blit_fullscreen(controls_bg)
            overlay_back_button().draw(screen, assets)
        elif screen_state == GameScreen.COMPLETE:
            # Level complete panel with star rating + buttons
            scale_blit_fullscreen(pause_bg)
            idx = level_completed_idx if level_completed_idx is not None else current_level_idx
            par = levels[idx].par_moves
            stars = star_rating(game.move_count, par)
            msg = "Almost There!"
            if stars == 3:
                msg = "Congratulations!"
            elif stars == 2:
                msg = "Great Job!"

            title = font.render(msg, True, PALETTE_TEXT)
            screen.blit(title, ((screen.get_width() - title.get_width()) // 2, int(screen.get_height() * 0.22)))

            # Stars (clear filled vs empty)
            filled = assets.fit("UI and Buttons/star rating.png", (90, 90))
            empty = assets.fit("UI and Buttons/Zero star.png", (90, 90))
            start_x = (screen.get_width() - (90 * 3 + 20 * 2)) // 2
            y = int(screen.get_height() * 0.32)
            for i in range(3):
                img = filled if i < stars else empty
                screen.blit(img, (start_x + i * (90 + 20), y))

            info = font.render(f"Moves: {game.move_count}   Par: {par}   Stars: {stars}", True, PALETTE_TEXT)
            screen.blit(info, ((screen.get_width() - info.get_width()) // 2, int(screen.get_height() * 0.48)))
            for b in complete_buttons():
                b.draw(screen, assets)
        else:
            # PLAY or PAUSE: draw themed room/grid + UI
            layout = compute_play_layout()
            theme_cfg = cfg_for(game.theme)
            grid_rect: pygame.Rect = layout["grid"]  # type: ignore[assignment]
            ui_rect: pygame.Rect = layout["ui"]  # type: ignore[assignment]
            ts = int(layout["tile"])

            # Room-like background behind the grid (cool palette panel)
            pygame.draw.rect(screen, PALETTE_PANEL, grid_rect.inflate(18, 18), border_radius=16)
            pygame.draw.rect(screen, PALETTE_PANEL_EDGE, grid_rect.inflate(18, 18), 2, border_radius=16)

            for y in range(game.grid.height):
                for x in range(game.grid.width):
                    p = (x, y)
                    t = game.grid.tile_at(p)
                    rect = cell_rect(x, y, layout)

                    # Base floor (theme-tinted, cool palette)
                    pygame.draw.rect(screen, theme_cfg.floor_color, rect)
                    pygame.draw.rect(screen, (30, 40, 52), rect, 1)

                    # Theme decorative “room” hints (non-blocking) on empty tiles
                    # Only uses assets from the correct theme folder.
                    if t == Tile.EMPTY:
                        # Light tile patterning for bathroom, parking lines, etc.
                        if game.theme == "Bathroom":
                            if (x + y) % 2 == 0:
                                pygame.draw.rect(screen, (196, 208, 214), rect.inflate(-6, -6), border_radius=6)
                        elif game.theme == "Parking Lot":
                            if x % 3 == 0 and y % 2 == 0:
                                pygame.draw.line(screen, (200, 210, 220), rect.midtop, rect.midbottom, 2)
                        elif game.theme == "Office":
                            if (x + y) % 5 == 0:
                                pygame.draw.rect(screen, (200, 205, 212), rect.inflate(-10, -10), border_radius=8)
                        elif game.theme == "Elevator":
                            if y % 2 == 0:
                                pygame.draw.rect(screen, (208, 214, 224), rect.inflate(-8, -8), border_radius=10)

                    # Goals (theme-correct folder)
                    if t == Tile.GOAL_A:
                        # Cute glow highlight behind goal
                        glow = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
                        pygame.draw.ellipse(glow, (90, 170, 255, 120), glow.get_rect().inflate(-6, -6))
                        screen.blit(glow, rect.topleft)
                        sprite = assets.fit(theme_cfg.goal_a_sprite, (ts, ts))
                        screen.blit(sprite, sprite.get_rect(center=rect.center).topleft)
                    elif t == Tile.GOAL_B:
                        glow = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
                        pygame.draw.ellipse(glow, (200, 120, 220, 120), glow.get_rect().inflate(-6, -6))
                        screen.blit(glow, rect.topleft)
                        sprite = assets.fit(theme_cfg.goal_b_sprite, (ts, ts))
                        screen.blit(sprite, sprite.get_rect(center=rect.center).topleft)

                    # Walls (procedural, cool palette)
                    if t == Tile.WALL:
                        pygame.draw.rect(screen, (40, 52, 68), rect.inflate(-4, -4), border_radius=8)
                        pygame.draw.rect(screen, (20, 28, 38), rect.inflate(-4, -4), 2, border_radius=8)

                    # Obstacles / blockers (max 3 per level; distinct images enforced by obstacle_sprite_map)
                    if t in theme_cfg.obstacle_tiles:
                        sprite_path = game.obstacle_sprite_map.get(p)
                        if sprite_path is None:
                            # Fallback: use the first theme-correct sprite if mapping wasn't built yet.
                            sprite_path = theme_cfg.obstacle_sprites[0] if theme_cfg.obstacle_sprites else None
                        if sprite_path is not None:
                            sprite = assets.fit(sprite_path, (ts, ts))
                            screen.blit(sprite, sprite.get_rect(center=rect.center).topleft)

            # Characters (aspect ratio preserved, elevator-only enforced by theme config)
            a_rect = cell_rect(game.a.pos[0], game.a.pos[1], layout)
            b_rect = cell_rect(game.b.pos[0], game.b.pos[1], layout)
            char_a = assets.fit(theme_cfg.character_a, (ts, ts))
            char_b = assets.fit(theme_cfg.character_b, (ts, ts))
            screen.blit(char_a, char_a.get_rect(center=a_rect.center).topleft)
            screen.blit(char_b, char_b.get_rect(center=b_rect.center).topleft)

            # UI panel (cool office palette)
            pygame.draw.rect(screen, PALETTE_PANEL, ui_rect, border_radius=14)
            pygame.draw.rect(screen, PALETTE_PANEL_EDGE, ui_rect, 2, border_radius=14)

            for b in play_buttons(layout):
                b.draw(screen, assets)

            # Soft themed decorative elements in UI panel (non-blocking)
            accent = {
                "Elevator": (90, 170, 230),
                "Office": (110, 170, 215),
                "Bathroom": (120, 180, 230),
                "Break Room": (120, 170, 215),
                "Parking Lot": (110, 170, 215),
            }.get(game.theme, (110, 170, 215))
            for i in range(7):
                cx = ui_rect.x + 210 + i * 46
                cy = ui_rect.y + 44 + (0 if i % 2 == 0 else 12)
                pygame.draw.circle(screen, accent, (cx, cy), 7)
                pygame.draw.circle(screen, (255, 255, 255), (cx - 3, cy - 3), 2)

            status = f"{game.level_name}   |   Moves: {game.move_count}   |   Par: {levels[current_level_idx].par_moves}   |   (WASD/arrows or click)"
            ui_text = font.render(status, True, PALETTE_TEXT)
            screen.blit(ui_text, (ui_rect.x + 14, ui_rect.y + 98))

            if screen_state == GameScreen.PAUSE:
                # Pause overlay with your background and correct buttons
                bg = pygame.transform.smoothscale(pause_bg, (screen.get_width(), screen.get_height()))
                bg.set_alpha(235)
                screen.blit(bg, (0, 0))
                for b in pause_buttons(layout):
                    b.draw(screen, assets)

        pygame.display.flip()
        clock.tick(60)

        # Apply brightness (dark overlay). 0 = no overlay, 1 = fully black.
        if brightness > 0:
            overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, int(255 * brightness)))
            screen.blit(overlay, (0, 0))
            pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()

