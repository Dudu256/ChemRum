"""HUD (GDD §3 e §7).

  * canto superior esquerdo: armadura (estilo Minecraft) logo acima dos
    corações, e o tempo restante do filtro de gás;
  * canto superior direito: inventário rápido de reagentes;
  * rodapé: aviso de interação ([E] ...) e mensagens curtas;
  * bancada portátil (Tab/Q): mistura livre + caderno de reações;
  * ficha de análise de obstáculos: equação com lacuna e escolha do reagente;
  * interface da fechadura térmica (cilindro latão/aço, termômetro, folga).

O HUD só decide layout e textos; ícones e fontes vêm do AssetManager.
"""
import math

import pygame

import config
from src.systems.chemistry import BLANK, format_mol, pretty_formula

HUD_MARGIN_X = 16
ARMOR_ROW_Y = 14
HEART_ROW_Y = 42
ARMOR_SPACING = 26
HEART_SPACING = 30

INVENTORY_WIDTH = 250
BENCH_RECT = pygame.Rect(HUD_MARGIN_X, 80, 600, 0)  # altura calculada a cada quadro
PROMPT_Y = config.VIRTUAL_HEIGHT - 34

# Ficha de análise: à esquerda do inventário (que fica no canto superior direito).
ANALYSIS_RECT = pygame.Rect(HUD_MARGIN_X + 24, 80, config.VIRTUAL_WIDTH - INVENTORY_WIDTH - 3 * HUD_MARGIN_X - 40, 0)

