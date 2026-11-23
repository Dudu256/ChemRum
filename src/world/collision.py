"""Geometria de colisão pura (sem desenho).

Funções reutilizáveis por qualquer entidade circular (jogador agora,
zumbis na Etapa 5) contra retângulos alinhados aos eixos (paredes, entulho).
"""
import math

import pygame


def circle_rect_push(center: pygame.Vector2, radius: float, rect: pygame.Rect):
    """Retorna o vetor mínimo que tira o círculo de dentro do retângulo.

    Retorna None se não houver sobreposição. O vetor aponta para fora da
    parede; normalizado, ele é a normal da superfície tocada.
    """
    closest_x = min(max(center.x, rect.left), rect.right)
    closest_y = min(max(center.y, rect.top), rect.bottom)
    dx = center.x - closest_x
    dy = center.y - closest_y
    dist_sq = dx * dx + dy * dy

    if dist_sq >= radius * radius:
        return None

    if dist_sq > 1e-9:
        dist = math.sqrt(dist_sq)
        overlap = radius - dist
        return pygame.Vector2(dx / dist * overlap, dy / dist * overlap)

    # Centro dentro do retângulo: empurra pelo eixo de menor penetração.
    to_left = center.x - rect.left
    to_right = rect.right - center.x
    to_top = center.y - rect.top
    to_bottom = rect.bottom - center.y
    smallest = min(to_left, to_right, to_top, to_bottom)
    if smallest == to_left:
        return pygame.Vector2(-(to_left + radius), 0)
    if smallest == to_right:
        return pygame.Vector2(to_right + radius, 0)
    if smallest == to_top:
        return pygame.Vector2(0, -(to_top + radius))
    return pygame.Vector2(0, to_bottom + radius)


def circle_circle_push(center: pygame.Vector2, radius: float, other_center, other_radius: float):
    """Vetor mínimo que separa dois círculos (ou None se não se tocam)."""
    offset = center - pygame.Vector2(other_center)
    min_dist = radius + other_radius
    dist_sq = offset.length_squared()
    if dist_sq >= min_dist * min_dist:
        return None
    if dist_sq < 1e-9:
        return pygame.Vector2(min_dist, 0)
    dist = math.sqrt(dist_sq)
    return offset / dist * (min_dist - dist)


def resolve_circle_vs_rects(center: pygame.Vector2, radius: float, rects, iterations: int = 4, circles=()):
    """Empurra o círculo para fora de retângulos e círculos sólidos (colisão deslizante).

    Altera `center` no lugar e devolve a lista de normais das superfícies
    tocadas, usada para zerar a componente da velocidade contra a parede.
    `circles` é uma sequência de (centro, raio), ex.: troncos de árvore.
    """
    normals = []
    for _ in range(iterations):
        moved = False
        # Cada empurrão é calculado já com a posição corrigida pelo anterior,
        # para dois tiles vizinhos não empurrarem em dobro.
        solids = [(circle_rect_push, (rect,)) for rect in rects]
        solids += [(circle_circle_push, (c, r)) for c, r in circles]
        for push_fn, args in solids:
            push = push_fn(center, radius, *args)
            if push is None:
                continue
            center += push
            if push.length_squared() > 0:
                normals.append(push.normalize())
            moved = True
        if not moved:
            break
    return normals
