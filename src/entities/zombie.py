"""Zumbi patrulheiro com Máquina de Estados Finitos (GDD §5, Roteiro Etapa 5).

Estados:
  PATROL      anda devagar entre os pontos da rota, parando e olhando em volta;
  SUSPICIOUS  ouviu um som: vira para a origem, vai até lá e vasculha;
  CHASE       viu o jogador no cone (80°, 320 px, sem obstáculo): persegue rápido;
  SEARCH      perdeu a linha de visão: corre até a última posição conhecida
              (last_known_pos), vasculha alguns pontos ao redor e volta a patrulhar.

Percepção:
  * visão  -> systems/vision.py (raycasting; paredes, troncos e portas bloqueiam);
              agachado na grama alta o jogador só é visto a metade da distância;
  * audição -> lista de SoundEvent da acústica: ouve quem estiver dentro do raio.

Apenas lógica: o desenho (triângulo verde-musgo + cone) fica no AssetManager.
"""
import heapq
import math
import random
from enum import Enum

import pygame

import config
from src.entities.player import DamageType, Posture
from src.systems import vision


class ZombieState(Enum):
    PATROL = "patrulha"
    SUSPICIOUS = "suspeito"
    CHASE = "perseguição"
    SEARCH = "busca"


# ----------------------------------------------------------------------
# Navegação: A* no grid de tiles
# ----------------------------------------------------------------------
_NEIGHBORS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def _tile_of(world, point):
    return int(point[0] // world.tile_size), int(point[1] // world.tile_size)


def _tile_center(world, tile) -> pygame.Vector2:
    size = world.tile_size
    return pygame.Vector2((tile[0] + 0.5) * size, (tile[1] + 0.5) * size)


def walkable_line(world, a, b, step: float = 12.0) -> bool:
    """Segmento inteiro sobre tiles transitáveis (amostrado a cada `step` px)."""
    a, b = pygame.Vector2(a), pygame.Vector2(b)
    length = a.distance_to(b)
    samples = max(1, int(length / step))
    for i in range(samples + 1):
        point = a.lerp(b, i / samples)
        if not world.nav_passable(*_tile_of(world, point)):
            return False
    return True


def _nearest_passable(world, tile, radius: int = 2):
    if world.nav_passable(*tile):
        return tile
    candidates = [
        (tile[0] + dx, tile[1] + dy)
        for dx in range(-radius, radius + 1)
        for dy in range(-radius, radius + 1)
        if world.nav_passable(tile[0] + dx, tile[1] + dy)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda t: (t[0] - tile[0]) ** 2 + (t[1] - tile[1]) ** 2)


def find_path(world, start, goal, max_nodes: int = 3000):
    """Caminho (lista de pontos) de start até goal, ou None se não houver.

    A* com 8 vizinhos, sem cortar quinas, seguido de um "puxa-fio" que
    remove pontos intermediários quando a reta entre eles é transitável.
    """
    start_tile = _tile_of(world, start)
    goal_tile = _nearest_passable(world, _tile_of(world, goal))
    if goal_tile is None:
        return None

    def heuristic(tile):
        dx, dy = abs(tile[0] - goal_tile[0]), abs(tile[1] - goal_tile[1])
        return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)  # distância octil

    open_heap = [(heuristic(start_tile), 0, start_tile)]
    came_from = {start_tile: None}
    cost = {start_tile: 0.0}
    counter = 0
    while open_heap and counter < max_nodes:
        _, _, current = heapq.heappop(open_heap)
        if current == goal_tile:
            break
        for dx, dy in _NEIGHBORS:
            nxt = (current[0] + dx, current[1] + dy)
            if not world.nav_passable(*nxt):
                continue
            if dx and dy and not (world.nav_passable(current[0] + dx, current[1]) and world.nav_passable(current[0], current[1] + dy)):
                continue  # não corta quinas
            new_cost = cost[current] + (math.sqrt(2) if dx and dy else 1.0)
            if new_cost < cost.get(nxt, float("inf")):
                cost[nxt] = new_cost
                came_from[nxt] = current
                counter += 1
                heapq.heappush(open_heap, (new_cost + heuristic(nxt), counter, nxt))
    if goal_tile not in came_from:
        return None

    tiles = []
    node = goal_tile
    while node is not None:
        tiles.append(node)
        node = came_from[node]
    tiles.reverse()
    points = [_tile_center(world, t) for t in tiles[1:]]
    exact_goal = pygame.Vector2(goal)
    if world.nav_passable(*_tile_of(world, exact_goal)):
        points = points[:-1] + [exact_goal] if points else [exact_goal]

    # Puxa-fio: corta caminho quando a reta for transitável.
    smoothed, anchor = [], pygame.Vector2(start)
    i = 0
    while i < len(points):
        j = len(points) - 1
        while j > i and not walkable_line(world, anchor, points[j]):
            j -= 1
        smoothed.append(points[j])
        anchor = points[j]
        i = j + 1
    return smoothed


