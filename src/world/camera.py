"""Câmera suave centrada no jogador.

A posição da câmera é o canto superior esquerdo da área visível, em
coordenadas do mundo. Shake e zoom (GDD §8) ficam para quando houver
eventos que os usem (explosões, termita).
"""
import math

import pygame

import config


class Camera:
    def __init__(self, view_width: int, view_height: int, world_bounds: pygame.Rect = None):
        self.view_width = view_width
        self.view_height = view_height
        self.world_bounds = world_bounds
        self.pos = pygame.Vector2()

    @property
    def offset(self) -> tuple:
        """Deslocamento inteiro usado por todo o desenho do quadro.

        Arredondar uma única vez evita que paredes e jogador "tremam" entre si.
        """
        return round(self.pos.x), round(self.pos.y)

    @property
    def view_rect(self) -> pygame.Rect:
        ox, oy = self.offset
        return pygame.Rect(ox, oy, self.view_width, self.view_height)

    def _target_for(self, focus: pygame.Vector2) -> pygame.Vector2:
        target = pygame.Vector2(focus.x - self.view_width / 2, focus.y - self.view_height / 2)
        if self.world_bounds is not None:
            target.x = self._clamp_axis(target.x, self.world_bounds.left, self.world_bounds.width, self.view_width)
            target.y = self._clamp_axis(target.y, self.world_bounds.top, self.world_bounds.height, self.view_height)
        return target

    @staticmethod
    def _clamp_axis(value: float, world_start: float, world_size: float, view_size: float) -> float:
        if world_size <= view_size:
            return world_start - (view_size - world_size) / 2  # mundo menor que a tela: centraliza
        return min(max(value, world_start), world_start + world_size - view_size)

    def snap_to(self, focus: pygame.Vector2) -> None:
        self.pos = self._target_for(focus)

    def update(self, dt: float, focus: pygame.Vector2) -> None:
        target = self._target_for(focus)
        blend = 1 - math.exp(-config.CAMERA_SMOOTHING * dt)
        self.pos += (target - self.pos) * blend

    def world_to_screen(self, point) -> tuple:
        ox, oy = self.offset
        return round(point[0]) - ox, round(point[1]) - oy

    def screen_to_world(self, point) -> pygame.Vector2:
        ox, oy = self.offset
        return pygame.Vector2(point[0] + ox, point[1] + oy)

    def rect_to_screen(self, rect: pygame.Rect) -> pygame.Rect:
        ox, oy = self.offset
        return rect.move(-ox, -oy)
