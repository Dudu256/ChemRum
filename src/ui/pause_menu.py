"""Menu de pausa (ESC) e tela de configurações (GDD §7, Roteiro Etapa 7).

Tela principal: Continuar, Salvar Jogo, Carregar Jogo, Configurações,
Manual, Menu principal (lobby) e Sair para o Desktop.
Configurações: volumes (Geral, Efeitos, Música), tela cheia/janela,
sensibilidade do maçarico e o anel visual de propagação sonora.

Teclado: ↑/↓ (ou W/S) escolhe, ←/→ (ou A/D) ajusta, Enter confirma,
Esc volta. Mouse: passar por cima seleciona, clicar confirma/ajusta.

O menu só altera o objeto Settings e devolve "ações" para o jogo executar
("resume", "save", "load", "manual", "lobby", "quit" ou ("setting", nome)).
"""
import pygame

import config

MAIN, SETTINGS = "main", "settings"
ROW_HEIGHT = 46
PANEL_WIDTH = 660
SLIDER_WIDTH = 220

KEYS_UP = (pygame.K_UP, pygame.K_w)
KEYS_DOWN = (pygame.K_DOWN, pygame.K_s)
KEYS_LEFT = (pygame.K_LEFT, pygame.K_a)
KEYS_RIGHT = (pygame.K_RIGHT, pygame.K_d)
KEYS_CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


