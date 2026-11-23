"""Sala de testes estática (sandbox) das Etapas 1 a 5.

Será substituída pelo gerador de setores (chunk_gen.py) na Etapa 6. A
interface pública (bounds, spawn, resolve_circle, visible_tiles) é a mesma
que o gerador de setores deverá oferecer.

Legenda do mapa:
    #  parede (bloqueia sempre)
    o  obstáculo baixo (bloqueia andando; pode ser pulado com Espaço)
    .  chão livre
    P  posição inicial do jogador
"""
import pygame

import config
from src.world.collision import circle_rect_push, resolve_circle_vs_rects

WALL = "#"
LOW_OBSTACLE = "o"
FLOOR = "."
SPAWN = "P"

ROOM_LAYOUT = [
    "########################################",
    "#......................#...............#",
    "#..P...................#...............#",
    "#......................#....######.....#",
    "#.....####.............#....#....#.....#",
    "#.....####.............#....#....#.....#",
    "#................................#.....#",
    "#......................................#",
    "#.............#........#...............#",
    "#.............#........#.....#.........#",
    "#.............#........#.....#.........#",
    "#.........#####........#.....#.........#",
    "#......................#...............#",
    "#......................#....######.....#",
    "#......................#...............#",
    "#......................................#",
    "#oooooooooooooooooooooooooooooooooooooo#",
    "#......................................#",
    "#...##.....##.....##.....##.....##.....#",
    "#......................................#",
    "#......................................#",
    "#.....#########............#.....#.....#",
    "#.....#.......#............#.....#.....#",
    "#.............#..................#.....#",
    "#......................................#",
    "########################################",
]


class TestRoom:
    def __init__(self, layout=ROOM_LAYOUT):
        widths = {len(row) for row in layout}
        if len(widths) != 1:
            raise ValueError("Todas as linhas do mapa precisam ter o mesmo tamanho")

        self.tile_size = config.TILE_SIZE
        self.rows = len(layout)
        self.cols = widths.pop()
        self.width = self.cols * self.tile_size
        self.height = self.rows * self.tile_size
        self.bounds = pygame.Rect(0, 0, self.width, self.height)

        self.spawn = pygame.Vector2(self.width / 2, self.height / 2)
        self.tiles = []
        for row_index, row in enumerate(layout):
            if SPAWN in row:
                col_index = row.index(SPAWN)
                self.spawn = pygame.Vector2(
                    (col_index + 0.5) * self.tile_size,
                    (row_index + 0.5) * self.tile_size,
                )
                row = row.replace(SPAWN, FLOOR)
            self.tiles.append(row)

    # ------------------------------------------------------------------
    # Consulta de tiles
    # ------------------------------------------------------------------
    def tile_at(self, col: int, row: int) -> str:
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.tiles[row][col]
        return WALL  # fora do mapa é sempre sólido

    def tile_rect(self, col: int, row: int) -> pygame.Rect:
        size = self.tile_size
        return pygame.Rect(col * size, row * size, size, size)

    def _tile_range(self, area: pygame.Rect):
        size = self.tile_size
        first_col = area.left // size
        last_col = (area.right - 1) // size
        first_row = area.top // size
        last_row = (area.bottom - 1) // size
        return first_col, last_col, first_row, last_row

    def solid_rects_near(self, center: pygame.Vector2, radius: float, include_low: bool):
        """Retângulos sólidos que podem tocar um círculo neste ponto."""
        margin = int(radius) + 2
        area = pygame.Rect(int(center.x) - margin, int(center.y) - margin, margin * 2, margin * 2)
        first_col, last_col, first_row, last_row = self._tile_range(area)
        rects = []
        for row in range(first_row, last_row + 1):
            for col in range(first_col, last_col + 1):
                kind = self.tile_at(col, row)
                if kind == WALL or (include_low and kind == LOW_OBSTACLE):
                    rects.append(self.tile_rect(col, row))
        return rects

    def circle_collides(self, center: pygame.Vector2, radius: float, include_low: bool = True) -> bool:
        """Verdadeiro se o círculo sobrepõe algum sólido (sem corrigir a posição)."""
        return any(
            circle_rect_push(center, radius, rect) is not None
            for rect in self.solid_rects_near(center, radius, include_low)
        )

    def resolve_circle(self, center: pygame.Vector2, radius: float, include_low: bool = True):
        """Corrige a posição de um círculo contra o mapa. Devolve as normais tocadas."""
        rects = self.solid_rects_near(center, radius, include_low)
        return resolve_circle_vs_rects(center, radius, rects)

    def visible_tiles(self, view: pygame.Rect):
        """Gera (rect, tipo) dos tiles não vazios dentro da área visível."""
        first_col, last_col, first_row, last_row = self._tile_range(view)
        for row in range(max(first_row, 0), min(last_row, self.rows - 1) + 1):
            for col in range(max(first_col, 0), min(last_col, self.cols - 1) + 1):
                kind = self.tiles[row][col]
                if kind != FLOOR:
                    yield self.tile_rect(col, row), kind
