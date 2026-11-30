"""Manual do jogo (lobby e menu de pausa): controles, minigames e sobrevivência.

Três abas (←/→, Tab ou clique). Esc fecha. As teclas são desenhadas como
keycaps, iguais às do resto da interface.
"""
import pygame

import config
from src.ui.widgets import draw_key, draw_key_hints, draw_panel

TABS = ("CONTROLES", "MINIGAMES", "SOBREVIVÊNCIA")

CONTROLS = [
    ("Movimento", [
        (["W", "A", "S", "D"], "andar (o mouse define para onde você olha)"),
        (["Shift"], "correr: rápido, mas barulhento"),
        (["Ctrl", "C"], "esgueirar: lento e quase silencioso"),
        (["Espaço"], "pular obstáculos baixos (o pouso faz barulho)"),
    ]),
    ("Ações", [
        (["E", "clique"], "coletar, analisar um obstáculo, abrir um minigame"),
        (["Tab", "Q"], "bancada de química (mistura livre)"),
        (["G"], "segure para agitar a garrafa de CO₂, solte para arremessar"),
        (["F"], "acender a bomba de fumaça aos seus pés (esconde dos zumbis)"),
        (["Esc"], "pausar (salvar, carregar, configurações, manual)"),
        (["F11"], "tela cheia"),
    ]),
    ("Bancada e ficha de análise", [
        (["1–9", "clique"], "pôr/tirar um item da mistura ou aplicar na ficha"),
        (["Enter"], "misturar"),
        (["Backspace"], "limpar a mistura"),
    ]),
]

MINIGAMES = [
    ("macarico", "utensilio", "Fechadura térmica", [("Espaço", "aquecer"), ("E", "girar"), ("F", "água")],
     "Aqueça até o \"clec\" revelar a faixa verde e gire dentro dela. O calor continua subindo depois de soltar."),
    ("NaOH", "base", "Titulação", [("Espaço", "gotejar"), ("E", "concluir")],
     "Pingue a base na poça e pare quando o indicador ficar verde (pH 6–8)."),
    ("garrafa_co2", "material", "Garrafa de CO₂", [("G", "agitar / soltar"), ("mouse", "mirar")],
     "Solte na faixa verde do manômetro: estoura onde cair e atrai os zumbis."),
    ("NaHCO3", "base", "Teste de chama", [("W/S", "ar"), ("C", "vidro de cobalto")],
     "Chama azul, amostra na ponta do cone, compare a cor. Todo sal tem uso: Sr vira sinalizador, K vira fumaça, Cu é eletrólito."),
    ("sucata", "material", "Decapagem a quente", [("W/S", "ar"), ("Espaço", "acender")],
     "Mantenha a chama azul até a ferrugem soltar. Chama amarela solta CO."),
    ("vinagre", "acido", "Pilha improvisada", [("clique", "placas"), ("E", "ligar")],
     "Monte células em série (Cu no +, Zn no −) até a tensão cair na faixa da bobina."),
]

SURVIVAL = [
    ("Vida e armadura", "Corações são a vida; placas de armadura absorvem dano físico (zumbis, "
                        "armadilhas). Gás e ácido ignoram a armadura."),
    ("Som", "Cada passo faz um som cujo raio depende do piso e da postura: grama abafa, chapa "
            "metálica ecoa. Zumbis investigam o que ouvem."),
    ("Visão dos zumbis", "Eles enxergam num cone de 80°. Paredes, árvores e portas bloqueiam a "
                         "visão; se te perderem de vista, vasculham a última posição."),
    ("Química", "Analise obstáculos (E) para ver a equação com lacuna. O reagente errado é gasto "
                "e tem consequência real. Reações novas vão para o caderno."),
    ("Pontuação", "Ações limpas aumentam o multiplicador (até ×3); desperdício o zera. Ao entrar "
                  "num setor novo, um checkpoint é salvo."),
]


