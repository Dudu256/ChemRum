"""Base comum dos minigames em painel (estado MINIGAME).

Cada minigame recebe um MinigameContext (inventário, jogador, acústica,
pontuação, caderno, química, HUD e áudio) e, a cada quadro, um
MinigameInput com o que está sendo segurado. Ele mesmo aplica os
resultados no jogo (consome itens, emite sons, dá pontos) e avisa que
terminou com `self.done = True`. O jogo chama `close()` exatamente uma vez
ao sair (concluído, Esc ou dano), para o minigame finalizar o que estiver
pela metade.

Também ficam aqui as peças visuais compartilhadas: moldura do painel com
título grande, botões de ação com ícone, partículas, tremida e clarão.
"""
import math
import random
from dataclasses import dataclass, field

import pygame

import config
from src.ui.widgets import draw_key, draw_key_hints, draw_panel, key_width, shade

PANEL_SIZE = (880, 500)


@dataclass
class MinigameContext:
    inventory: object
    player: object
    acoustics: object
    score: object
    notebook: object
    chemistry: object
    hud: object
    audio: object

    def message(self, text: str, color=config.COLOR_UI_TEXT) -> None:
        self.hud.push_message(text, color)


@dataclass
class MinigameInput:
    primary: bool = False     # Espaço ou botão esquerdo (segurar)
    secondary: bool = False   # E ou botão direito (segurar)
    up: bool = False          # W / ↑
    down: bool = False        # S / ↓
    mouse: tuple = (0, 0)     # posição do mouse no canvas virtual
    keys: set = field(default_factory=set)


