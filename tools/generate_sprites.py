"""Gera os sprites .png do jogo (Etapa 8) desenhando com o próprio pygame.

Uso:  python tools/generate_sprites.py

Tudo é desenhado em 4x e reduzido com suavização (antialiasing). Os
tamanhos batem com as primitivas da Fase 1 (GDD §6), então trocar
USE_SPRITES no config.py não altera hitboxes nem colisões. Qualquer arquivo
em assets/sprites/ pode ser substituído por arte própria com o mesmo nome.
Convenção: personagens desenhados olhando para a DIREITA (ângulo 0).
"""
import math
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

K = 4
OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites"
rng = random.Random(8)


# ----------------------------------------------------------------------
# Utilidades de desenho em escala K
# ----------------------------------------------------------------------
def new(w, h):
    return pygame.Surface((w * K, h * K), pygame.SRCALPHA)


def p(x, y):
    return round(x * K), round(y * K)


def circle(s, color, center, r, width=0):
    pygame.draw.circle(s, color, p(*center), round(r * K), round(width * K))


def ellipse(s, color, x, y, w, h, width=0):
    pygame.draw.ellipse(s, color, pygame.Rect(*p(x, y), round(w * K), round(h * K)), round(width * K))


def rect(s, color, x, y, w, h, width=0, radius=0):
    pygame.draw.rect(s, color, pygame.Rect(*p(x, y), round(w * K), round(h * K)), round(width * K), round(radius * K))


def poly(s, color, points, width=0):
    pygame.draw.polygon(s, color, [p(*pt) for pt in points], round(width * K))


def line(s, color, a, b, width=1):
    pygame.draw.line(s, color, p(*a), p(*b), max(1, round(width * K)))


def shade(color, f):
    return tuple(max(0, min(255, round(c * f))) for c in color[:3]) + tuple(color[3:])


def save(name, surface, w, h):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    final = pygame.transform.smoothscale(surface, (w, h))
    pygame.image.save(final, str(OUT_DIR / f"{name}.png"))
    print(f"  {name}.png ({w}x{h})")


# ----------------------------------------------------------------------
# Personagens (olhando para a direita)
# ----------------------------------------------------------------------
def player():
    s = new(44, 44)
    outline = (18, 48, 92)
    rect(s, (112, 82, 52), 6, 13, 11, 18, radius=3)              # mochila
    rect(s, (80, 58, 36), 6, 13, 11, 18, width=1, radius=3)
    ellipse(s, (45, 130, 220), 11, 6, 20, 32)                     # ombros/jaqueta (azul cobalto)
    ellipse(s, outline, 11, 6, 20, 32, width=1.5)
    ellipse(s, (38, 110, 190), 25, 8, 10, 7)                      # braços para a frente
    ellipse(s, (38, 110, 190), 25, 29, 10, 7)
    rect(s, (70, 70, 76), 31, 19, 9, 6, radius=1.5)               # lanterna
    rect(s, (245, 235, 170), 39, 19.5, 2.5, 5)
    circle(s, (62, 42, 30), (22.5, 22), 7.5)                      # cabelo (nuca)
    circle(s, (214, 170, 130), (24.5, 22), 6.2)                   # rosto
    circle(s, outline, (23.5, 22), 7.5, width=1)
    save("player", s, 44, 44)


def zombie():
    s = new(44, 44)
    outline = (30, 52, 26)
    skin = (128, 168, 104)
    line(s, skin, (22, 12), (40, 13), 4.5)                        # braços esticados
    line(s, skin, (22, 32), (40, 31), 4.5)
    circle(s, shade(skin, 0.9), (40.5, 13), 2.6)
    circle(s, shade(skin, 0.9), (40.5, 31), 2.6)
    ellipse(s, (85, 140, 70), 8, 7, 20, 30)                       # corpo (verde musgo)
    for _ in range(5):                                            # roupa rasgada
        cx, cy = rng.uniform(11, 24), rng.uniform(10, 34)
        poly(s, (62, 104, 52), [(cx, cy), (cx + 3, cy + 1.5), (cx + 0.5, cy + 3.5)])
    ellipse(s, outline, 8, 7, 20, 30, width=1.5)
    circle(s, skin, (25, 22), 6.8)                                # cabeça
    circle(s, (44, 30, 30), (28.5, 19.4), 1.5)                    # olhos fundos
    circle(s, (44, 30, 30), (28.5, 24.6), 1.5)
    circle(s, outline, (25, 22), 6.8, width=1)
    save("zombie", s, 44, 44)


# ----------------------------------------------------------------------
# Pisos, paredes e cenário (48 x 48)
# ----------------------------------------------------------------------
FLOOR_BASE = {"grass": (50, 82, 44), "dirt": (88, 70, 52), "concrete": (42, 44, 46), "metal": (84, 96, 108)}


