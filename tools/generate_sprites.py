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
    tree()
    traps()
    pickups()
    class_icons()
