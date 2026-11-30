"""Base comum dos mundos em grade (sala de testes e setores infinitos).

Concentra tudo o que depende só de "qual tile há em (coluna, linha)":
colisão deslizante, raycasting, navegação dos zumbis e tiles visíveis.
As subclasses implementam:
    tile_at(col, row) -> str        tipo do tile (fora do mapa = parede)
    floor_at(pos) -> str            chave do piso em config.FLOOR_TYPES
    interactables, trees, zombies   objetos ativos do mundo
    bounds                          retângulo do mundo carregado
    floor_chunks()                  pedaços de piso para pré-renderizar
"""
import pygame

import config
from src.world.collision import circle_circle_push, circle_rect_push, resolve_circle_vs_rects

WALL = "#"
CAR = "c"            # carcaça de carro: sólida e opaca
SHELF = "h"          # prateleira de farmácia/loja: sólida e opaca
MACHINE = "m"        # maquinário de fábrica: sólido e opaco
TANK = "k"           # silo/tanque: sólido e opaco
FENCE = "f"          # cerca de arame: sólida, mas dá para ver através dela
LOW_OBSTACLE = "o"   # tronco caído: bloqueia andando, pode ser pulado, não bloqueia a visão
RUBBLE = "r"         # monte de escombros: baixo (pulável)
BARREL = "b"         # tambor químico: baixo (pulável)
FLOOR = "."
SPAWN = "P"

SOLID_TILES = {WALL, CAR, SHELF, MACHINE, TANK, FENCE}
OPAQUE_TILES = {WALL, CAR, SHELF, MACHINE, TANK}
LOW_TILES = {LOW_OBSTACLE, RUBBLE, BARREL}


class GridWorld:
    tile_size = config.TILE_SIZE
    interactables = []
    trees = []
    zombies = []

    # ------------------------------------------------------------------
    # Interface das subclasses
    # ------------------------------------------------------------------
    def tile_at(self, col: int, row: int) -> str:
        raise NotImplementedError

    def floor_at(self, pos) -> str:
        raise NotImplementedError

    def sector_index_at(self, pos) -> int:
        return 1

    # --- save/load (Etapa 7) --------------------------------------------
    def export_state(self) -> dict:
        """Estado mutável dos objetos (a geometria é refeita a partir dos dados)."""
        return {"objects": [obj.save_state() for obj in self.interactables]}

    def import_state(self, data: dict) -> None:
        for obj, state in zip(self.interactables, data.get("objects", [])):
            obj.load_state(state)

    # ------------------------------------------------------------------
    # Consultas de tiles e pisos
    # ------------------------------------------------------------------
    def tile_rect(self, col: int, row: int) -> pygame.Rect:
        size = self.tile_size
        return pygame.Rect(col * size, row * size, size, size)

    def _tile_range(self, area: pygame.Rect):
        size = self.tile_size
        return area.left // size, (area.right - 1) // size, area.top // size, (area.bottom - 1) // size

    def floor_coefficient_at(self, pos) -> float:
        return config.FLOOR_TYPES[self.floor_at(pos)]["k"]

    def movement_factor_at(self, pos) -> float:
        """Multiplicador de velocidade imposto pelo cenário (ex.: poça de ácido)."""
        return min((obj.movement_factor(pos) for obj in self.interactables), default=1.0)

    def visible_tiles(self, view: pygame.Rect):
        """Gera (rect, tipo) dos tiles não vazios dentro da área visível."""
        first_col, last_col, first_row, last_row = self._tile_range(view)
        for row in range(first_row, last_row + 1):
            for col in range(first_col, last_col + 1):
                kind = self.tile_at(col, row)
                if kind != FLOOR:
                    yield self.tile_rect(col, row), kind

    # ------------------------------------------------------------------
    # Colisão
    # ------------------------------------------------------------------
    def solid_rects_near(self, center: pygame.Vector2, radius: float, include_low: bool):
        """Retângulos sólidos que podem tocar um círculo neste ponto."""
        margin = int(radius) + 2
        area = pygame.Rect(int(center.x) - margin, int(center.y) - margin, margin * 2, margin * 2)
        first_col, last_col, first_row, last_row = self._tile_range(area)
        rects = []
        for row in range(first_row, last_row + 1):
            for col in range(first_col, last_col + 1):
                kind = self.tile_at(col, row)
                if kind in SOLID_TILES or (include_low and kind in LOW_TILES):
                    rects.append(self.tile_rect(col, row))
        for obj in self.interactables:  # grades e portas trancadas
            blocking = obj.blocking_rect
            if blocking is not None and blocking.colliderect(area):
                rects.append(blocking)
        return rects

    def solid_circles_near(self, center: pygame.Vector2, radius: float):
        """Troncos de árvore que podem tocar um círculo neste ponto."""
        return [(c, r) for c, r in self.trees if c.distance_to(center) < r + radius + 2]

    def circle_collides(self, center: pygame.Vector2, radius: float, include_low: bool = True) -> bool:
        """Verdadeiro se o círculo sobrepõe algum sólido (sem corrigir a posição)."""
        if any(circle_circle_push(center, radius, c, r) is not None for c, r in self.solid_circles_near(center, radius)):
            return True
        return any(
            circle_rect_push(center, radius, rect) is not None
            for rect in self.solid_rects_near(center, radius, include_low)
        )

    def resolve_circle(self, center: pygame.Vector2, radius: float, include_low: bool = True):
        """Corrige a posição de um círculo contra o mapa. Devolve as normais tocadas."""
        rects = self.solid_rects_near(center, radius, include_low)
        return resolve_circle_vs_rects(center, radius, rects, circles=self.solid_circles_near(center, radius))

    # ------------------------------------------------------------------
    # Visão (raycasting) e navegação dos zumbis
    # ------------------------------------------------------------------
    def is_opaque(self, col: int, row: int) -> bool:
        return self.tile_at(col, row) in OPAQUE_TILES

    def vision_circles(self):
        smoke = getattr(self, "smoke", None)   # bombas de fumaça acesas (SmokeBombs do jogo)
        return self.trees + smoke.circles() if smoke is not None else self.trees

    def vision_rects(self):
        """Estruturas dinâmicas que bloqueiam a visão (portas fechadas; grades não)."""
        return [obj.blocking_rect for obj in self.interactables
                if getattr(obj, "blocks_vision", False) and obj.blocking_rect is not None]

    def nav_passable(self, col: int, row: int) -> bool:
        """Tile por onde um zumbi consegue andar (não pula entulho)."""
        if self.tile_at(col, row) in SOLID_TILES | LOW_TILES:
            return False
        rect = self.tile_rect(col, row)
        if any(obj.blocking_rect is not None and obj.blocking_rect.colliderect(rect) for obj in self.interactables):
            return False
        center = pygame.Vector2(rect.center)
        return all(c.distance_to(center) >= r + config.ZOMBIE_RADIUS * 0.5 for c, r in self.trees)