class PauseMenu:
    def __init__(self, assets, settings):
        self.assets = assets
        self.settings = settings
        self.screen = MAIN
        self.index = 0
        self.can_save = True
        self.can_load = False
        self.status = ""
        self._rows = []   # [(rect, item)] do último desenho, para o mouse

    def open(self, can_save: bool, can_load: bool) -> None:
        self.screen = MAIN
        self.index = 0
        self.can_save = can_save
        self.can_load = can_load
        self.status = ""

    # ------------------------------------------------------------------
    # Itens
    # ------------------------------------------------------------------
    def items(self) -> list:
        if self.screen == MAIN:
            return [
                {"label": "Continuar", "action": "resume", "enabled": True},
                {"label": "Salvar Jogo", "action": "save", "enabled": self.can_save},
                {"label": "Carregar Jogo", "action": "load", "enabled": self.can_load},
                {"label": "Configurações", "action": "settings", "enabled": True},
                {"label": "Manual", "action": "manual", "enabled": True},
                {"label": "Menu principal", "action": "lobby", "enabled": True},
                {"label": "Sair para o Desktop", "action": "quit", "enabled": True},
            ]
        low, high = config.TORCH_SENSITIVITY_RANGE
        return [
            {"label": "Volume geral", "slider": "master_volume", "range": (0.0, 1.0), "step": 0.1},
            {"label": "Efeitos", "slider": "sfx_volume", "range": (0.0, 1.0), "step": 0.1},
            {"label": "Música", "slider": "ambient_volume", "range": (0.0, 1.0), "step": 0.1},
            {"label": "Tela cheia", "toggle": "fullscreen"},
            {"label": "Sensibilidade do maçarico", "slider": "torch_sensitivity", "range": (low, high), "step": 0.1},
            {"label": "Anel visual de som", "toggle": "show_sound_rings"},
            {"label": "Voltar", "action": "back", "enabled": True},
        ]

    def _move(self, step: int) -> None:
        items = self.items()
        for _ in range(len(items)):
            self.index = (self.index + step) % len(items)
            if items[self.index].get("enabled", True):
                return

    def _adjust(self, item, direction: int):
        if "slider" in item:
            low, high = item["range"]
            value = getattr(self.settings, item["slider"]) + direction * item["step"]
            setattr(self.settings, item["slider"], round(max(low, min(high, value)), 2))
            return ("setting", item["slider"])
        if "toggle" in item:
            setattr(self.settings, item["toggle"], not getattr(self.settings, item["toggle"]))
            return ("setting", item["toggle"])
        return None

    def _activate(self, item):
        if not item.get("enabled", True):
            return None
        if "toggle" in item:
            return self._adjust(item, 1)
        action = item.get("action")
        if action == "settings":
            self.screen, self.index = SETTINGS, 0
            return "navigate"
        if action == "back":
            self.screen, self.index = MAIN, 3
            return "navigate"
        return action

    # ------------------------------------------------------------------
    # Entrada
    # ------------------------------------------------------------------
    def handle_key(self, key):
        item = self.items()[self.index]
        if key == config.KEY_PAUSE:
            if self.screen == SETTINGS:
                self.screen, self.index = MAIN, 3
                return "navigate"
            return "resume"
        if key in KEYS_UP:
            self._move(-1)
            return "navigate"
        if key in KEYS_DOWN:
            self._move(1)
            return "navigate"
        if key in KEYS_LEFT:
            return self._adjust(item, -1)
        if key in KEYS_RIGHT:
            return self._adjust(item, 1)
        if key in KEYS_CONFIRM:
            return self._activate(item)
        return None

    def handle_motion(self, point) -> None:
        for i, (rect, item) in enumerate(self._rows):
            if rect.collidepoint(point) and item.get("enabled", True):
                self.index = i

    def handle_click(self, point):
        for i, (rect, item) in enumerate(self._rows):
            if not rect.collidepoint(point) or not item.get("enabled", True):
                continue
            self.index = i
            if "slider" in item:
                bar = self._slider_rect(rect)
                if bar.inflate(0, 20).collidepoint(point):
                    low, high = item["range"]
                    fraction = max(0.0, min(1.0, (point[0] - bar.left) / bar.width))
                    steps = round((low + fraction * (high - low)) / item["step"])
                    setattr(self.settings, item["slider"], round(max(low, min(high, steps * item["step"])), 2))
                    return ("setting", item["slider"])
                return None
            return self._activate(item)
        return None

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------
    @staticmethod
    def _slider_rect(row: pygame.Rect) -> pygame.Rect:
        return pygame.Rect(row.right - SLIDER_WIDTH - 90, row.centery - 5, SLIDER_WIDTH, 10)

    def draw(self, surface) -> None:
        a = self.assets
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        surface.blit(shade, (0, 0))

        items = self.items()
        panel = pygame.Rect(0, 0, PANEL_WIDTH, 110 + len(items) * ROW_HEIGHT)
        panel.center = (config.VIRTUAL_WIDTH // 2, config.VIRTUAL_HEIGHT // 2)
        a.panel(surface, panel, config.COLOR_UI_HIGHLIGHT)
        title = "PAUSADO" if self.screen == MAIN else "CONFIGURAÇÕES"
        a.text(surface, title, (panel.centerx, panel.top + 16), "title", config.COLOR_UI_HIGHLIGHT, "midtop")

        self._rows = []
        y = panel.top + 58
        for i, item in enumerate(items):
            row = pygame.Rect(panel.left + 20, y, panel.width - 40, ROW_HEIGHT - 6)
            self._rows.append((row, item))
            enabled = item.get("enabled", True)
            if i == self.index:
                pygame.draw.rect(surface, (44, 58, 66), row, border_radius=5)
                pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT, row, 1, border_radius=5)
            color = config.COLOR_UI_TEXT if enabled else config.COLOR_UI_MUTED
            anchor_x = row.centerx if "action" in item else row.left + 14
            a.text(surface, item["label"], (anchor_x, row.centery), "bold", color, "center" if "action" in item else "midleft")
            if "slider" in item:
                self._draw_slider(surface, row, item)
            elif "toggle" in item:
                on = getattr(self.settings, item["toggle"])
                a.text(surface, "SIM" if on else "NÃO", (row.right - 14, row.centery), "bold",
                       config.COLOR_UI_OK if on else config.COLOR_UI_MUTED, "midright")
            y += ROW_HEIGHT

        hint = "↑↓ escolher   ←→ ajustar   Enter confirmar   Esc voltar"
        a.text(surface, self.status or hint, (panel.centerx, panel.bottom - 14), "small",
               config.COLOR_UI_OK if self.status else config.COLOR_UI_MUTED, "midbottom")

    def _draw_slider(self, surface, row, item) -> None:
        bar = self._slider_rect(row)
        low, high = item["range"]
        value = getattr(self.settings, item["slider"])
        fraction = (value - low) / (high - low)
        pygame.draw.rect(surface, (30, 36, 40), bar, border_radius=5)
        pygame.draw.rect(surface, config.COLOR_UI_BORDER, (bar.left, bar.top, round(bar.width * fraction), bar.height), border_radius=5)
        pygame.draw.circle(surface, config.COLOR_UI_TEXT, (bar.left + round(bar.width * fraction), bar.centery), 8)
        label = f"{value:.1f}x" if item["slider"] == "torch_sensitivity" else f"{round(value * 100)}%"
        self.assets.text(surface, label, (row.right - 14, row.centery), "bold", config.COLOR_UI_TEXT, "midright")
