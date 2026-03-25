from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from game.generator import generate_level, random_theme_config
from game.level import Character, Level
from game.levels import static_levels
from game.movement import move_characters
from game.types import Tile, Vec2


@dataclass(slots=True)
class LevelStats:
    completed: bool = False
    best_moves: int | None = None
    best_stars: int | None = None


class GameApp:
    def __init__(self) -> None:
        self.rng = random.Random()

        self.levels: list[Level] = static_levels()
        self.level_idx = 0
        self.level: Level = self.levels[self.level_idx]

        self.a = Character("A", start=self.level.a_start, pos=self.level.a_start)
        self.b = Character("B", start=self.level.b_start, pos=self.level.b_start)

        self.move_count = 0
        self.completed = False

        self.stats: dict[int, LevelStats] = {}

        self.tile_px = 48
        self.pad_px = 14
        self.hud_w_px = 320

        self.screen = pygame.display.set_mode(self._window_size())
        pygame.display.set_caption("9 to 5")
        self.clock = pygame.time.Clock()

        self.font = pygame.font.SysFont("consolas", 18)
        self.font_big = pygame.font.SysFont("consolas", 26, bold=True)

        self.flash_ms = 0
        self.flash_color: tuple[int, int, int] | None = None

    def _window_size(self) -> tuple[int, int]:
        w = self.level.w * self.tile_px + self.pad_px * 2 + self.hud_w_px
        h = self.level.h * self.tile_px + self.pad_px * 2
        return w, h

    def run(self) -> int:
        running = True
        while running:
            dt_ms = self.clock.tick(60)
            self._update_flash(dt_ms)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    running = self._on_keydown(ev.key)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self._on_mouse_click(ev.pos)

            self._draw()
        return 0

    def _update_flash(self, dt_ms: int) -> None:
        if self.flash_ms > 0:
            self.flash_ms = max(0, self.flash_ms - dt_ms)
            if self.flash_ms == 0:
                self.flash_color = None

    def _set_flash(self, rgb: tuple[int, int, int], ms: int = 120) -> None:
        self.flash_color = rgb
        self.flash_ms = ms

    def _reset_level(self) -> None:
        self.a.start = self.level.a_start
        self.b.start = self.level.b_start
        self.a.reset()
        self.b.reset()
        self.move_count = 0
        self.completed = False

    def _load_level(self, idx: int) -> None:
        self.level_idx = max(0, min(idx, len(self.levels) - 1))
        self.level = self.levels[self.level_idx]
        self.screen = pygame.display.set_mode(self._window_size())
        self._reset_level()

    def _generate_and_load(self) -> None:
        cfg = random_theme_config(self.rng)
        lvl = generate_level(self.rng, cfg)
        self.levels.append(lvl)
        self._load_level(len(self.levels) - 1)

    def _on_keydown(self, key: int) -> bool:
        if key == pygame.K_ESCAPE:
            return False
        if key == pygame.K_r:
            self._reset_level()
            return True
        if key == pygame.K_LEFTBRACKET:
            self._load_level(self.level_idx - 1)
            return True
        if key == pygame.K_RIGHTBRACKET:
            self._load_level(self.level_idx + 1)
            return True
        if key == pygame.K_g:
            self._generate_and_load()
            return True

        if self.completed:
            # Allow navigation/reset/generation even when completed, but no moves.
            return True

        direction: str | None = None
        if key in (pygame.K_w, pygame.K_UP):
            direction = "up"
        elif key in (pygame.K_s, pygame.K_DOWN):
            direction = "down"
        elif key in (pygame.K_a, pygame.K_LEFT):
            direction = "left"
        elif key in (pygame.K_d, pygame.K_RIGHT):
            direction = "right"

        if direction is not None:
            self._step(direction)
        return True

    def _on_mouse_click(self, pos_px: tuple[int, int]) -> None:
        if self.completed:
            return
        grid_p = self._px_to_grid(pos_px)
        if grid_p is None:
            return
        dx = grid_p.x - self.a.pos.x
        dy = grid_p.y - self.a.pos.y
        if dx == 0 and dy == 0:
            return
        if abs(dx) > abs(dy):
            direction = "right" if dx > 0 else "left"
        else:
            direction = "down" if dy > 0 else "up"
        self._step(direction)

    def _step(self, direction: str) -> None:
        step = move_characters(self.level, self.a.pos, self.b.pos, direction)
        if step.fell_off:
            self._set_flash((220, 70, 70), ms=220)
            self._reset_level()
            return

        if step.overlapped_prevented:
            self._set_flash((230, 190, 70), ms=120)

        self.a.pos = step.a_to
        self.b.pos = step.b_to
        self.move_count += 1

        if self.level.tile_at(self.a.pos) == Tile.GOAL_A and self.level.tile_at(self.b.pos) == Tile.GOAL_B:
            self.completed = True
            self._set_flash((70, 200, 120), ms=250)
            self._record_completion()

    def _record_completion(self) -> None:
        stars = self._compute_stars()
        st = self.stats.get(self.level_idx) or LevelStats()
        st.completed = True
        st.best_moves = self.move_count if st.best_moves is None else min(st.best_moves, self.move_count)
        st.best_stars = stars if st.best_stars is None else max(st.best_stars, stars)
        self.stats[self.level_idx] = st

    def _compute_stars(self) -> int:
        if not self.completed:
            return 0
        if self.level.par_moves is None:
            return 1
        if self.move_count <= self.level.par_moves:
            return 3
        if self.move_count <= self.level.par_moves + 3:
            return 2
        return 1

    def _grid_origin_px(self) -> tuple[int, int]:
        return (self.pad_px, self.pad_px)

    def _grid_rect_px(self) -> pygame.Rect:
        x0, y0 = self._grid_origin_px()
        return pygame.Rect(x0, y0, self.level.w * self.tile_px, self.level.h * self.tile_px)

    def _px_to_grid(self, pos_px: tuple[int, int]) -> Vec2 | None:
        gx0, gy0 = self._grid_origin_px()
        x, y = pos_px
        if x < gx0 or y < gy0:
            return None
        x -= gx0
        y -= gy0
        if x >= self.level.w * self.tile_px or y >= self.level.h * self.tile_px:
            return None
        return Vec2(x // self.tile_px, y // self.tile_px)

    def _theme_palette(self) -> dict[str, tuple[int, int, int]]:
        # Background / tile accents per theme.
        t = self.level.theme
        if t == "Elevator":
            return {"bg": (18, 20, 26), "floor": (42, 45, 58)}
        if t == "Office":
            return {"bg": (17, 23, 20), "floor": (40, 56, 46)}
        if t == "Bathroom":
            return {"bg": (18, 22, 24), "floor": (44, 54, 58)}
        if t == "Break Room":
            return {"bg": (24, 19, 18), "floor": (62, 44, 40)}
        if t == "Parking Lot":
            return {"bg": (16, 16, 18), "floor": (46, 46, 52)}
        return {"bg": (18, 18, 22), "floor": (48, 48, 56)}

    def _draw(self) -> None:
        pal = self._theme_palette()
        self.screen.fill(pal["bg"])

        self._draw_grid(pal)
        self._draw_hud()

        if self.flash_color is not None:
            overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
            alpha = 90 if self.flash_ms > 0 else 0
            overlay.fill((*self.flash_color, alpha))
            self.screen.blit(overlay, (0, 0))

        pygame.display.flip()

    def _draw_grid(self, pal: dict[str, tuple[int, int, int]]) -> None:
        x0, y0 = self._grid_origin_px()

        # Tiles
        for y in range(self.level.h):
            for x in range(self.level.w):
                t = self.level.grid[y][x]
                r = pygame.Rect(x0 + x * self.tile_px, y0 + y * self.tile_px, self.tile_px, self.tile_px)

                base = pal["floor"]
                if t == Tile.WALL:
                    base = (80, 84, 96)
                elif t == Tile.BLOCKER:
                    base = (110, 92, 60)
                elif t == Tile.GOAL_A:
                    base = (68, 120, 210)
                elif t == Tile.GOAL_B:
                    base = (190, 90, 210)
                elif t == Tile.HAZARD:
                    base = (170, 55, 55)
                elif t == Tile.INTERACTIVE:
                    base = (55, 140, 120)

                pygame.draw.rect(self.screen, base, r, border_radius=6)
                pygame.draw.rect(self.screen, (10, 10, 12), r, width=2, border_radius=6)

        # Characters
        def draw_char(p: Vec2, color: tuple[int, int, int], label: str) -> None:
            r = pygame.Rect(
                x0 + p.x * self.tile_px + 6,
                y0 + p.y * self.tile_px + 6,
                self.tile_px - 12,
                self.tile_px - 12,
            )
            pygame.draw.rect(self.screen, color, r, border_radius=10)
            txt = self.font_big.render(label, True, (10, 10, 12))
            self.screen.blit(txt, txt.get_rect(center=r.center))

        draw_char(self.a.pos, (120, 175, 255), "A")
        draw_char(self.b.pos, (220, 135, 255), "B")

        # Grid border
        pygame.draw.rect(self.screen, (10, 10, 12), self._grid_rect_px(), width=3, border_radius=10)

    def _draw_hud(self) -> None:
        w, h = self.screen.get_size()
        hud_x = w - self.hud_w_px
        panel = pygame.Rect(hud_x, 0, self.hud_w_px, h)
        pygame.draw.rect(self.screen, (12, 12, 14), panel)
        pygame.draw.line(self.screen, (30, 30, 36), (hud_x, 0), (hud_x, h), 2)

        y = 18
        def line(text: str, big: bool = False, color: tuple[int, int, int] = (235, 235, 240)) -> None:
            nonlocal y
            f = self.font_big if big else self.font
            surf = f.render(text, True, color)
            self.screen.blit(surf, (hud_x + 16, y))
            y += surf.get_height() + (10 if big else 6)

        line("9 to 5", big=True)
        line(f"Level {self.level_idx + 1}/{len(self.levels)}")
        line(f"Theme: {self.level.theme}")
        y += 8

        line(f"Moves: {self.move_count}", color=(240, 240, 255))
        if self.level.par_moves is not None:
            line(f"Par: {self.level.par_moves}", color=(210, 210, 220))
        if self.completed:
            stars = self._compute_stars()
            line(f"Completed: {stars} star(s)", color=(90, 220, 140))
            line("Press ] for next level", color=(210, 210, 220))
        y += 14

        st = self.stats.get(self.level_idx)
        if st and st.completed:
            line("Best:", color=(210, 210, 220))
            if st.best_moves is not None:
                line(f"- Moves: {st.best_moves}", color=(210, 210, 220))
            if st.best_stars is not None:
                line(f"- Stars: {st.best_stars}", color=(210, 210, 220))
            y += 8

        line("Controls", big=True)
        line("WASD / Arrows: move")
        line("Mouse click: move (from A)")
        line("R: reset (no penalty)")
        line("[ / ]: prev / next")
        line("G: generate level")
        line("Esc: quit")

