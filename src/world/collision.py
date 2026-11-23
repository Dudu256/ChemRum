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


def resolve_circle_vs_rects(center: pygame.Vector2, radius: float, rects, iterations: int = 4):
    """Empurra o círculo para fora de todos os retângulos (colisão deslizante).

    Altera `center` no lugar e devolve a lista de normais das superfícies
    tocadas, usada para zerar a componente da velocidade contra a parede.
    """
    normals = []
    for _ in range(iterations):
        moved = False
        for rect in rects:
            push = circle_rect_push(center, radius, rect)
            if push is None:
                continue
            center += push
            if push.length_squared() > 0:
                normals.append(push.normalize())
            moved = True
        if not moved:
            break
    return normals
