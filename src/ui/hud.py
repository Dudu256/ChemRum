"""HUD (GDD §3 e §7).

  * canto superior esquerdo: armadura (estilo Minecraft) logo acima dos
    corações, e o tempo restante do filtro de gás;
  * canto superior direito: mochila — grade de slots com ícone e quantidade;
  * rodapé: aviso de interação ([E] ...) e mensagens curtas;
  * bancada (Tab/Q): mochila → slots de mistura → resultado, e o caderno de
    reações em cartas com ícones;
  * ficha de análise de obstáculos: equação com lacuna e escolha do reagente
    num slot (passar o mouse mostra o reagente encaixado na lacuna);
  * fechadura térmica: maçarico, cilindro que gira com a chave, termômetro
    com a zona ideal escondida até o "clec" e botões grandes de ação.

Os itens se explicam pelo ícone; nome, fórmula e descrição ficam no tooltip.
O HUD só decide layout e textos; ícones e fontes vêm do AssetManager e as
peças de interface (slots, tooltip, animações) de src/ui/widgets.py.
"""
import math
import random

import pygame

import config
from src.systems import lockpick
from src.systems.chemistry import BLANK, format_mol, pretty_formula
from src.ui.widgets import (
    CLASS_LABELS, ItemFX, draw_button, draw_class_corner, draw_count, draw_key, draw_key_hints, draw_panel,
    draw_slot, draw_tooltip, ease_out_cubic, key_width, shade,
)

HUD_MARGIN_X = 16
ARMOR_ROW_Y = 14
HEART_ROW_Y = 42
ARMOR_SPACING = 26
HEART_SPACING = 30
PROMPT_Y = config.VIRTUAL_HEIGHT - 34

# Mochila do HUD (canto superior direito)
HUD_SLOT, HUD_GAP, HUD_COLS = 40, 4, 5

# Bancada e ficha de análise (centralizadas)
SLOT, GAP = 52, 6
BENCH_COLS = 6
MIX_SLOTS = 6               # a mistura comporta até 6 itens (3 x 2)
BENCH_WIDTH = 800
BENCH_TOP = 72
ANALYSIS_WIDTH = 840
ANALYSIS_TOP = 88
ANALYSIS_COLS = 8
OPEN_TIME = 0.22            # painel desliza ao abrir
FLASH_TIME = 0.7            # resposta visual de "Misturar"

LOCK_PANEL_RECT = pygame.Rect(0, 0, 860, 476)
LOCK_PANEL_RECT.center = (config.VIRTUAL_WIDTH // 2, 334)
LOCK_RADIUS = 104
LOCK_CENTER = (LOCK_PANEL_RECT.left + 390, LOCK_PANEL_RECT.top + 212)
FLAME_CONTACT = (LOCK_CENTER[0] - LOCK_RADIUS + 4, LOCK_CENTER[1])   # onde a chama encosta no latão
THERMO_MAX = 300.0  # °C no topo do termômetro

# Atalhos dos itens nos painéis: 1-9, depois 0, depois Shift+1..9 (o mouse alcança todos).
_DIGIT_KEYS = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
               pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9]


def item_key_label(index: int) -> str:
    if index < 9:
        return f"[{index + 1}]"
    if index == 9:
        return "[0]"
    if index < 19:
        return f"[⇧{index - 9}]"
    return "[·]"  # só pelo clique


def item_index_for_key(key, shift: bool = False):
    """Índice do item para uma tecla (o inverso de item_key_label), ou None."""
    if key == pygame.K_0 and not shift:
        return 9
    if key in _DIGIT_KEYS:
        index = _DIGIT_KEYS.index(key)
        return index + 10 if shift else index
    return None


def _slot_key(index: int):
    """Rótulo curto da tecla no cantinho do slot ("1", "0", "⇧1"), ou None."""
    label = item_key_label(index).strip("[]")
    return None if label == "·" else label


# Ações devolvidas por hit_at() para cliques do mouse.
ACTION_TOGGLE_ITEM = "toggle_item"      # bancada: colocar/tirar item da mistura
ACTION_PREPARE_RECIPE = "prepare"       # bancada: preencher mistura de receita conhecida
ACTION_MIX = "mix"                      # bancada: botão Misturar
ACTION_CLEAR = "clear"                  # bancada: botão Limpar
ACTION_APPLY_ITEM = "apply_item"        # ficha de análise: aplicar reagente


def effect_summary(recipe, items) -> str:
    """'+1 coração', 'filtro 25 s'... (resumo curto do que a síntese dá)."""
    effect = recipe.effect
    parts = []
    if effect.get("heal"):
        parts.append(f"+{effect['heal']} coração")
    if effect.get("armor"):
        parts.append(f"+{effect['armor']} armadura")
    if effect.get("gas_filter"):
        parts.append(f"filtro {effect['gas_filter']} s")
    for item_id, qty in effect.get("item", {}).items():
        parts.append(f"+{qty} {items.formula(item_id)}")
    return ", ".join(parts)