class ManualScreen:
    def __init__(self, assets):
        self.assets = assets
        self.active = False
        self.tab = 0
        self._tab_rects = []

    def open(self, tab: int = 0) -> None:
        self.active = True
        self.tab = tab

    def close(self) -> None:
        self.active = False

    def handle_key(self, key) -> None:
        if key in (config.KEY_PAUSE, pygame.K_BACKSPACE):
            self.close()
        elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_TAB):
            self.tab = (self.tab + 1) % len(TABS)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.tab = (self.tab - 1) % len(TABS)

    def handle_click(self, point) -> None:
        for i, rect in enumerate(self._tab_rects):
            if rect.collidepoint(point):
                self.tab = i

    # ------------------------------------------------------------------
    def draw(self, surface) -> None:
        a = self.assets
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        surface.blit(shade, (0, 0))
        panel = pygame.Rect(0, 0, 980, 600)
        panel.center = (config.VIRTUAL_WIDTH // 2, config.VIRTUAL_HEIGHT // 2)
        pygame.draw.rect(surface, (20, 24, 28), panel)
        draw_panel(surface, panel, config.COLOR_UI_HIGHLIGHT)
        a.text(surface, "MANUAL", (panel.left + 28, panel.top + 18), "title", config.COLOR_UI_HIGHLIGHT)
        draw_key_hints(a, surface, [("←→", "aba"), ("Esc", "voltar")], (panel.right - 120, panel.top + 30))

        self._tab_rects = []
        x = panel.left + 150
        for i, name in enumerate(TABS):
            width = a.text_width(name, "bold") + 36
            tab = pygame.Rect(x, panel.top + 14, width, 34)
            self._tab_rects.append(tab)
            active = i == self.tab
            pygame.draw.rect(surface, (44, 58, 66) if active else (28, 34, 40), tab, border_radius=6)
            pygame.draw.rect(surface, config.COLOR_UI_HIGHLIGHT if active else (64, 72, 80), tab, 2, border_radius=6)
            a.text(surface, name, tab.center, "bold", config.COLOR_UI_TEXT if active else config.COLOR_UI_MUTED, "center")
            x += width + 10
        pygame.draw.line(surface, (64, 72, 80), (panel.left + 20, panel.top + 60), (panel.right - 20, panel.top + 60), 1)

        body = pygame.Rect(panel.left + 36, panel.top + 76, panel.width - 72, panel.height - 96)
        [self._draw_controls, self._draw_minigames, self._draw_survival][self.tab](surface, body)

    def _draw_keys(self, surface, keys, x, y) -> int:
        """Desenha uma sequência de keycaps separadas por "/"; devolve a largura."""
        start = x
        for i, key in enumerate(keys):
            if i:
                self.assets.text(surface, "/", (x + 3, y + 9), "small", config.COLOR_UI_MUTED, "midleft")
                x += 14
            x += draw_key(self.assets, surface, key, (x, y)) + 2
        return x - start

    def _draw_controls(self, surface, body) -> None:
        a = self.assets
        x, y = body.left + 40, body.top
        for title, rows in CONTROLS:
            a.text(surface, title.upper(), (x, y), "tiny", config.COLOR_UI_HIGHLIGHT)
            y += 22
            for keys, text in rows:
                self._draw_keys(surface, keys, x, y)
                a.text(surface, text, (x + 190, y + 9), "normal", config.COLOR_UI_TEXT, "midleft")
                y += 28
            y += 12

    def _draw_minigames(self, surface, body) -> None:
        a = self.assets
        card_w, card_h = (body.width - 20) // 2, 150
        for i, (item, item_class, name, keys, text) in enumerate(MINIGAMES):
            card = pygame.Rect(body.left + (i % 2) * (card_w + 20), body.top + (i // 2) * (card_h + 12), card_w, card_h)
            pygame.draw.rect(surface, (30, 36, 42), card, border_radius=8)
            pygame.draw.rect(surface, (64, 72, 80), card, 2, border_radius=8)
            a.draw_item_icon(surface, item, item_class, (card.left + 40, card.top + 42), 56)
            a.text(surface, name, (card.left + 80, card.top + 14), "title", config.COLOR_UI_TEXT)
            x = card.left + 80
            for key, action in keys:
                x += draw_key(a, surface, key, (x, card.top + 44)) + 4
                a.text(surface, action, (x, card.top + 53), "small", config.COLOR_UI_MUTED, "midleft")
                x += a.text_width(action, "small") + 16
            y = card.top + 80
            for line in self._wrap(text, card.width - 40):
                a.text(surface, line, (card.left + 20, y), "small", config.COLOR_UI_TEXT)
                y += 18

    def _draw_survival(self, surface, body) -> None:
        a = self.assets
        y = body.top
        for title, text in SURVIVAL:
            a.text(surface, title.upper(), (body.left, y), "tiny", config.COLOR_UI_HIGHLIGHT)
            y += 20
            for line in self._wrap(text, body.width, "normal"):
                a.text(surface, line, (body.left, y), "normal", config.COLOR_UI_TEXT)
                y += 20
            y += 16

    def _wrap(self, text, width, font="small"):
        words, lines, current = text.split(), [], ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and self.assets.text_width(candidate, font) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines
