"""Geração procedural contínua por setores (GDD §4 e Roteiro Etapa 6).

Estrutura de um setor (42 x 24 tiles), sempre ligado ao seguinte pela
direita, sem telas de carregamento:

    cols 0-5   faixa do portão: corredor na linha 6 com o GARGALO do setor
    cols 6-41  grade de 3 x 2 células (12 x 12) conectadas por passagens

    ######|###########|###########|##########
    ......G  célula    =  célula   =  célula  ->  próximo setor
    ######|###########|###########|##########

Cada célula tem uma "cruz" livre (linha e coluna centrais) que liga suas
passagens: isso garante a conectividade. Os quatro quadrantes em volta da
cruz recebem desafios, coletas e decoração conforme o bioma.

Tool-gating (regra do GDD): o gargalo do Setor N+1 fica na entrada dele, e
os reagentes para vencê-lo são colocados como RECOMPENSA dos desafios
secundários do Setor N. Cada setor gerado é verificado por busca em
largura (BFS); se algo ficar inalcançável, o setor é gerado de novo.

Biomas: floresta (1) e rodovia (2) -> subúrbio/farmácias (3-4) -> zona
industrial (5+). Zumbis só a partir do Setor 3.
"""
import math
import random
from collections import deque
from dataclasses import dataclass, field

import pygame

import config
from src.entities.interactables import AcidPuddle, BearTrap, CollectionPoint, LockedDoor, RustedGrate, ToxicCloud
from src.entities.zombie import Zombie
from src.world.grid_world import CAR, FLOOR, LOW_OBSTACLE, SOLID_TILES, WALL, GridWorld

COLS, ROWS = config.SECTOR_COLS, config.SECTOR_ROWS
STRIP, CELL, MAIN_ROW = config.SECTOR_GATE_STRIP, config.SECTOR_CELL, config.SECTOR_MAIN_ROW
T = config.TILE_SIZE

FOREST, HIGHWAY, SUBURB, INDUSTRIAL = "floresta", "rodovia", "suburbio", "industrial"
SECTOR_NAMES = {1: "FLORESTA DENSA", 2: "RODOVIA ABANDONADA", 3: "RUÍNAS RESIDENCIAIS", 4: "FARMÁCIAS DO SUBÚRBIO"}
INDUSTRIAL_NAMES = ["ZONA INDUSTRIAL PERIFÉRICA", "COMPLEXO QUÍMICO", "PÁTIO DE TANQUES", "REFINARIA ABANDONADA"]

GATE_ACID, GATE_GRATE, GATE_DOOR = "acid", "grate", "door"

# De onde vem cada item (id da fonte em items.json), para as coletas geradas.
ITEM_SOURCE = {
    "CaCO3": "escombros", "NaHCO3": "bancada_farmacia", "NaOH": "desentupidor", "HCl": "produtos_limpeza",
    "H2SO4": "bateria", "macarico": "caixa_ferramentas", "H2O": "galao_agua", "carvao_ativado": "fogueira_apagada",
    "extrato_vegetal": "babosa", "C2H5OH": "bancada_farmacia", "H2O2": "bancada_farmacia", "sucata": "sucata_metalica",
}

# Linhas das células e a linha central ("cruz") de cada uma.
CELL_ROWS = [(1, 11, MAIN_ROW), (13, 22, 17)]


def biome_for(index: int) -> str:
    if index == 1:
        return FOREST
    if index == 2:
        return HIGHWAY
    if index <= 4:
        return SUBURB
    return INDUSTRIAL


def sector_name(index: int) -> str:
    return SECTOR_NAMES.get(index) or INDUSTRIAL_NAMES[(index - 5) % len(INDUSTRIAL_NAMES)]


def cell_bounds(ci: int, cj: int):
    """(c0, r0, c1, r1, coluna central, linha central) do interior de uma célula."""
    c0 = STRIP + CELL * ci + 1
    c1 = min(c0 + CELL - 2, COLS - 2)
    r0, r1, center_row = CELL_ROWS[cj]
    return c0, r0, c1, r1, c0 + 5, center_row


@dataclass
class GatePlan:
    kind: str
    mols: float = 0.0
    solution: dict = field(default_factory=dict)   # item -> quantidade necessária