class HUD:
    BOTTOM = HEART_ROW_Y + 30  # primeira linha livre abaixo do HUD

    def __init__(self, assets):
        self.assets = assets
        self.messages = []    # [texto, cor, tempo restante]
        self._hitboxes = []   # [(rect, (ação, valor))]
        self._tooltips = []   # [(rect, linhas, cor da borda)] — desenhados por último
        self.banner = None    # [texto, tempo restante] — aviso discreto de setor
        self.mouse = (-1, -1)
        self.fx = ItemFX()
        self._selection = []          # mistura do quadro anterior (para animar o que entrou)
        self._bench_opened = None     # instante em que a bancada abriu (None = fechada)
        self._analysis_opened = None
        self._analysis_target = None
        self._mix_flash = None        # (sucesso, instante, receita)
        self._lock_particles = []     # faíscas e vapor do minigame da fechadura
        self._lock_shake = 0.0
        self._lock_flash = None       # (tipo, instante)
        self._spark_debt = 0.0
        self._clec_seen = None        # instante do "clec" (a faixa verde acende)

    def show_banner(self, text: str) -> None:
        self.banner = [text, config.SECTOR_BANNER_TIME]

    # ------------------------------------------------------------------
    # Mensagens, mouse, animações e cliques
    # ------------------------------------------------------------------
    def push_message(self, text: str, color=config.COLOR_UI_TEXT) -> None:
        if not text:
            return
        self.messages.append([text, color, config.MESSAGE_DURATION])
        self.messages = self.messages[-config.MAX_MESSAGES:]

    def update(self, dt: float) -> None:
        for message in self.messages:
            message[2] -= dt
        self.messages = [m for m in self.messages if m[2] > 0]
        if self.banner is not None:
            self.banner[1] -= dt
            if self.banner[1] <= 0:
                self.banner = None

    def set_mouse(self, point) -> None:
        self.mouse = (point[0], point[1])

    def tick(self, dt: float, inventory, selection, lock=None) -> None:
        """Animações de interface (rodam todo quadro, até com a bancada/ficha/fechadura abertas)."""
        self.fx.tick(dt, inventory)
        self._tick_lock(dt, lock)
        for item_id in selection:
            if item_id not in self._selection:
                self.fx.pop(("mix", item_id))
        self._selection = list(selection)

    def bench_feedback(self, outcome) -> None:
        """Brilho verde (deu certo) ou tremida vermelha (não deu) depois de Misturar."""
        self._mix_flash = (outcome.success, self.fx.time, outcome.recipe if outcome.success else None)

    def hit_at(self, point):
        """(ação, valor) sob o cursor, ou None."""
        for rect, action in self._hitboxes:
            if rect.collidepoint(point):
                return action
        return None

    @staticmethod
    def bench_items(inventory) -> list:
        """Itens listados na bancada (reagentes e utensílios), na ordem das teclas 1-9."""
        return [item_id for item_id, _ in inventory.entries()]

    @staticmethod
    def analysis_items(inventory) -> list:
        """Itens que podem ser aplicados num obstáculo (sem utensílios)."""
        return inventory.reagents()

    # ------------------------------------------------------------------
    # Desenho principal
    # ------------------------------------------------------------------
    def draw(self, surface, player, inventory, chemistry, notebook, target, bench_selection=None,
             score=None, sector_label: str = "", analysis_open: bool = False) -> None:
        """bench_selection = None quando a bancada está fechada; com a ficha aberta, a mochila some do canto."""
        self._hitboxes = []
        self._tooltips = []
        crafting = bench_selection is not None
        if crafting and self._bench_opened is None:
            self._bench_opened = self.fx.time
        elif not crafting:
            self._bench_opened = None
        if not analysis_open:
            self._analysis_target = None

        if score is not None:
            self._draw_score(surface, score, sector_label)
        self._draw_banner(surface)
        self._draw_row(surface, "armor", player.armor, player.max_armor, ARMOR_ROW_Y, ARMOR_SPACING)
        self._draw_row(surface, "heart", player.life, player.max_life, HEART_ROW_Y, HEART_SPACING)
        if player.has_gas_filter:
            x = HUD_MARGIN_X + math.ceil(player.max_life) * HEART_SPACING + 10
            self.assets.text(surface, f"FILTRO {player.gas_filter_timer:4.1f} s", (x, HEART_ROW_Y + 3), "bold",
                             config.REAGENT_CLASS_COLORS["base"])
        # A bancada e a ficha têm a própria grade de itens: a mochila do canto sai da frente.
        if not (crafting or analysis_open):
            self._draw_inventory(surface, inventory, chemistry.items)
        if crafting:
            self._draw_bench(surface, inventory, chemistry, notebook, bench_selection)
        center_x = config.VIRTUAL_WIDTH // 2
        self._draw_prompt(surface, target, center_x)
        self._draw_messages(surface, center_x)

    def draw_overlay(self, surface) -> None:
        """Por cima de tudo (depois da ficha de análise): +N/−N dos itens e o tooltip sob o mouse."""
        self.fx.draw_floaters(self.assets, surface)
        for rect, lines, border in reversed(self._tooltips):
            if rect.collidepoint(self.mouse):
                draw_tooltip(self.assets, surface, self.mouse, lines, border)
                break

    def _draw_score(self, surface, score, sector_label: str) -> None:
        a = self.assets
        cx = config.VIRTUAL_WIDTH // 2
        rect = pygame.Rect(0, 0, 300, 46)
        rect.midtop = (cx, 8)
        a.panel(surface, rect)
        a.text(surface, f"PONTOS {score.score:,}".replace(",", "."), (rect.left + 14, rect.top + 6), "title")
        mult_color = config.COLOR_UI_HIGHLIGHT if score.multiplier > 1 else config.COLOR_UI_MUTED
        a.text(surface, f"x{score.multiplier:.2f}".replace(".", ","), (rect.right - 14, rect.top + 8), "title", mult_color, "topright")
        a.text(surface, sector_label, (rect.left + 14, rect.top + 29), "small", config.COLOR_UI_MUTED)
        a.text(surface, f"recorde {score.best:,}".replace(",", "."), (rect.right - 14, rect.top + 29), "small",
               config.COLOR_UI_MUTED, "topright")
        y = rect.bottom + 4
        for text, remaining in score.popups:
            alpha = round(255 * min(1.0, remaining / 0.5))
            color = config.COLOR_UI_BAD if text.startswith("eficiência") else config.COLOR_UI_OK
            a.text(surface, text, (cx, y), "bold", color, "midtop", alpha)
            y += 20

    def _draw_banner(self, surface) -> None:
        """Aviso discreto de setor no canto inferior esquerdo (entra e sai suavemente)."""
        if self.banner is None:
            return
        text, remaining = self.banner
        elapsed = config.SECTOR_BANNER_TIME - remaining
        alpha = round(255 * min(1.0, elapsed / 0.6, remaining / 1.0))
        label = self.assets.fonts["title"].render(text, True, config.COLOR_UI_TEXT)
        box = pygame.Surface((label.get_width() + 28, label.get_height() + 16), pygame.SRCALPHA)
        box.fill((10, 14, 16, 170))
        pygame.draw.line(box, (*config.COLOR_UI_BORDER, 255), (0, 0), (0, box.get_height()), 4)
        box.blit(label, (16, 8))
        box.set_alpha(alpha)
        surface.blit(box, (HUD_MARGIN_X, config.VIRTUAL_HEIGHT - box.get_height() - 18))

    def _draw_row(self, surface, kind: str, value: float, maximum: float, y: int, spacing: int) -> None:
        for i in range(math.ceil(maximum)):
            fill = max(0.0, min(1.0, value - i))  # 1 = cheio, 0.5 = metade, 0 = vazio
            self.assets.draw_meter_icon(surface, kind, (HUD_MARGIN_X + i * spacing, y), fill)

    def _draw_prompt(self, surface, target, center_x: int) -> None:
        if target is None:
            return
        text = pretty_formula(f"[E] {target.prompt}")
        rect = pygame.Rect(0, 0, self.assets.text_width(text, "bold") + 24, 34)
        rect.midbottom = (center_x, PROMPT_Y + 26)
        self.assets.panel(surface, rect, config.COLOR_UI_HIGHLIGHT)
        self.assets.text(surface, text, (center_x, rect.top + 7), "bold", config.COLOR_UI_TEXT, "midtop")

    def _draw_messages(self, surface, center_x: int) -> None:
        y = PROMPT_Y - 40
        for text, color, remaining in reversed(self.messages):
            alpha = round(255 * min(1.0, remaining / 0.5))  # some suavemente no fim
            width = self.assets.text_width(text, "bold") + 16
            x = max(width // 2 + 4, min(center_x, config.VIRTUAL_WIDTH - width // 2 - 4))
            backdrop = pygame.Surface((width, 22), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, round(160 * alpha / 255)))
            surface.blit(backdrop, backdrop.get_rect(midbottom=(x, y + 2)))
            self.assets.text(surface, text, (x, y), "bold", color, "midbottom", alpha)
            y -= 26

    # ------------------------------------------------------------------
    # Slots de item e tooltips
    # ------------------------------------------------------------------
    def _item_tooltip(self, item_id: str, items, hint: str = None):
        info = items.item(item_id)
        item_class = items.item_class(item_id)
        color = config.REAGENT_CLASS_COLORS[item_class]
        formula = items.formula(item_id)
        subtitle = CLASS_LABELS[item_class]
        if formula.lower() not in info["name"].lower():
            subtitle = f"{formula}  ·  {subtitle}"
        lines = [(info["name"], "bold", color), (subtitle, "small", config.COLOR_UI_MUTED), ("", "tiny", None),
                 (pretty_formula(info.get("description", "")), "small", config.COLOR_UI_TEXT)]
        if hint:
            lines += [("", "tiny", None), (hint, "small", config.COLOR_UI_HIGHLIGHT)]
        return lines, color

    def _item_slot(self, surface, rect, item_id, count, items, key=None, selected=False, action=None,
                   hint=None, show_count=True) -> bool:
        """Slot com ícone, quantidade, classe e animações. Devolve True se o mouse está em cima."""
        a = self.assets
        hovered = rect.collidepoint(self.mouse)
        dx, red = self.fx.shake(item_id)
        cell = rect.move(dx, 0)
        draw_slot(surface, cell, hovered, selected, (220, 50, 40, red) if red else None)
        item_class = items.item_class(item_id)
        draw_class_corner(surface, cell, item_class)
        size = round(rect.width * 0.8 * self.fx.scale(item_id) * (1.1 if hovered else 1.0))
        a.draw_item_icon(surface, item_id, item_class, (cell.centerx, cell.centery - (2 if hovered else 0)), size)
        if show_count and count > 1:
            draw_count(a, surface, cell, str(count))
        if key:
            a.text(surface, key, (cell.left + 4, cell.top + 2), "tiny", config.COLOR_UI_MUTED)
        self.fx.slot_rects[item_id] = rect
        if action is not None:
            self._hitboxes.append((rect, action))
        lines, color = self._item_tooltip(item_id, items, hint)
        self._tooltips.append((rect, lines, color))
        return hovered

    def _grid_cells(self, left: int, top: int, cols: int, count: int, size: int = SLOT, gap: int = GAP):
        return [pygame.Rect(left + (i % cols) * (size + gap), top + (i // cols) * (size + gap), size, size)
                for i in range(count)]

    def _opening(self, opened_at) -> float:
        """0 → 1 enquanto o painel desliza para o lugar."""
        if opened_at is None:
            return 1.0
        return ease_out_cubic((self.fx.time - opened_at) / OPEN_TIME)

    # ------------------------------------------------------------------
    # Mochila do HUD (canto superior direito)
    # ------------------------------------------------------------------
    def _draw_inventory(self, surface, inventory, items) -> None:
        entries = inventory.entries()
        rows = max(2, math.ceil(len(entries) / HUD_COLS))
        width = HUD_COLS * (HUD_SLOT + HUD_GAP) - HUD_GAP + 16
        height = rows * (HUD_SLOT + HUD_GAP) - HUD_GAP + 16
        rect = pygame.Rect(config.VIRTUAL_WIDTH - width - HUD_MARGIN_X, 12, width, height)
        draw_panel(surface, rect)
        cells = self._grid_cells(rect.left + 8, rect.top + 8, HUD_COLS, rows * HUD_COLS, HUD_SLOT, HUD_GAP)
        for index, cell in enumerate(cells):
            if index < len(entries):
                item_id, count = entries[index]
                self._item_slot(surface, cell, item_id, count, items)
            else:
                draw_slot(surface, cell)
        # Dica de onde usar os itens, logo abaixo da mochila.
        y = rect.bottom + 14
        x = rect.right - key_width(self.assets, "Tab") - self.assets.text_width("bancada", "small") - 6
        draw_key(self.assets, surface, "Tab", (x, y - 9))
        self.assets.text(surface, "bancada", (rect.right, y), "small", config.COLOR_UI_MUTED, "midright")

    # ------------------------------------------------------------------
    # Ficha de análise (estado ANALYZING)
    # ------------------------------------------------------------------
    def draw_analysis(self, surface, target, chemistry, inventory, notebook) -> None:
        a = self.assets
        if target is not self._analysis_target:
            self._analysis_target = target
            self._analysis_opened = self.fx.time
        info = chemistry.target_info(target.kind)
        items = self.analysis_items(inventory)
        known = [r for r in chemistry.recipes_for_target(target.kind) if notebook.knows(r.id)]
        choosing = not info.analysis_only and bool(items)

        rows = math.ceil(len(items) / ANALYSIS_COLS)
        choice_height = 30 + rows * (SLOT + GAP) if choosing else 34
        height = (50 + (0 if info.analysis_only else 26) + len(info.properties) * 22
                  + 76 + len(known) * 22 + 10 + choice_height + 36)
        rect = pygame.Rect(0, 0, ANALYSIS_WIDTH, height)
        rect.midtop = (config.VIRTUAL_WIDTH // 2, ANALYSIS_TOP + round(26 * (1 - self._opening(self._analysis_opened))))
        draw_panel(surface, rect, config.COLOR_UI_HIGHLIGHT)

        x = rect.left + 22
        y = rect.top + 12
        a.text(surface, "ANÁLISE", (x, y + 4), "tiny", config.COLOR_UI_MUTED)
        a.text(surface, info.name.upper(), (x + 62, y), "title", config.COLOR_UI_HIGHLIGHT)
        a.text(surface, pretty_formula(info.formula), (rect.right - 22, y), "title", config.COLOR_UI_TEXT, "topright")
        y += 36
        if not info.analysis_only:
            a.text(surface, f"Quantidade restante: {format_mol(target.amount)} {pretty_formula(info.unit)}", (x, y), "bold")
            y += 26
        for prop in info.properties:
            a.text(surface, f"•  {pretty_formula(prop)}", (x, y), "normal", config.COLOR_UI_MUTED)
            y += 22

        # Grade dos reagentes calculada antes da equação: o item sob o mouse entra na lacuna.
        puzzle_y = y + 32
        y = puzzle_y + 44 + len(known) * 22 + 10
        cells = []
        if choosing:
            grid_w = min(len(items), ANALYSIS_COLS) * (SLOT + GAP) - GAP
            cells = self._grid_cells(rect.centerx - grid_w // 2, y + 28, ANALYSIS_COLS, len(items))
        hovered_item = next((i for i, c in zip(items, cells) if c.collidepoint(self.mouse)), None)

        a.text(surface, "Reação-alvo — que reagente completa a equação?", (x, puzzle_y - 22), "small", config.COLOR_UI_MUTED)
        preview = chemistry.items.formula(hovered_item) if hovered_item else None
        self._draw_puzzle(surface, pretty_formula(info.puzzle), (rect.centerx, puzzle_y), preview)
        ky = puzzle_y + 44
        for recipe in known:
            a.text(surface, f"✓ {recipe.pretty_equation}", (x, ky), "normal", config.COLOR_UI_OK)
            ky += 22

        if info.analysis_only:
            a.text(surface, pretty_formula(info.advice), (rect.centerx, y), "bold", config.COLOR_UI_TEXT, "midtop")
        elif not items:
            a.text(surface, "Nenhum reagente na mochila. Explore e colete.", (rect.centerx, y), "bold",
                   config.COLOR_UI_BAD, "midtop")
        else:
            label_w = a.text_width("ESCOLHA O REAGENTE", "bold")
            note = "  (errar gasta 1 dose)"
            lx = rect.centerx - (label_w + a.text_width(note, "small")) // 2
            a.text(surface, "ESCOLHA O REAGENTE", (lx, y), "bold")
            a.text(surface, note, (lx + label_w, y + 2), "small", config.COLOR_UI_BAD)
            for index, (item_id, cell) in enumerate(zip(items, cells)):
                self._item_slot(surface, cell, item_id, inventory.count(item_id), chemistry.items, _slot_key(index),
                                action=(ACTION_APPLY_ITEM, item_id), hint="Clique: aplicar no obstáculo")
        hints = [("1-9", "aplicar"), ("Esc", "fechar")] if choosing else [("Esc", "fechar")]
        draw_key_hints(a, surface, hints, (rect.centerx, rect.bottom - 18))

    def _draw_puzzle(self, surface, equation: str, center, preview: str = None) -> None:
        """Equação com a lacuna destacada (mostra o reagente sob o mouse, como prévia)."""
        left, _, right = equation.partition(BLANK)
        blank = f"[ {preview} ? ]" if preview else "[ ? ]"
        widths = [self.assets.text_width(part, "title") for part in (left, blank, right)]
        x = center[0] - sum(widths) // 2
        blank_rect = pygame.Rect(x + widths[0] - 4, center[1] - 4, widths[1] + 8, 30)
        pygame.draw.rect(surface, (60, 52, 24), blank_rect, border_radius=4)
        pulse = 0.75 + 0.25 * math.sin(self.fx.time * 4)
        pygame.draw.rect(surface, shade(config.COLOR_UI_HIGHLIGHT, pulse), blank_rect, 2, border_radius=4)
        for part, width, color in zip((left, blank, right), widths,
                                      (config.COLOR_UI_TEXT, config.COLOR_UI_HIGHLIGHT, config.COLOR_UI_TEXT)):
            self.assets.text(surface, part, (x, center[1]), "title", color)
            x += width

    # ------------------------------------------------------------------
    # Bancada: mochila → mistura → resultado, e o caderno (estado CRAFTING)
    # ------------------------------------------------------------------
    def _draw_bench(self, surface, inventory, chemistry, notebook, selection) -> None:
        a = self.assets
        items_db = chemistry.items
        item_ids = self.bench_items(inventory)
        recipes = chemistry.synthesis_recipes
        rows = max(3, math.ceil(len(item_ids) / BENCH_COLS))
        work_height = max(rows * (SLOT + GAP) - GAP, 2 * (SLOT + GAP) + 64)
        card_rows = math.ceil(len(recipes) / 4)
        height = 66 + work_height + 34 + 110 * card_rows + 52
        rect = pygame.Rect(0, 0, BENCH_WIDTH, height)
        rect.midtop = (config.VIRTUAL_WIDTH // 2, BENCH_TOP + round(30 * (1 - self._opening(self._bench_opened))))
        draw_panel(surface, rect)

        x0 = rect.left + 22
        a.text(surface, "BANCADA DE QUÍMICA", (x0, rect.top + 14), "title", config.COLOR_UI_BORDER)
        discovered = sum(notebook.knows(r.id) for r in recipes)
        a.text(surface, f"caderno {discovered}/{len(recipes)}", (rect.right - 22, rect.top + 18), "small",
               config.COLOR_UI_MUTED, "topright")

        # Mochila (clique ou 1-9 coloca/tira da mistura)
        top = rect.top + 66
        a.text(surface, "MOCHILA", (x0, top - 16), "tiny", config.COLOR_UI_MUTED)
        for index, cell in enumerate(self._grid_cells(x0, top, BENCH_COLS, rows * BENCH_COLS)):
            if index >= len(item_ids):
                draw_slot(surface, cell)
                continue
            item_id = item_ids[index]
            chosen = item_id in selection
            self._item_slot(surface, cell, item_id, inventory.count(item_id), items_db, _slot_key(index), chosen,
                            (ACTION_TOGGLE_ITEM, item_id),
                            "Clique: tirar da mistura" if chosen else "Clique: colocar na mistura")

        self._draw_mix_area(surface, rect.left + 420, top, inventory, chemistry, notebook, selection)

        # Caderno de reações em cartas
        y = top + work_height + 20
        pygame.draw.line(surface, (52, 62, 70), (x0, y - 8), (rect.right - 22, y - 8), 2)
        a.text(surface, "CADERNO DE REAÇÕES", (x0, y), "tiny", config.COLOR_UI_MUTED)
        card_w = (rect.width - 44 - 3 * 12) // 4
        for index, recipe in enumerate(recipes):
            card = pygame.Rect(x0 + (index % 4) * (card_w + 12), y + 16 + (index // 4) * 110, card_w, 100)
            self._draw_recipe_card(surface, card, recipe, notebook.knows(recipe.id), inventory, items_db)

        draw_key_hints(a, surface, [("1-9", "colocar/tirar"), ("Enter", "misturar"), ("Backspace", "limpar"),
                                    ("Tab", "fechar")], (rect.centerx, rect.bottom - 20))

    def _matching_recipe(self, chemistry, notebook, selection):
        """Receita JÁ DESCOBERTA que bate com a mistura (as não descobertas nunca são reveladas)."""
        chosen = frozenset(selection)
        for recipe in chemistry.synthesis_recipes:
            if notebook.knows(recipe.id) and recipe.matches(chosen):
                return recipe
        return None

    def _draw_mix_area(self, surface, left, top, inventory, chemistry, notebook, selection) -> None:
        a = self.assets
        items_db = chemistry.items
        a.text(surface, "MISTURA", (left, top - 16), "tiny", config.COLOR_UI_MUTED)

        flash = self._mix_flash
        elapsed = self.fx.time - flash[1] if flash else FLASH_TIME
        failing = flash is not None and not flash[0] and elapsed < FLASH_TIME
        shake = round(math.sin(elapsed * 60) * 6 * (1 - elapsed / FLASH_TIME)) if failing else 0

        # Bandeja 3 x 2
        tray = pygame.Rect(left - 6, top - 6, 3 * (SLOT + GAP) + 6, 2 * (SLOT + GAP) + 6).move(shake, 0)
        pygame.draw.rect(surface, (40, 34, 30) if failing else (30, 36, 42), tray, border_radius=6)
        pygame.draw.rect(surface, config.COLOR_UI_BAD if failing else (58, 68, 76), tray, 2, border_radius=6)
        for index, cell in enumerate(self._grid_cells(left, top, 3, MIX_SLOTS)):
            cell = cell.move(shake, 0)
            if index >= len(selection):
                draw_slot(surface, cell)
                if index == len(selection):  # próximo lugar livre
                    a.text(surface, "+", cell.center, "title", (70, 80, 88), "center")
                continue
            item_id = selection[index]
            hovered = cell.collidepoint(self.mouse)
            draw_slot(surface, cell, hovered, tint=(220, 50, 40, 70) if failing else None)
            scale = self.fx.scale(("mix", item_id)) * (1.1 if hovered else 1.0)
            a.draw_item_icon(surface, item_id, items_db.item_class(item_id), cell.center, round(SLOT * 0.8 * scale))
            self._hitboxes.append((cell, (ACTION_TOGGLE_ITEM, item_id)))
            lines, color = self._item_tooltip(item_id, items_db, "Clique: tirar da mistura")
            self._tooltips.append((cell, lines, color))

        # Seta → resultado
        match = self._matching_recipe(chemistry, notebook, selection)
        missing = inventory.missing(match.reagents) if match else {}
        arrow_x, arrow_y = tray.right + 14, tray.centery
        arrow_color = (config.COLOR_UI_OK if not missing else config.COLOR_UI_BAD) if match else (70, 80, 88)
        if match:
            arrow_color = shade(arrow_color, 0.8 + 0.2 * math.sin(self.fx.time * 5))
        pygame.draw.rect(surface, arrow_color, (arrow_x, arrow_y - 5, 26, 10))
        pygame.draw.polygon(surface, arrow_color, [(arrow_x + 26, arrow_y - 13), (arrow_x + 42, arrow_y), (arrow_x + 26, arrow_y + 13)])

        result = pygame.Rect(arrow_x + 54, arrow_y - 34, 68, 68)
        succeeded = flash is not None and flash[0] and elapsed < FLASH_TIME
        shown = flash[2] if succeeded else match
        if shown is not None and not (match and missing):
            glow = pygame.Surface((result.width + 28, result.height + 28), pygame.SRCALPHA)
            strength = (1 - elapsed / FLASH_TIME) if succeeded else 0.35 + 0.15 * math.sin(self.fx.time * 4)
            pygame.draw.rect(glow, (*config.COLOR_UI_OK, round(110 * strength)), glow.get_rect(), border_radius=14)
            surface.blit(glow, glow.get_rect(center=result.center))
        draw_slot(surface, result, tint=(220, 50, 40, 60) if match and missing else None)
        if shown is not None:
            pop = 1 + 0.5 * math.sin(math.pi * min(1.0, elapsed / 0.35)) if succeeded else 1.0
            self._draw_recipe_result(surface, shown, result.center, round(48 * pop), items_db)
            name = shown.goal.split(":")[0]
            a.text(surface, name, (result.centerx, result.bottom + 6), "small",
                   config.COLOR_UI_BAD if missing and not succeeded else config.COLOR_UI_OK, "midtop")
            if match and not succeeded:
                lines = [(match.name, "bold", config.COLOR_UI_OK), (effect_summary(match, items_db), "small", config.COLOR_UI_TEXT)]
                if missing:
                    lacking = ", ".join(f"{qty}x {items_db.formula(i)}" for i, qty in missing.items())
                    lines += [("", "tiny", None), (f"Falta: {lacking}", "small", config.COLOR_UI_BAD)]
                self._tooltips.append((result, lines, config.COLOR_UI_OK))
        else:
            a.text(surface, "?", result.center, "title", (90, 100, 108) if selection else (60, 68, 76), "center")
            self._tooltips.append((result, [("Resultado", "bold", config.COLOR_UI_TEXT),
                                            ("Reações novas só aparecem aqui depois de descobertas.", "small",
                                             config.COLOR_UI_MUTED)], config.COLOR_UI_BORDER))
        if succeeded:
            self._draw_burst(surface, result.center, elapsed / FLASH_TIME)

        # Botões
        by = top + 2 * (SLOT + GAP) + 14
        mix_btn = pygame.Rect(left - 6, by, 196, 40)
        clear_btn = pygame.Rect(mix_btn.right + 10, by, 160, 40)
        draw_button(a, surface, mix_btn, "MISTURAR", "Enter", bool(selection), mix_btn.collidepoint(self.mouse))
        draw_button(a, surface, clear_btn, "LIMPAR", "⌫", bool(selection), clear_btn.collidepoint(self.mouse),
                    config.COLOR_UI_MUTED)
        if selection:
            self._hitboxes += [(mix_btn, (ACTION_MIX, None)), (clear_btn, (ACTION_CLEAR, None))]

    def _draw_recipe_result(self, surface, recipe, center, size: int, items_db) -> None:
        """Ícone do que a síntese produz: coração, armadura, máscara ou o item fabricado."""
        made = list(recipe.effect.get("item", {}))
        if made:
            self.assets.draw_item_icon(surface, made[0], items_db.item_class(made[0]), center, size)
            return
        kind = next(k for k in ("heal", "armor", "gas_filter") if recipe.effect.get(k))
        self.assets.draw_effect_icon(surface, kind, center, round(size * 0.85))

    def _draw_burst(self, surface, center, t: float) -> None:
        """Faíscas quadradas saindo do resultado (sucesso)."""
        alpha = round(255 * (1 - t))
        dot = pygame.Surface((6, 6), pygame.SRCALPHA)
        for i in range(12):
            angle = math.tau * i / 12 + 0.3
            dist = 20 + 50 * ease_out_cubic(t)
            color = config.COLOR_UI_HIGHLIGHT if i % 2 else config.COLOR_UI_OK
            dot.fill((*color, alpha))
            surface.blit(dot, (center[0] + math.cos(angle) * dist - 3, center[1] + math.sin(angle) * dist - 3))

    def _draw_recipe_card(self, surface, card, recipe, known: bool, inventory, items_db) -> None:
        a = self.assets
        hovered = card.collidepoint(self.mouse)
        title = recipe.goal.split(":")[0]
        fill = (34, 52, 44) if known else (30, 34, 38)
        if hovered:
            fill = shade(fill, 1.25)
        pygame.draw.rect(surface, fill, card, border_radius=6)
        pygame.draw.rect(surface, config.COLOR_UI_OK if known else (58, 66, 72), card, 2, border_radius=6)

        icon_center = (card.left + 24, card.top + 24)
        if known:
            self._draw_recipe_result(surface, recipe, icon_center, 34, items_db)
        else:  # silhueta apagada do efeito: dá o objetivo sem dar a receita
            pygame.draw.circle(surface, (44, 50, 56), icon_center, 17)
            a.text(surface, "?", icon_center, "title", (100, 108, 116), "center")
        a.text(surface, title, (card.left + 46, card.top + 9), "bold", config.COLOR_UI_TEXT if known else config.COLOR_UI_MUTED)
        subtitle, color = (effect_summary(recipe, items_db), config.COLOR_UI_OK) if known else ("não descoberta", (100, 108, 116))
        a.text(surface, subtitle, (card.left + 46, card.top + 28), "small", color)

        chips = [(i, q) for i, q in recipe.reagents.items()] + [(t, 1) for t in recipe.tools]
        size, gap = 36, 4
        cx = card.left + (card.width - (len(chips) * (size + gap) - gap)) // 2
        for item_id, qty in chips:
            chip = pygame.Rect(cx, card.bottom - size - 12, size, size)
            draw_slot(surface, chip)
            if known:
                have = inventory.count(item_id)
                a.draw_item_icon(surface, item_id, items_db.item_class(item_id), chip.center, 28)
                draw_count(a, surface, chip, f"{min(have, 99)}/{qty}", config.COLOR_UI_OK if have >= qty else config.COLOR_UI_BAD,
                           "tiny")
            else:
                a.text(surface, "?", chip.center, "bold", (90, 98, 106), "center")
            cx += size + gap

        if known:
            self._hitboxes.append((card, (ACTION_PREPARE_RECIPE, recipe.id)))
            lines = [(recipe.name, "bold", config.COLOR_UI_OK), (recipe.pretty_equation, "small", config.COLOR_UI_TEXT),
                     ("", "tiny", None), (pretty_formula(recipe.principle), "small", config.COLOR_UI_MUTED),
                     ("", "tiny", None), ("Clique: montar a mistura", "small", config.COLOR_UI_HIGHLIGHT)]
            self._tooltips.append((card, lines, config.COLOR_UI_OK))
        else:
            lines = [(f"??? — {recipe.goal}", "bold", config.COLOR_UI_TEXT), ("", "tiny", None),
                     (pretty_formula(recipe.hint), "small", config.COLOR_UI_HIGHLIGHT), ("", "tiny", None),
                     ("Descubra misturando itens na bancada.", "small", config.COLOR_UI_MUTED)]
            self._tooltips.append((card, lines, config.COLOR_UI_BORDER))

    # ------------------------------------------------------------------
    # Fechadura térmica (estado LOCKPICK)
    # ------------------------------------------------------------------
    def lock_event(self, event: str) -> None:
        """Efeitos de um evento da fechadura aberta no minigame."""
        cx, cy = LOCK_CENTER
        if event == lockpick.QUENCH:
            self._lock_flash = ("water", self.fx.time)
            for _ in range(46):
                a = random.uniform(0, math.tau)
                r = random.uniform(0, LOCK_RADIUS * 0.9)
                self._lock_particles.append(["steam", cx + math.cos(a) * r, cy + math.sin(a) * r,
                                             random.uniform(-25, 25), random.uniform(-90, -30), 0.0,
                                             random.uniform(0.9, 1.6), random.uniform(10, 22)])
        elif event == lockpick.SLIP:
            self._lock_shake = 0.35
            self._burst(cx, cy + 20, 14, (255, 220, 120), 260)
        elif event == lockpick.JAM:
            self._lock_shake = 0.6
            self._lock_flash = ("jam", self.fx.time)
            self._burst(cx, cy, 26, config.COLOR_TEMP_DANGER, 320)
        elif event == lockpick.OPEN:
            self._lock_flash = ("open", self.fx.time)
            self._burst(cx, cy, 40, config.COLOR_UI_HIGHLIGHT, 380)
            self._burst(cx, cy, 20, config.COLOR_UI_OK, 260)
        elif event == lockpick.CLEC:
            self._clec_seen = self.fx.time

    def _burst(self, x, y, count, color, speed) -> None:
        for _ in range(count):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.35, 1.0) * speed
            self._lock_particles.append(["spark", x, y, math.cos(a) * v, math.sin(a) * v, 0.0,
                                         random.uniform(0.4, 0.8), color])

    def _tick_lock(self, dt: float, lock) -> None:
        self._lock_shake = max(0.0, self._lock_shake - dt)
        if lock is not None and lock.torch_on:  # faíscas onde a chama encosta no latão
            self._spark_debt += dt * 45
            while self._spark_debt >= 1:
                self._spark_debt -= 1
                x, y = FLAME_CONTACT
                a = random.uniform(-2.2, 2.2) + math.pi
                v = random.uniform(80, 220)
                color = random.choice([(255, 200, 80), (255, 150, 40), (255, 240, 180)])
                self._lock_particles.append(["spark", x, y + random.uniform(-10, 10), math.cos(a) * v,
                                             math.sin(a) * v - 40, 0.0, random.uniform(0.2, 0.5), color])
        alive = []
        for p in self._lock_particles:
            p[5] += dt
            if p[5] >= p[6]:
                continue
            p[1] += p[3] * dt
            p[2] += p[4] * dt
            if p[0] == "spark":
                p[4] += 420 * dt  # gravidade
            else:
                p[3] *= 0.96
            alive.append(p)
        self._lock_particles = alive[-400:]

    def _draw_lock_particles(self, surface) -> None:
        for kind, x, y, vx, vy, age, life, extra in self._lock_particles:
            t = age / life
            if kind == "steam":
                radius = round(extra * (0.6 + t))
                puff = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (235, 240, 245, round(120 * (1 - t))), (radius, radius), radius)
                surface.blit(puff, (x - radius, y - radius))
            else:
                end = (x - vx * 0.03, y - vy * 0.03)
                pygame.draw.line(surface, shade(extra, 1.0 - 0.5 * t), (x, y), end, 3 if t < 0.5 else 2)

    def draw_lockpick(self, surface, door, water: int, time: float) -> None:
        a = self.assets
        lock = door.lock
        dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120))
        surface.blit(dim, (0, 0))

        dx = round(math.sin(time * 80) * 8 * self._lock_shake / 0.6) if self._lock_shake > 0 else 0
        rect = LOCK_PANEL_RECT.move(dx, 0)
        accent = config.COLOR_TEMP_DANGER if lock.jammed else config.COLOR_UI_OK if lock.unlocked else config.COLOR_BRASS
        draw_panel(surface, rect, accent)
        self._draw_lock_flash(surface, rect)

        title, color, sub = self._lock_status(lock)
        label = a.fonts["headline"].render(title, True, color)
        if lock.in_window or lock.jammed or lock.unlocked:  # título pulsando nos momentos decisivos
            pulse = 1.0 + 0.06 * math.sin(time * 9)
            label = pygame.transform.smoothscale(label, (round(label.get_width() * pulse), round(label.get_height() * pulse)))
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.top + 34)))
        if sub:
            a.text(surface, sub, (rect.centerx, rect.top + 58), "small", config.COLOR_UI_MUTED, "midtop")
        draw_key_hints(a, surface, [("Esc", "sair")], (rect.right - 50, rect.top + 20))

        center = (LOCK_CENTER[0] + dx, LOCK_CENTER[1])
        self._draw_torch(surface, center, lock, time)
        self._draw_turn_ring(surface, center, lock)
        a.draw_lock_cylinder(surface, center, LOCK_RADIUS, lock, time)
        self._draw_lock_particles(surface)
        gap = f"folga  ΔL = L₀·Δα·ΔT = {lock.gap_um:4.1f} µm".replace(".", ",")
        a.text(surface, gap, (center[0], center[1] + LOCK_RADIUS + 28), "small", config.COLOR_UI_MUTED, "midtop")

        self._draw_thermometer(surface, pygame.Rect(rect.left + 690 + dx, rect.top + 100, 30, 250), lock, time)
        self._draw_lock_actions(surface, rect.move(-dx, 0), lock, water, time)

    def _draw_lock_flash(self, surface, rect) -> None:
        """Clarão rápido no painel: vermelho (travou), azul (água), verde (abriu)."""
        if self._lock_flash is None:
            return
        kind, start = self._lock_flash
        t = (self.fx.time - start) / 0.6
        if t >= 1:
            return
        color = {"jam": config.COLOR_TEMP_DANGER, "water": (90, 170, 255), "open": config.COLOR_UI_OK}[kind]
        flash = pygame.Surface(rect.size, pygame.SRCALPHA)
        flash.fill((*color, round(70 * (1 - t))))
        surface.blit(flash, rect.topleft)

    def _draw_torch(self, surface, center, lock, time) -> None:
        """Maçarico à esquerda do cilindro; a chama ruge enquanto aquece."""
        tip = (center[0] - LOCK_RADIUS - 70, center[1])
        size = 132
        # No ícone o bico fica em (21; 11,5) numa grade de 32: alinha o bico com a ponta.
        icon_center = (tip[0] - (21 - 16) / 32 * size, tip[1] + (16 - 11.5) / 32 * size)
        self.assets.draw_item_icon(surface, "macarico", "utensilio", icon_center, size)
        if lock.torch_on:
            reach = center[0] - LOCK_RADIUS + 10 - tip[0]
            layers = (((255, 140, 40), 18, 1.0), ((255, 220, 120), 11, 0.82), ((110, 170, 255), 6, 0.55))
            for layer, (color, width, length) in enumerate(layers):
                flick = 1 + 0.08 * math.sin(time * 47 + layer * 2) + 0.05 * math.sin(time * 83 + layer)
                end = tip[0] + reach * length * flick
                w = width * (1 + 0.15 * math.sin(time * 61 + layer))
                mid = tip[0] + (end - tip[0]) * 0.35
                pygame.draw.polygon(surface, color, [(tip[0], tip[1] - w * 0.45), (mid, tip[1] - w), (end, tip[1]),
                                                     (mid, tip[1] + w), (tip[0], tip[1] + w * 0.45)])
            glow = pygame.Surface((90, 90), pygame.SRCALPHA)
            for r in range(6):
                pygame.draw.circle(glow, (255, 170, 60, 34), (45, 45), 45 - r * 7)
            surface.blit(glow, (center[0] - LOCK_RADIUS + 4 - 45, center[1] - 45))
        else:  # chama piloto
            pygame.draw.polygon(surface, (110, 170, 255), [(tip[0], tip[1] - 3), (tip[0] + 10 + 2 * math.sin(time * 30), tip[1]),
                                                           (tip[0], tip[1] + 3)])

    def _draw_turn_ring(self, surface, center, lock) -> None:
        """Anel de progresso do giro em volta do cilindro."""
        radius = LOCK_RADIUS + 18
        pygame.draw.circle(surface, (40, 46, 52), center, radius, 8)
        if lock.turn_progress > 0:
            box = pygame.Rect(0, 0, radius * 2, radius * 2)
            box.center = center
            pygame.draw.arc(surface, config.COLOR_UI_OK, box, math.pi / 2 - lock.turn_progress * math.tau, math.pi / 2, 8)

    def _draw_thermometer(self, surface, bar: pygame.Rect, lock, time) -> None:
        a = self.assets

        def y_of(temp):
            return bar.bottom - round(bar.height * max(0.0, min(temp, THERMO_MAX)) / THERMO_MAX)

        bulb = (bar.centerx, bar.bottom + 24)
        pygame.draw.rect(surface, (14, 16, 18), bar.inflate(10, 10), border_radius=14)
        pygame.draw.circle(surface, (14, 16, 18), bulb, 30)
        pygame.draw.rect(surface, (30, 34, 38), bar, border_radius=10)

        # Zonas. Antes do "clec" a faixa ideal é um mistério (hachurado com "?").
        if lock.window_known:
            reveal = min(1.0, (self.fx.time - self._clec_seen) / 0.5) if self._clec_seen is not None else 1.0
            danger = pygame.Rect(bar.left, bar.top, bar.width, y_of(lock.overheat) - bar.top)
            pygame.draw.rect(surface, (120, 32, 28), danger, border_top_left_radius=10, border_top_right_radius=10)
            band = pygame.Rect(bar.left - 8, y_of(lock.ideal_max), bar.width + 16, y_of(lock.ideal_min) - y_of(lock.ideal_max))
            glow = 0.7 + 0.3 * math.sin(time * 5)
            pygame.draw.rect(surface, shade(config.COLOR_TEMP_IDEAL, glow * reveal), band, border_radius=4)
            self._draw_key_glyph(surface, (band.right + 18, band.centery), config.COLOR_TEMP_IDEAL)
            a.text(surface, "GIRE", (band.right + 32, band.centery), "tiny", config.COLOR_TEMP_IDEAL, "midleft")
            a.text(surface, "TRAVA", (bar.right + 10, y_of(lock.overheat) - 2), "tiny", config.COLOR_TEMP_DANGER, "bottomleft")
        else:
            low = config.LOCK_WINDOW_START_RANGE[0]
            high = config.LOCK_WINDOW_START_RANGE[1] + config.LOCK_WINDOW_WIDTH
            band = pygame.Rect(bar.left, y_of(high), bar.width, y_of(low) - y_of(high))
            hatch = pygame.Surface(band.size, pygame.SRCALPHA)
            for k in range(0, band.width + band.height, 8):
                pygame.draw.line(hatch, (130, 140, 150, 110), (k, 0), (k - band.height, band.height), 2)
            surface.blit(hatch, band.topleft)
            pygame.draw.rect(surface, (90, 98, 106), band, 1)
            a.text(surface, "?", (band.right + 16, band.centery - 8), "title", config.COLOR_UI_MUTED, "center")
            a.text(surface, "ouça o", (band.right + 6, band.centery + 8), "tiny", config.COLOR_UI_MUTED, "midleft")
            a.text(surface, "clec", (band.right + 6, band.centery + 20), "tiny", config.COLOR_UI_MUTED, "midleft")

        # Líquido
        level = y_of(lock.temperature)
        liquid = a.lock_heat_color(lock) if lock.temperature > 60 else config.COLOR_TEMP_COLD
        pygame.draw.circle(surface, liquid, bulb, 24)
        pygame.draw.rect(surface, liquid, (bar.centerx - 7, level, 14, bulb[1] - level))
        pygame.draw.circle(surface, shade(liquid, 1.3), (bulb[0] - 8, bulb[1] - 8), 6)
        for temp in range(50, int(THERMO_MAX) + 1, 50):  # escala
            ty = y_of(temp)
            pygame.draw.line(surface, (90, 98, 106), (bar.left - 12, ty), (bar.left - 4, ty), 2)
            a.text(surface, str(temp), (bar.left - 16, ty), "tiny", config.COLOR_UI_MUTED, "midright")
        if lock.jammed:  # até onde precisa esfriar
            uy = y_of(config.LOCK_UNJAM_TEMP)
            pygame.draw.line(surface, config.COLOR_TEMP_COLD, (bar.left - 10, uy), (bar.right + 10, uy), 3)
            a.draw_item_icon(surface, "H2O", "neutro", (bar.right + 24, uy), 24)

        # Setas: calor que ainda vai entrar (inércia térmica)
        for k in range(min(4, int(lock.heat_buffer / 9))):
            ay = level - 14 - k * 11 - (time * 30) % 11
            pygame.draw.lines(surface, shade((255, 160, 60), 1 - k * 0.2), False,
                              [(bar.centerx - 8, ay + 6), (bar.centerx, ay), (bar.centerx + 8, ay + 6)], 3)

        pygame.draw.polygon(surface, config.COLOR_UI_TEXT, [(bar.left - 4, level), (bar.left - 14, level - 7), (bar.left - 14, level + 7)])
        a.text(surface, f"{lock.temperature:.0f} °C", (bar.centerx, bar.top - 12), "title", a.lock_heat_color(lock), "midbottom")

    @staticmethod
    def _draw_key_glyph(surface, center, color) -> None:
        x, y = center
        pygame.draw.circle(surface, color, (x - 6, y), 5, 2)
        pygame.draw.line(surface, color, (x - 1, y), (x + 8, y), 2)
        pygame.draw.line(surface, color, (x + 5, y), (x + 5, y + 4), 2)
        pygame.draw.line(surface, color, (x + 8, y), (x + 8, y + 4), 2)

    @staticmethod
    def _draw_big_key(surface, center, color) -> None:
        x, y = center
        pygame.draw.circle(surface, color, (x - 9, y), 9)
        pygame.draw.circle(surface, (34, 40, 46), (x - 9, y), 4)
        pygame.draw.rect(surface, color, (x - 2, y - 3, 20, 6))
        pygame.draw.rect(surface, color, (x + 10, y + 2, 3, 6))
        pygame.draw.rect(surface, color, (x + 15, y + 2, 3, 8))

    def _draw_lock_actions(self, surface, rect, lock, water: int, time) -> None:
        """Três botões grandes; o que a pessoa deve fazer agora pulsa."""
        a = self.assets
        suggest = None
        if not lock.unlocked:
            if lock.jammed or (lock.window_known and lock.temperature > lock.ideal_max):
                suggest = "water" if water else None
            elif lock.in_window and lock.torque_cooldown == 0:
                suggest = "turn"
            elif lock.temperature < lock.ideal_min and lock.heat_buffer < 15:
                suggest = "heat"
        tiles = [
            ("heat", "AQUECER", "Espaço", "segure", lock.torch_on, (255, 150, 50)),
            ("turn", "GIRAR", "E", "segure", lock.torquing and lock.turn_progress > 0, config.COLOR_UI_OK),
            ("water", f"ÁGUA  x{water}", "F", "esfria já", False, (90, 170, 255)),
        ]
        width, gap = 200, 16
        x = rect.left + 40
        y = rect.bottom - 84
        for kind, label, key, hint, active, color in tiles:
            tile = pygame.Rect(x, y, width, 62)
            enabled = not (kind == "water" and water == 0) and not lock.unlocked
            pygame.draw.rect(surface, shade(color, 0.42) if active else (34, 40, 46), tile, border_radius=8)
            if kind == "turn" and lock.turn_progress > 0:
                fill = pygame.Rect(tile.left + 5, tile.bottom - 10, round((tile.width - 10) * lock.turn_progress), 5)
                pygame.draw.rect(surface, config.COLOR_UI_OK, fill, border_radius=2)
            if suggest == kind:
                pygame.draw.rect(surface, shade(color, 0.65 + 0.35 * math.sin(time * 8)), tile.inflate(6, 6), 3, border_radius=10)
            pygame.draw.rect(surface, color if active and enabled else (64, 72, 80), tile, 2, border_radius=8)
            icon_center = (tile.left + 34, tile.centery)
            if kind == "heat":
                a.draw_item_icon(surface, "macarico", "utensilio", icon_center, 44)
            elif kind == "water":
                a.draw_item_icon(surface, "H2O", "neutro", icon_center, 40, 255 if enabled else 80)
            else:
                self._draw_big_key(surface, icon_center, config.COLOR_UI_HIGHLIGHT if enabled else config.COLOR_UI_MUTED)
            text_color = config.COLOR_UI_TEXT if enabled else config.COLOR_UI_MUTED
            a.text(surface, label, (tile.left + 66, tile.top + 10), "bold", text_color)
            draw_key(a, surface, key, (tile.left + 66, tile.top + 33))
            a.text(surface, hint, (tile.left + 72 + key_width(a, key), tile.top + 42), "small", config.COLOR_UI_MUTED, "midleft")
            x += width + gap

    @staticmethod
    def _lock_status(lock):
        """(título curto, cor, subtítulo) — uma ordem por vez."""
        if lock.unlocked:
            return "ABERTA!", config.COLOR_UI_OK, ""
        if lock.jammed:
            return "TRAVADA!", config.COLOR_TEMP_DANGER, "molas destemperadas: jogue água ou espere esfriar"
        if lock.torque_cooldown > 0:
            return "ESCORREGOU!", config.COLOR_UI_BAD, "fora da zona: espere a chave assentar"
        if lock.in_window and lock.turn_progress > 0:
            return "GIRANDO...", config.COLOR_TEMP_IDEAL, "não solte!"
        if lock.in_window:
            return "GIRE AGORA!", config.COLOR_TEMP_IDEAL, "segure E"
        if lock.window_known and lock.temperature > lock.ideal_max:
            return "QUENTE DEMAIS!", config.COLOR_TEMP_WARN, "espere baixar ou use água"
        if lock.torch_on:
            return "AQUECENDO...", (255, 170, 70), "o calor continua subindo depois que você solta"
        if lock.heat_buffer > 10:
            return "AINDA ESQUENTANDO", (255, 170, 70), ""
        if lock.window_known:
            return "VOLTE À FAIXA VERDE", config.COLOR_UI_TEXT, "aqueça de leve"
        return "AQUEÇA O LATÃO", config.COLOR_UI_TEXT, "segure Espaço e ouça o clec"