def panel_rect() -> pygame.Rect:
    rect = pygame.Rect((0, 0), PANEL_SIZE)
    rect.center = (config.VIRTUAL_WIDTH // 2, 340)
    return rect


class Minigame:
    accent = config.COLOR_UI_BORDER
    return_state = None   # estado para onde o jogo volta (None = PLAYING)

    def __init__(self, ctx: MinigameContext, world_pos=None):
        self.ctx = ctx
        self.world_pos = pygame.Vector2(world_pos) if world_pos is not None else pygame.Vector2(ctx.player.pos)
        self.time = 0.0
        self.done = False
        self.closed = False
        self._close_timer = None
        self.particles = []      # [tipo, x, y, vx, vy, idade, vida, extra]
        self.shake = 0.0
        self.flash = None        # (cor, instante)
        self.rect = panel_rect()

    # --- ciclo de vida ------------------------------------------------
    def update(self, dt: float, inp: MinigameInput) -> None:
        self.time += dt
        self.shake = max(0.0, self.shake - dt)
        if self._close_timer is not None:
            self._close_timer -= dt
            if self._close_timer <= 0:
                self.done = True
        self.tick_particles(dt)

    def close_after(self, seconds: float) -> None:
        """Mostra o resultado por um instante antes de fechar."""
        if self._close_timer is None:
            self._close_timer = seconds

    @property
    def finishing(self) -> bool:
        return self._close_timer is not None

    def close(self) -> None:
        """Chamado uma vez ao sair do minigame (por qualquer motivo)."""
        if not self.closed:
            self.closed = True
            self.on_close()

    def on_close(self) -> None:
        pass

    def handle_key(self, key) -> None:
        pass

    def handle_click(self, point, button: int) -> None:
        pass

    def handle_wheel(self, dy: int) -> None:
        pass

    def draw(self, surface, assets) -> None:
        raise NotImplementedError

    # --- efeitos ------------------------------------------------------
    def emit(self, radius: float, source: str) -> None:
        self.ctx.acoustics.emit(self.world_pos, radius, source)

    def burst(self, x, y, count, color, speed, gravity=True) -> None:
        for _ in range(count):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.35, 1.0) * speed
            self.particles.append(["spark" if gravity else "float", x, y, math.cos(a) * v, math.sin(a) * v, 0.0,
                                   random.uniform(0.4, 0.8), color])

    def puff(self, x, y, count, color=(235, 240, 245), size=(8, 18), rise=(-90, -30), life=(0.9, 1.6)) -> None:
        for _ in range(count):
            self.particles.append(["puff", x + random.uniform(-14, 14), y + random.uniform(-6, 6),
                                   random.uniform(-25, 25), random.uniform(*rise), 0.0,
                                   random.uniform(*life), (color, random.uniform(*size))])

    def flash_panel(self, color) -> None:
        self.flash = (color, self.time)

    def tick_particles(self, dt: float) -> None:
        alive = []
        for p in self.particles:
            p[5] += dt
            if p[5] >= p[6]:
                continue
            p[1] += p[3] * dt
            p[2] += p[4] * dt
            if p[0] == "spark":
                p[4] += 420 * dt
            else:
                p[3] *= 0.96
            alive.append(p)
        self.particles = alive[-500:]

    def draw_particles(self, surface) -> None:
        for kind, x, y, vx, vy, age, life, extra in self.particles:
            t = age / life
            if kind == "puff":
                color, size = extra
                radius = max(1, round(size * (0.6 + t)))
                puff = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (*color[:3], round(130 * (1 - t))), (radius, radius), radius)
                surface.blit(puff, (x - radius, y - radius))
            else:
                end = (x - vx * 0.03, y - vy * 0.03)
                pygame.draw.line(surface, shade(extra, 1.0 - 0.5 * t), (x, y), end, 3 if t < 0.5 else 2)

    # --- moldura ------------------------------------------------------
    @property
    def shake_offset(self) -> int:
        return round(math.sin(self.time * 80) * 8 * min(1.0, self.shake / 0.5)) if self.shake > 0 else 0

    def draw_frame(self, surface, assets, title: str, color, subtitle: str = "", pulse: bool = False,
                   accent=None) -> pygame.Rect:
        """Escurece o jogo, desenha o painel (tremendo, se for o caso) e o título-ordem."""
        dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120))
        surface.blit(dim, (0, 0))
        rect = self.rect.move(self.shake_offset, 0)
        draw_panel(surface, rect, accent or self.accent)
        if self.flash is not None:
            flash_color, start = self.flash
            t = (self.time - start) / 0.6
            if t < 1:
                layer = pygame.Surface(rect.size, pygame.SRCALPHA)
                layer.fill((*flash_color[:3], round(70 * (1 - t))))
                surface.blit(layer, rect.topleft)
        label = assets.fonts["headline"].render(title, True, color)
        if pulse:
            k = 1.0 + 0.06 * math.sin(self.time * 9)
            label = pygame.transform.smoothscale(label, (round(label.get_width() * k), round(label.get_height() * k)))
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.top + 34)))
        if subtitle:
            assets.text(surface, subtitle, (rect.centerx, rect.top + 58), "small", config.COLOR_UI_MUTED, "midtop")
        draw_key_hints(assets, surface, [("Esc", "sair")], (rect.right - 50, rect.top + 20))
        return rect

    def draw_action_tile(self, surface, assets, tile: pygame.Rect, label: str, key: str, hint: str, color,
                         icon=None, active=False, enabled=True, suggested=False, progress=None) -> None:
        """Botão grande de ação (ícone + rótulo + tecla); o sugerido pulsa."""
        pygame.draw.rect(surface, shade(color, 0.42) if active else (34, 40, 46), tile, border_radius=8)
        if progress:
            fill = pygame.Rect(tile.left + 5, tile.bottom - 10, round((tile.width - 10) * min(1.0, progress)), 5)
            pygame.draw.rect(surface, color, fill, border_radius=2)
        if suggested and enabled:
            pygame.draw.rect(surface, shade(color, 0.65 + 0.35 * math.sin(self.time * 8)), tile.inflate(6, 6), 3,
                             border_radius=10)
        pygame.draw.rect(surface, color if active and enabled else (64, 72, 80), tile, 2, border_radius=8)
        text_x = tile.left + 14
        if icon is not None:
            icon((tile.left + 32, tile.centery), enabled)
            text_x = tile.left + 62
        text_color = config.COLOR_UI_TEXT if enabled else config.COLOR_UI_MUTED
        assets.text(surface, label, (text_x, tile.top + 10), "bold", text_color)
        if key:
            draw_key(assets, surface, key, (text_x, tile.top + 33))
            assets.text(surface, hint, (text_x + 6 + key_width(assets, key), tile.top + 42), "small",
                        config.COLOR_UI_MUTED, "midleft")
        else:
            assets.text(surface, hint, (text_x, tile.top + 42), "small", config.COLOR_UI_MUTED, "midleft")


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3 - 2 * t)


def blend(color_a, color_b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(round(a + (b - a) * t) for a, b in zip(color_a[:3], color_b[:3]))


def gradient_color(stops, x: float):
    """Cor interpolada numa lista [(posição, cor), ...] ordenada."""
    if x <= stops[0][0]:
        return stops[0][1]
    for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
        if x <= x1:
            return blend(c0, c1, (x - x0) / (x1 - x0))
    return stops[-1][1]


def glow(surface, center, radius: int, color, strength: int = 34) -> None:
    layer = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(6):
        pygame.draw.circle(layer, (*color[:3], strength), (radius, radius), max(1, radius - r * radius // 6))
    surface.blit(layer, (center[0] - radius, center[1] - radius))
