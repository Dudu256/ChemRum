"""Camada de abstração visual (GDD §6 e §8).

Hoje desenha apenas primitivas geométricas. Na Etapa 8 este é o único
arquivo que muda para carregar sprites .png — a lógica do jogo nunca
desenha nada diretamente.
"""
import pygame

import config
from src.entities.player import Posture
from src.world.test_room import LOW_OBSTACLE, WALL


class AssetManager:
    def __init__(self):
        self.debug_font = pygame.font.SysFont("consolas", 15)
        self._shadow_cache = {}

    # ------------------------------------------------------------------
    # Cenário
    # ------------------------------------------------------------------
    def draw_floor(self, surface: pygame.Surface, camera) -> None:
        surface.fill(config.COLOR_FLOOR)
        size = config.TILE_SIZE
        ox, oy = camera.offset
        width, height = surface.get_size()
        # Grade sutil: ajuda a perceber o deslocamento da câmera.
        for x in range(-(ox % size), width, size):
            pygame.draw.line(surface, config.COLOR_FLOOR_GRID, (x, 0), (x, height))
        for y in range(-(oy % size), height, size):
            pygame.draw.line(surface, config.COLOR_FLOOR_GRID, (0, y), (width, y))

    def draw_world(self, surface: pygame.Surface, camera, world) -> None:
        for rect, kind in world.visible_tiles(camera.view_rect):
            screen_rect = camera.rect_to_screen(rect)
            if kind == WALL:
                pygame.draw.rect(surface, config.COLOR_WALL, screen_rect)
                pygame.draw.rect(surface, config.COLOR_WALL_EDGE, screen_rect, 1)
            elif kind == LOW_OBSTACLE:
                inner = screen_rect.inflate(-8, -8)
                pygame.draw.rect(surface, config.COLOR_LOW_OBSTACLE, inner, border_radius=4)
                pygame.draw.rect(surface, config.COLOR_LOW_OBSTACLE_EDGE, inner, 2, border_radius=4)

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

        # Corpo sobe e cresce levemente no ápice do pulo.
        body_radius = round(player.radius * (1 + 0.25 * lift / config.JUMP_HEIGHT))
        center = (ground_x, ground_y - round(lift))
        color = config.COLOR_PLAYER
        if player.posture is Posture.SNEAK:
            color = tuple(int(c * 0.7) for c in color)  # agachado: tom mais escuro
        pygame.draw.circle(surface, color, center, body_radius)

        tip = (
            center[0] + round(player.facing.x * (body_radius + 10)),
            center[1] + round(player.facing.y * (body_radius + 10)),
        )
        pygame.draw.line(surface, config.COLOR_PLAYER_DIRECTION, center, tip, 3)

    # ------------------------------------------------------------------
    # Depuração (F3)
    # ------------------------------------------------------------------
    def draw_debug(self, surface: pygame.Surface, camera, world, player, lines) -> None:
        for rect in world.solid_rects_near(player.pos, player.radius * 3, include_low=True):
            pygame.draw.rect(surface, config.COLOR_DEBUG_NEAR, camera.rect_to_screen(rect), 1)
        pygame.draw.circle(surface, config.COLOR_DEBUG, camera.world_to_screen(player.pos), player.radius, 1)

        y = 8
        for text in lines:
            label = self.debug_font.render(text, True, config.COLOR_DEBUG_TEXT)
            backdrop = pygame.Surface((label.get_width() + 8, label.get_height() + 2), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, 150))
            surface.blit(backdrop, (6, y - 1))
            surface.blit(label, (10, y))
            y += label.get_height() + 3