def floor(material, variant):
    s = new(48, 48)
    base = FLOOR_BASE[material]
    rect(s, base, 0, 0, 48, 48)
    for _ in range(140):  # granulação
        x, y = rng.uniform(0, 48), rng.uniform(0, 48)
        rect(s, shade(base, rng.uniform(0.88, 1.12)), x, y, 1.5, 1.5)
    if material == "grass":
        for _ in range(26):
            x, y = rng.uniform(2, 46), rng.uniform(6, 47)
            line(s, shade(base, rng.uniform(1.2, 1.5)), (x, y), (x + rng.uniform(-3, 3), y - rng.uniform(5, 9)), 1.2)
    elif material == "dirt":
        for _ in range(9):
            circle(s, shade(base, rng.uniform(0.65, 0.85)), (rng.uniform(3, 45), rng.uniform(3, 45)), rng.uniform(1.2, 2.4))
    elif material == "concrete":
        if variant == 2:  # rachadura longa e discreta (variante rara)
            x, y = rng.uniform(4, 14), rng.uniform(10, 38)
            pts = [(x, y)]
            for _ in range(6):
                x, y = x + rng.uniform(4, 7), y + rng.uniform(-4, 4)
                pts.append((x, y))
            pygame.draw.lines(s, shade(base, 0.82), False, [p(*pt) for pt in pts], max(1, K // 2))
        elif variant == 1:  # manchas de umidade
            for _ in range(3):
                circle(s, shade(base, 0.92), (rng.uniform(8, 40), rng.uniform(8, 40)), rng.uniform(4, 8))
    else:  # chapa metálica com piso antiderrapante
        for i in range(-48, 48, 8):
            line(s, shade(base, 1.18), (i, 48), (i + 48, 0), 1)
        rect(s, shade(base, 1.25), 3, 3, 42, 42, width=1.2)
        for cx, cy in ((5, 5), (43, 5), (5, 43), (43, 43)):
            circle(s, shade(base, 1.45), (cx, cy), 1.6)
    rect(s, shade(base, 1.1), 0, 0, 48, 48, width=0.6)  # junta sutil (mantém a leitura da grade)
    save(f"floor_{material}_{variant}", s, 48, 48)


def wall(variant):
    s = new(48, 48)
    rect(s, (70, 75, 80), 0, 0, 48, 48)                 # Cinza Ardósia
    for _ in range(90):
        rect(s, shade((70, 75, 80), rng.uniform(0.85, 1.12)), rng.uniform(0, 48), rng.uniform(0, 48), 1.5, 1.5)
    rect(s, (108, 113, 118), 0, 0, 48, 5)               # luz no topo
    rect(s, (50, 54, 58), 0, 43, 48, 5)                 # sombra na base
    if variant == 1:    # rachadura
        x, y = rng.uniform(10, 38), 6
        for _ in range(3):
            nx, ny = x + rng.uniform(-6, 6), y + rng.uniform(8, 12)
            line(s, (54, 58, 62), (x, y), (nx, ny), 1)
            x, y = nx, ny
    elif variant == 2:  # tijolo aparente
        for row_y in (12, 24, 36):
            line(s, (60, 64, 68), (2, row_y), (46, row_y), 0.8)
        for col_x, row_y in ((16, 6), (32, 6), (24, 18), (8, 30), (40, 30)):
            line(s, (60, 64, 68), (col_x, row_y), (col_x, row_y + 6), 0.8)
    rect(s, (28, 30, 33), 0, 0, 48, 48, width=1)
    save(f"wall_{variant}", s, 48, 48)


def car():
    """Carcaça de carro de 2 tiles (96x48), salva inteira em metades + versão de 1 tile."""
    rust = (120, 70, 50)
    s = new(96, 48)
    rect(s, rust, 3, 5, 90, 38, radius=10)
    for _ in range(22):
        circle(s, shade(rust, rng.uniform(0.6, 0.85)), (rng.uniform(6, 90), rng.uniform(8, 40)), rng.uniform(1.5, 4.5))
    rect(s, (60, 72, 80), 22, 10, 22, 28, radius=4)     # para-brisa
    rect(s, (52, 62, 70), 48, 11, 30, 26, radius=4)     # teto
    rect(s, (60, 72, 80), 80, 11, 8, 26, radius=3)      # vidro traseiro
    line(s, (120, 140, 150), (26, 14), (34, 28), 0.8)   # vidro trincado
    line(s, (120, 140, 150), (34, 28), (40, 18), 0.8)
    rect(s, (230, 220, 160), 4, 9, 4, 6, radius=1)      # faróis
    rect(s, (230, 220, 160), 4, 33, 4, 6, radius=1)
    rect(s, shade(rust, 0.55), 3, 5, 90, 38, width=1.5, radius=10)
    full = pygame.transform.smoothscale(s, (96, 48))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, x in (("car_l", 0), ("car_r", 48)):
        pygame.image.save(full.subsurface((x, 0, 48, 48)).copy(), str(OUT_DIR / f"{name}.png"))
        print(f"  {name}.png (48x48)")
    single = new(48, 48)
    rect(single, rust, 2, 5, 44, 38, radius=7)
    rect(single, (60, 72, 80), 11, 11, 26, 26, radius=4)
    rect(single, shade(rust, 0.55), 2, 5, 44, 38, width=1.5, radius=7)
    save("car", single, 48, 48)


def log():
    s = new(48, 48)
    bark = (104, 76, 50)
    rect(s, bark, 3, 14, 40, 20, radius=9)
    for x in range(8, 40, 6):
        line(s, shade(bark, 0.7), (x, 16), (x + 2, 32), 0.8)
    ellipse(s, (170, 135, 90), 36, 14, 10, 20)          # ponta cortada com anéis
    ellipse(s, (130, 100, 66), 38, 18, 6, 12, width=0.8)
    rect(s, shade(bark, 0.55), 3, 14, 40, 20, width=1, radius=9)
    save("log", s, 48, 48)


def props():
    """Elementos do mundo pós-apocalíptico (48 x 48): escombros, farmácia, fábrica."""
    s = new(48, 48)  # monte de escombros (baixo, pulável)
    for _ in range(9):
        cx, cy, r = rng.uniform(10, 38), rng.uniform(12, 38), rng.uniform(5, 10)
        poly(s, shade((120, 118, 112), rng.uniform(0.8, 1.15)),
             [(cx + math.cos(a) * r * rng.uniform(0.6, 1.1), cy + math.sin(a) * r * rng.uniform(0.6, 1.1))
              for a in [i * math.tau / 5 for i in range(5)]])
    for _ in range(3):  # vergalhões
        x, y = rng.uniform(8, 36), rng.uniform(8, 36)
        line(s, (120, 70, 50), (x, y), (x + rng.uniform(-10, 10), y + rng.uniform(-10, 10)), 1.2)
    save("rubble", s, 48, 48)

    s = new(48, 48)  # prateleira de farmácia/loja
    rect(s, (96, 80, 62), 2, 6, 44, 36, radius=2)
    for row_y in (9, 21, 33):
        for x in range(5, 42, 7):
            if rng.random() < 0.75:
                rect(s, rng.choice([(220, 220, 215), (90, 160, 210), (230, 120, 80), (120, 190, 120)]), x, row_y, 5, 8, radius=1)
    rect(s, (60, 50, 40), 2, 6, 44, 36, width=1.5, radius=2)
    save("shelf", s, 48, 48)

    s = new(48, 48)  # máquina industrial
    rect(s, (78, 82, 88), 1, 1, 46, 46, radius=3)
    for i in range(0, 48, 8):  # faixa zebrada de segurança
        poly(s, (230, 190, 40), [(i, 1), (i + 4, 1), (i, 5), (i - 4, 5)])
    rect(s, (58, 62, 68), 8, 10, 32, 28, radius=3)
    circle(s, (110, 114, 120), (24, 24), 9)
    circle(s, (58, 62, 68), (24, 24), 4)
    for y in (13, 17):
        line(s, (40, 42, 46), (11, y), (19, y), 1.5)
    rect(s, (34, 36, 40), 1, 1, 46, 46, width=1.5, radius=3)
    save("machine", s, 48, 48)

    s = new(48, 48)  # tambor químico visto de cima
    drum = rng.choice([(40, 90, 170), (210, 170, 40)])
    circle(s, drum, (24, 24), 17)
    circle(s, shade(drum, 0.7), (24, 24), 17, width=2)
    circle(s, shade(drum, 0.8), (24, 24), 11, width=1.2)
    circle(s, (40, 40, 40), (30, 18), 2.5)  # tampa
    poly(s, (30, 30, 30), [(24, 21), (28, 28), (20, 28)])  # aviso de perigo
    poly(s, (240, 220, 80), [(24, 22.5), (26.6, 27), (21.4, 27)])
    save("barrel", s, 48, 48)

    s = new(48, 48)  # silo / tanque
    circle(s, (150, 154, 158), (24, 24), 22)
    for r in (17, 11):
        circle(s, (120, 124, 128), (24, 24), r, width=1)
    for _ in range(5):
        circle(s, (150, 90, 60, 160), (rng.uniform(8, 40), rng.uniform(8, 40)), rng.uniform(2, 4))
    circle(s, (90, 94, 98), (24, 24), 22, width=1.5)
    rect(s, (70, 74, 78), 21, 3, 6, 4)  # escotilha
    save("tank", s, 48, 48)

    s = new(48, 48)  # cerca de arame (transparente entre os fios)
    for i in range(-48, 48, 7):
        line(s, (150, 155, 160, 200), (i, 0), (i + 48, 48), 0.7)
        line(s, (150, 155, 160, 200), (i, 48), (i + 48, 0), 0.7)
    rect(s, (110, 114, 118), 0, 21, 48, 3)
    for x in (2, 44):
        rect(s, (90, 94, 98), x, 18, 3, 9)
    save("fence", s, 48, 48)


def tree():
    s = new(96, 96)
    for _ in range(26):  # copa: muitas folhagens sobrepostas
        angle, dist = rng.uniform(0, math.tau), rng.uniform(0, 28)
        cx, cy = 48 + math.cos(angle) * dist, 48 + math.sin(angle) * dist
        circle(s, rng.choice([(30, 70, 36), (38, 86, 42), (26, 60, 30)]), (cx, cy), rng.uniform(12, 18))
    for _ in range(10):
        angle, dist = rng.uniform(math.pi, 1.5 * math.pi), rng.uniform(4, 22)
        circle(s, (62, 118, 60, 170), (48 + math.cos(angle) * dist, 48 + math.sin(angle) * dist), rng.uniform(4, 8))
    save("tree", s, 96, 96)


def traps():
    s = new(32, 32)
    steel = (150, 150, 145)
    circle(s, steel, (16, 16), 13, width=2)
    for i in range(10):
        a = math.tau * i / 10
        poly(s, steel, [(16 + math.cos(a) * 12, 16 + math.sin(a) * 12),
                        (16 + math.cos(a + 0.15) * 7, 16 + math.sin(a + 0.15) * 7),
                        (16 + math.cos(a + 0.3) * 12, 16 + math.sin(a + 0.3) * 12)])
    circle(s, shade(steel, 0.7), (16, 16), 4)
    save("trap_armed", s, 32, 32)

    s = new(32, 32)
    circle(s, (110, 30, 30, 140), (16, 18), 11)          # mancha
    rect(s, steel, 3, 12, 26, 4, radius=2)
    rect(s, steel, 3, 17, 26, 4, radius=2)
    for x in range(5, 28, 4):
        line(s, shade(steel, 0.6), (x, 12), (x + 1, 21), 0.8)
    save("trap_sprung", s, 32, 32)


# ----------------------------------------------------------------------
# Pontos de coleta (32 x 32) e ícones de reagentes por classe (24 x 24)
# ----------------------------------------------------------------------
def pickups():
    items = {}

    s = new(32, 32)  # escombros de concreto (calcário)
    for cx, cy, r in ((11, 18, 7), (20, 13, 6), (21, 22, 6), (13, 10, 4)):
        poly(s, (128, 128, 122), [(cx + math.cos(a) * r * rng.uniform(0.7, 1.1), cy + math.sin(a) * r * rng.uniform(0.7, 1.1))
                                  for a in [i * math.tau / 6 for i in range(6)]])
        circle(s, (220, 220, 210), (cx + 1, cy - 1), 1.2)
    items["escombros"] = s

    s = new(32, 32)  # bancada de farmácia: caixa branca com cruz verde
    rect(s, (232, 232, 226), 4, 6, 24, 20, radius=3)
    rect(s, (60, 170, 90), 13, 9, 6, 14)
    rect(s, (60, 170, 90), 9, 13, 14, 6)
    rect(s, (150, 150, 145), 4, 6, 24, 20, width=1, radius=3)
    items["bancada_farmacia"] = s

    s = new(32, 32)  # produtos de limpeza (frasco azul)
    rect(s, (60, 120, 210), 9, 8, 14, 20, radius=3)
    rect(s, (240, 240, 240), 11, 14, 10, 7)
    rect(s, (230, 60, 60), 13, 3, 6, 6, radius=1)
    items["produtos_limpeza"] = s

    s = new(32, 32)  # bateria automotiva
    rect(s, (40, 40, 46), 4, 8, 24, 18, radius=2)
    rect(s, (200, 60, 50), 7, 5, 5, 4)
    rect(s, (60, 60, 66), 20, 5, 5, 4)
    rect(s, (230, 200, 60), 9, 14, 14, 5)
    items["bateria"] = s

    s = new(32, 32)  # babosa
    for i in range(7):
        a = math.tau * i / 7 + 0.3
        poly(s, (70, 150, 80), [(16, 16), (16 + math.cos(a - 0.25) * 6, 16 + math.sin(a - 0.25) * 6),
                                (16 + math.cos(a) * 14, 16 + math.sin(a) * 14), (16 + math.cos(a + 0.25) * 6, 16 + math.sin(a + 0.25) * 6)])
    circle(s, (120, 190, 120), (16, 16), 3)
    items["babosa"] = s

    s = new(32, 32)  # sucata metálica
    poly(s, (140, 92, 62), [(4, 10), (20, 6), (24, 18), (8, 22)])
    poly(s, (122, 122, 128), [(12, 14), (28, 12), (26, 27), (10, 26)])
    circle(s, (90, 60, 40), (19, 20), 2)
    items["sucata_metalica"] = s

    s = new(32, 32)  # caixa de ferramentas
    rect(s, (190, 52, 42), 4, 11, 24, 15, radius=2)
    rect(s, (120, 120, 126), 11, 6, 10, 6, width=2, radius=2)
    rect(s, (150, 40, 32), 4, 16, 24, 2)
    items["caixa_ferramentas"] = s

    s = new(32, 32)  # galão de água
    rect(s, (90, 150, 230, 220), 7, 8, 18, 20, radius=4)
    rect(s, (60, 110, 200), 18, 4, 6, 6, width=2, radius=2)
    rect(s, (200, 225, 255, 160), 10, 12, 4, 12, radius=2)
    items["galao_agua"] = s

    s = new(32, 32)  # fogueira apagada (carvão)
    for a in (0.3, 1.9, 3.6):
        line(s, (38, 34, 32), (16 - math.cos(a) * 11, 16 - math.sin(a) * 11), (16 + math.cos(a) * 11, 16 + math.sin(a) * 11), 4)
    for _ in range(6):
        circle(s, (230, 110, 40), (rng.uniform(11, 21), rng.uniform(11, 21)), 1.1)
    items["fogueira_apagada"] = s

    s = new(32, 32)  # desentupidor (soda cáustica)
    rect(s, (226, 196, 46), 9, 9, 14, 19, radius=3)
    rect(s, (30, 30, 30), 12, 4, 8, 6, radius=1)
    for x in range(10, 22, 4):
        line(s, (30, 30, 30), (x, 20), (x + 3, 15), 1.2)
    items["desentupidor"] = s

    s = new(32, 32)  # latas de alumínio amassadas
    for cx, cy, a in ((11, 12, 0.4), (20, 16, -0.6), (13, 22, 1.2)):
        pts = [(cx + math.cos(a + k * math.pi / 2) * 6, cy + math.sin(a + k * math.pi / 2) * 3.5) for k in range(4)]
        poly(s, (200, 205, 212), pts)
        poly(s, (140, 145, 150), pts, width=0.8)
    items["latas_aluminio"] = s

    s = new(32, 32)  # tambor enferrujado (óxido de ferro)
    circle(s, (150, 82, 44), (16, 16), 12)
    for _ in range(8):
        circle(s, (110, 58, 30), (rng.uniform(8, 24), rng.uniform(8, 24)), rng.uniform(1.5, 3))
    circle(s, (90, 50, 30), (16, 16), 12, width=1.5)
    circle(s, (90, 50, 30), (16, 16), 7, width=1)
    items["tambor_ferrugem"] = s

    s = new(32, 32)  # kit de sinalização (sinalizadores vermelhos)
    for x, rot in ((9, -0.3), (16, 0.0), (23, 0.3)):
        line(s, (210, 40, 40), (x - math.sin(rot) * 9, 6), (x + math.sin(rot) * 9, 26), 4)
        circle(s, (250, 220, 120), (x - math.sin(rot) * 9, 6), 2)
    items["kit_sinalizacao"] = s

    for name, surface in items.items():
        save(f"pickup_{name}", surface, 32, 32)


def class_icons():
    icons = {}
    s = new(24, 24)  # ácido: erlenmeyer âmbar
    poly(s, (255, 176, 40, 220), [(9, 12), (15, 12), (20, 21), (4, 21)])
    poly(s, (230, 240, 245), [(9, 3), (15, 3), (15, 10), (21, 21), (3, 21), (9, 10)], width=1.3)
    icons["acido"] = s
    s = new(24, 24)  # base: pote com pó ciano
    rect(s, (60, 220, 230), 5, 10, 14, 11, radius=2)
    rect(s, (230, 240, 245), 5, 6, 14, 15, width=1.3, radius=2)
    rect(s, (120, 130, 140), 4, 3, 16, 4, radius=1)
    icons["base"] = s
    s = new(24, 24)  # oxidante: frasco âmbar escuro
    rect(s, (150, 90, 30), 7, 8, 10, 14, radius=2)
    rect(s, (255, 176, 40), 7, 12, 10, 5)
    rect(s, (230, 230, 230), 9, 3, 6, 5)
    icons["oxidante"] = s
    s = new(24, 24)  # orgânico: conta-gotas verde
    rect(s, (60, 220, 160), 7, 9, 10, 13, radius=3)
    rect(s, (40, 40, 40), 10, 3, 4, 7, radius=1)
    icons["organico"] = s
    s = new(24, 24)  # material: sucata
    poly(s, (165, 160, 150), [(3, 8), (16, 4), (21, 15), (7, 20)])
    circle(s, (110, 105, 98), (12, 12), 2)
    icons["material"] = s
    s = new(24, 24)  # utensílio: maçarico
    rect(s, (200, 200, 205), 4, 10, 12, 6, radius=2)
    poly(s, (110, 170, 255), [(16, 13), (23, 10), (21, 13), (23, 16)])
    icons["utensilio"] = s
    s = new(24, 24)  # neutro: gota d'água
    poly(s, (110, 170, 255), [(12, 2), (19, 13), (5, 13)])
    circle(s, (110, 170, 255), (12, 15), 7)
    circle(s, (210, 230, 255), (9.5, 14), 2)
    icons["neutro"] = s
    for name, surface in icons.items():
        save(f"icon_{name}", surface, 24, 24)


# ----------------------------------------------------------------------
# Ícones de item do inventário (48 x 48, desenhados numa grade de 32)
# Cada reagente tem a cara do objeto real de onde veio, com contorno escuro
# para ler bem em qualquer fundo: bater o olho e saber o que é.
# ----------------------------------------------------------------------
ITEM_OUTLINE = (16, 14, 18, 255)
item_rng = random.Random(42)  # gerador próprio: não altera os sprites acima


def outlined(s, thickness=1.1):
    """Contorno escuro em volta de tudo o que foi desenhado (estilo ícone de jogo)."""
    mask = pygame.mask.from_surface(s, 40)
    silhouette = mask.to_surface(setcolor=ITEM_OUTLINE, unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    r = round(thickness * K)
    for i in range(16):
        a = math.tau * i / 16
        out.blit(silhouette, (round(math.cos(a) * r), round(math.sin(a) * r)))
    out.blit(s, (0, 0))
    return out


def rotated(s, degrees):
    """Gira o desenho em volta do centro mantendo o tamanho do ícone."""
    turned = pygame.transform.rotate(s, degrees)
    out = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    out.blit(turned, turned.get_rect(center=out.get_rect().center))
    return out


def rock(s, cx, cy, r, color, sides=6, jitter=0.25):
    pts = [(cx + math.cos(a) * r * item_rng.uniform(1 - jitter, 1 + jitter * 0.4),
            cy + math.sin(a) * r * item_rng.uniform(1 - jitter, 1 + jitter * 0.4))
           for a in [i * math.tau / sides + item_rng.uniform(-0.2, 0.2) for i in range(sides)]]
    poly(s, shade(color, 0.7), [(x + 0.6, y + 1.0) for x, y in pts])    # lado na sombra
    poly(s, color, pts)
    top = [pts[i] for i in range(sides) if pts[i][1] <= cy] + [(cx, cy)]
    if len(top) >= 3:
        poly(s, shade(color, 1.12), top)                                    # face iluminada


def heap(s, cx, base_y, w, h, color):
    """Montinho de pó com brilho no topo."""
    ellipse(s, shade(color, 0.75), cx - w / 2, base_y - h * 0.45, w, h * 0.9)
    poly(s, color, [(cx - w / 2, base_y), (cx - w * 0.12, base_y - h), (cx + w * 0.12, base_y - h), (cx + w / 2, base_y)])
    ellipse(s, color, cx - w / 2, base_y - h * 0.35, w, h * 0.7)
    for _ in range(14):
        x = item_rng.uniform(cx - w * 0.35, cx + w * 0.35)
        y = item_rng.uniform(base_y - h * 0.8, base_y - 1)
        circle(s, shade(color, item_rng.uniform(0.8, 1.25)), (x, y), 0.6)


def glint(s, cx, cy, size, color=(255, 255, 255, 230)):
    """Estrelinha de brilho (metal, vidro)."""
    poly(s, color, [(cx, cy - size), (cx + size * 0.25, cy - size * 0.25), (cx + size, cy),
                    (cx + size * 0.25, cy + size * 0.25), (cx, cy + size), (cx - size * 0.25, cy + size * 0.25),
                    (cx - size, cy), (cx - size * 0.25, cy - size * 0.25)])


def item_icons():
    icons = {}

    # Calcário triturado: pedras brancas de concreto + pó
    s = new(32, 32)
    ellipse(s, (236, 232, 220), 4, 24, 24, 5)
    for cx, cy, r in ((11, 19, 6.5), (21, 19, 6), (16, 11, 5.5), (24, 25, 3.5), (8, 25, 3)):
        rock(s, cx, cy, r, (228, 224, 208))
    for _ in range(10):
        circle(s, (150, 148, 140), (item_rng.uniform(7, 25), item_rng.uniform(9, 26)), 0.5)
    icons["CaCO3"] = outlined(s)

    # Bicarbonato de sódio: caixinha de farmácia + montinho branco
    s = new(32, 32)
    poly(s, (210, 212, 214), [(5, 10), (10, 6), (23, 6), (18, 10)])        # tampa
    poly(s, (196, 198, 202), [(18, 10), (23, 6), (23, 24), (18, 28)])      # lateral
    rect(s, (244, 244, 240), 5, 10, 13, 18)                               # frente
    rect(s, (40, 110, 205), 5, 14, 13, 6)                                 # faixa azul
    poly(s, (30, 86, 165), [(18, 14), (23, 10), (23, 16), (18, 20)])
    rect(s, (255, 255, 255), 8, 15.5, 7, 1.4)
    rect(s, (255, 255, 255), 8, 18, 4, 1.0)
    heap(s, 25, 29, 9, 5, (250, 250, 248))
    icons["NaHCO3"] = outlined(s)

    # Soda cáustica: pote baixo de pastilhas brancas com rótulo de corrosivo
    s = new(32, 32)
    rect(s, (190, 215, 225, 150), 6, 11, 20, 17, radius=3)                 # vidro
    for _ in range(26):
        circle(s, (248, 248, 244), (item_rng.uniform(8.5, 23.5), item_rng.uniform(16, 26)), 1.3)
    rect(s, (200, 50, 40), 5, 7, 22, 5, radius=1.5)                       # tampa vermelha
    rect(s, (150, 30, 25), 5, 10.5, 22, 1.2)
    poly(s, (245, 145, 30), [(16, 14.5), (21, 19.5), (16, 24.5), (11, 19.5)])  # losango de perigo
    poly(s, (30, 30, 30), [(16, 16.5), (19, 19.5), (16, 22.5), (13, 19.5)], width=0.8)
    rect(s, (255, 255, 255, 120), 8, 12.5, 1.5, 13)                       # reflexo
    icons["NaOH"] = outlined(s)

    # Carvão ativado: torrões pretos e porosos
    s = new(32, 32)
    for cx, cy, r in ((11, 20, 7), (21, 21, 6.5), (16, 12, 5.5)):
        rock(s, cx, cy, r, (52, 50, 54), sides=7)
    for _ in range(22):
        circle(s, (24, 22, 26), (item_rng.uniform(6, 26), item_rng.uniform(8, 27)), item_rng.uniform(0.5, 0.9))
    glint(s, 14, 9.5, 1.6, (180, 180, 190, 200))
    glint(s, 23, 17, 1.2, (180, 180, 190, 170))
    icons["carvao_ativado"] = outlined(s)

    # Ácido clorídrico (muriático): galão plástico com alça e líquido amarelado
    s = new(32, 32)
    rect(s, (226, 232, 236), 6, 9, 20, 20, radius=4)                      # galão branco
    rect(s, (226, 232, 236), 18, 4, 7, 7, width=2.2, radius=2)            # alça
    rect(s, (200, 50, 40), 8, 4, 6, 5, radius=1)                          # tampa
    rect(s, (238, 214, 90, 230), 7.5, 17, 17, 10.5, radius=3)             # nível do ácido
    rect(s, (255, 240, 150), 7.5, 17, 17, 1.4)
    poly(s, (255, 176, 40), [(16, 11), (20.5, 15.5), (16, 20), (11.5, 15.5)])  # perigo
    line(s, (30, 30, 30), (16, 13), (16, 16.5), 1)
    circle(s, (30, 30, 30), (16, 18), 0.6)
    icons["HCl"] = outlined(s)

    # Ácido sulfúrico de bateria: béquer de laboratório com raio (eletrólito)
    s = new(32, 32)
    poly(s, (200, 225, 235, 120), [(7, 6), (25, 6), (24, 28), (8, 28)])  # vidro
    poly(s, (210, 225, 120, 210), [(7.6, 14), (24.4, 14), (24, 28), (8, 28)])  # líquido
    line(s, (240, 250, 190), (7.6, 14), (24.4, 14), 1.1)
    poly(s, (235, 245, 250), [(5, 5), (8, 6), (7, 8)])                    # bico
    for y in (10, 14, 18, 22):
        line(s, (240, 248, 252), (20, y), (23.5, y), 0.7)                 # graduação
    rect(s, (34, 34, 38), 10, 17, 9, 8, radius=1)                         # rótulo de bateria
    poly(s, (255, 214, 40), [(15.5, 18), (12, 21.6), (14.5, 21.6), (13.3, 24.4), (17, 20.4), (14.5, 20.4)])
    line(s, (255, 255, 255, 150), (9, 8), (10, 26), 1)                    # reflexo
    icons["H2SO4"] = outlined(s)

    # Etanol (álcool 70%): frasco alto transparente, tampa azul, rótulo com chama
    s = new(32, 32)
    rect(s, (40, 110, 210), 13, 2, 6, 5, radius=1.5)                      # tampa
    rect(s, (215, 232, 240, 170), 10, 7, 12, 23, radius=3)                # frasco
    rect(s, (196, 226, 245, 200), 10.6, 12, 10.8, 17.4, radius=2.5)       # álcool
    rect(s, (250, 250, 250), 10, 15, 12, 9)                               # rótulo
    rect(s, (40, 110, 210), 10, 15, 12, 2.4)
    poly(s, (60, 150, 255), [(16, 17.8), (18.4, 21.2), (16, 23.4), (13.6, 21.2)])  # chama
    poly(s, (160, 210, 255), [(16, 19.8), (17.2, 21.6), (16, 22.6), (14.8, 21.6)])
    line(s, (255, 255, 255, 170), (12, 8.5), (12, 14), 1)
    icons["C2H5OH"] = outlined(s)

    # Água oxigenada: frasco marrom com bico branco (o de farmácia)
    s = new(32, 32)
    poly(s, (245, 245, 240), [(14, 6), (18, 6), (16.6, 1.5), (15.4, 1.5)])  # bico
    rect(s, (240, 240, 236), 12.5, 6, 7, 4, radius=1)
    rect(s, (118, 62, 26), 9, 10, 14, 19, radius=4)                       # frasco âmbar
    rect(s, (150, 84, 38), 9, 10, 4.5, 19, radius=3)
    rect(s, (250, 250, 250), 10.5, 16, 11, 7, radius=1)
    rect(s, (60, 170, 220), 10.5, 16, 11, 2)
    for bx, by in ((13.5, 20.5), (16.5, 21), (18.5, 19.6)):              # bolhinhas de O2
        circle(s, (60, 170, 220), (bx, by), 0.9, width=0.4)
    icons["H2O2"] = outlined(s)

    # Extrato vegetal: folhas de babosa e uma gota de gel
    s = new(32, 32)
    base = (13, 29)
    for tilt, length, color in ((-38, 21, (60, 135, 70)), (8, 24, (70, 150, 80)), (44, 19, (84, 165, 90))):
        a = math.radians(tilt)

        def at(across, along):  # coordenadas da folha (eixo "along" sobe da base)
            return (base[0] + across * math.cos(a) + along * math.sin(a),
                    base[1] + across * math.sin(a) - along * math.cos(a))
        poly(s, color, [at(0, 0), at(-2.8, length * 0.4), at(-0.4, length), at(0.6, length), at(2.8, length * 0.4)])
        poly(s, shade(color, 1.25), [at(0, 1), at(-0.8, length * 0.4), at(0, length * 0.85), at(0.8, length * 0.4)])
        for k in range(1, 4):                                            # espinhos na borda
            along = length * k / 4.5
            width = 2.8 * (1 - abs(along / length - 0.4))
            line(s, (220, 240, 200), at(-width, along), at(-width - 1, along + 0.8), 0.6)
    poly(s, (150, 230, 160, 235), [(24, 18), (27.5, 24), (20.5, 24)])     # gota de gel
    circle(s, (150, 230, 160, 235), (24, 25), 3.5)
    circle(s, (230, 255, 230), (23, 24.4), 1)
    icons["extrato_vegetal"] = outlined(s)

    # Sucata de ferro oxidada: chapa dobrada com manchas de ferrugem e furos
    s = new(32, 32)
    poly(s, (132, 134, 140), [(3, 13), (17, 7), (29, 12), (27, 24), (13, 28), (5, 22)])
    poly(s, (104, 106, 112), [(17, 7), (29, 12), (27, 24), (16, 19)])     # dobra
    for _ in range(9):
        circle(s, item_rng.choice([(160, 82, 40), (130, 62, 30), (178, 100, 52)]),
               (item_rng.uniform(7, 25), item_rng.uniform(11, 24)), item_rng.uniform(1.2, 2.8))
    for hx, hy in ((8, 15), (11, 24), (24, 21)):
        circle(s, (30, 30, 34), (hx, hy), 1.1)
    icons["sucata"] = outlined(s)

    # Pó de alumínio: montinho prateado e brilhante
    s = new(32, 32)
    heap(s, 16, 28, 24, 14, (196, 202, 212))
    for gx, gy, size in ((11, 18, 2.6), (20, 22, 1.8), (17, 15, 1.4), (24, 10, 2.4)):
        glint(s, gx, gy, size)
    icons["Al"] = outlined(s)

    # Óxido de ferro III: pó vermelho-ferrugem num almofariz com pistilo
    s = new(32, 32)
    line(s, (150, 150, 156), (17, 18), (26, 5), 3.4)                      # pistilo
    circle(s, (170, 170, 176), (26, 5), 2.2)
    ellipse(s, (166, 72, 40), 6, 13, 20, 7)                               # pó
    for _ in range(12):
        circle(s, item_rng.choice([(186, 84, 46), (140, 56, 30)]), (item_rng.uniform(9, 23), item_rng.uniform(14, 18)), 0.8)
    poly(s, (176, 176, 182), [(4, 16.5), (28, 16.5), (25, 24), (20, 28), (12, 28), (7, 24)])  # almofariz
    line(s, (206, 206, 212), (5, 17.2), (27, 17.2), 1.2)
    rect(s, (150, 150, 156), 11, 27.5, 10, 2.2, radius=1)
    icons["Fe2O3"] = outlined(s)

    # Sinalizador de estrada: bastão vermelho soltando faíscas
    s = new(32, 32)
    stick = new(32, 32)
    rect(stick, (205, 38, 38), 13, 9, 6, 21, radius=1.5)
    rect(stick, (235, 80, 70), 13, 9, 2, 21, radius=1)
    rect(stick, (245, 245, 245), 13, 14, 6, 2.2)
    rect(stick, (40, 40, 40), 13, 6, 6, 3.4, radius=1)                     # ponta acesa
    s.blit(rotated(stick, -35), (0, 0))
    s = outlined(s)
    circle(s, (255, 180, 60, 150), (9.5, 6.5), 4.2)                       # brilho (sem contorno)
    circle(s, (255, 240, 180), (9.5, 6.5), 2)
    for sx, sy in ((4, 3), (14, 2.5), (5, 11), (15, 7.5), (3, 7)):
        circle(s, (255, 214, 90), (sx, sy), 0.7)
    icons["sinalizador"] = s

    # Carga de termita: lata com faixa de perigo e pavio aceso
    s = new(32, 32)
    rect(s, (84, 88, 94), 8, 11, 16, 18, radius=2)
    ellipse(s, (118, 122, 128), 8, 8.5, 16, 5)
    rect(s, (102, 106, 112), 8, 11, 4, 18, radius=1.5)
    for i in range(4):                                                   # faixa zebrada
        x = 8 + i * 4
        poly(s, (245, 196, 30), [(x, 17), (x + 2, 17), (x + 4, 22), (x + 2, 22)])
    line(s, (30, 30, 30), (8, 17), (24, 17), 0.6)
    line(s, (30, 30, 30), (8, 22), (24, 22), 0.6)
    line(s, (70, 50, 30), (16, 10), (19, 4.5), 1)                         # pavio
    s = outlined(s)
    circle(s, (255, 150, 40, 160), (19.5, 4), 3)
    circle(s, (255, 245, 200), (19.5, 4), 1.2)
    icons["termita"] = s

    # Água: gota azul brilhante
    s = new(32, 32)
    poly(s, (60, 140, 235), [(16, 2), (24.5, 16), (7.5, 16)])
    circle(s, (60, 140, 235), (16, 19.5), 9)
    circle(s, (90, 170, 250), (15, 18.5), 7)
    ellipse(s, (220, 238, 255), 10.5, 15.5, 3.2, 6)
    circle(s, (220, 238, 255), (12.5, 24), 1)
    icons["H2O"] = outlined(s)

    # Maçarico portátil: cilindro de gás, bocal de latão e chama azul
    s = new(32, 32)
    rect(s, (200, 50, 40), 4, 13, 10, 16, radius=3)                       # cilindro
    rect(s, (230, 90, 70), 5.5, 14, 2.5, 14, radius=1)
    rect(s, (240, 240, 240), 4, 19, 10, 3)
    rect(s, (196, 160, 60), 6, 9, 6, 5, radius=1)                         # válvula
    rect(s, (196, 160, 60), 11, 10, 10, 3, radius=1)                      # bocal
    rect(s, (60, 60, 64), 7, 7, 4, 2.5)                                   # registro
    s = outlined(s)
    poly(s, (70, 140, 255, 220), [(21, 9.5), (30, 11.5), (21, 13.5)])     # chama
    poly(s, (190, 225, 255), [(21, 10.6), (26, 11.5), (21, 12.4)])
    icons["macarico"] = s

    for name, surface in icons.items():
        save(f"item_{name}", surface, 48, 48)


def minigame_icons():
    """Itens e fonte dos minigames (desenhados por último: não mudam os sprites anteriores)."""
    icons = {}

    # Vinagre: garrafa de vidro com líquido âmbar claro e rótulo vermelho
    s = new(32, 32)
    rect(s, (200, 225, 235, 140), 10, 11, 12, 18, radius=3)               # corpo de vidro
    rect(s, (200, 225, 235, 140), 13, 5, 6, 7)                            # gargalo
    rect(s, (236, 206, 140, 230), 10.6, 15, 10.8, 13.4, radius=2.5)       # vinagre
    rect(s, (196, 50, 40), 12, 2.5, 8, 3.5, radius=1)                     # tampa
    rect(s, (196, 50, 40), 10.6, 18, 10.8, 6)                             # rótulo
    rect(s, (250, 240, 220), 12, 19.5, 8, 1.2)
    rect(s, (250, 240, 220), 12, 21.5, 5, 1.0)
    rect(s, (255, 255, 255, 130), 11.5, 12, 1.4, 15)
    icons["vinagre"] = outlined(s)

    # Garrafa de CO2: PET transparente, tampa azul, papelote de bicarbonato e bolhas
    s = new(32, 32)
    rect(s, (190, 225, 240, 150), 9, 10, 14, 19, radius=5)
    rect(s, (190, 225, 240, 150), 13, 5, 6, 6)
    rect(s, (40, 110, 205), 12.5, 2.5, 7, 3.5, radius=1)
    rect(s, (236, 214, 160, 220), 9.6, 19, 12.8, 9.4, radius=4)           # vinagre
    poly(s, (250, 250, 246), [(13, 12), (19, 12.5), (18, 19), (14, 18.5)])  # papelote
    line(s, (200, 200, 196), (13.5, 15), (18.5, 15.5), 0.6)
    for bx, by, r in ((12, 23, 1.1), (16, 21, 0.9), (20, 24.5, 1.2), (18, 26.5, 0.7)):
        circle(s, (255, 255, 255, 220), (bx, by), r, width=0.4)
    rect(s, (255, 255, 255, 120), 10.5, 11, 1.4, 16)
    icons["garrafa_co2"] = outlined(s)

    for name, surface in icons.items():
        save(f"item_{name}", surface, 48, 48)

    # Armário de cozinha (fonte do vinagre), visto de cima
    s = new(32, 32)
    rect(s, (150, 106, 66), 4, 7, 24, 19, radius=2)
    rect(s, (120, 82, 50), 4, 7, 24, 19, width=1.2, radius=2)
    line(s, (100, 70, 42), (16, 8), (16, 25), 1.2)
    circle(s, (230, 220, 200), (14, 16.5), 1.1)
    circle(s, (230, 220, 200), (18, 16.5), 1.1)
    rect(s, (236, 206, 140), 21, 3, 4, 6, radius=1)                       # garrafa em cima
    rect(s, (196, 50, 40), 21.5, 1.8, 3, 1.8)
    save("pickup_armario_cozinha", s, 32, 32)


def flame_test_icons():
    """Sais do teste de chama e a bomba de fumaça (por último: não mexem nos anteriores)."""
    icons = {}

    # Nitrato de estrôncio: pote de cristais brancos, tampa vermelha e chaminha carmim
    s = new(32, 32)
    rect(s, (200, 225, 235, 140), 7, 11, 18, 17, radius=3)
    for x, y in ((10, 22), (14, 24), (18, 22), (22, 24), (12, 19), (16, 20), (20, 19), (11, 26), (19, 26)):
        poly(s, (248, 248, 246), [(x, y - 2), (x + 1.6, y), (x, y + 2), (x - 1.6, y)])
    rect(s, (200, 30, 60), 6, 7, 20, 5, radius=1.5)
    poly(s, (235, 28, 64), [(16, 13), (19, 18), (16, 21), (13, 18)])
    poly(s, (255, 150, 160), [(16, 15.5), (17.4, 18), (16, 19.5), (14.6, 18)])
    rect(s, (255, 255, 255, 120), 8.5, 12, 1.4, 14)
    icons["nitrato_estroncio"] = outlined(s)

    # Sulfato de cobre: cristais azuis em losango
    s = new(32, 32)
    for cx, cy, r in ((11, 20, 6), (20, 21, 6.5), (16, 12, 5), (24, 13, 3.5), (8, 12, 3)):
        poly(s, (30, 110, 220), [(cx, cy - r), (cx + r * 0.8, cy), (cx, cy + r), (cx - r * 0.8, cy)])
        poly(s, (90, 170, 255), [(cx, cy - r), (cx + r * 0.8, cy), (cx, cy)])
        glint(s, cx - r * 0.2, cy - r * 0.45, r * 0.25, (220, 240, 255, 220))
    icons["sulfato_cobre"] = outlined(s)

    # Salitre: saco de papel pardo com cristais brancos derramando
    s = new(32, 32)
    poly(s, (176, 136, 86), [(6, 9), (22, 7), (25, 27), (8, 28)])
    poly(s, (150, 112, 68), [(6, 9), (22, 7), (21, 11), (7, 12)])
    line(s, (120, 90, 54), (9, 16), (22, 15), 0.8)
    heap(s, 24, 29, 10, 6, (250, 250, 248))
    for x, y in ((22, 25), (26, 26), (24, 23)):
        poly(s, (255, 255, 255), [(x, y - 1.5), (x + 1.2, y), (x, y + 1.5), (x - 1.2, y)])
    poly(s, (196, 120, 255), [(13, 18), (15.5, 21.5), (13, 25), (10.5, 21.5)])
    icons["salitre"] = outlined(s)

    # Bomba de fumaça: tubo de papelão com pavio e nuvenzinha branca
    s = new(32, 32)
    rect(s, (130, 130, 124), 9, 13, 14, 16, radius=3)
    rect(s, (160, 160, 152), 9, 13, 4, 16, radius=2)
    rect(s, (60, 60, 60), 9, 18, 14, 2.5)
    line(s, (70, 50, 30), (16, 13), (18, 8), 1)
    s = outlined(s)
    for cx, cy, r in ((20, 6, 3.5), (24, 4.5, 3), (16.5, 4, 2.6), (22, 2.5, 2.2)):
        circle(s, (236, 236, 240, 230), (cx, cy), r)
    circle(s, (255, 190, 80), (18, 8), 1.2)
    icons["bomba_fumaca"] = s

    for name, surface in icons.items():
        save(f"item_{name}", surface, 48, 48)


if __name__ == "__main__":
    pygame.init()
    print(f"Gerando sprites em {OUT_DIR}")
    player()
    zombie()
    for material in FLOOR_BASE:
        for variant in range(3):
            floor(material, variant)
    for variant in range(3):
        wall(variant)
    car()
    log()
    props()
    tree()
    traps()
    pickups()
    class_icons()
    item_icons()
    minigame_icons()
    flame_test_icons()
