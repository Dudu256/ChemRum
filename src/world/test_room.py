"""Sala de testes estática (sandbox) das Etapas 1 a 5.

Será substituída pelo gerador de setores (chunk_gen.py) na Etapa 6. A
interface pública (bounds, spawn, resolve_circle, visible_tiles, floor_at,
movement_factor_at, interactables) é a mesma que o gerador de setores
deverá oferecer.

Legenda do mapa:
    #  parede (bloqueia sempre)
    o  obstáculo baixo (bloqueia andando; pode ser pulado com Espaço)
    .  chão livre
    P  posição inicial do jogador

Cadeia de desafios das Etapas 3 e 4 (mini tool-gating):
    escombros (CaCO3), bancada (NaHCO3) ou desentupidor (NaOH)
    -> neutraliza a poça de H2SO4
    -> farmácia com produtos de limpeza (HCl) -> dissolve a grade oxidada
    -> sucata + maçarico -> decapagem com H2SO4 da bateria = +1 armadura
    -> maçarico abre a porta do cofre (fechadura térmica) -> mais sucata
       e outra bateria = segunda placa de armadura
    Paralelo: carvão ativado + NaOH = filtro de gás -> HCl extra dentro da
    nuvem de cloro.
"""
import pygame

import config
from src.entities.interactables import (
    AcidPuddle, BearTrap, CollectionPoint, LockedDoor, RustedGrate, ToxicCloud,
)
from src.entities.zombie import Zombie
from src.systems.chemistry import ItemDatabase
from src.world.collision import circle_circle_push, circle_rect_push, resolve_circle_vs_rects

WALL = "#"
LOW_OBSTACLE = "o"
FLOOR = "."
SPAWN = "P"

ROOM_LAYOUT = [
    "########################################",
    "#......................#......#........#",
    "#..P...................#......#........#",
    "#......................#......#........#",
    "#.....####.............#......#........#",
    "#.....####.............#......####.#####",
    "#......................................#",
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
    "#...##.....##.....##.....##............#",
    "#......................................#",
    "#..............................#########",
    "#.....#########..........#######.......#",
    "#.....#.......#........................#",
    "#.....####.####..........#######.......#",
    "#..............................#.......#",
    "########################################",
]

# Matriz de pisos (Roteiro Etapa 2): zonas em tiles (piso, coluna, linha,
# largura, altura), aplicadas em ordem sobre o piso padrão (concreto).
FLOOR_ZONES = [
    ("dirt", 1, 1, 11, 7),       # área inicial: terra batida
    ("grass", 12, 1, 11, 7),     # grama alta (com armadilhas escondidas)
    ("metal", 12, 8, 11, 8),     # chapas metálicas
    ("metal", 24, 14, 15, 2),    # faixa de chapas na área da direita
    ("metal", 31, 1, 8, 4),      # depósito trancado pela grade
    ("grass", 1, 17, 38, 8),     # área de baixo: grama alta
    ("dirt", 1, 19, 38, 2),      # trilha de terra cortando a grama
    ("concrete", 25, 21, 14, 4), # corredor da poça e farmácia
    ("concrete", 7, 22, 7, 1),   # cofre trancado pela porta térmica
]

# Perigos (centro em tiles; podem ter frações).
BEAR_TRAPS = [(16.5, 3.5), (20.5, 6.5), (8.5, 17.5), (22.5, 23.5), (30.5, 17.5)]
TOXIC_CLOUDS = [((5.5, 13.5), 55), ((35.5, 11.5), 60)]  # (centro, raio em px)

# Pontos de coleta contextuais (id da fonte em items.json, centro em tiles).
COLLECTION_POINTS = [
    ("escombros", (8.5, 2.5)),
    ("escombros", (4.5, 10.5)),
    ("babosa", (13.5, 5.5)),
    ("babosa", (5.5, 23.5)),
    ("bateria", (20.5, 9.5)),
    ("bancada_farmacia", (36.5, 7.5)),
    ("produtos_limpeza", (34.5, 21.5)),   # dentro da farmácia (atrás da poça)
    ("produtos_limpeza", (36.5, 23.5)),
    ("sucata_metalica", (32.5, 2.5)),     # dentro do depósito (atrás da grade)
    ("caixa_ferramentas", (37.5, 2.5)),
    ("galao_agua", (2.5, 21.5)),          # água para resfriar a fechadura
    ("fogueira_apagada", (2.5, 9.5)),     # carvão ativado (filtro de gás)
    ("desentupidor", (9.5, 13.5)),        # NaOH (filtro de gás ou neutralização)
    ("produtos_limpeza", (35.5, 11.5)),   # no centro da nuvem de cloro: exige filtro
    ("sucata_metalica", (8.5, 22.5)),     # dentro do cofre (atrás da porta térmica)
    ("bateria", (12.5, 22.5)),
]

# Barreiras químicas: (centro em tiles, raio px, mols de H2SO4) e (tile, mols de Fe2O3).
ACID_PUDDLES = [((28.5, 22.5), 80, 2)]
RUSTED_GRATES = [((34, 5), 1)]

