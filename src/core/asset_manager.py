"""Camada de abstração visual (GDD §6 e §8).

Dois modos de desenho, escolhidos por config.USE_SPRITES (F9 alterna em
teste): primitivas geométricas (Fase 1) ou sprites .png de assets/sprites/
(Fase 2). Os sprites têm o tamanho das primitivas e a lógica do jogo nunca
desenha nada diretamente: trocar o modo não altera hitboxes nem colisões.
Também cuida da fonte embutida, das partículas e do flash de dano.
"""
import math
import random

import pygame

import config
from src.entities.interactables import (
    ACTIVE, DONE, AcidPuddle, BearTrap, CollectionPoint, ElectricDoor, LockedDoor, RustedGrate, SteelGate, ToxicCloud,
    UnlabeledShelf,
)
from src.entities.player import Posture
from src.core.particles import ParticleSystem
from src.entities.zombie import ZombieState
from src.systems import vision
from src.world.grid_world import BARREL, CAR, FENCE, LOW_OBSTACLE, MACHINE, RUBBLE, SHELF, TANK, WALL

# Tiles de cenário com sprite próprio (nome do arquivo) e cor de reserva (primitiva).
PROP_TILES = {
    RUBBLE: ("rubble", (118, 116, 110)), SHELF: ("shelf", (96, 80, 62)), MACHINE: ("machine", (78, 82, 88)),
    BARREL: ("barrel", (40, 90, 170)), TANK: ("tank", (150, 154, 158)), FENCE: ("fence", (150, 155, 160)),
}

FLOOR_CACHE_LIMIT = 6  # pedaços de piso pré-renderizados mantidos em memória
ROTATION_STEP = 6      # graus: sprites girados são guardados em cache a cada 6°
DAMAGE_FLASH_TIME = 0.3

CONE_COLORS = {
    ZombieState.PATROL: config.COLOR_CONE_PATROL,
    ZombieState.SUSPICIOUS: config.COLOR_CONE_SUSPICIOUS,
    ZombieState.SEARCH: config.COLOR_CONE_SUSPICIOUS,
    ZombieState.CHASE: config.COLOR_CONE_CHASE,
}


def _blend(color_a, color_b, t: float):
    return tuple(round(a + (b - a) * t) for a, b in zip(color_a, color_b))


def _shade(color, factor: float):
    return tuple(max(0, min(255, round(c * factor))) for c in color)