LOCK_PANEL_RECT = pygame.Rect(0, 0, 780, 440)
LOCK_PANEL_RECT.center = (config.VIRTUAL_WIDTH // 2, 330)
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


# Ações devolvidas por hit_at() para cliques do mouse.
ACTION_TOGGLE_ITEM = "toggle_item"      # bancada: marcar/desmarcar item
ACTION_PREPARE_RECIPE = "prepare"       # bancada: preencher mistura de receita conhecida
ACTION_APPLY_ITEM = "apply_item"        # ficha de análise: aplicar reagente


class HUD:
    BOTTOM = HEART_ROW_Y + 30  # primeira linha livre abaixo do HUD

    def __init__(self, assets):
        self.assets = assets
        self.messages = []    # [texto, cor, tempo restante]
        self._hitboxes = []   # [(rect, (ação, valor))]
        self.banner = None    # [texto, tempo restante] — aviso discreto de setor

    def show_banner(self, text: str) -> None:
        self.banner = [text, config.SECTOR_BANNER_TIME]

    # ------------------------------------------------------------------
    # Mensagens e cliques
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
             score=None, sector_label: str = "") -> None:
        """bench_selection = None quando a bancada está fechada."""
        self._hitboxes = []
        if score is not None:
            self._draw_score(surface, score, sector_label)
        self._draw_banner(surface)
        self._draw_row(surface, "armor", player.armor, player.max_armor, ARMOR_ROW_Y, ARMOR_SPACING)
        self._draw_row(surface, "heart", player.life, player.max_life, HEART_ROW_Y, HEART_SPACING)
        if player.has_gas_filter:
            x = HUD_MARGIN_X + math.ceil(player.max_life) * HEART_SPACING + 10
            self.assets.text(surface, f"FILTRO {player.gas_filter_timer:4.1f} s", (x, HEART_ROW_Y + 3), "bold",
                             config.REAGENT_CLASS_COLORS["base"])
        self._draw_inventory(surface, inventory, chemistry.items)

        crafting = bench_selection is not None
        if crafting:
            self._draw_bench(surface, player, inventory, chemistry, notebook, bench_selection)
        # Com a bancada aberta, avisos e mensagens vão para a metade livre da tela.
        center_x = (BENCH_RECT.right + config.VIRTUAL_WIDTH) // 2 if crafting else config.VIRTUAL_WIDTH // 2
        self._draw_prompt(surface, target, center_x)
        self._draw_messages(surface, center_x)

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

    def _draw_inventory(self, surface, inventory, items) -> None:
        entries = inventory.entries()
        height = 34 + max(1, len(entries)) * 22
        rect = pygame.Rect(config.VIRTUAL_WIDTH - INVENTORY_WIDTH - HUD_MARGIN_X, 12, INVENTORY_WIDTH, height)
        self.assets.panel(surface, rect)
        self.assets.text(surface, "INVENTÁRIO", (rect.left + 10, rect.top + 7), "bold", config.COLOR_UI_BORDER)
        if not entries:
            self.assets.text(surface, "(vazio)", (rect.left + 12, rect.top + 32), "normal", config.COLOR_UI_MUTED)
            return
        y = rect.top + 32
        for item_id, count in entries:
            self.assets.draw_hexagon(surface, (rect.left + 20, y + 9), 7, items.item_class(item_id))
            self.assets.text(surface, items.formula(item_id), (rect.left + 34, y), "bold")
            self.assets.text(surface, f"x{count}", (rect.right - 10, y), "bold", config.COLOR_UI_HIGHLIGHT, "topright")
            y += 22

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
            # Mantém a mensagem inteira dentro da tela, mesmo deslocada pela bancada.
            x = max(width // 2 + 4, min(center_x, config.VIRTUAL_WIDTH - width // 2 - 4))
            backdrop = pygame.Surface((width, 22), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, round(160 * alpha / 255)))
            surface.blit(backdrop, backdrop.get_rect(midbottom=(x, y + 2)))
            self.assets.text(surface, text, (x, y), "bold", color, "midbottom", alpha)
            y -= 26

    # ------------------------------------------------------------------
    # Ficha de análise (estado ANALYZING)
    # ------------------------------------------------------------------
    def draw_analysis(self, surface, target, chemistry, inventory, notebook) -> None:
        a = self.assets
        info = chemistry.target_info(target.kind)
        items = self.analysis_items(inventory)
        known = [r for r in chemistry.recipes_for_target(target.kind) if notebook.knows(r.id)]

        rows = math.ceil(len(items) / 2)
        choice_height = 28 if info.analysis_only or not items else 26 + rows * 28
        rect = ANALYSIS_RECT.copy()
        rect.height = (46 + (0 if info.analysis_only else 26) + len(info.properties) * 22
                       + 70 + len(known) * 22 + 8 + choice_height + 34)
        a.panel(surface, rect, config.COLOR_UI_HIGHLIGHT)

        x = rect.left + 20
        y = rect.top + 12
        a.text(surface, f"ANÁLISE: {info.name.upper()}", (x, y), "title", config.COLOR_UI_HIGHLIGHT)
        a.text(surface, pretty_formula(info.formula), (rect.right - 20, y), "title", config.COLOR_UI_TEXT, "topright")
        y += 34
        if not info.analysis_only:
            a.text(surface, f"Quantidade restante: {format_mol(target.amount)} {pretty_formula(info.unit)}", (x, y), "bold")
            y += 26
        for prop in info.properties:
            a.text(surface, f"•  {pretty_formula(prop)}", (x, y), "normal", config.COLOR_UI_MUTED)
            y += 22

        y += 10
        a.text(surface, "Reação-alvo — descubra o reagente que completa a equação:", (x, y), "small", config.COLOR_UI_MUTED)
        y += 22
        self._draw_puzzle(surface, pretty_formula(info.puzzle), (rect.centerx, y))
        y += 38
        for recipe in known:
            a.text(surface, f"Descoberta: {recipe.pretty_equation}", (x, y), "normal", config.COLOR_UI_OK)
            y += 22

        y += 8
        if info.analysis_only:
            a.text(surface, pretty_formula(info.advice), (rect.centerx, y), "bold", config.COLOR_UI_TEXT, "midtop")
            y += 28
        elif not items:
            a.text(surface, "Você não tem reagentes para testar. Explore e colete.", (x, y), "bold", config.COLOR_UI_BAD)
            y += 28
        else:
            a.text(surface, "Aplicar no obstáculo (o erro gasta uma dose):", (x, y), "bold")
            y += 26
            column_width = (rect.width - 40) // 2
            for index, item_id in enumerate(items):
                col, row = index % 2, index // 2
                cell = pygame.Rect(x + col * column_width, y + row * 28, column_width - 10, 26)
                pygame.draw.rect(surface, (34, 42, 48), cell, border_radius=4)
                self._hitboxes.append((cell, (ACTION_APPLY_ITEM, item_id)))
                self._draw_item_label(surface, cell, item_key_label(index), item_id, inventory.count(item_id), chemistry.items)
            y += rows * 28
        a.text(surface, "1-9, 0, Shift+1-9 ou clique: aplicar   |   Esc / E: fechar", (rect.centerx, rect.bottom - 12), "small",
               config.COLOR_UI_MUTED, "midbottom")

    def _draw_puzzle(self, surface, equation: str, center) -> None:
        """Equação com a lacuna destacada."""
        left, _, right = equation.partition(BLANK)
        blank = "[ ? ]"
        widths = [self.assets.text_width(part, "title") for part in (left, blank, right)]
        x = center[0] - sum(widths) // 2
        for part, width, color in zip((left, blank, right), widths,
                                      (config.COLOR_UI_TEXT, config.COLOR_UI_HIGHLIGHT, config.COLOR_UI_TEXT)):
            self.assets.text(surface, part, (x, center[1]), "title", color)
            x += width

    def _draw_item_label(self, surface, cell, key, item_id, count, items, selected=None) -> None:
        a = self.assets
        x = cell.left + 6
        if selected is not None:  # caixinha de seleção da bancada
            box = pygame.Rect(x, cell.centery - 7, 14, 14)
            pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT if selected else config.COLOR_UI_MUTED, box, 0 if selected else 1)
            x += 20
        key_width = a.text(surface, key, (x, cell.top + 4), "small", config.COLOR_UI_MUTED).width
        icon_x = x + max(36, key_width + 12)  # rótulos longos ([⇧1]) empurram o ícone
        a.draw_hexagon(surface, (icon_x, cell.centery), 7, items.item_class(item_id))
        a.text(surface, items.formula(item_id), (icon_x + 12, cell.top + 3), "bold")
        a.text(surface, f"x{count}", (cell.right - 8, cell.top + 3), "bold", config.COLOR_UI_HIGHLIGHT, "topright")

    # ------------------------------------------------------------------
    # Bancada portátil: mistura livre + caderno (estado CRAFTING)
    # ------------------------------------------------------------------
    def _draw_bench(self, surface, player, inventory, chemistry, notebook, selection) -> None:
        a = self.assets
        items = self.bench_items(inventory)
        recipes = chemistry.synthesis_recipes
        item_rows = max(1, math.ceil(len(items) / 2))
        recipe_heights = [66 if notebook.knows(r.id) else 46 for r in recipes]

        rect = BENCH_RECT.copy()
        rect.height = 160 + item_rows * 28 + sum(recipe_heights)
        a.panel(surface, rect)
        x, y = rect.left + 14, rect.top + 10
        a.text(surface, "BANCADA PORTÁTIL — MISTURA LIVRE", (x, y), "title", config.COLOR_UI_BORDER)
        y += 32
        a.text(surface, "Marque os itens da mistura (1-9, 0, Shift+1-9 ou clique):", (x, y), "small", config.COLOR_UI_MUTED)
        y += 22

        if not items:
            a.text(surface, "(inventário vazio)", (x, y), "normal", config.COLOR_UI_MUTED)
        column_width = (rect.width - 28) // 2
        for index, item_id in enumerate(items):
            col, row = index % 2, index // 2
            cell = pygame.Rect(x + col * column_width, y + row * 28, column_width - 8, 26)
            pygame.draw.rect(surface, (34, 42, 48), cell, border_radius=4)
            self._hitboxes.append((cell, (ACTION_TOGGLE_ITEM, item_id)))
            self._draw_item_label(surface, cell, item_key_label(index), item_id, inventory.count(item_id), chemistry.items,
                                  selected=item_id in selection)
        y += item_rows * 28 + 8

        mixture = " + ".join(chemistry.items.formula(i) for i in selection) if selection else "(vazia)"
        a.text(surface, f"Mistura: {mixture}", (x, y), "bold", config.COLOR_UI_HIGHLIGHT if selection else config.COLOR_UI_MUTED)
        y += 24
        a.text(surface, "[Enter] reagir    [Backspace] limpar    [Tab/Q/Esc] fechar", (x, y), "small", config.COLOR_UI_MUTED)
        y += 30

        pygame.draw.line(surface, config.COLOR_UI_BORDER, (x, y - 8), (rect.right - 14, y - 8))
        a.text(surface, "CADERNO DE REAÇÕES", (x, y), "bold", config.COLOR_UI_BORDER)
        a.text(surface, f"{sum(notebook.knows(r.id) for r in recipes)}/{len(recipes)} descobertas",
               (rect.right - 14, y + 2), "small", config.COLOR_UI_MUTED, "topright")
        y += 28
        for recipe, row_height in zip(recipes, recipe_heights):
            if notebook.knows(recipe.id):
                self._draw_known_recipe(surface, rect, y, recipe, row_height, inventory, chemistry)
            else:
                a.text(surface, f"???  —  {recipe.goal}", (x, y), "bold", config.COLOR_UI_MUTED)
                a.text(surface, pretty_formula(recipe.hint), (x + 12, y + 20), "small", config.COLOR_UI_MUTED)
            y += row_height

    def _draw_known_recipe(self, surface, panel, y, recipe, row_height, inventory, chemistry) -> None:
        a = self.assets
        x = panel.left + 14
        row = pygame.Rect(panel.left + 6, y - 4, panel.width - 12, row_height - 6)
        pygame.draw.rect(surface, (34, 52, 44), row, border_radius=4)
        self._hitboxes.append((row, (ACTION_PREPARE_RECIPE, recipe.id)))
        a.text(surface, recipe.name, (x, y), "bold", config.COLOR_UI_HIGHLIGHT)
        a.text(surface, "clique: preparar mistura", (panel.right - 14, y + 2), "small", config.COLOR_UI_MUTED, "topright")
        a.text(surface, recipe.pretty_equation, (x + 8, y + 20), "normal")
        cx = x + 8
        chips = [(item, qty) for item, qty in recipe.reagents.items()] + [(tool, 1) for tool in recipe.tools]
        for item_id, qty in chips:
            have = inventory.count(item_id)
            enough = have >= qty
            a.draw_hexagon(surface, (cx + 6, y + 48), 6, chemistry.items.item_class(item_id))
            label = f"{chemistry.items.formula(item_id)} {have}/{qty}"
            cx += a.text(surface, label, (cx + 16, y + 40), "small", config.COLOR_UI_OK if enough else config.COLOR_UI_BAD).width + 30

    # ------------------------------------------------------------------
    # Fechadura térmica (estado LOCKPICK)
    # ------------------------------------------------------------------
    def draw_lockpick(self, surface, door, water: int, time: float) -> None:
        a = self.assets
        lock = door.lock
        rect = LOCK_PANEL_RECT
        a.panel(surface, rect, config.COLOR_BRASS)
        a.text(surface, "FECHADURA EMPERRADA — DILATAÇÃO TÉRMICA DIFERENCIAL", (rect.centerx, rect.top + 12), "title", config.COLOR_BRASS, "midtop")

        a.draw_lock_cylinder(surface, (rect.left + 200, rect.top + 200), 112, lock, time)
        a.text(surface, "latão (corpo)  |  folga  |  aço (pinos)", (rect.left + 200, rect.top + 330), "small", config.COLOR_UI_MUTED, "midtop")

        self._draw_thermometer(surface, pygame.Rect(rect.left + 400, rect.top + 60, 26, 280), lock)

        x, y = rect.left + 500, rect.top + 62
        a.text(surface, f"T = {lock.temperature:5.1f} °C", (x, y), "title", a.lock_heat_color(lock))
        a.text(surface, f"ΔT = {lock.delta_t:5.1f} K", (x, y + 30), "bold")
        a.text(surface, f"Folga ΔL = {lock.gap_um:5.1f} µm", (x, y + 54), "bold", config.COLOR_UI_HIGHLIGHT)
        a.text(surface, "ΔL = L₀·(α_latão − α_aço)·ΔT", (x, y + 90), "normal", config.COLOR_UI_MUTED)
        a.text(surface, f"L₀ = {config.LOCK_CYLINDER_MM:.0f} mm", (x, y + 112), "normal", config.COLOR_UI_MUTED)
        a.text(surface, f"α_latão = {config.ALPHA_BRASS * 1e6:.0f}×10⁻⁶ K⁻¹", (x, y + 134), "normal", config.COLOR_UI_MUTED)
        a.text(surface, f"α_aço   = {config.ALPHA_STEEL * 1e6:.0f}×10⁻⁶ K⁻¹", (x, y + 156), "normal", config.COLOR_UI_MUTED)
        ideal_gap = (lock.gap_at(config.LOCK_IDEAL_MIN), lock.gap_at(config.LOCK_IDEAL_MAX))
        a.text(surface, f"Folga ideal: {ideal_gap[0]:.1f}–{ideal_gap[1]:.1f} µm", (x, y + 184), "normal", config.COLOR_TEMP_IDEAL)

        status, color = self._lock_status(lock)
        a.text(surface, status, (rect.centerx, rect.bottom - 62), "bold", color, "midtop")
        controls = f"Segure ESPAÇO/clique: aquecer  |  E/clique dir.: torque  |  F: água (H₂O x{water})  |  Esc: sair"
        a.text(surface, controls, (rect.centerx, rect.bottom - 30), "small", config.COLOR_UI_MUTED, "midtop")

    def _draw_thermometer(self, surface, bar: pygame.Rect, lock) -> None:
        def y_of(temp):
            return bar.bottom - round(bar.height * min(temp, THERMO_MAX) / THERMO_MAX)

        zones = [
            (0, config.LOCK_IDEAL_MIN, config.COLOR_TEMP_COLD),
            (config.LOCK_IDEAL_MIN, config.LOCK_IDEAL_MAX, config.COLOR_TEMP_IDEAL),
            (config.LOCK_IDEAL_MAX, config.LOCK_OVERHEAT, config.COLOR_TEMP_WARN),
            (config.LOCK_OVERHEAT, THERMO_MAX, config.COLOR_TEMP_DANGER),
        ]
        for low, high, color in zones:
            pygame.draw.rect(surface, tuple(c // 3 for c in color), (bar.left, y_of(high), bar.width, y_of(low) - y_of(high)))
        fill_top = y_of(lock.temperature)
        if lock.jammed:
            level_color = config.COLOR_TEMP_DANGER  # travada: nenhuma faixa é "boa" até esfriar
        else:
            level_color = next(c for low, high, c in zones if lock.temperature < high or high == THERMO_MAX)
        pygame.draw.rect(surface, level_color, (bar.left + 5, fill_top, bar.width - 10, bar.bottom - fill_top))
        pygame.draw.rect(surface, config.COLOR_UI_TEXT, bar, 1)
        for temp in (config.LOCK_IDEAL_MIN, config.LOCK_IDEAL_MAX, config.LOCK_OVERHEAT):
            pygame.draw.line(surface, config.COLOR_UI_TEXT, (bar.left - 6, y_of(temp)), (bar.right + 6, y_of(temp)))
            self.assets.text(surface, f"{temp:.0f}", (bar.right + 10, y_of(temp)), "small", config.COLOR_UI_TEXT, "midleft")
        if lock.jammed:
            unjam_y = y_of(config.LOCK_UNJAM_TEMP)
            pygame.draw.line(surface, config.COLOR_TEMP_COLD, (bar.left - 6, unjam_y), (bar.right + 6, unjam_y), 2)
            self.assets.text(surface, f"{config.LOCK_UNJAM_TEMP:.0f} destrava", (bar.right + 10, unjam_y), "small",
                             config.COLOR_TEMP_COLD, "midleft")
        marker_y = fill_top
        pygame.draw.polygon(surface, config.COLOR_UI_HIGHLIGHT, [(bar.left - 14, marker_y - 6), (bar.left - 4, marker_y), (bar.left - 14, marker_y + 6)])
        self.assets.text(surface, "°C", (bar.centerx, bar.bottom + 6), "small", config.COLOR_UI_MUTED, "midtop")

    @staticmethod
    def _lock_status(lock):
        if lock.unlocked:
            return "DESTRANCADA!", config.COLOR_UI_OK
        if lock.jammed:
            return (f"TRAVADA — molas destemperadas. Resfrie: [F] água ou aguarde (< {config.LOCK_UNJAM_TEMP:.0f} °C)",
                    config.COLOR_TEMP_DANGER)
        if lock.torque_cooldown > 0:
            return "A chave escorregou fora da zona ideal... reassentando", config.COLOR_UI_BAD
        if lock.in_window:
            return "CLEC! Folga ideal — aplique o torque agora [E]", config.COLOR_TEMP_IDEAL
        if lock.temperature > config.LOCK_IDEAL_MAX:
            return "Quente demais — solte o maçarico!", config.COLOR_TEMP_WARN
        if lock.heating:
            return "Aquecendo o latão... espere o estalo", config.COLOR_UI_TEXT
        return "Segure ESPAÇO (ou clique) para aquecer até o estalo", config.COLOR_UI_TEXT