@dataclass
class Quadrant:
    cell: tuple
    c0: int
    r0: int
    c1: int
    r1: int
    above: bool   # acima da linha central da célula
    left: bool    # à esquerda da coluna central

    @property
    def w(self):
        return self.c1 - self.c0 + 1

    @property
    def h(self):
        return self.r1 - self.r0 + 1

    @property
    def center_tile(self):
        return self.c0 + self.w // 2, self.r0 + self.h // 2

    def tiles(self):
        return [(c, r) for r in range(self.r0, self.r1 + 1) for c in range(self.c0, self.c1 + 1)]


@dataclass
class Sector:
    index: int
    name: str
    biome: str
    origin_col: int
    tiles: list
    floor: list
    interactables: list
    trees: list
    zombies: list
    spawn: pygame.Vector2 = None
    gate: object = None

    @property
    def origin_px(self):
        return self.origin_col * T, 0


# ----------------------------------------------------------------------
# Gerador
# ----------------------------------------------------------------------
class SectorGenerator:
    def __init__(self, seed: int, chemistry):
        self.seed = seed
        self.chemistry = chemistry
        self.items = chemistry.items
        self._gates = {}

    # --- Planejamento dos gargalos ------------------------------------
    def gate_plan(self, index: int) -> GatePlan:
        """Gargalo na entrada do Setor `index` (determinístico pela semente)."""
        if index < 2:
            return None
        if index in self._gates:
            return self._gates[index]
        rng = random.Random(f"{self.seed}:gate:{index}")
        if index == 2:
            kind, mols = GATE_ACID, 2
        elif index == 3:
            kind, mols = GATE_GRATE, 1
        elif index == 4:
            kind, mols = GATE_DOOR, 0
        else:
            kind = rng.choice([GATE_ACID, GATE_GRATE, GATE_DOOR])
            mols = {GATE_ACID: min(2 + (index - 5) // 2, 4), GATE_GRATE: 1 if index < 8 else 1.5, GATE_DOOR: 0}[kind]

        if kind == GATE_ACID:
            # A base disponível depende do bioma onde ela será encontrada (setor anterior).
            base = {FOREST: "CaCO3", HIGHWAY: "CaCO3", SUBURB: "NaHCO3"}.get(biome_for(index - 1))
            base = base or rng.choice(["NaOH", "CaCO3"])
            solution = {base: self._per_mol("acid_puddle", base, mols)}
        elif kind == GATE_GRATE:
            solution = {"HCl": self._per_mol("rusted_grate", "HCl", mols)}
        else:
            solution = {"macarico": 1}
        plan = GatePlan(kind, mols, solution)
        self._gates[index] = plan
        return plan

    def _per_mol(self, target_kind: str, item_id: str, mols: float) -> int:
        recipe = next(r for r in self.chemistry.recipes_for_target(target_kind) if item_id in r.reagents)
        return math.ceil(recipe.reagents[item_id] * mols)

    def torch_owned_by(self, index: int) -> bool:
        """O jogador já passou por alguma porta térmica até este setor (logo, tem maçarico)."""
        return any(self.gate_plan(k).kind == GATE_DOOR for k in range(2, index + 1))

    # --- Geração com validação ----------------------------------------
    def generate(self, index: int) -> Sector:
        for attempt in range(30):
            rng = random.Random(f"{self.seed}:sector:{index}:{attempt}")
            try:
                sector = _SectorBuilder(self, index, rng).build()
            except _Retry:
                continue
            if validate_sector(sector):
                return sector
        raise RuntimeError(f"Não foi possível gerar um setor válido ({index})")


class _Retry(Exception):
    """Tentativa de geração descartada (sem espaço para um desafio)."""


def _pickup(items, origin_px, tile, source_id, gives) -> CollectionPoint:
    source = dict(items.source(source_id))
    source["gives"] = dict(gives)
    main = next(iter(gives))
    pos = ((tile[0] + 0.5) * T + origin_px, (tile[1] + 0.5) * T)
    return CollectionPoint(pos, source_id, source, items.item_class(main))


class _SectorBuilder:
    """Monta um setor: layout base, portão, desafios, coletas, decoração e zumbis."""

    def __init__(self, generator: SectorGenerator, index: int, rng: random.Random):
        self.gen = generator
        self.items = generator.items
        self.index = index
        self.rng = rng
        self.biome = biome_for(index)
        self.origin_col = (index - 1) * COLS
        self.ox = self.origin_col * T
        self.tiles = []
        self.floor = []
        self.objects = []
        self.trees = []
        self.zombies = []
        self.used = set()       # tiles ocupados por objetos/decoração
        self.free_quadrants = []
        self.pending_free = []  # reagentes que os desafios secundários exigem (ficam à vista)

    # --- utilidades ---------------------------------------------------
    def px(self, col: float, row: float) -> pygame.Vector2:
        return pygame.Vector2((col + 0.5) * T + self.ox, (row + 0.5) * T)

    def rect(self, col: int, row: int) -> pygame.Rect:
        return pygame.Rect((self.origin_col + col) * T, row * T, T, T)

    def add_pickup(self, tile, item_gives: dict, source_id: str = None) -> None:
        source_id = source_id or ITEM_SOURCE[next(iter(item_gives))]
        self.objects.append(_pickup(self.items, self.ox, tile, source_id, item_gives))
        self.used.add(tile)

    def take_quadrant(self, min_size: int = 4, avoid_entry: bool = False):
        for quad in list(self.free_quadrants):
            if quad.w >= min_size and quad.h >= min_size and not (avoid_entry and quad.cell == (0, 0)):
                self.free_quadrants.remove(quad)
                return quad
        return None

    def random_free_tile(self, quad: Quadrant):
        options = [t for t in quad.tiles() if t not in self.used and self.tiles[t[1]][t[0]] == FLOOR]
        return self.rng.choice(options) if options else None

    # --- etapas -------------------------------------------------------
    def build(self) -> Sector:
        self._base_layout()
        self._base_floor()
        self._make_quadrants()
        gate = self._place_gate()
        self._place_challenges()
        self._place_decor()
        if self.index >= config.ZOMBIES_FROM_SECTOR:
            self._place_roaming_zombies()
        spawn = self.px(8, MAIN_ROW) if self.index == 1 else None
        return Sector(self.index, sector_name(self.index), self.biome, self.origin_col, self.tiles, self.floor,
                      self.objects, self.trees, self.zombies, spawn, gate)

    def _base_layout(self) -> None:
        tiles = [[WALL] * COLS for _ in range(ROWS)]
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, center_col, _ = cell_bounds(ci, cj)
                for r in range(r0, r1 + 1):
                    for c in range(c0, c1 + 1):
                        tiles[r][c] = FLOOR
                if cj == 0:  # passagem vertical (célula de cima <-> de baixo)
                    for c in (center_col - 1, center_col, center_col + 1):
                        tiles[12][c] = FLOOR
        for wall_col in (STRIP + CELL, STRIP + 2 * CELL):  # passagens horizontais entre células
            for r in (5, 6, 7, 16, 17, 18):
                tiles[r][wall_col] = FLOOR
        first = 0 if self.index > 1 else 1  # o Setor 1 não tem entrada pelo oeste
        for c in range(first, STRIP + 1):
            tiles[MAIN_ROW][c] = FLOOR
        tiles[MAIN_ROW][COLS - 1] = FLOOR  # saída para o próximo setor
        self.tiles = tiles

    def _base_floor(self) -> None:
        base = {FOREST: "grass", HIGHWAY: "grass", SUBURB: "concrete", INDUSTRIAL: "concrete"}[self.biome]
        path = {FOREST: "dirt", HIGHWAY: "concrete", SUBURB: "concrete", INDUSTRIAL: "concrete"}[self.biome]
        floor = [[base] * COLS for _ in range(ROWS)]
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, center_col, center_row = cell_bounds(ci, cj)
                for c in range(c0, c1 + 1):
                    floor[center_row][c] = path
                for r in range(r0, r1 + 1):
                    floor[r][center_col] = "dirt" if self.biome in (FOREST, HIGHWAY) else path
        if self.biome == HIGHWAY:  # a rodovia: asfalto largo atravessando o setor
            for r in (5, 6, 7):
                for c in range(COLS):
                    floor[r][c] = "concrete"
        for c in range(STRIP + 1):
            floor[MAIN_ROW][c] = "dirt" if self.biome == FOREST else "concrete"
        self.floor = floor

    def _make_quadrants(self) -> None:
        quads = []
        for ci in range(3):
            for cj in range(2):
                c0, r0, c1, r1, cc, cr = cell_bounds(ci, cj)
                for above in (True, False):
                    for left in (True, False):
                        qc0, qc1 = (c0, cc - 1) if left else (cc + 1, c1)
                        qr0, qr1 = (r0, cr - 1) if above else (cr + 1, r1)
                        quads.append(Quadrant((ci, cj), qc0, qr0, qc1, qr1, above, left))
        self.rng.shuffle(quads)
        self.free_quadrants = quads

    # --- gargalo na entrada -------------------------------------------
    def _place_gate(self):
        plan = self.gen.gate_plan(self.index)
        if plan is None:
            return None
        if plan.kind == GATE_ACID:
            gate = AcidPuddle(pygame.Vector2(self.ox + 3.0 * T, (MAIN_ROW + 0.5) * T), 80, plan.mols)
        elif plan.kind == GATE_GRATE:
            gate = RustedGrate(self.rect(3, MAIN_ROW), plan.mols)
        else:
            gate = LockedDoor(self.rect(3, MAIN_ROW))
        self.objects.append(gate)
        return gate

    # --- desafios secundários (recompensa = reagentes do próximo gargalo)
    def _reward_slots(self) -> list:
        plan = self.gen.gate_plan(self.index + 1)
        slots = []
        if plan.kind == GATE_DOOR:
            slots.append({"macarico": 1})
            slots.append({"H2O": 2})
        else:
            item, qty = next(iter(plan.solution.items()))
            total = qty + (2 if plan.kind == GATE_GRATE else 1)  # folga para um erro
            first = math.ceil(total / 2)
            slots += [{item: first}, {item: total - first}]
        if self.index >= 2:  # bônus: kit de cura (os ingredientes estão espalhados pelo setor)
            slots.append({"C2H5OH": 1, "H2O2": 1})
        return slots

    def _challenge_options(self):
        """(categorias com pesos, tipos químicos permitidos) para este setor.

        Um desafio secundário nunca usa o mesmo reagente do próximo gargalo:
        assim, gastar o reagente "errado" no lugar errado não cria beco sem saída.
        """
        next_items = set(self.gen.gate_plan(self.index + 1).solution)
        chemical = []
        if "HCl" not in next_items:
            chemical.append("closet_grate")
        if self.gen.torch_owned_by(self.index):
            chemical.append("closet_door")
        if "NaOH" not in next_items:
            chemical.append("gas")
        options = {"traps": config.CHALLENGE_WEIGHTS["traps"]}
        if chemical:
            options["chemical"] = config.CHALLENGE_WEIGHTS["chemical"]
        if self.index >= config.ZOMBIES_FROM_SECTOR:
            options["zombie"] = config.CHALLENGE_WEIGHTS["zombie"]
        return options, chemical

    def _place_challenges(self) -> None:
        options, chemical = self._challenge_options()
        for reward in self._reward_slots():
            category = self.rng.choices(list(options), weights=list(options.values()))[0]
            kind = self.rng.choice(chemical) if category == "chemical" else category
            if kind.startswith("closet"):
                quad = self.take_quadrant(min_size=5)
                if quad is None:
                    kind, quad = "traps", self.take_quadrant()
            else:
                quad = self.take_quadrant(avoid_entry=(kind == "zombie"))
            if quad is None:
                raise _Retry()
            getattr(self, f"_challenge_{kind}")(quad, reward)
        self._place_free_pickups()

    def _challenge_closet_grate(self, quad, reward) -> None:
        entrance = self._closet(quad, reward)
        self.objects.append(RustedGrate(self.rect(*entrance), 0.5))   # 0,5 mol de Fe2O3 = 3 HCl
        self.pending_free.append({"HCl": 4})   # 3 + 1 de folga

    def _challenge_closet_door(self, quad, reward) -> None:
        entrance = self._closet(quad, reward)
        self.objects.append(LockedDoor(self.rect(*entrance)))
        self.pending_free.append({"H2O": 2})

    def _closet(self, quad, reward):
        """Quartinho 5x5 (interior 3x3) com a entrada virada para a cruz da célula."""
        cols = range(quad.c1 - 4, quad.c1 + 1) if quad.left else range(quad.c0, quad.c0 + 5)
        rows = range(quad.r1 - 4, quad.r1 + 1) if quad.above else range(quad.r0, quad.r0 + 5)
        for r in rows:
            for c in cols:
                ring = r in (rows[0], rows[-1]) or c in (cols[0], cols[-1])
                self.tiles[r][c] = WALL if ring else FLOOR
                self.used.add((c, r))
        mid_col, mid_row = cols[2], rows[2]
        entrance = (mid_col, rows[-1] if quad.above else rows[0])
        self.tiles[entrance[1]][entrance[0]] = FLOOR
        for offset, (item, qty) in zip((0, -1, 1), reward.items()):
            self.add_pickup((mid_col + offset, mid_row), {item: qty})
        return entrance

    def _challenge_traps(self, quad, reward) -> None:
        """Recompensa cercada por armadilhas escondidas na grama alta (pular ou desviar)."""
        center = quad.center_tile
        for c, r in quad.tiles():
            self.floor[r][c] = "grass"
            self.used.add((c, r))
        pos = self.px(*center)
        for k in range(6):
            angle = math.tau * k / 6 + self.rng.uniform(-0.2, 0.2)
            self.objects.append(BearTrap(pos + pygame.Vector2(math.cos(angle), math.sin(angle)) * 62))
        self._reward_pile(center, reward)

    def _challenge_gas(self, quad, reward) -> None:
        """Recompensa no meio de uma nuvem de cloro: exige o filtro (carvão + NaOH)."""
        center = quad.center_tile
        for tile in quad.tiles():
            self.used.add(tile)
        self.objects.append(ToxicCloud(self.px(*center), 60))
        self._reward_pile(center, reward)
        self.pending_free += [{"carvao_ativado": 2}, {"NaOH": 2}]

    def _challenge_zombie(self, quad, reward) -> None:
        """Recompensa vigiada por um zumbi que circula o quadrante."""
        center = quad.center_tile
        for tile in quad.tiles():
            self.used.add(tile)
        route = [self.px(quad.c0, quad.r0), self.px(quad.c1, quad.r0), self.px(quad.c1, quad.r1), self.px(quad.c0, quad.r1)]
        self.zombies.append(Zombie(route[0], route))
        self._reward_pile(center, reward)

    def _reward_pile(self, center, reward) -> None:
        for offset, (item, qty) in zip((0, 1, -1), reward.items()):
            self.add_pickup((center[0] + offset, center[1]), {item: qty})

    def _place_free_pickups(self) -> None:
        """Reagentes dos desafios secundários + itens comuns, espalhados à vista."""
        free = list(self.pending_free)
        free.append({"extrato_vegetal": 1})
        if self.rng.random() < 0.5:
            free.append({"H2O": 2})
        if self.gen.torch_owned_by(self.index) and self.rng.random() < 0.5:
            free += [{"sucata": 1}, {"H2SO4": 3}]   # material para mais armadura
        for gives in free:
            quad = self.free_quadrants[self.rng.randrange(len(self.free_quadrants))]
            tile = self.random_free_tile(quad)
            if tile is not None:
                self.add_pickup(tile, gives)

    # --- decoração por bioma ------------------------------------------
    def _place_decor(self) -> None:
        for quad in self.free_quadrants:
            decorate = {FOREST: self._decor_forest, HIGHWAY: self._decor_highway,
                        SUBURB: self._decor_suburb, INDUSTRIAL: self._decor_industrial}[self.biome]
            decorate(quad)

    def _add_tree(self, quad, count) -> None:
        for _ in range(count):
            tile = self.random_free_tile(quad)
            if tile is None:
                return
            jitter = pygame.Vector2(self.rng.uniform(-6, 6), self.rng.uniform(-6, 6))
            self.trees.append((self.px(*tile) + jitter, self.rng.randint(14, 21)))
            self.used.add(tile)

    def _add_hidden_traps(self, quad, count) -> None:
        for _ in range(count):
            tile = self.random_free_tile(quad)
            if tile is not None and self.floor[tile[1]][tile[0]] == "grass":
                self.objects.append(BearTrap(self.px(*tile)))
                self.used.add(tile)

    def _decor_forest(self, quad) -> None:
        self._add_tree(quad, self.rng.randint(1, 3))
        if self.rng.random() < 0.35:  # tronco caído (entulho baixo)
            tile = self.random_free_tile(quad)
            if tile:
                self.tiles[tile[1]][tile[0]] = LOW_OBSTACLE
                self.used.add(tile)
        if self.rng.random() < 0.3:
            self._add_hidden_traps(quad, 1)

    def _decor_highway(self, quad) -> None:
        road_row = quad.r1 if quad.above else quad.r0
        if quad.cell[1] == 0 and road_row in (5, 7) and self.rng.random() < 0.7:
            start = self.rng.randint(quad.c0, quad.c1 - 1)
            for c in (start, start + 1):  # carcaça de carro (2 tiles)
                if (c, road_row) not in self.used:
                    self.tiles[road_row][c] = CAR
                    self.used.add((c, road_row))
        else:
            self._add_tree(quad, self.rng.randint(0, 2))
        if self.rng.random() < 0.3:
            self._add_hidden_traps(quad, 1)

    def _decor_suburb(self, quad) -> None:
        if self.rng.random() < 0.4:
            for c, r in quad.tiles():
                self.floor[r][c] = "grass"  # quintal
            self._add_tree(quad, 1)
        elif quad.w >= 4 and quad.h >= 4 and self.rng.random() < 0.6:
            # Ruína de casa: bloco 2x2 de paredes com folga em volta.
            c, r = quad.c0 + 1, quad.r0 + 1
            for dc in range(2):
                for dr in range(2):
                    if (c + dc, r + dr) not in self.used:
                        self.tiles[r + dr][c + dc] = WALL
                        self.used.add((c + dc, r + dr))

    def _decor_industrial(self, quad) -> None:
        roll = self.rng.random()
        if roll < 0.45:
            for c, r in quad.tiles():
                self.floor[r][c] = "metal"   # chapas: barulhentas
        if roll > 0.7:
            tile = quad.center_tile        # vazamento de gás perigoso (sem recompensa)
            if not any(t in self.used for t in quad.tiles()):  # nunca em cima de um item
                self.objects.append(ToxicCloud(self.px(*tile), 45))
                for t in quad.tiles():
                    self.used.add(t)
                return
        tile = self.random_free_tile(quad)
        if tile:  # pilar
            self.tiles[tile[1]][tile[0]] = WALL
            self.used.add(tile)

    # --- zumbis -------------------------------------------------------
    def _place_roaming_zombies(self) -> None:
        count = min(self.index - config.ZOMBIES_FROM_SECTOR + 1, config.MAX_ROAMING_ZOMBIES)
        cells = [(ci, cj) for ci in range(3) for cj in range(2) if (ci, cj) != (0, 0)]
        self.rng.shuffle(cells)
        for ci, cj in cells[:count]:
            c0, r0, c1, r1, cc, cr = cell_bounds(ci, cj)
            route = [self.px(c0 + 1, cr), self.px(cc, r0 + 1), self.px(c1 - 1, cr), self.px(cc, r1 - 1)]
            self.zombies.append(Zombie(route[0], route))


# ----------------------------------------------------------------------
# Validação: nada pode ficar inalcançável
# ----------------------------------------------------------------------
def validate_sector(sector: Sector) -> bool:
    """BFS a pé (entulho conta como pulável; obstáculos químicos como solucionáveis)."""
    blocked = set()
    for center, radius in sector.trees:
        blocked.add((int(center.x // T) - sector.origin_col, int(center.y // T)))

    def passable(c, r):
        return 0 <= c < COLS and 0 <= r < ROWS and sector.tiles[r][c] not in SOLID_TILES and (c, r) not in blocked

    if sector.spawn is not None:
        start = (int(sector.spawn.x // T) - sector.origin_col, int(sector.spawn.y // T))
    else:
        start = (0, MAIN_ROW)
    seen = {start}
    queue = deque([start])
    while queue:
        c, r = queue.popleft()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (c + dc, r + dr)
            if nxt not in seen and passable(*nxt):
                seen.add(nxt)
                queue.append(nxt)

    targets = [(COLS - 1, MAIN_ROW)]
    for obj in sector.interactables:
        if isinstance(obj, (CollectionPoint, RustedGrate, LockedDoor)):
            targets.append((int(obj.pos.x // T) - sector.origin_col, int(obj.pos.y // T)))
    for zombie in sector.zombies:
        targets += [(int(p.x // T) - sector.origin_col, int(p.y // T)) for p in zombie.route]
    return all(t in seen for t in targets)


# ----------------------------------------------------------------------
# Mundo de setores contínuos
# ----------------------------------------------------------------------
class SectorWorld(GridWorld):
    """Mantém os setores gerados e simula só os vizinhos do jogador (N-1, N, N+1)."""

    def __init__(self, chemistry, seed: int = None):
        self.seed = seed if seed is not None else random.randrange(1, 10 ** 9)
        self.generator = SectorGenerator(self.seed, chemistry)
        self.sectors = {}
        self.current = 1
        self.max_reached = 1
        self._ensure(1)
        self._ensure(2)
        self.spawn = pygame.Vector2(self.sectors[1].spawn)
        self._refresh_active()

    def _ensure(self, index: int) -> None:
        if index >= 1 and index not in self.sectors:
            self.sectors[index] = self.generator.generate(index)

    def _active_indices(self):
        return [i for i in (self.current - 1, self.current, self.current + 1) if i in self.sectors]

    def _refresh_active(self) -> None:
        active = [self.sectors[i] for i in self._active_indices()]
        self.interactables = [obj for s in active for obj in s.interactables]
        self.trees = [tree for s in active for tree in s.trees]
        self.zombies = [z for s in active for z in s.zombies]

    # --- save/load (Etapa 7) --------------------------------------------
    def export_state(self) -> dict:
        """Semente + estado dos objetos de cada setor gerado (a geometria é refeita)."""
        return {
            "seed": self.seed,
            "current": self.current,
            "max_reached": self.max_reached,
            "sectors": {str(i): [obj.save_state() for obj in s.interactables] for i, s in self.sectors.items()},
        }

    def import_state(self, data: dict) -> None:
        for key, states in data.get("sectors", {}).items():
            index = int(key)
            self._ensure(index)
            for obj, state in zip(self.sectors[index].interactables, states):
                obj.load_state(state)
        self.current = data.get("current", 1)
        self.max_reached = data.get("max_reached", self.current)
        self._ensure(self.current + 1)
        self._refresh_active()

    def update_progress(self, pos):
        """Atualiza o setor atual; devolve o índice se for um setor nunca alcançado."""
        index = self.sector_index_at(pos)
        if index == self.current:
            return None
        self.current = index
        self._ensure(index + 1)   # o próximo setor já existe antes de o jogador chegar
        self._refresh_active()
        if index > self.max_reached:
            self.max_reached = index
            return index
        return None

    # --- interface do GridWorld ---------------------------------------
    @property
    def width(self):
        return max(self.sectors) * COLS * T

    @property
    def height(self):
        return ROWS * T

    @property
    def bounds(self) -> pygame.Rect:
        return pygame.Rect(0, 0, self.width, self.height)

    def sector_index_at(self, pos) -> int:
        return max(1, int(pos[0] // (COLS * T)) + 1)

    def sector_name(self, index: int) -> str:
        return sector_name(index)

    def entry_position(self, index: int) -> pygame.Vector2:
        """Começo do corredor de entrada do setor (antes do gargalo): o checkpoint."""
        return pygame.Vector2(((index - 1) * COLS + 0.5) * T, (MAIN_ROW + 0.5) * T)

    def tile_at(self, col: int, row: int) -> str:
        if row < 0 or row >= ROWS or col < 0:
            return WALL
        sector = self.sectors.get(col // COLS + 1)
        if sector is None:
            return WALL
        return sector.tiles[row][col - sector.origin_col]

    def floor_at(self, pos) -> str:
        col, row = int(pos[0] // T), int(pos[1] // T)
        sector = self.sectors.get(col // COLS + 1) if col >= 0 else None
        if sector is None or not 0 <= row < ROWS:
            return config.DEFAULT_FLOOR
        return sector.floor[row][col - sector.origin_col]

    def floor_chunks(self):
        return [(("setor", self.seed, i), self.sectors[i].origin_px, self.sectors[i].floor)
                for i in self._active_indices()]