class AssetManager:
    def __init__(self, use_sprites: bool = config.USE_SPRITES):
        # Fonte embutida (DejaVu Sans Mono, licença livre): subscritos (H₂SO₄),
        # α, µ e setas iguais em Windows, Mac e Linux.
        self.debug_font = self._font(14)
        self.big_font = self._font(60, bold=True)
        self.medium_font = self._font(21)
        self.fonts = {
            "small": self._font(13),
            "normal": self._font(15),
            "bold": self._font(16, bold=True),
            "title": self._font(19, bold=True),
            "tiny": self._font(11, bold=True),
            "headline": self._font(30, bold=True),
        }
        self._shadow_cache = {}
        self._floor_cache = {}
        self._cloud_phases = {}
        self._overlay = None
        self._dirty = []
        self._icons = {}
        self._sprite_cache = {}
        self.sprites = self._load_sprites()
        self.use_sprites = use_sprites and bool(self.sprites)
        self.particles = ParticleSystem()
        self.damage_flash = 0.0

    @staticmethod
    def _font(size: int, bold: bool = False) -> pygame.font.Font:
        path = config.FONT_BOLD_FILE if bold else config.FONT_FILE
        if path.exists():
            return pygame.font.Font(str(path), size)
        return pygame.font.SysFont("consolas", size + 1, bold=bold)  # reserva

    @staticmethod
    def _load_sprites() -> dict:
        sprites = {}
        for file in sorted(config.SPRITES_DIR.glob("*.png")):
            try:
                sprites[file.stem] = pygame.image.load(str(file)).convert_alpha()
            except pygame.error:
                pass  # imagem inválida: aquele objeto volta a ser primitiva
        return sprites

    def set_use_sprites(self, enabled: bool) -> None:
        self.use_sprites = enabled and bool(self.sprites)
        self._floor_cache.clear()
        self._sprite_cache.clear()

    def sprite(self, name: str):
        """Sprite pelo nome, ou None (modo primitivas ou arquivo ausente)."""
        return self.sprites.get(name) if self.use_sprites else None

    def _rotated(self, name: str, facing, scale: float = 1.0):
        """Sprite girado para `facing` (desenhado olhando para a direita), com cache."""
        angle = round(-math.degrees(math.atan2(facing.y, facing.x)) / ROTATION_STEP) * ROTATION_STEP
        key = (name, angle, round(scale, 2))
        if key not in self._sprite_cache:
            self._sprite_cache[key] = pygame.transform.rotozoom(self.sprites[name], angle, scale)
        return self._sprite_cache[key]

    def _scaled(self, name: str, size):
        key = (name, size)
        if key not in self._sprite_cache:
            self._sprite_cache[key] = pygame.transform.smoothscale(self.sprites[name], size)
        return self._sprite_cache[key]

    # ------------------------------------------------------------------
    # Efeitos (partículas e flash de dano)
    # ------------------------------------------------------------------
    def flash_damage(self) -> None:
        self.damage_flash = DAMAGE_FLASH_TIME

    def update_effects(self, dt: float) -> None:
        self.particles.update(dt)
        self.damage_flash = max(0.0, self.damage_flash - dt)

    def draw_particles(self, surface, camera) -> None:
        if not self.particles.particles:
            return
        overlay = self._overlay_surface(surface.get_size())
        self._dirty += self.particles.draw(overlay, camera)
        self._commit_overlay(surface)

    def draw_damage_flash(self, surface) -> None:
        if self.damage_flash <= 0:
            return
        alpha = round(110 * self.damage_flash / DAMAGE_FLASH_TIME)
        overlay = self._overlay_surface(surface.get_size())
        overlay.fill((200, 20, 20, alpha))
        width, height = surface.get_size()
        pygame.draw.rect(overlay, (255, 30, 30, min(255, alpha * 2)), (0, 0, width, height), 14)  # borda mais forte
        self._dirty.append(overlay.get_rect())
        self._commit_overlay(surface)

    # ------------------------------------------------------------------
    # Cenário
    # ------------------------------------------------------------------
    def _build_floor_surface(self, floor_grid, size: int, seed) -> pygame.Surface:
        """Pré-renderiza um pedaço de piso uma única vez (cada material com textura simples)."""
        rows, cols = len(floor_grid), len(floor_grid[0])
        surface = pygame.Surface((cols * size, rows * size))
        rng = random.Random(str(seed))  # padrão fixo por pedaço: o piso não "cintila"
        for row in range(rows):
            for col in range(cols):
                material = floor_grid[row][col]
                base = config.FLOOR_TYPES[material]["color"]
                rect = pygame.Rect(col * size, row * size, size, size)
                variant = rng.choices((0, 1, 2), weights=(4, 1, 1))[0]  # variações raras: menos repetição
                tile = self.sprite(f"floor_{material}_{variant}")
                if tile is not None:
                    surface.blit(tile, rect)
                    continue
                pygame.draw.rect(surface, base, rect)
                self._decorate_floor_tile(surface, rect, material, base, rng)
                pygame.draw.rect(surface, _shade(base, 1.12), rect, 1)  # grade sutil
        return surface

    @staticmethod
    def _decorate_floor_tile(surface, rect, material, base, rng) -> None:
        if material == "grass":
            for _ in range(7):  # tufos de grama alta
                x = rect.left + rng.randint(4, rect.width - 4)
                y = rect.top + rng.randint(8, rect.height - 2)
                pygame.draw.line(surface, _shade(base, 1.35), (x, y), (x + rng.randint(-3, 3), y - 7), 2)
        elif material == "dirt":
            for _ in range(6):  # pedrinhas
                x = rect.left + rng.randint(3, rect.width - 3)
                y = rect.top + rng.randint(3, rect.height - 3)
                pygame.draw.circle(surface, _shade(base, 0.8), (x, y), 2)
        elif material == "concrete":
            if rng.random() < 0.25:  # rachaduras ocasionais
                x = rect.left + rng.randint(6, rect.width - 6)
                y = rect.top + rng.randint(6, rect.height - 6)
                pygame.draw.line(surface, _shade(base, 0.75), (x, y), (x + rng.randint(-12, 12), y + rng.randint(-12, 12)))
        elif material == "metal":
            inner = rect.inflate(-6, -6)
            pygame.draw.rect(surface, _shade(base, 1.2), inner, 1)  # borda da chapa
            for cx, cy in (inner.topleft, inner.topright, inner.bottomleft, inner.bottomright):
                pygame.draw.circle(surface, _shade(base, 1.4), (cx, cy), 2)  # rebites

    def draw_floor(self, surface: pygame.Surface, camera, world) -> None:
        surface.fill(config.COLOR_LETTERBOX)
        ox, oy = camera.offset
        view = camera.view_rect
        size = world.tile_size
        for key, origin, floor_grid in world.floor_chunks():
            area = pygame.Rect(origin, (len(floor_grid[0]) * size, len(floor_grid) * size))
            if not area.colliderect(view):
                continue
            key = (key, self.use_sprites)  # o modo de desenho faz parte da chave
            if key not in self._floor_cache:
                if len(self._floor_cache) >= FLOOR_CACHE_LIMIT:
                    self._floor_cache.pop(next(iter(self._floor_cache)))  # descarta o mais antigo
                self._floor_cache[key] = self._build_floor_surface(floor_grid, size, key)
            surface.blit(self._floor_cache[key], (origin[0] - ox, origin[1] - oy))

    @staticmethod
    def _draw_prop_primitive(surface, kind, rect) -> None:
        color = PROP_TILES[kind][1]
        if kind in (BARREL, TANK):  # redondos
            radius = rect.width // 2 - (7 if kind == BARREL else 2)
            pygame.draw.circle(surface, color, rect.center, radius)
            pygame.draw.circle(surface, _shade(color, 0.6), rect.center, radius, 2)
        elif kind == FENCE:
            for i in range(0, rect.width, 8):
                pygame.draw.line(surface, color, (rect.left + i, rect.top), (rect.left + i, rect.bottom), 1)
            pygame.draw.line(surface, color, (rect.left, rect.centery), (rect.right, rect.centery), 3)
        elif kind == RUBBLE:
            for dx, dy, r in ((-10, 4, 9), (8, -6, 8), (6, 10, 7), (-6, -10, 6)):
                pygame.draw.circle(surface, color, (rect.centerx + dx, rect.centery + dy), r)
        else:  # prateleira / máquina
            inner = rect.inflate(-4, -8)
            pygame.draw.rect(surface, color, inner, border_radius=3)
            pygame.draw.rect(surface, _shade(color, 0.6), inner, 2, border_radius=3)
            if kind == MACHINE:
                pygame.draw.rect(surface, (230, 190, 40), (inner.left, inner.top, inner.width, 4))

    def _tile_sprite(self, world, kind: str, col: int, row: int):
        if kind == WALL:
            return self.sprite(f"wall_{(col * 7 + row * 13) % 3}")  # variação fixa por posição
        if kind == LOW_OBSTACLE:
            return self.sprite("log")
        if kind in PROP_TILES:
            return self.sprite(PROP_TILES[kind][0])
        if kind == CAR:
            # Carros ocupam 2 tiles: conta a sequência para usar metade esquerda/direita.
            start = col
            while world.tile_at(start - 1, row) == CAR:
                start -= 1
            index = col - start
            if index % 2 == 0:
                return self.sprite("car_l" if world.tile_at(col + 1, row) == CAR else "car")
            return self.sprite("car_r")
        return None

    def draw_world(self, surface: pygame.Surface, camera, world) -> None:
        size = world.tile_size
        for rect, kind in world.visible_tiles(camera.view_rect):
            screen_rect = camera.rect_to_screen(rect)
            sprite = self._tile_sprite(world, kind, rect.x // size, rect.y // size)
            if sprite is not None:
                surface.blit(sprite, screen_rect)
            elif kind == WALL:
                pygame.draw.rect(surface, config.COLOR_WALL, screen_rect)
                top = pygame.Rect(screen_rect.left, screen_rect.top, screen_rect.width, 4)
                pygame.draw.rect(surface, config.COLOR_WALL_EDGE, top)  # relevo: luz no topo
                pygame.draw.rect(surface, config.COLOR_WALL_OUTLINE, screen_rect, 1)
            elif kind == CAR:
                body = screen_rect.inflate(-4, -10)
                pygame.draw.rect(surface, config.COLOR_CAR, body, border_radius=6)
                pygame.draw.rect(surface, _shade(config.COLOR_CAR, 0.6), body, 2, border_radius=6)
                glass = body.inflate(-18, -12)
                pygame.draw.rect(surface, config.COLOR_CAR_GLASS, glass, border_radius=3)
            elif kind == LOW_OBSTACLE:
                inner = screen_rect.inflate(-8, -8)
                pygame.draw.rect(surface, config.COLOR_LOW_OBSTACLE, inner, border_radius=4)
                pygame.draw.rect(surface, config.COLOR_LOW_OBSTACLE_EDGE, inner, 2, border_radius=4)
            elif kind in PROP_TILES:
                self._draw_prop_primitive(surface, kind, screen_rect)
        view = camera.view_rect.inflate(80, 80)
        for center, radius in world.trees:  # troncos grossos (GDD §6: círculo verde-escuro)
            if not view.collidepoint(center):
                continue
            pos = camera.world_to_screen(center)
            if self.sprite("tree") is not None:
                size = round(radius * 2.6)  # copa maior que o tronco (a hitbox continua o tronco)
                canopy = self._scaled("tree", (size, size))
                surface.blit(canopy, canopy.get_rect(center=pos))
                continue
            pygame.draw.circle(surface, config.TREE_COLOR, pos, radius)
            pygame.draw.circle(surface, config.TREE_EDGE, pos, radius, 3)
            pygame.draw.circle(surface, config.TREE_TRUNK, pos, max(4, radius // 3))

    # ------------------------------------------------------------------
    # Zumbis e cones de visão
    # ------------------------------------------------------------------
    def draw_vision_cones(self, surface, camera, world, zombies) -> None:
        """Cone translúcido recortado pelos obstáculos: mostra os pontos cegos."""
        view = camera.view_rect.inflate(config.ZOMBIE_VIEW_RANGE * 2, config.ZOMBIE_VIEW_RANGE * 2)
        visible = [z for z in zombies if view.collidepoint(z.pos)]
        if not visible:
            return
        overlay = self._overlay_surface(surface.get_size())
        for zombie in visible:
            polygon = vision.visibility_polygon(world, zombie.pos, zombie.facing, config.ZOMBIE_FOV_DEG,
                                                config.ZOMBIE_VIEW_RANGE, config.ZOMBIE_CONE_RAYS)
            points = [camera.world_to_screen(p) for p in polygon]
            color = CONE_COLORS[zombie.state]
            self._dirty.append(pygame.draw.polygon(overlay, (*color, 38 if zombie.state is ZombieState.PATROL else 60), points))
            self._dirty.append(pygame.draw.lines(overlay, (*color, 110), True, points, 1))
        self._commit_overlay(surface)

    def draw_zombies(self, surface, camera, zombies, debug: bool) -> None:
        view = camera.view_rect.inflate(60, 60)
        for zombie in zombies:
            if not view.collidepoint(zombie.pos):
                continue
            center = pygame.Vector2(camera.world_to_screen(zombie.pos))
            if self.sprite("zombie") is not None:
                body = self._rotated("zombie", zombie.facing)
                surface.blit(body, body.get_rect(center=(round(center.x), round(center.y))))
            else:
                # Triângulo isósceles (base 28 px) apontando para onde o zumbi olha.
                forward, side = zombie.facing, zombie.facing.rotate(90)
                tip = center + forward * 18
                base_l = center - forward * 12 + side * zombie.radius
                base_r = center - forward * 12 - side * zombie.radius
                pygame.draw.polygon(surface, config.COLOR_ZOMBIE, [tip, base_l, base_r])
                pygame.draw.polygon(surface, config.COLOR_ZOMBIE_EDGE, [tip, base_l, base_r], 2)

            marker = {ZombieState.SUSPICIOUS: "?", ZombieState.SEARCH: "?", ZombieState.CHASE: "!"}.get(zombie.state)
            if marker:
                color = config.COLOR_CONE_CHASE if marker == "!" else config.COLOR_CONE_SUSPICIOUS
                size = "title" if zombie.alert_timer > 0 else "bold"
                self.text(surface, marker, (center.x, center.y - 26), size, color, "midbottom")
            if debug:
                pygame.draw.circle(surface, config.COLOR_DEBUG, center, zombie.radius, 1)
                if zombie.path:
                    points = [center] + [camera.world_to_screen(p) for p in zombie.path]
                    pygame.draw.lines(surface, config.COLOR_DEBUG_NEAR, False, points, 1)
                if zombie.last_known_pos is not None:
                    lk = camera.world_to_screen(zombie.last_known_pos)
                    pygame.draw.line(surface, config.COLOR_CONE_CHASE, (lk[0] - 6, lk[1] - 6), (lk[0] + 6, lk[1] + 6), 2)
                    pygame.draw.line(surface, config.COLOR_CONE_CHASE, (lk[0] - 6, lk[1] + 6), (lk[0] + 6, lk[1] - 6), 2)
                self.text(surface, zombie.state.value, (center.x, center.y + 20), "small", config.COLOR_DEBUG_TEXT, "midtop")

    # ------------------------------------------------------------------
    # Interativos (armadilhas, zonas tóxicas)
    # ------------------------------------------------------------------
    def _overlay_surface(self, size) -> pygame.Surface:
        """Camada translúcida do tamanho do canvas, reaproveitada (sempre limpa ao ser entregue).

        Quem desenha nela registra em self._dirty o retângulo de cada desenho;
        _commit_overlay copia e limpa só essa região, em vez da tela inteira.
        """
        if self._overlay is None or self._overlay.get_size() != size:
            self._overlay = pygame.Surface(size, pygame.SRCALPHA)
        self._dirty = []
        return self._overlay

    def _commit_overlay(self, surface) -> None:
        if not self._dirty:
            return
        area = self._dirty[0].unionall(self._dirty[1:]).clip(self._overlay.get_rect())
        surface.blit(self._overlay, area.topleft, area)
        self._overlay.fill((0, 0, 0, 0), area)
        self._dirty = []

    def draw_interactables(self, surface, camera, world, debug: bool) -> None:
        """Objetos no nível do chão (desenhados antes das paredes)."""
        view = camera.view_rect.inflate(200, 200)
        nearby = [obj for obj in world.interactables if view.collidepoint(obj.pos)]
        puddles = [obj for obj in nearby if isinstance(obj, AcidPuddle)]
        if puddles:
            overlay = self._overlay_surface(surface.get_size())
            for puddle in puddles:
                self._draw_acid_puddle(overlay, camera, puddle)
            self._commit_overlay(surface)
        for obj in nearby:
            if isinstance(obj, BearTrap):
                self._draw_bear_trap(surface, camera, world, obj, debug)
            elif isinstance(obj, CollectionPoint) and not obj.collected:
                self._draw_pickup(surface, camera, obj)
            elif isinstance(obj, UnlabeledShelf):
                self._draw_unlabeled_shelf(surface, camera, obj)

    def draw_structures(self, surface, camera, world) -> None:
        """Estruturas sólidas dinâmicas (grades, portas), desenhadas sobre as paredes."""
        view = camera.view_rect.inflate(100, 100)
        for obj in world.interactables:
            if isinstance(obj, RustedGrate) and obj.state != DONE and view.colliderect(obj.rect):
                self._draw_grate(surface, camera, obj)
            elif isinstance(obj, SteelGate) and obj.state != DONE and view.colliderect(obj.rect):
                self._draw_steel_gate(surface, camera, obj)
            elif isinstance(obj, LockedDoor) and view.colliderect(obj.rect):
                self._draw_door(surface, camera, obj)
            elif isinstance(obj, ElectricDoor) and view.colliderect(obj.rect):
                self._draw_electric_door(surface, camera, obj)

    @staticmethod
    def _draw_unlabeled_shelf(surface, camera, shelf) -> None:
        """Caixote com três frascos de pó branco (os já analisados ganham tampa verde ou somem)."""
        x, y = camera.world_to_screen(shelf.pos)
        box = pygame.Rect(0, 0, 34, 20)
        box.center = (x, y + 4)
        if shelf.interactive:
            pygame.draw.circle(surface, (255, 170, 80), (x, y), shelf.radius + 6, 2)
        pygame.draw.rect(surface, (110, 80, 50), box, border_radius=3)
        pygame.draw.rect(surface, (60, 40, 25), box, 2, border_radius=3)
        for i, state in enumerate(shelf.states):
            if state == "lost":
                continue
            cx = box.left + 7 + i * 10
            pygame.draw.rect(surface, (235, 235, 228), (cx - 4, box.top - 8, 8, 12), border_radius=2)
            cap = (110, 220, 120) if state == "ok" else (90, 70, 50)
            pygame.draw.rect(surface, cap, (cx - 4, box.top - 11, 8, 4))

    @staticmethod
    def _draw_electric_door(surface, camera, door) -> None:
        """Porta de aço com faixa de perigo e a caixa da bobina (raio amarelo); aberta, recolhe."""
        rect = camera.rect_to_screen(door.rect)
        steel = (96, 104, 114)
        if door.is_open:
            leaf = pygame.Rect(rect.left, rect.top, 8, rect.height)
            pygame.draw.rect(surface, steel, leaf)
            pygame.draw.rect(surface, (40, 44, 50), leaf, 1)
            return
        pygame.draw.rect(surface, steel, rect)
        stripe = pygame.Rect(rect.left, rect.centery - 5, rect.width, 10)
        pygame.draw.rect(surface, (230, 190, 40), stripe)
        for k in range(rect.left - 10, rect.right, 10):
            pygame.draw.line(surface, (30, 30, 30), (k, stripe.bottom), (k + 10, stripe.top), 3)
        pygame.draw.rect(surface, (40, 44, 50), rect, 2)
        box = pygame.Rect(0, 0, 14, 12)
        box.center = (rect.centerx, rect.top + 9)
        pygame.draw.rect(surface, (30, 34, 40), box, border_radius=2)
        bx, by = box.center
        pygame.draw.lines(surface, (255, 220, 60), False, [(bx + 2, by - 5), (bx - 2, by), (bx + 2, by), (bx - 2, by + 5)], 2)

    @staticmethod
    def _draw_steel_gate(surface, camera, gate) -> None:
        """Chapa de aço rebitada; durante a termita, brilha branco-alaranjado e escorre ferro líquido."""
        rect = camera.rect_to_screen(gate.rect)
        steel = (112, 118, 126)
        pygame.draw.rect(surface, steel, rect)
        for i in range(1, 3):
            y = rect.top + i * rect.height // 3
            pygame.draw.line(surface, _shade(steel, 0.7), (rect.left, y), (rect.right, y), 2)
        for cx in (rect.left + 6, rect.right - 7):
            for cy in (rect.top + 6, rect.centery, rect.bottom - 7):
                pygame.draw.circle(surface, _shade(steel, 1.3), (cx, cy), 2)
        pygame.draw.rect(surface, (48, 52, 58), rect, 2)
        if gate.state != ACTIVE:
            t = gate.reaction_progress
            glow = _blend((255, 140, 40), (255, 250, 220), 0.5 + 0.5 * math.sin(t * 40))
            radius = round(6 + 16 * t)
            pygame.draw.circle(surface, glow, rect.center, radius)
            drip = round(rect.height * 0.5 * t)
            pygame.draw.line(surface, (255, 170, 60), rect.center, (rect.centerx, rect.centery + drip), 4)

    @staticmethod
    def lock_heat_color(lock):
        """Latão que vira brasa conforme esquenta: latão → cobre → laranja → vermelho vivo (trava)."""
        t = max(0.0, min(1.0, lock.delta_t / (lock.overheat - config.LOCK_AMBIENT_TEMP)))
        stops = [(0.0, config.COLOR_BRASS), (0.55, (214, 128, 58)), (0.8, (240, 100, 36)), (1.0, (255, 54, 30))]
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                return _blend(c0, c1, (t - t0) / (t1 - t0))
        return stops[-1][1]

    def _draw_door(self, surface, camera, door) -> None:
        rect = camera.rect_to_screen(door.rect)
        if door.is_open:
            # Porta aberta: folha recolhida junto ao batente esquerdo.
            leaf = pygame.Rect(rect.left, rect.top, 8, rect.height)
            pygame.draw.rect(surface, config.COLOR_DOOR, leaf)
            pygame.draw.rect(surface, config.COLOR_DOOR_EDGE, leaf, 1)
            return
        pygame.draw.rect(surface, config.COLOR_DOOR, rect)
        for i in range(1, 4):  # tábuas reforçadas
            x = rect.left + i * rect.width // 4
            pygame.draw.line(surface, config.COLOR_DOOR_EDGE, (x, rect.top + 2), (x, rect.bottom - 2))
        pygame.draw.rect(surface, config.COLOR_STEEL, (rect.left, rect.top + 8, rect.width, 4))
        pygame.draw.rect(surface, config.COLOR_STEEL, (rect.left, rect.bottom - 12, rect.width, 4))
        pygame.draw.rect(surface, config.COLOR_DOOR_EDGE, rect, 2)
        pygame.draw.circle(surface, self.lock_heat_color(door.lock), rect.center, 7)
        pygame.draw.circle(surface, config.COLOR_DOOR_EDGE, rect.center, 7, 1)
        if door.lock.jammed:
            pygame.draw.line(surface, config.COLOR_TEMP_DANGER, (rect.centerx - 5, rect.centery - 5), (rect.centerx + 5, rect.centery + 5), 2)
            pygame.draw.line(surface, config.COLOR_TEMP_DANGER, (rect.centerx - 5, rect.centery + 5), (rect.centerx + 5, rect.centery - 5), 2)

    def draw_lock_cylinder(self, surface, center, radius: int, lock, time: float) -> None:
        """Corte transversal: corpo de latão, folga dilatada e núcleo de aço que gira com a chave.

        A folga real é de micrômetros; aqui ela é exagerada (1 µm ≈ 0,6 px)
        só para ficar visível. Os pinos estão partidos na linha de cisalhamento:
        a metade de baixo gira com o núcleo, a de cima fica no corpo.
        """
        cx, cy = center
        heat = max(0.0, min(1.15, lock.delta_t / (lock.overheat - config.LOCK_AMBIENT_TEMP)))
        body = self.lock_heat_color(lock)
        gap_px = max(1, round(lock.gap_um * 0.6))
        core_r = radius - 26
        slip_jitter = math.sin(time * 70) * 0.06 * lock.torque_cooldown
        angle = -lock.turn_progress * math.pi / 2 + slip_jitter

        def rot(px, py):  # gira um ponto relativo ao centro junto com o núcleo
            c, s = math.cos(angle), math.sin(angle)
            return cx + px * c - py * s, cy + px * s + py * c

        if heat > 0.35:  # halo de brasa
            glow = pygame.Surface((radius * 4, radius * 4), pygame.SRCALPHA)
            for i in range(6):
                alpha = round(36 * (heat - 0.3) * (1 - i / 6))
                pygame.draw.circle(glow, (*body, alpha), (radius * 2, radius * 2), round(radius * (1.08 + i * 0.12)))
            surface.blit(glow, (cx - radius * 2, cy - radius * 2))
        for i in range(7):  # corpo com volume (borda escura, miolo claro)
            pygame.draw.circle(surface, _shade(body, 0.62 + i * 0.07), center, round(radius - i * 3))
        for i in range(48):  # serrilhado da borda
            a = math.tau * i / 48
            pygame.draw.line(surface, _shade(body, 0.5),
                             (cx + math.cos(a) * (radius - 1), cy + math.sin(a) * (radius - 1)),
                             (cx + math.cos(a) * (radius - 7), cy + math.sin(a) * (radius - 7)), 2)
        pygame.draw.circle(surface, (16, 14, 14), center, core_r + gap_px)  # folga
        if lock.in_window and not lock.jammed:  # folga "certa": a luz verde vaza pela fresta
            pulse = 0.6 + 0.4 * math.sin(time * 8)
            pygame.draw.circle(surface, _shade(config.COLOR_TEMP_IDEAL, pulse), center, core_r + gap_px, max(2, gap_px - 2))

        steel = config.COLOR_STEEL
        for i in range(5):  # núcleo de aço com volume
            pygame.draw.circle(surface, _shade(steel, 0.7 + i * 0.08), center, round(core_r - i * 4))
        pygame.draw.circle(surface, _shade(steel, 0.45), center, core_r, 2)
        for i in range(5):  # pinos (metade do corpo fixa, metade do núcleo girando)
            a = -math.pi / 2 + (i - 2) * 0.3
            ca, sa = math.cos(a), math.sin(a)
            driver_in, driver_out = core_r + gap_px, core_r + gap_px + 18
            pygame.draw.line(surface, _shade(body, 0.45), (cx + ca * driver_in, cy + sa * driver_in),
                             (cx + ca * driver_out, cy + sa * driver_out), 7)
            pygame.draw.line(surface, (220, 222, 228), rot(ca * (core_r - 30), sa * (core_r - 30)), rot(ca * (core_r - 1), sa * (core_r - 1)), 7)
            pygame.draw.circle(surface, _shade(steel, 0.5), [round(v) for v in rot(ca * (core_r - 30), sa * (core_r - 30))], 3)
        keyway = [rot(-6, -26), rot(6, -26), rot(6, 22), rot(-6, 22)]
        pygame.draw.polygon(surface, (24, 24, 28), keyway)
        # Chave de tensão: haste no rasgo + cabeça para fora, girando junto.
        key_color = (226, 196, 90)
        pygame.draw.polygon(surface, key_color, [rot(-3, -18), rot(3, -18), rot(3, 40), rot(-3, 40)])
        head = [round(v) for v in rot(0, 52)]
        pygame.draw.circle(surface, key_color, head, 15)
        pygame.draw.circle(surface, _shade(key_color, 0.55), head, 15, 3)
        pygame.draw.circle(surface, (30, 30, 34), head, 5)

        if lock.clec_timer > 0:  # pulso do "clec"
            t = 1 - lock.clec_timer / config.LOCK_CLEC_FLASH
            for k in range(2):
                pygame.draw.circle(surface, config.COLOR_TEMP_IDEAL, center, round(radius + 8 + 50 * t + k * 14), max(1, 4 - k * 2))
        if lock.jammed:
            pulse = 0.5 + 0.5 * math.sin(time * 9)
            pygame.draw.circle(surface, _shade(config.COLOR_TEMP_DANGER, 0.6 + 0.4 * pulse), center, radius + 5, 4)
        elif lock.unlocked:
            pygame.draw.circle(surface, config.COLOR_UI_OK, center, radius + 5, 4)
        if heat > 0.25:  # ar quente tremulando acima do latão
            for k in range(3):
                pts = []
                for j in range(14):
                    y = cy - radius - 6 - j * 6
                    x = cx + (k - 1) * 38 + math.sin(time * 6 + j * 0.7 + k * 2) * 6
                    pts.append((x, y))
                color = _blend((90, 90, 90), body, 0.6)
                alpha_color = (*color, round(min(1.0, heat) * 90))
                line_surf = pygame.Surface((80, 100), pygame.SRCALPHA)
                local = [(x - (cx - 40 + (k - 1) * 38), y - (cy - radius - 96)) for x, y in pts]
                pygame.draw.lines(line_surf, alpha_color, False, local, 2)
                surface.blit(line_surf, (cx - 40 + (k - 1) * 38, cy - radius - 96))

    # ------------------------------------------------------------------
    # Reagentes (hexágono com borda, cor por classe — GDD §6)
    # ------------------------------------------------------------------
    @staticmethod
    def _hexagon_points(center, radius: float):
        return [
            (center[0] + math.cos(math.radians(60 * i - 30)) * radius,
             center[1] + math.sin(math.radians(60 * i - 30)) * radius)
            for i in range(6)
        ]

    def _draw_pickup(self, surface, camera, point) -> None:
        center = camera.world_to_screen(point.pos)
        icon = self.sprite(f"pickup_{point.source_id}")
        if icon is None:
            self.draw_hexagon(surface, center, point.radius, point.display_class)
            return
        # Anel na cor da classe (GDD: ciano/âmbar) mantém a leitura do tipo de reagente.
        color = config.REAGENT_CLASS_COLORS[point.display_class]
        pygame.draw.circle(surface, _shade(color, 0.5), center, point.radius + 5, 2)
        surface.blit(icon, icon.get_rect(center=center))

    def draw_hexagon(self, surface, center, radius: float, item_class: str) -> None:
        icon = self.sprite(f"icon_{item_class}")
        if icon is not None:  # ícone de vidraria por classe (HUD, bancada, ficha)
            size = round(radius * 2.6)
            scaled = self._scaled(f"icon_{item_class}", (size, size))
            surface.blit(scaled, scaled.get_rect(center=(round(center[0]), round(center[1]))))
            return
        color = config.REAGENT_CLASS_COLORS[item_class]
        points = self._hexagon_points(center, radius)
        pygame.draw.polygon(surface, _shade(color, 0.45), points)
        pygame.draw.polygon(surface, color, points, 2)
        pygame.draw.circle(surface, color, (round(center[0]), round(center[1])), max(2, round(radius * 0.25)))

    def draw_item_icon(self, surface, item_id: str, item_class: str, center, size: int, alpha: int = 255) -> None:
        """Ícone próprio do item (frasco, pó, ferramenta...) com `size` px; hexágono da classe como reserva."""
        name = f"item_{item_id}"
        if self.sprite(name) is None:
            self.draw_hexagon(surface, center, size * 0.3, item_class)
            return
        icon = self._scaled(name, (size, size))
        if alpha < 255:
            icon = icon.copy()
            icon.set_alpha(alpha)
        surface.blit(icon, icon.get_rect(center=(round(center[0]), round(center[1]))))

    def draw_effect_icon(self, surface, kind: str, center, size: int) -> None:
        """Ícone do efeito de uma síntese: heal (coração), armor (placa) ou gas_filter (máscara)."""
        key = ("effect", kind, size)
        if key not in self._sprite_cache:
            base = {"heal": lambda: self.icon("heart_full"), "armor": lambda: self.icon("armor_full"),
                    "gas_filter": self._make_gas_mask}[kind]()
            w, h = base.get_size()
            scale = size / max(w, h)
            self._sprite_cache[key] = pygame.transform.smoothscale(base, (round(w * scale), round(h * scale)))
        icon = self._sprite_cache[key]
        surface.blit(icon, icon.get_rect(center=(round(center[0]), round(center[1]))))

    # ------------------------------------------------------------------
    # Barreiras químicas
    # ------------------------------------------------------------------
    def _blob_outline(self, seed, center, radius: float, time: float, wobble: float, vertices: int = 18):
        """Polígono irregular e ondulante (gás, poças)."""
        if seed not in self._cloud_phases:
            rng = random.Random(seed * 7919)
            self._cloud_phases[seed] = [(rng.uniform(0, math.tau), rng.uniform(0.8, 1.6)) for _ in range(vertices)]
        points = []
        phases = self._cloud_phases[seed]
        for i, (phase, speed) in enumerate(phases):
            angle = math.tau * i / len(phases)
            r = radius * (1 - wobble + wobble * math.sin(time * speed + phase))
            points.append((center.x + math.cos(angle) * r, center.y + math.sin(angle) * r))
        return points

    def _draw_acid_puddle(self, overlay, camera, puddle) -> None:
        points = [camera.world_to_screen(p) for p in self._blob_outline(puddle.seed, puddle.pos, puddle.radius, puddle.time * 0.4, 0.06)]
        if puddle.state == ACTIVE:
            self._dirty.append(pygame.draw.polygon(overlay, (*config.COLOR_TOXIC, 110), points))
            self._dirty.append(pygame.draw.polygon(overlay, (*config.COLOR_TOXIC, 200), points, 2))
            self._draw_bubbles(overlay, camera, puddle, count=6, color=config.COLOR_TOXIC, alpha=150, rise=4)
            if puddle.partial_timer > 0:  # neutralização parcial: efervescência curta
                fade = puddle.partial_timer / config.PARTIAL_REACTION_FLASH
                self._draw_bubbles(overlay, camera, puddle, count=24, color=(240, 250, 240), alpha=round(230 * fade), rise=16)
            return
        # Reagindo: o verde dá lugar ao branco do CaSO4 enquanto o CO2 borbulha.
        t = puddle.reaction_progress
        color = _blend(config.COLOR_TOXIC, config.COLOR_ACID_NEUTRALIZED, t)
        self._dirty.append(pygame.draw.polygon(overlay, (*color, round(110 - 60 * t)), points))
        self._dirty.append(pygame.draw.polygon(overlay, (*color, round(200 - 120 * t)), points, 2))
        if puddle.state != DONE:
            self._draw_bubbles(overlay, camera, puddle, count=40, color=(240, 250, 240), alpha=230, rise=18)

    def _draw_bubbles(self, overlay, camera, puddle, count: int, color, alpha: int, rise: float) -> None:
        rng = random.Random(puddle.seed)
        for _ in range(count):
            angle = rng.uniform(0, math.tau)
            dist = math.sqrt(rng.random()) * puddle.radius * 0.85
            cycle = (puddle.time * rng.uniform(0.8, 1.6) + rng.random()) % 1.0
            x = puddle.pos.x + math.cos(angle) * dist
            y = puddle.pos.y + math.sin(angle) * dist - cycle * rise
            size = 2 + round(3 * math.sin(cycle * math.pi))
            self._dirty.append(pygame.draw.circle(overlay, (*color, round(alpha * (1 - cycle))), camera.world_to_screen((x, y)), size, 1))

    def _draw_grate(self, surface, camera, grate) -> None:
        rect = camera.rect_to_screen(grate.rect)
        # Progresso visual: o quanto já foi dissolvido (parcial) + a reação final.
        t = max(grate.reaction_progress, 1 - grate.integrity) if grate.state == ACTIVE else grate.reaction_progress
        bar_color = _blend(config.COLOR_RUST, config.COLOR_FECL3, t)
        thickness = max(1, round(6 * (1 - t)))
        pygame.draw.rect(surface, config.COLOR_RUST_DARK, (rect.left, rect.top + 6, rect.width, 5))
        pygame.draw.rect(surface, config.COLOR_RUST_DARK, (rect.left, rect.bottom - 11, rect.width, 5))
        for i in range(5):
            x = rect.left + 4 + i * (rect.width - 8) // 4
            pygame.draw.line(surface, bar_color, (x, rect.top), (x, rect.bottom), thickness)
        if grate.state != ACTIVE or grate.integrity < 1:
            # Escorrido amarelado de FeCl3 descendo pelas barras.
            drip = round(rect.height * t)
            for i in range(5):
                x = rect.left + 4 + i * (rect.width - 8) // 4
                pygame.draw.line(surface, config.COLOR_FECL3, (x + 1, rect.top), (x + 1, rect.top + drip), 2)

    def draw_toxic_clouds(self, surface, camera, world) -> None:
        """Desenhadas depois do jogador: o gás fica "por cima" de quem está dentro."""
        clouds = [obj for obj in world.interactables if isinstance(obj, ToxicCloud)]
        view = camera.view_rect
        clouds = [c for c in clouds if view.inflate(c.radius * 2, c.radius * 2).collidepoint(c.pos)]
        if not clouds:
            return
        overlay = self._overlay_surface(surface.get_size())
        for cloud in clouds:
            outline = self._blob_outline(cloud.seed, cloud.pos, cloud.radius * 1.06, cloud.time, 0.14)
            points = [camera.world_to_screen(p) for p in outline]
            pulse = 0.5 + 0.5 * math.sin(cloud.time * 2.0 + cloud.seed)
            self._dirty.append(pygame.draw.polygon(overlay, (*config.COLOR_TOXIC, round(55 + 25 * pulse)), points))
            self._dirty.append(pygame.draw.polygon(overlay, (*config.COLOR_TOXIC, 150), points, 2))
        self._commit_overlay(surface)

    def _draw_bear_trap(self, surface, camera, world, trap, debug: bool) -> None:
        center = camera.world_to_screen(trap.pos)
        r = trap.radius
        icon = self.sprite("trap_armed" if trap.armed else "trap_sprung")
        if icon is not None:
            hidden = trap.armed and not debug and world.floor_at(trap.pos) == "grass"
            if hidden:  # oculta na vegetação: quase transparente
                icon = icon.copy()
                icon.set_alpha(70)
            surface.blit(icon, icon.get_rect(center=center))
            if debug:
                pygame.draw.circle(surface, config.COLOR_DEBUG, center, r, 1)
            return
        if trap.armed:
            color = config.COLOR_BEAR_TRAP
            floor = world.floor_at(trap.pos)
            if floor == "grass" and not debug:
                # Oculta na vegetação: quase da cor da grama.
                color = _blend(color, config.FLOOR_TYPES["grass"]["color"], 0.72)
            pygame.draw.circle(surface, color, center, r, 2)
            for i in range(8):  # dentes da mandíbula
                angle = math.tau * i / 8
                outer = (center[0] + math.cos(angle) * r, center[1] + math.sin(angle) * r)
                inner = (center[0] + math.cos(angle) * (r - 6), center[1] + math.sin(angle) * (r - 6))
                pygame.draw.line(surface, color, outer, inner, 2)
            pygame.draw.circle(surface, color, center, 3)
        else:
            # Disparada: mandíbulas fechadas, bem visível.
            jaw = pygame.Rect(0, 0, r * 2, 8)
            jaw.center = center
            pygame.draw.rect(surface, config.COLOR_BEAR_TRAP_SPRUNG, jaw, border_radius=3)
            pygame.draw.rect(surface, config.COLOR_BEAR_TRAP, jaw, 1, border_radius=3)
        if debug:
            pygame.draw.circle(surface, config.COLOR_DEBUG, center, r, 1)

    # ------------------------------------------------------------------
    # Som (anel translúcido expansível — Roteiro Etapa 2)
    # ------------------------------------------------------------------
    def draw_sound_events(self, surface, camera, events) -> None:
        view = camera.view_rect
        visible = [e for e in events if view.inflate(e.radius * 2, e.radius * 2).collidepoint(e.pos)]
        if not visible:
            return
        overlay = self._overlay_surface(surface.get_size())
        rings = []
        for event in visible:
            eased = 1 - (1 - event.progress) ** 3  # expande rápido e desacelera
            radius = round(event.radius * eased)
            if radius < 2:
                continue
            fade = 1 - event.progress
            rings.append((camera.world_to_screen(event.pos), radius, fade))
        for center, radius, fade in rings:  # preenchimentos primeiro...
            self._dirty.append(pygame.draw.circle(overlay, (*config.COLOR_SOUND_RING, round(22 * fade)), center, radius))
        for center, radius, fade in rings:  # ...contornos por cima
            self._dirty.append(pygame.draw.circle(overlay, (*config.COLOR_SOUND_RING, round(190 * fade)), center, radius, 2))
        self._commit_overlay(surface)

    # ------------------------------------------------------------------
    # Jogador
    # ------------------------------------------------------------------
    def _shadow(self, radius: int) -> pygame.Surface:
        if radius not in self._shadow_cache:
            shadow = pygame.Surface((radius * 2, radius), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, config.COLOR_SHADOW, shadow.get_rect())
            self._shadow_cache[radius] = shadow
        return self._shadow_cache[radius]

    def draw_player(self, surface: pygame.Surface, camera, player) -> None:
        ground_x, ground_y = camera.world_to_screen(player.pos)
        lift = player.jump_offset

        # Sombra no chão: mostra onde está a hitbox real durante o pulo.
        shadow = self._shadow(player.radius)
        surface.blit(shadow, shadow.get_rect(center=(ground_x, ground_y + player.radius // 2)))

        # Pisca durante os i-frames após levar dano.
        if player.invulnerable and int(player.invulnerable_timer * 12) % 2 == 0:
            return

        # Corpo sobe e cresce levemente no ápice do pulo.
        body_radius = round(player.radius * (1 + 0.25 * lift / config.JUMP_HEIGHT))
        center = (ground_x, ground_y - round(lift))
        if self.sprites.get("player") is not None and self.use_sprites:
            name = "player"
            if player.posture is Posture.SNEAK:  # agachado: tom mais escuro (cache próprio)
                name = "player_sneak"
                if name not in self.sprites:
                    dark = self.sprites["player"].copy()
                    dark.fill((175, 175, 175), special_flags=pygame.BLEND_RGB_MULT)
                    self.sprites[name] = dark
            body = self._rotated(name, player.facing, body_radius / player.radius)
            surface.blit(body, body.get_rect(center=center))
            return
        color = config.COLOR_PLAYER
        if player.posture is Posture.SNEAK:
            color = _shade(color, 0.7)  # agachado: tom mais escuro
        pygame.draw.circle(surface, color, center, body_radius)

        tip = (
            center[0] + round(player.facing.x * (body_radius + 10)),
            center[1] + round(player.facing.y * (body_radius + 10)),
        )
        pygame.draw.line(surface, config.COLOR_PLAYER_DIRECTION, center, tip, 3)

    # ------------------------------------------------------------------
    # Ícones do HUD (corações e placas de armadura)
    # ------------------------------------------------------------------
    def _make_heart(self, color) -> pygame.Surface:
        icon = pygame.Surface((26, 24), pygame.SRCALPHA)
        for outline, grow in ((True, 1), (False, 0)):
            c = config.COLOR_ICON_OUTLINE if outline else color
            pygame.draw.circle(icon, c, (7, 8), 6 + grow)
            pygame.draw.circle(icon, c, (19, 8), 6 + grow)
            pygame.draw.polygon(icon, c, [(1 - grow, 10), (25 + grow, 10), (13, 23 + grow)])
        return icon

    def _make_shield(self, color) -> pygame.Surface:
        icon = pygame.Surface((22, 24), pygame.SRCALPHA)
        shape = [(2, 3), (11, 0), (20, 3), (20, 12), (11, 23), (2, 12)]
        pygame.draw.polygon(icon, color, shape)
        pygame.draw.polygon(icon, config.COLOR_ICON_OUTLINE, shape, 2)
        return icon

    @staticmethod
    def _make_gas_mask() -> pygame.Surface:
        """Máscara de gás de frente (efeito do filtro de carvão ativado)."""
        icon = pygame.Surface((96, 96), pygame.SRCALPHA)
        outline = config.COLOR_ICON_OUTLINE
        face = [(20, 22), (48, 10), (76, 22), (80, 52), (64, 80), (32, 80), (16, 52)]
        pygame.draw.polygon(icon, (88, 96, 92), face)
        pygame.draw.polygon(icon, outline, face, 5)
        for cx in (34, 62):  # lentes
            pygame.draw.circle(icon, (60, 220, 230), (cx, 40), 12)
            pygame.draw.circle(icon, (200, 250, 255), (cx - 4, 36), 4)
            pygame.draw.circle(icon, outline, (cx, 40), 13, 4)
        pygame.draw.circle(icon, (58, 62, 60), (48, 74), 17)  # filtro
        for r in (17, 10):
            pygame.draw.circle(icon, outline, (48, 74), r, 4)
        for dx in (-5, 0, 5):
            pygame.draw.line(icon, outline, (48 + dx, 68), (48 + dx, 80), 2)
        return icon

    def icon(self, name: str) -> pygame.Surface:
        if not self._icons:
            self._icons = {
                "heart_full": self._make_heart(config.COLOR_HEART),
                "heart_empty": self._make_heart(config.COLOR_HEART_EMPTY),
                "armor_full": self._make_shield(config.COLOR_ARMOR),
                "armor_empty": self._make_shield(config.COLOR_ARMOR_EMPTY),
            }
        return self._icons[name]

    def draw_meter_icon(self, surface, kind: str, pos, fill: float) -> None:
        """Desenha um ícone cheio, vazio ou pela metade (fill entre 0 e 1)."""
        empty = self.icon(f"{kind}_empty")
        surface.blit(empty, pos)
        if fill <= 0:
            return
        full = self.icon(f"{kind}_full")
        width = round(full.get_width() * min(1.0, fill))
        surface.blit(full, pos, pygame.Rect(0, 0, width, full.get_height()))

    # ------------------------------------------------------------------
    # Texto e painéis de interface
    # ------------------------------------------------------------------
    def text(self, surface, text: str, pos, font: str = "normal", color=config.COLOR_UI_TEXT,
             anchor: str = "topleft", alpha: int = 255) -> pygame.Rect:
        label = self.fonts[font].render(text, True, color)
        if alpha < 255:
            label.set_alpha(alpha)
        rect = label.get_rect(**{anchor: pos})
        surface.blit(label, rect)
        return rect

    def text_width(self, text: str, font: str = "normal") -> int:
        return self.fonts[font].size(text)[0]

    def panel(self, surface, rect: pygame.Rect, border=config.COLOR_UI_BORDER) -> None:
        box = pygame.Surface(rect.size, pygame.SRCALPHA)
        box.fill(config.COLOR_UI_PANEL)
        surface.blit(box, rect.topleft)
        pygame.draw.rect(surface, border, rect, 1, border_radius=4)

    # ------------------------------------------------------------------
    # Telas e depuração
    # ------------------------------------------------------------------
    def draw_victory(self, surface: pygame.Surface, summary: str, hint_text: str) -> None:
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((0, 10, 6, 185))
        surface.blit(shade, (0, 0))
        cx, cy = surface.get_width() // 2, surface.get_height() // 2
        title = self.big_font.render("VOCÊ ESCAPOU!", True, config.COLOR_UI_OK)
        subtitle = self.medium_font.render("Saída da zona de colapso alcançada — 15 setores vencidos", True, config.COLOR_UI_TEXT)
        info = self.medium_font.render(summary, True, config.COLOR_UI_HIGHLIGHT)
        hint = self.medium_font.render(hint_text, True, config.COLOR_DEBUG_TEXT)
        surface.blit(title, title.get_rect(center=(cx, cy - 60)))
        surface.blit(subtitle, subtitle.get_rect(center=(cx, cy)))
        surface.blit(info, info.get_rect(center=(cx, cy + 40)))
        surface.blit(hint, hint.get_rect(center=(cx, cy + 90)))

    def draw_game_over(self, surface: pygame.Surface, summary: str = "", hint_text: str = "Pressione R para reiniciar") -> None:
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        surface.blit(shade, (0, 0))
        cx, cy = surface.get_width() // 2, surface.get_height() // 2
        title = self.big_font.render("GAME OVER", True, config.COLOR_GAMEOVER_TEXT)
        hint = self.medium_font.render(hint_text, True, config.COLOR_DEBUG_TEXT)
        surface.blit(title, title.get_rect(center=(cx, cy - 30)))
        if summary:
            info = self.medium_font.render(summary, True, config.COLOR_UI_HIGHLIGHT)
            surface.blit(info, info.get_rect(center=(cx, cy + 25)))
        surface.blit(hint, hint.get_rect(center=(cx, cy + 65)))

    def draw_debug(self, surface: pygame.Surface, camera, world, player, lines, top: int = 8) -> None:
        for rect in world.solid_rects_near(player.pos, player.radius * 3, include_low=True):
            pygame.draw.rect(surface, config.COLOR_DEBUG_NEAR, camera.rect_to_screen(rect), 1)
        pygame.draw.circle(surface, config.COLOR_DEBUG, camera.world_to_screen(player.pos), player.radius, 1)
        for obj in world.interactables:
            if isinstance(obj, (ToxicCloud, AcidPuddle)):
                pygame.draw.circle(surface, config.COLOR_DEBUG, camera.world_to_screen(obj.pos), round(obj.radius), 1)

        y = top
        for text in lines:
            label = self.debug_font.render(text, True, config.COLOR_DEBUG_TEXT)
            backdrop = pygame.Surface((label.get_width() + 8, label.get_height() + 2), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, 150))
            surface.blit(backdrop, (6, y - 1))
            surface.blit(label, (10, y))
            y += label.get_height() + 3