# Portas com fechadura térmica (tile).
LOCKED_DOORS = [(10, 23)]

# Árvores (centro em tiles, raio do tronco em px): bloqueiam passagem e visão.
TREES = [((14.5, 2.5), 18), ((18.5, 4.5), 20), ((21.5, 2.0), 16), ((16.5, 22.5), 18), ((28.5, 18.5), 17)]

# Zumbis patrulheiros: rota de pontos em tiles (o primeiro ponto é o nascimento).
ZOMBIES = [
    [(13.5, 9.5), (21.5, 9.5), (21.5, 14.5), (13.5, 14.5)],   # área das chapas metálicas
    [(25.5, 7.5), (33.5, 7.5), (33.5, 12.5), (26.5, 12.5)],   # área da direita
    [(3.5, 19.5), (22.5, 19.5), (22.5, 17.5), (3.5, 17.5)],   # trilha de terra, embaixo
]


class TestRoom:
    def __init__(self, layout=ROOM_LAYOUT, floor_zones=FLOOR_ZONES, items: ItemDatabase = None):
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

        self.floor = [[config.DEFAULT_FLOOR] * self.cols for _ in range(self.rows)]
        for material, col, row, width, height in floor_zones:
            if material not in config.FLOOR_TYPES:
                raise ValueError(f"Piso desconhecido: {material}")
            for r in range(row, min(row + height, self.rows)):
                for c in range(col, min(col + width, self.cols)):
                    self.floor[r][c] = material

        size = self.tile_size
        self.trees = [(pygame.Vector2(x * size, y * size), radius) for (x, y), radius in TREES]
        self.interactables = self._build_interactables(items or ItemDatabase())
        self.zombies = []
        for route in ZOMBIES:
            points = [(x * size, y * size) for x, y in route]
            self.zombies.append(Zombie(points[0], points))  # nasce no primeiro ponto da rota

    def _build_interactables(self, items: ItemDatabase) -> list:
        size = self.tile_size
        objects = []
        for x, y in BEAR_TRAPS:
            objects.append(BearTrap((x * size, y * size)))
        for (x, y), radius in TOXIC_CLOUDS:
            objects.append(ToxicCloud((x * size, y * size), radius))
        for source_id, (x, y) in COLLECTION_POINTS:
            source = items.source(source_id)
            main_item = next(iter(source["gives"]))
            objects.append(CollectionPoint((x * size, y * size), source_id, source, items.item_class(main_item)))
        for (x, y), radius, mols in ACID_PUDDLES:
            objects.append(AcidPuddle((x * size, y * size), radius, mols))
        for (col, row), mols in RUSTED_GRATES:
            objects.append(RustedGrate(self.tile_rect(col, row), mols))
        for col, row in LOCKED_DOORS:
            objects.append(LockedDoor(self.tile_rect(col, row)))
        return objects

    # ------------------------------------------------------------------
    # Pisos
    # ------------------------------------------------------------------
    def floor_at(self, pos) -> str:
        col = int(pos[0] // self.tile_size)
        row = int(pos[1] // self.tile_size)
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.floor[row][col]
        return config.DEFAULT_FLOOR

    def floor_coefficient_at(self, pos) -> float:
        return config.FLOOR_TYPES[self.floor_at(pos)]["k"]

    def movement_factor_at(self, pos) -> float:
        """Multiplicador de velocidade imposto pelo cenário (ex.: poça de ácido)."""
        return min((obj.movement_factor(pos) for obj in self.interactables), default=1.0)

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
        return self.tile_at(col, row) == WALL

    def vision_circles(self):
        return self.trees

    def vision_rects(self):
        """Estruturas dinâmicas que bloqueiam a visão (portas fechadas; grades não)."""
        return [obj.blocking_rect for obj in self.interactables
                if getattr(obj, "blocks_vision", False) and obj.blocking_rect is not None]

    def nav_passable(self, col: int, row: int) -> bool:
        """Tile por onde um zumbi consegue andar (não pula entulho)."""
        if self.tile_at(col, row) in (WALL, LOW_OBSTACLE):
            return False
        rect = self.tile_rect(col, row)
        if any(obj.blocking_rect is not None and obj.blocking_rect.colliderect(rect) for obj in self.interactables):
            return False
        center = pygame.Vector2(rect.center)
        return all(c.distance_to(center) >= r + config.ZOMBIE_RADIUS * 0.5 for c, r in self.trees)

    def visible_tiles(self, view: pygame.Rect):
        """Gera (rect, tipo) dos tiles não vazios dentro da área visível."""
        first_col, last_col, first_row, last_row = self._tile_range(view)
        for row in range(max(first_row, 0), min(last_row, self.rows - 1) + 1):
            for col in range(max(first_col, 0), min(last_col, self.cols - 1) + 1):
                kind = self.tiles[row][col]
                if kind != FLOOR:
                    yield self.tile_rect(col, row), kind
