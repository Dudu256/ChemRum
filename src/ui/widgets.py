"""Peças visuais do inventário: slots, tooltips, teclas e animações.

O inventário é uma grade de slots com o ícone do item e a quantidade no
canto (nada de listas de texto). Nome, fórmula e descrição aparecem só no
tooltip, ao passar o mouse. ItemFX compara o inventário a cada quadro e
anima sozinho o que mudou: o item "pula" ao ser coletado (+N subindo) e o
slot treme em vermelho quando uma dose é gasta.
"""
import math

import pygame

import config

CLASS_LABELS = {
    "acido": "Ácido", "base": "Base", "oxidante": "Oxidante", "organico": "Orgânico",
    "material": "Material", "utensilio": "Utensílio", "neutro": "Neutro",
}

PANEL_FILL = (22, 27, 32, 238)
PANEL_LIGHT = (66, 78, 86)
PANEL_DARK = (8, 10, 12)
SLOT_FILL = (34, 40, 46)
SLOT_HOVER = (52, 62, 70)
SLOT_DARK = (12, 14, 17)
SLOT_LIGHT = (78, 88, 96)
TOOLTIP_FILL = (14, 12, 22, 245)

POP_TIME = 0.45     # "pulo" do item coletado
HURT_TIME = 0.35    # tremida do slot quando gasta
FLOAT_TIME = 1.0    # +N / −N subindo do slot


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def shade(color, factor: float):
    return tuple(max(0, min(255, round(c * factor))) for c in color[:3])


# ----------------------------------------------------------------------
# Painéis, slots e botões
# ----------------------------------------------------------------------
def draw_panel(surface, rect: pygame.Rect, accent=config.COLOR_UI_BORDER) -> None:
    """Painel com bisel (claro em cima, escuro embaixo) e fio de cor da seção."""
    box = pygame.Surface(rect.size, pygame.SRCALPHA)
    box.fill(PANEL_FILL)
    surface.blit(box, rect.topleft)
    pygame.draw.rect(surface, PANEL_DARK, rect, 2)
    inner = rect.inflate(-4, -4)
    pygame.draw.line(surface, PANEL_LIGHT, inner.topleft, inner.topright, 2)
    pygame.draw.line(surface, PANEL_LIGHT, inner.topleft, inner.bottomleft, 2)
    pygame.draw.line(surface, accent, (rect.left + 2, rect.top + 1), (rect.right - 3, rect.top + 1), 2)


def draw_slot(surface, rect: pygame.Rect, hovered=False, selected=False, tint=None) -> None:
    """Slot afundado: sombra em cima/esquerda, luz embaixo/direita."""
    pygame.draw.rect(surface, SLOT_HOVER if hovered else SLOT_FILL, rect)
    if tint is not None:
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
        overlay.fill(tint)
        surface.blit(overlay, rect.topleft)
    pygame.draw.line(surface, SLOT_DARK, rect.topleft, (rect.right - 1, rect.top), 2)
    pygame.draw.line(surface, SLOT_DARK, rect.topleft, (rect.left, rect.bottom - 1), 2)
    pygame.draw.line(surface, SLOT_LIGHT, (rect.left + 1, rect.bottom - 1), (rect.right - 1, rect.bottom - 1), 2)
    pygame.draw.line(surface, SLOT_LIGHT, (rect.right - 1, rect.top + 1), (rect.right - 1, rect.bottom - 1), 2)
    if selected:
        pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT, rect.inflate(2, 2), 3)


def draw_class_corner(surface, rect: pygame.Rect, item_class: str, size: int = 8) -> None:
    """Cantinho colorido com a classe química (âmbar = ácido/oxidante, ciano = base/orgânico...)."""
    color = config.REAGENT_CLASS_COLORS[item_class]
    x, y = rect.right - 2, rect.top + 2
    pygame.draw.polygon(surface, color, [(x - size, y), (x, y), (x, y + size)])


def draw_count(assets, surface, rect: pygame.Rect, text: str, color=config.COLOR_UI_TEXT, font="bold") -> None:
    """Quantidade no canto inferior direito, com sombra (legível sobre qualquer ícone)."""
    pos = (rect.right - 3, rect.bottom - 1)
    assets.text(surface, text, (pos[0] + 1, pos[1] + 1), font, (10, 10, 12), "bottomright")
    assets.text(surface, text, pos, font, color, "bottomright")


def draw_button(assets, surface, rect: pygame.Rect, label: str, key: str, enabled=True, hovered=False,
                color=config.COLOR_UI_OK) -> None:
    base = color if enabled else (70, 76, 82)
    fill = shade(base, 0.55 if hovered and enabled else 0.4)
    pygame.draw.rect(surface, fill, rect, border_radius=4)
    pygame.draw.line(surface, shade(base, 0.85), (rect.left + 3, rect.top + 1), (rect.right - 4, rect.top + 1), 2)
    pygame.draw.rect(surface, PANEL_DARK, rect, 2, border_radius=4)
    text_color = config.COLOR_UI_TEXT if enabled else config.COLOR_UI_MUTED
    label_w = assets.text_width(label, "bold")
    key_w = key_width(assets, key)
    x = rect.centerx - (label_w + 8 + key_w) // 2
    assets.text(surface, label, (x, rect.centery), "bold", text_color, "midleft")
    draw_key(assets, surface, key, (x + label_w + 8, rect.centery - 9))


def key_width(assets, key: str) -> int:
    return assets.text_width(key, "tiny") + 10


