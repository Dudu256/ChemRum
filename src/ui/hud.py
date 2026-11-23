"""HUD (GDD §3 e §7).

  * canto superior esquerdo: armadura (estilo Minecraft) logo acima dos corações;
  * canto superior direito: inventário rápido de reagentes;
  * rodapé: aviso de interação ([E] ...) e mensagens curtas;
  * painel rápido de síntese (Tab/Q), desenhado com o jogo rodando ao fundo;
  * interface da fechadura térmica (cilindro latão/aço, termômetro, folga).

O HUD só decide layout e textos; ícones e fontes vêm do AssetManager.
"""
import math

import pygame

import config
from src.systems.chemistry import pretty_formula

HUD_MARGIN_X = 16
ARMOR_ROW_Y = 14
HEART_ROW_Y = 42
ARMOR_SPACING = 26
HEART_SPACING = 30

INVENTORY_WIDTH = 250
PANEL_RECT = pygame.Rect(HUD_MARGIN_X, 80, 600, 0)  # altura calculada a cada quadro
PANEL_ROW_HEIGHT = 86
PROMPT_Y = config.VIRTUAL_HEIGHT - 34

LOCK_PANEL_RECT = pygame.Rect(0, 0, 780, 440)
LOCK_PANEL_RECT.center = (config.VIRTUAL_WIDTH // 2, 330)
THERMO_MAX = 300.0  # °C no topo do termômetro


class HUD:
    BOTTOM = HEART_ROW_Y + 30  # primeira linha livre abaixo do HUD

    def __init__(self, assets):
        self.assets = assets
        self.messages = []        # [texto, cor, tempo restante]
        self._panel_hitboxes = []  # [(rect, receita)] das receitas prontas

    # ------------------------------------------------------------------
    # Mensagens
    # ------------------------------------------------------------------
    def push_message(self, text: str, color=config.COLOR_UI_TEXT) -> None:
        self.messages.append([text, color, config.MESSAGE_DURATION])
        self.messages = self.messages[-config.MAX_MESSAGES:]

    def update(self, dt: float) -> None:
        for message in self.messages:
            message[2] -= dt
        self.messages = [m for m in self.messages if m[2] > 0]

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------
    def draw(self, surface, player, inventory, chemistry, target, crafting: bool) -> None:
        self._draw_row(surface, "armor", player.armor, player.max_armor, ARMOR_ROW_Y, ARMOR_SPACING)
        self._draw_row(surface, "heart", player.life, player.max_life, HEART_ROW_Y, HEART_SPACING)
        self._draw_inventory(surface, inventory, chemistry.items)
        self._panel_hitboxes = []
        if crafting:
            self._draw_crafting_panel(surface, player, inventory, chemistry, target)
        # Com o painel aberto, avisos e mensagens vão para a metade livre da tela.
        center_x = (PANEL_RECT.right + config.VIRTUAL_WIDTH) // 2 if crafting else config.VIRTUAL_WIDTH // 2
        self._draw_prompt(surface, player, inventory, chemistry, target, center_x)
        self._draw_messages(surface, center_x)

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

    def _draw_prompt(self, surface, player, inventory, chemistry, target, center_x: int) -> None:
        if target is None:
            return
        lines = [(f"[E] {target.prompt}", config.COLOR_UI_TEXT)]
        if hasattr(target, "kind"):  # barreira química: mostra o que será usado
            recipe, need = chemistry.best_recipe_for(target, player, inventory)
            if recipe is not None:
                reqs = chemistry.requirements(recipe, target)
                used = " + ".join(f"{q}x {chemistry.items.formula(i)}" for i, q in reqs.items())
                lines.append((f"{recipe.name}: {used}", config.COLOR_UI_OK))
            else:
                lines.append((need, config.COLOR_UI_BAD))
        width = max(self.assets.text_width(text, "bold") for text, _ in lines) + 24
        rect = pygame.Rect(0, 0, width, 12 + 22 * len(lines))
        rect.midbottom = (center_x, PROMPT_Y + 26)
        self.assets.panel(surface, rect, config.COLOR_UI_HIGHLIGHT)
        for i, (text, color) in enumerate(lines):
            self.assets.text(surface, text, (center_x, rect.top + 7 + 22 * i), "bold", color, "midtop")

    def _draw_messages(self, surface, center_x: int) -> None:
        y = PROMPT_Y - 64
        for text, color, remaining in reversed(self.messages):
            alpha = round(255 * min(1.0, remaining / 0.5))  # some suavemente no fim
            width = self.assets.text_width(text, "bold") + 16
            backdrop = pygame.Surface((width, 22), pygame.SRCALPHA)
            backdrop.fill((0, 0, 0, round(150 * alpha / 255)))
            surface.blit(backdrop, backdrop.get_rect(midbottom=(center_x, y + 2)))
            self.assets.text(surface, text, (center_x, y), "bold", color, "midbottom", alpha)
            y -= 26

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

    # ------------------------------------------------------------------
    # Painel rápido de síntese (Tab / Q)
    # ------------------------------------------------------------------
    @staticmethod
    def crafting_lists(chemistry, player, inventory, target):
        """Separa as receitas em (prontas, faltando).

        Cada item é (receita, checagem, alvo): o alvo só é usado quando a
        receita é de aplicação e o jogador está ao lado do obstáculo certo.
        """
        ready, blocked = [], []
        for recipe in chemistry.recipes:
            check_target = target if recipe.is_application and getattr(target, "kind", None) == recipe.target else None
            result = chemistry.check(recipe, player, inventory, check_target)
            (ready if result.ok else blocked).append((recipe, result, check_target))
        return ready, blocked

    def recipe_at(self, point):
        """Receita pronta sob o cursor (para clique), ou None."""
        for rect, recipe in self._panel_hitboxes:
            if rect.collidepoint(point):
                return recipe
        return None

    def _draw_crafting_panel(self, surface, player, inventory, chemistry, target) -> None:
        ready, blocked = self.crafting_lists(chemistry, player, inventory, target)
        rows = len(ready) + len(blocked)
        rect = PANEL_RECT.copy()
        rect.height = 94 + rows * PANEL_ROW_HEIGHT + (26 if ready and blocked else 0)
        self.assets.panel(surface, rect)
        self.assets.text(surface, "BANCADA PORTÁTIL DE SÍNTESE", (rect.left + 14, rect.top + 10), "title", config.COLOR_UI_BORDER)
        self.assets.text(surface, "1-9 ou clique: reagir  |  Tab/Q/Esc: fechar", (rect.centerx, rect.bottom - 10),
                         "small", config.COLOR_UI_MUTED, "midbottom")

        y = rect.top + 42
        if not ready:
            self.assets.text(surface, "Nenhuma reação possível com os reagentes atuais.", (rect.left + 14, y), "normal", config.COLOR_UI_MUTED)
            y += 26
        for index, (recipe, result, check_target) in enumerate(ready, start=1):
            row = pygame.Rect(rect.left + 6, y - 4, rect.width - 12, PANEL_ROW_HEIGHT - 4)
            pygame.draw.rect(surface, (40, 60, 50), row, border_radius=4)
            self._panel_hitboxes.append((row, recipe))
            self._draw_recipe_row(surface, rect, y, recipe, result, chemistry, inventory, check_target, f"[{index}]")
            y += PANEL_ROW_HEIGHT
        if ready and blocked:
            self.assets.text(surface, "Faltando reagentes ou alvo:", (rect.left + 14, y), "small", config.COLOR_UI_MUTED)
            y += 26
        for recipe, result, check_target in blocked:
            self._draw_recipe_row(surface, rect, y, recipe, result, chemistry, inventory, check_target, " - ")
            y += PANEL_ROW_HEIGHT

    def _draw_recipe_row(self, surface, panel, y, recipe, result, chemistry, inventory, target, key: str) -> None:
        a = self.assets
        x = panel.left + 14
        title_color = config.COLOR_UI_HIGHLIGHT if result.ok else config.COLOR_UI_MUTED
        a.text(surface, f"{key} {recipe.name}", (x, y), "bold", title_color)
        status_color = config.COLOR_UI_OK if result.ok else config.COLOR_UI_BAD
        a.text(surface, result.reason, (panel.right - 14, y + 1), "small", status_color, "topright")
        a.text(surface, recipe.pretty_equation, (x + 8, y + 20), "normal", config.COLOR_UI_TEXT if result.ok else config.COLOR_UI_MUTED)

        # Reagentes: tem/precisa, verde quando suficiente.
        per_mol = recipe.is_application and target is None
        cx = x + 8
        requirements = chemistry.requirements(recipe, target)
        chips = [(item, qty, False) for item, qty in requirements.items()] + [(tool, 1, True) for tool in recipe.tools]
        for item_id, qty, is_tool in chips:
            have = inventory.count(item_id)
            enough = have >= qty
            if is_tool:
                label = f"{chemistry.items.formula(item_id)} {'ok' if enough else 'falta'}"
            elif per_mol:
                label = f"{chemistry.items.formula(item_id)} {have} ({qty}/mol)"
            else:
                label = f"{chemistry.items.formula(item_id)} {have}/{qty}"
            a.draw_hexagon(surface, (cx + 6, y + 47), 6, chemistry.items.item_class(item_id))
            width = a.text(surface, label, (cx + 16, y + 39), "normal", config.COLOR_UI_OK if enough else config.COLOR_UI_BAD).width
            cx += width + 30
        if recipe.is_application:
            target_label = f"alvo: {pretty_formula(recipe.target_name)}"
            a.text(surface, target_label, (panel.right - 14, y + 40), "small", config.COLOR_UI_MUTED, "topright")
        a.text(surface, pretty_formula(recipe.principle), (x + 8, y + 60), "small", config.COLOR_UI_MUTED)
