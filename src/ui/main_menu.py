"""Lobby (tela inicial): Novo jogo, Continuar, Sala de testes, Configurações, Manual e Sair.

Reaproveita a navegação e a tela de configurações do menu de pausa
(teclado ↑/↓ + Enter ou mouse) e devolve ações para o jogo executar:
"new", "continue", "sandbox", "manual", "quit" ou ("setting", nome).
O fundo é animado: reagentes do jogo flutuando como bolhas num béquer.
"""
import math
import random

import pygame

import config
from src.ui.pause_menu import MAIN, ROW_HEIGHT, PauseMenu

FLOATING_ITEMS = [("HCl", "acido"), ("NaOH", "base"), ("CaCO3", "base"), ("H2SO4", "acido"), ("macarico", "utensilio"),
                  ("H2O2", "oxidante"), ("Al", "material"), ("termita", "material"), ("NaHCO3", "base"),
                  ("vinagre", "acido"), ("garrafa_co2", "material"), ("H2O", "neutro"), ("sinalizador", "oxidante")]


class MainMenu(PauseMenu):
    def __init__(self, assets, settings):
        super().__init__(assets, settings)
        self.time = 0.0
        rng = random.Random(3)
        self.floaters = [(item, cls, rng.uniform(0, config.VIRTUAL_WIDTH), rng.uniform(0, config.VIRTUAL_HEIGHT),
                          rng.uniform(14, 34), rng.uniform(36, 72), rng.uniform(0, math.tau))
                         for item, cls in FLOATING_ITEMS * 2]

    def items(self) -> list:
        if self.screen != MAIN:
            return super().items()
        return [
            {"label": "Novo jogo", "action": "new", "enabled": True},
            {"label": "Continuar", "action": "continue", "enabled": self.can_load},
            {"label": "Sala de testes", "action": "sandbox", "enabled": True},
            {"label": "Configurações", "action": "settings", "enabled": True},
            {"label": "Manual", "action": "manual", "enabled": True},
            {"label": "Sair", "action": "quit", "enabled": True},
        ]

    def open(self, can_save: bool = False, can_load: bool = False) -> None:
        super().open(can_save, can_load)
        self.index = 1 if can_load else 0

    def handle_key(self, key):
        if key == config.KEY_PAUSE and self.screen == MAIN:
            return None   # Esc no lobby não "continua" nada
        return super().handle_key(key)

    def update(self, dt: float) -> None:
        self.time += dt

    # ------------------------------------------------------------------
    def draw(self, surface) -> None:
        a = self.assets
        w, h = surface.get_size()
        for y in range(0, h, 4):   # degradê escuro
            t = y / h
            pygame.draw.rect(surface, (round(12 + 10 * t), round(18 + 14 * t), round(22 + 10 * t)), (0, y, w, 4))
        for item, cls, x0, y0, size, speed, phase in self.floaters:
            y = (y0 - self.time * speed) % (h + 120) - 60
            x = x0 + math.sin(self.time * 0.6 + phase) * 24
            a.draw_item_icon(surface, item, cls, (x, y), round(size * 1.6), 70)
        if self.screen != MAIN:
            super().draw(surface)
            return

        glow = 0.5 + 0.5 * math.sin(self.time * 2)
        title = a.big_font.render("ChemScape", True, (120 + round(60 * glow), 230, 170))
        shadow = a.big_font.render("ChemScape", True, (10, 30, 24))
        cx = w // 2
        surface.blit(shadow, shadow.get_rect(center=(cx + 4, 128)))
        surface.blit(title, title.get_rect(center=(cx, 124)))
        a.text(surface, "POST-COLLAPSE", (cx, 168), "title", config.COLOR_UI_HIGHLIGHT, "midtop")
        a.text(surface, "sobreviva com química de verdade", (cx, 196), "small", config.COLOR_UI_MUTED, "midtop")

        items = self.items()
        panel = pygame.Rect(0, 0, 380, 40 + len(items) * ROW_HEIGHT)
        panel.midtop = (cx, 240)
        a.panel(surface, panel, config.COLOR_UI_HIGHLIGHT)
        self._rows = []
        y = panel.top + 20
        for i, item in enumerate(items):
            row = pygame.Rect(panel.left + 20, y, panel.width - 40, ROW_HEIGHT - 6)
            self._rows.append((row, item))
            enabled = item.get("enabled", True)
            if i == self.index:
                pygame.draw.rect(surface, (44, 58, 66), row, border_radius=5)
                pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT, row, 1, border_radius=5)
                a.text(surface, "▶", (row.left + 14, row.centery), "bold", config.COLOR_UI_HIGHLIGHT, "midleft")
            a.text(surface, item["label"], row.center, "bold", config.COLOR_UI_TEXT if enabled else config.COLOR_UI_MUTED,
                   "center")
            y += ROW_HEIGHT
        hint = self.status or "↑↓ escolher   Enter confirmar   mouse também funciona"
        a.text(surface, hint, (cx, panel.bottom + 14), "small", config.COLOR_UI_MUTED, "midtop")
        if self.settings.high_score:
            a.text(surface, f"Recorde: {self.settings.high_score}", (cx, h - 24), "small", config.COLOR_UI_HIGHLIGHT, "midbottom")