def draw_key(assets, surface, key: str, topleft) -> int:
    """Tecla desenhada (keycap) — substitui os "[Enter]" em texto."""
    rect = pygame.Rect(topleft, (key_width(assets, key), 18))
    pygame.draw.rect(surface, (58, 64, 70), rect, border_radius=3)
    pygame.draw.rect(surface, (90, 98, 106), rect.inflate(-2, -4).move(0, -1), border_radius=3)
    pygame.draw.rect(surface, PANEL_DARK, rect, 1, border_radius=3)
    assets.text(surface, key, (rect.centerx, rect.centery - 1), "tiny", config.COLOR_UI_TEXT, "center")
    return rect.width


def draw_key_hints(assets, surface, hints, center) -> None:
    """Linha de dicas: [(tecla, ação), ...] centralizada em `center`."""
    parts = [(key_width(assets, k), assets.text_width(a, "small")) for k, a in hints]
    total = sum(k + 4 + a for k, a in parts) + 18 * (len(hints) - 1)
    x, y = center[0] - total // 2, center[1]
    for (key, action), (kw, aw) in zip(hints, parts):
        draw_key(assets, surface, key, (x, y - 9))
        assets.text(surface, action, (x + kw + 4, y), "small", config.COLOR_UI_MUTED, "midleft")
        x += kw + 4 + aw + 18


# ----------------------------------------------------------------------
# Tooltip
# ----------------------------------------------------------------------
def wrap(assets, text: str, font: str, max_width: int) -> list:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and assets.text_width(candidate, font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def draw_tooltip(assets, surface, mouse, lines, border=config.COLOR_UI_BORDER, max_width: int = 300) -> None:
    """lines: [(texto, fonte, cor)]; textos longos quebram em `max_width`."""
    rows = []
    for text, font, color in lines:
        if text == "":
            rows.append(("", "tiny", color))
            continue
        for part in wrap(assets, text, font, max_width):
            rows.append((part, font, color))
    heights = [assets.fonts[f].get_linesize() if t else 6 for t, f, _ in rows]
    width = max(assets.text_width(t, f) for t, f, _ in rows) + 20
    height = sum(heights) + 14
    rect = pygame.Rect(round(mouse[0]) + 18, round(mouse[1]) + 14, width, height)
    if rect.right > config.VIRTUAL_WIDTH - 6:
        rect.right = round(mouse[0]) - 12
    if rect.bottom > config.VIRTUAL_HEIGHT - 6:
        rect.bottom = config.VIRTUAL_HEIGHT - 6
    box = pygame.Surface(rect.size, pygame.SRCALPHA)
    box.fill(TOOLTIP_FILL)
    surface.blit(box, rect.topleft)
    pygame.draw.rect(surface, shade(border, 0.55), rect.inflate(-4, -4), 1)
    pygame.draw.rect(surface, border, rect, 2)
    y = rect.top + 7
    for (text, font, color), h in zip(rows, heights):
        if text:
            assets.text(surface, text, (rect.left + 10, y), font, color)
        y += h


# ----------------------------------------------------------------------
# Animações dos itens
# ----------------------------------------------------------------------
class ItemFX:
    """Detecta o que entrou/saiu do inventário e guarda as animações em andamento."""

    def __init__(self):
        self.time = 0.0
        self._counts_ref = None   # dict observado (trocar de partida/carregar save não anima)
        self._counts = {}
        self.pops = {}            # item_id -> tempo restante do pulo
        self.hurts = {}           # item_id -> tempo restante da tremida
        self.floaters = []        # [item_id, texto, cor, idade]
        self.slot_rects = {}      # item_id -> último slot desenhado (onde soltar o +N)

    def tick(self, dt: float, inventory) -> None:
        self.time += dt
        self.pops = {k: t - dt for k, t in self.pops.items() if t - dt > 0}
        self.hurts = {k: t - dt for k, t in self.hurts.items() if t - dt > 0}
        for floater in self.floaters:
            floater[3] += dt
        self.floaters = [f for f in self.floaters if f[3] < FLOAT_TIME]

        counts = inventory.counts
        if counts is not self._counts_ref:
            self._counts_ref = counts
            self._counts = dict(counts)
            return
        for item_id in set(counts) | set(self._counts):
            old, new = self._counts.get(item_id, 0), counts.get(item_id, 0)
            if new > old:
                self.pop(item_id)
                self.floaters.append([item_id, f"+{new - old}", config.COLOR_UI_OK, 0.0])
            elif new < old:
                self.hurts[item_id] = HURT_TIME
                self.floaters.append([item_id, f"−{old - new}", config.COLOR_UI_BAD, 0.0])
        self._counts = dict(counts)

    def pop(self, key) -> None:
        self.pops[key] = POP_TIME

    def scale(self, key) -> float:
        """Escala do ícone: cresce, passa do ponto e assenta (efeito "pulo")."""
        remaining = self.pops.get(key)
        if remaining is None:
            return 1.0
        t = 1 - remaining / POP_TIME
        return 1 + 0.45 * math.sin(math.pi * min(1.0, t * 1.4)) * (1 - t)

    def shake(self, key):
        """(deslocamento x, alpha do vermelho) da tremida de item gasto."""
        remaining = self.hurts.get(key)
        if remaining is None:
            return 0, 0
        k = remaining / HURT_TIME
        return round(math.sin(self.time * 70) * 3 * k), round(120 * k)

    def draw_floaters(self, assets, surface) -> None:
        for item_id, text, color, age in self.floaters:
            rect = self.slot_rects.get(item_id)
            if rect is None:
                continue
            t = age / FLOAT_TIME
            y = rect.centery + 2 - 24 * ease_out_cubic(t)  # do centro do slot: nunca sai da tela
            alpha = round(255 * min(1.0, (1 - t) * 2.5))
            assets.text(surface, text, (rect.centerx + 1, y + 1), "bold", (10, 10, 12), "midbottom", alpha)
            assets.text(surface, text, (rect.centerx, y), "bold", color, "midbottom", alpha)
