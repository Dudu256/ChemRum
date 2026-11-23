"""Raycasting 2D e linha de visão (GDD §5 e Roteiro Etapa 5).

Obstáculos que bloqueiam a visão:
  * paredes do grid  -> travessia DDA (Amanatides & Woo): o raio visita só os
    tiles que atravessa, do mais perto ao mais longe;
  * troncos de árvore (círculos) -> interseção raio x círculo;
  * portas fechadas (retângulos dinâmicos) -> método das "slabs".
Grades e entulho baixo NÃO bloqueiam a visão (dá para ver entre as barras
e por cima do entulho).

O mundo precisa oferecer: tile_size, is_opaque(col, row), vision_circles()
e vision_rects().
"""
import math

import pygame

INF = float("inf")


def _ray_vs_grid(world, origin, direction, max_dist: float) -> float:
    size = world.tile_size
    x, y = origin
    dx, dy = direction
    col, row = int(x // size), int(y // size)

    step_x = 1 if dx > 0 else -1
    step_y = 1 if dy > 0 else -1
    # Distância (ao longo do raio) até a próxima borda vertical/horizontal de tile.
    t_max_x = ((col + (step_x > 0)) * size - x) / dx if dx != 0 else INF
    t_max_y = ((row + (step_y > 0)) * size - y) / dy if dy != 0 else INF
    t_delta_x = size / abs(dx) if dx != 0 else INF
    t_delta_y = size / abs(dy) if dy != 0 else INF

    while True:
        if t_max_x < t_max_y:
            t = t_max_x
            t_max_x += t_delta_x
            col += step_x
        else:
            t = t_max_y
            t_max_y += t_delta_y
            row += step_y
        if t > max_dist:
            return max_dist
        if world.is_opaque(col, row):
            return t


def _ray_vs_circle(origin, direction, center, radius: float) -> float:
    ox, oy = origin[0] - center[0], origin[1] - center[1]
    b = ox * direction[0] + oy * direction[1]
    c = ox * ox + oy * oy - radius * radius
    disc = b * b - c
    if disc < 0:
        return INF
    t = -b - math.sqrt(disc)
    return t if t >= 0 else INF  # origem dentro do círculo: ignora


def _ray_vs_rect(origin, direction, rect: pygame.Rect) -> float:
    t_near, t_far = -INF, INF
    for o, d, low, high in ((origin[0], direction[0], rect.left, rect.right),
                            (origin[1], direction[1], rect.top, rect.bottom)):
        if abs(d) < 1e-12:
            if o < low or o > high:
                return INF
            continue
        t1, t2 = (low - o) / d, (high - o) / d
        t_near = max(t_near, min(t1, t2))
        t_far = min(t_far, max(t1, t2))
    if t_near > t_far or t_far < 0:
        return INF
    return max(t_near, 0.0)


def raycast(world, origin, direction, max_dist: float, circles=None, rects=None) -> float:
    """Distância até o primeiro obstáculo opaco (no máximo max_dist).

    `circles`/`rects` permitem passar os obstáculos dinâmicos já filtrados
    (ex.: os 41 raios de um mesmo cone compartilham a mesma lista).
    """
    hit = _ray_vs_grid(world, origin, direction, max_dist)
    for center, radius in (world.vision_circles() if circles is None else circles):
        hit = min(hit, _ray_vs_circle(origin, direction, center, radius))
    for rect in (world.vision_rects() if rects is None else rects):
        hit = min(hit, _ray_vs_rect(origin, direction, rect))
    return hit


def nearby_blockers(world, eye, reach: float):
    """Troncos e portas que podem cruzar algum raio que sai de `eye` com alcance `reach`."""
    eye = pygame.Vector2(eye)
    circles = [(c, r) for c, r in world.vision_circles() if c.distance_to(eye) <= reach + r]
    area = pygame.Rect(eye.x - reach, eye.y - reach, reach * 2, reach * 2)
    rects = [rect for rect in world.vision_rects() if rect.colliderect(area)]
    return circles, rects


def has_line_of_sight(world, a, b) -> bool:
    delta = pygame.Vector2(b) - pygame.Vector2(a)
    dist = delta.length()
    if dist < 1e-6:
        return True
    return raycast(world, a, delta / dist, dist) >= dist - 1e-6


def in_cone(eye, facing: pygame.Vector2, target, fov_deg: float, view_range: float) -> bool:
    delta = pygame.Vector2(target) - pygame.Vector2(eye)
    dist = delta.length()
    if dist > view_range:
        return False
    if dist < 1e-6:
        return True
    angle = (facing.angle_to(delta) + 180) % 360 - 180  # diferença em [-180, 180)
    return abs(angle) <= fov_deg / 2


def can_see(world, eye, facing, target, fov_deg: float, view_range: float) -> bool:
    """Dentro do cone (ângulo + alcance) E sem obstáculo no caminho."""
    return in_cone(eye, facing, target, fov_deg, view_range) and has_line_of_sight(world, eye, target)


def visibility_polygon(world, eye, facing: pygame.Vector2, fov_deg: float, view_range: float, rays: int):
    """Pontos do cone de visão já recortado pelos obstáculos (para desenhar)."""
    points = [pygame.Vector2(eye)]
    base_angle = math.degrees(math.atan2(facing.y, facing.x))
    circles, rects = nearby_blockers(world, eye, view_range)
    for i in range(rays):
        angle = math.radians(base_angle - fov_deg / 2 + fov_deg * i / (rays - 1))
        direction = (math.cos(angle), math.sin(angle))
        dist = raycast(world, eye, direction, view_range, circles, rects)
        points.append(pygame.Vector2(eye[0] + direction[0] * dist, eye[1] + direction[1] * dist))
    return points