# ----------------------------------------------------------------------
# Zumbi
# ----------------------------------------------------------------------
class Zombie:
    _next_seed = 0

    def __init__(self, pos, route):
        self.pos = pygame.Vector2(pos)
        self.radius = config.ZOMBIE_RADIUS
        self.route = [pygame.Vector2(p) for p in route] or [pygame.Vector2(pos)]
        self.route_index = 0
        first = self.route[0] - self.pos
        self.facing = first.normalize() if first.length_squared() > 1 else pygame.Vector2(1, 0)

        self.state = ZombieState.PATROL
        self.state_timer = 0.0
        self.path = None           # pontos a seguir (None = recalcular)
        self.wait_timer = 0.0      # parado (pausa na rota / olhando em volta)
        self.look_base = None      # direção central ao "olhar em volta"
        self._look_clock = 0.0
        self.target = None         # ponto de interesse atual
        self.last_known_pos = None
        self.search_points = []
        self.last_heard_uid = 0
        self.sees_player = False
        self.alert_timer = 0.0     # pulso visual do "!" ao avistar
        self._stuck_timer = 0.0
        self._stuck_anchor = pygame.Vector2(self.pos)
        self._chase_repath = 0.0
        self.events = []   # "alert" (avistou) / "groan" (ouviu algo): viram sons no jogo

        self.rng = random.Random(1234 + Zombie._next_seed)
        Zombie._next_seed += 1

    # ------------------------------------------------------------------
    # Percepção
    # ------------------------------------------------------------------
    def can_see(self, player, world) -> bool:
        view_range = config.ZOMBIE_VIEW_RANGE
        hidden_in_grass = (player.posture is Posture.SNEAK and not player.airborne
                           and world.floor_at(player.pos) == "grass")
        if hidden_in_grass:
            view_range *= config.GRASS_SNEAK_VISIBILITY
        close = self.pos.distance_to(player.pos) <= config.ZOMBIE_PROXIMITY_SENSE
        if close and vision.has_line_of_sight(world, self.pos, player.pos):
            return True  # encostou: percebe mesmo pelas costas
        return vision.can_see(world, self.pos, self.facing, player.pos, config.ZOMBIE_FOV_DEG, view_range)

    def _listen(self, acoustics):
        """Som mais recente (ainda não processado) audível daqui, ou None."""
        heard = None
        for event in acoustics.events:
            if event.uid <= self.last_heard_uid:
                continue
            if event.audible_at(self.pos) and (heard is None or event.uid > heard.uid):
                heard = event
        if acoustics.events:
            self.last_heard_uid = max(self.last_heard_uid, max(e.uid for e in acoustics.events))
        return heard

    # ------------------------------------------------------------------
    # Transições
    # ------------------------------------------------------------------
    def _enter(self, state: ZombieState) -> None:
        self.state = state
        self.state_timer = 0.0
        self.path = None
        self.wait_timer = 0.0
        self.look_base = None
        self._stuck_timer = 0.0

    def _enter_suspicious(self, origin) -> None:
        self._enter(ZombieState.SUSPICIOUS)
        self.target = pygame.Vector2(origin)

    def _enter_search(self) -> None:
        self._enter(ZombieState.SEARCH)
        self.target = pygame.Vector2(self.last_known_pos)
        self.search_points = []

    # ------------------------------------------------------------------
    # Atualização
    # ------------------------------------------------------------------
    def update(self, dt: float, player, world, acoustics) -> None:
        self.state_timer += dt
        self.alert_timer = max(0.0, self.alert_timer - dt)

        self.sees_player = self.can_see(player, world)
        heard = self._listen(acoustics)
        if self.sees_player:
            self.last_known_pos = pygame.Vector2(player.pos)
            if self.state is not ZombieState.CHASE:
                self._enter(ZombieState.CHASE)
                self.alert_timer = 0.8
                self.events.append("alert")
        elif self.state is ZombieState.CHASE:
            self._enter_search()
        elif heard is not None:
            if self.state is not ZombieState.SUSPICIOUS:
                self.events.append("groan")
            self._enter_suspicious(heard.pos)

        if self.state is ZombieState.PATROL:
            self._update_patrol(dt, world)
        elif self.state is ZombieState.SUSPICIOUS:
            self._update_suspicious(dt, world)
        elif self.state is ZombieState.CHASE:
            self._update_chase(dt, player, world)
        elif self.state is ZombieState.SEARCH:
            self._update_search(dt, world)

        self._try_attack(player)

    def _update_patrol(self, dt, world) -> None:
        if self.wait_timer > 0:
            self.wait_timer -= dt
            self._look_around(dt)
            return
        goal = self.route[self.route_index]
        if self._go_to(dt, goal, config.ZOMBIE_SPEED_PATROL, config.ZOMBIE_TURN_RATE, world):
            self.route_index = (self.route_index + 1) % len(self.route)
            self.wait_timer = config.ZOMBIE_PATROL_PAUSE
            self.look_base = None

    def _update_suspicious(self, dt, world) -> None:
        if self.state_timer < config.ZOMBIE_REACTION_TIME:
            self._turn_towards(self.target - self.pos, dt, config.ZOMBIE_TURN_RATE * 1.5)  # vira para o som
            return
        if self.wait_timer > 0:  # chegou: olha em volta
            self.wait_timer -= dt
            self._look_around(dt)
            if self.wait_timer <= 0:
                self._enter(ZombieState.PATROL)
            return
        if self._go_to(dt, self.target, config.ZOMBIE_SPEED_SUSPICIOUS, config.ZOMBIE_TURN_RATE, world):
            self.wait_timer = config.ZOMBIE_LOOK_AROUND_TIME
            self.look_base = None

    def _update_chase(self, dt, player, world) -> None:
        self._turn_towards(player.pos - self.pos, dt, config.ZOMBIE_TURN_RATE_CHASE)
        if walkable_line(world, self.pos, player.pos):
            self.path = None
            self._step_towards(player.pos, config.ZOMBIE_SPEED_CHASE, dt, world, turn=False)
        else:
            # Visível mas não alcançável em linha reta (ex.: entulho no meio): contorna.
            self._chase_repath -= dt
            if self.path is None or self._chase_repath <= 0:
                self.path = find_path(world, self.pos, player.pos) or []
                self._chase_repath = 0.5
            self._follow_path(dt, config.ZOMBIE_SPEED_CHASE, config.ZOMBIE_TURN_RATE_CHASE, world)

    def _update_search(self, dt, world) -> None:
        if self.wait_timer > 0:
            self.wait_timer -= dt
            self._look_around(dt)
            return
        if self._go_to(dt, self.target, config.ZOMBIE_SPEED_SEARCH, config.ZOMBIE_TURN_RATE, world):
            if not self.search_points and self.target == self.last_known_pos:
                self.search_points = self._pick_search_points(world)
            if self.search_points:
                self.target = self.search_points.pop(0)
                self.wait_timer = 1.0
                self.look_base = None
                self.path = None
            else:
                self._enter(ZombieState.PATROL)

    def _pick_search_points(self, world) -> list:
        origin = self.last_known_pos
        radius = config.ZOMBIE_SEARCH_RADIUS * world.tile_size
        points = []
        for _ in range(30):
            if len(points) >= config.ZOMBIE_SEARCH_POINTS:
                break
            angle = self.rng.uniform(0, math.tau)
            dist = self.rng.uniform(radius * 0.4, radius)
            candidate = origin + pygame.Vector2(math.cos(angle), math.sin(angle)) * dist
            if world.nav_passable(*_tile_of(world, candidate)):
                points.append(candidate)
        return points

    # ------------------------------------------------------------------
    # Movimento
    # ------------------------------------------------------------------
    def _go_to(self, dt, goal, speed, turn_rate, world) -> bool:
        """Segue (calculando se preciso) um caminho até goal. True ao chegar."""
        if self.pos.distance_to(goal) <= 8:
            return True
        if self.path is None:
            self.path = find_path(world, self.pos, goal)
            if self.path is None:
                return True  # inalcançável: desiste deste ponto
        self._follow_path(dt, speed, turn_rate, world)
        if self._check_stuck(dt):
            self.path = None
            return True  # preso há muito tempo: considera o ponto visitado
        # Caminho esgotado = chegou o mais perto possível.
        return self.path is not None and not self.path

    def _follow_path(self, dt, speed, turn_rate, world) -> None:
        while self.path and self.pos.distance_to(self.path[0]) <= 6:
            self.path.pop(0)
        if not self.path:
            return
        self._turn_towards(self.path[0] - self.pos, dt, turn_rate)
        self._step_towards(self.path[0], speed, dt, world, turn=False)

    def _step_towards(self, point, speed, dt, world, turn=True) -> None:
        delta = pygame.Vector2(point) - self.pos
        dist = delta.length()
        if dist < 1e-6:
            return
        if turn:
            self._turn_towards(delta, dt, config.ZOMBIE_TURN_RATE)
        self.pos += delta / dist * min(dist, speed * dt)
        world.resolve_circle(self.pos, self.radius, include_low=True)  # zumbis não pulam entulho

    def _check_stuck(self, dt) -> bool:
        if self.pos.distance_to(self._stuck_anchor) > 4:
            self._stuck_anchor = pygame.Vector2(self.pos)
            self._stuck_timer = 0.0
            return False
        self._stuck_timer += dt
        if self._stuck_timer >= config.ZOMBIE_STUCK_TIME:
            self._stuck_timer = 0.0
            return True
        return False

    def _turn_towards(self, direction, dt, rate_deg) -> None:
        direction = pygame.Vector2(direction)
        if direction.length_squared() < 1e-6:
            return
        angle = (self.facing.angle_to(direction) + 180) % 360 - 180
        max_turn = rate_deg * dt
        self.facing = self.facing.rotate(max(-max_turn, min(max_turn, angle))).normalize()

    def _look_around(self, dt) -> None:
        if self.look_base is None:
            self.look_base = pygame.Vector2(self.facing)
            self._look_clock = 0.0
        self._look_clock += dt
        target = self.look_base.rotate(65 * math.sin(self._look_clock * 2.2))
        self._turn_towards(target, dt, config.ZOMBIE_TURN_RATE)

    # ------------------------------------------------------------------
    # Ataque
    # ------------------------------------------------------------------
    def _try_attack(self, player) -> None:
        reach = self.radius + player.radius + config.ZOMBIE_ATTACK_REACH
        if self.pos.distance_to(player.pos) <= reach:
            player.take_damage(config.ZOMBIE_ATTACK_DAMAGE, DamageType.PHYSICAL)
