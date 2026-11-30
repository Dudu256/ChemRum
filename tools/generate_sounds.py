"""Gera os efeitos sonoros do jogo por síntese (Python puro, sem bibliotecas extras).

Uso:  python tools/generate_sounds.py

Cria arquivos .wav (16 bits, mono, 22 050 Hz) em assets/audio/. São sons
"placeholder" originais e livres de licença; qualquer um pode ser trocado
por uma gravação real com o mesmo nome de arquivo, sem mexer no código.
"""
import math
import random
import struct
import wave
from pathlib import Path

RATE = 22050
OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "audio"
rng = random.Random(2026)


# ----------------------------------------------------------------------
# Blocos básicos de síntese
# ----------------------------------------------------------------------
def n_samples(seconds):
    return int(seconds * RATE)


def noise(seconds):
    return [rng.uniform(-1, 1) for _ in range(n_samples(seconds))]


def tone(freq, seconds, shape="sine", vibrato=0.0, vib_rate=5.0, sweep_to=None):
    out, phase = [], 0.0
    total = n_samples(seconds)
    for i in range(total):
        t = i / RATE
        f = freq if sweep_to is None else freq + (sweep_to - freq) * i / total
        f *= 1 + vibrato * math.sin(2 * math.pi * vib_rate * t)
        phase += 2 * math.pi * f / RATE
        if shape == "sine":
            out.append(math.sin(phase))
        elif shape == "saw":
            out.append(2 * ((phase / (2 * math.pi)) % 1.0) - 1)
        else:  # square
            out.append(1.0 if math.sin(phase) >= 0 else -1.0)
    return out


def lowpass(signal, alpha):
    out, y = [], 0.0
    for x in signal:
        y += alpha * (x - y)
        out.append(y)
    return out


def highpass(signal, alpha):
    low = lowpass(signal, alpha)
    return [x - l for x, l in zip(signal, low)]


def envelope(signal, attack=0.005, decay=10.0, release=None):
    """Ataque linear e queda exponencial (decay em 1/s)."""
    out = []
    for i, x in enumerate(signal):
        t = i / RATE
        gain = min(1.0, t / attack) if attack > 0 else 1.0
        gain *= math.exp(-decay * t)
        out.append(x * gain)
    if release:
        r = n_samples(release)
        for i in range(max(0, len(out) - r), len(out)):
            out[i] *= (len(out) - i) / r
    return out


def mix(*signals, gains=None):
    length = max(len(s) for s in signals)
    gains = gains or [1.0] * len(signals)
    out = [0.0] * length
    for s, g in zip(signals, gains):
        for i, x in enumerate(s):
            out[i] += x * g
    return out


def concat(*signals):
    out = []
    for s in signals:
        out += s
    return out


def silence(seconds):
    return [0.0] * n_samples(seconds)


def normalize(signal, peak=0.85):
    top = max(1e-9, max(abs(x) for x in signal))
    return [x * peak / top for x in signal]


def save(name, signal, peak=0.85):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = normalize(signal, peak)
    with wave.open(str(OUT_DIR / f"{name}.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32767)) for x in data))
    print(f"  {name}.wav  ({len(data) / RATE:.2f} s)")


def metallic(freqs, seconds, decay):
    return envelope(mix(*[tone(f, seconds) for f in freqs], gains=[1 / (k + 1) for k in range(len(freqs))]), 0.001, decay)


# ----------------------------------------------------------------------
# Sons do jogo
# ----------------------------------------------------------------------
def build_all():
    # Passos: o timbre muda com o piso (grama abafada ... chapa metálica).
    save("step_grass", envelope(highpass(lowpass(noise(0.14), 0.25), 0.02), 0.01, 28), 0.45)
    save("step_dirt", mix(envelope(tone(85, 0.12, sweep_to=55), 0.002, 30),
                          envelope(lowpass(noise(0.12), 0.08), 0.002, 35), gains=[1.0, 0.6]), 0.6)
    save("step_concrete", mix(envelope(highpass(noise(0.08), 0.3), 0.001, 70),
                              envelope(tone(170, 0.08), 0.001, 55), gains=[0.8, 0.5]), 0.7)
    save("step_metal", mix(metallic([520, 1230, 1870, 2610], 0.45, 9),
                           envelope(highpass(noise(0.05), 0.4), 0.001, 90), gains=[1.0, 0.5]), 0.85)

    # Química
    crackle = [0.0] * n_samples(1.4)
    for _ in range(140):  # estalos de bolhas de CO2
        start = rng.randrange(len(crackle) - 200)
        amp = rng.uniform(0.3, 1.0)
        for k in range(rng.randint(20, 80)):
            crackle[start + k] += amp * rng.uniform(-1, 1) * math.exp(-k / 15)
    hiss = highpass(noise(1.4), 0.5)
    fizz = mix(hiss, crackle, gains=[0.35, 0.8])
    fizz = [x * math.sin(math.pi * i / len(fizz)) for i, x in enumerate(fizz)]  # sobe e desce
    save("fizz", fizz, 0.7)
    save("steam", envelope(highpass(noise(1.0), 0.6), 0.02, 3.0), 0.65)
    save("mix_ok", concat(envelope(tone(784, 0.16), 0.003, 12), envelope(tone(1175, 0.3), 0.003, 9)), 0.55)
    save("mix_bad", envelope(lowpass(tone(110, 0.35, "square"), 0.3), 0.005, 6), 0.5)

    # Fechadura térmica
    save("lock_clec", mix(envelope(tone(3200, 0.06), 0.0005, 80), envelope(highpass(noise(0.03), 0.5), 0.0005, 150)), 0.7)
    scrape = highpass(noise(0.3), 0.35)
    save("lock_slip", [x * (0.5 + 0.5 * math.sin(2 * math.pi * 38 * i / RATE)) * math.exp(-4 * i / RATE)
                       for i, x in enumerate(scrape)], 0.6)
    save("lock_jam", mix(envelope(tone(140, 0.3, sweep_to=90), 0.002, 12), envelope(lowpass(noise(0.3), 0.1), 0.002, 14)), 0.8)
    save("lock_open", concat(envelope(highpass(noise(0.03), 0.5), 0.0005, 120), silence(0.06),
                             metallic([900, 2100, 3300], 0.3, 14)), 0.75)
    roar = lowpass(noise(1.0), 0.18)
    save("torch_loop", [x * (0.85 + 0.15 * math.sin(2 * math.pi * 7 * i / RATE)) for i, x in enumerate(roar)], 0.5)

    # Perigos
    save("trap_snap", mix(metallic([740, 1650, 2900, 4100], 0.4, 12), envelope(highpass(noise(0.06), 0.4), 0.0005, 70),
                          gains=[1.0, 0.9]), 0.9)
    save("hurt", mix(envelope(tone(160, 0.22, sweep_to=60), 0.002, 12), envelope(lowpass(noise(0.2), 0.15), 0.002, 18)), 0.8)
    growl = mix(tone(92, 0.9, "saw", vibrato=0.06, vib_rate=7), lowpass(noise(0.9), 0.1), gains=[0.7, 0.5])
    save("zombie_alert", envelope(lowpass(growl, 0.12), 0.08, 1.8, release=0.15), 0.8)
    groan = mix(tone(68, 1.1, "saw", vibrato=0.03, vib_rate=3), lowpass(noise(1.1), 0.05), gains=[0.6, 0.4])
    save("zombie_groan", envelope(lowpass(groan, 0.08), 0.2, 1.2, release=0.25), 0.6)

    # Interface
    save("pickup", envelope(tone(660, 0.16, sweep_to=990), 0.003, 14), 0.5)
    save("ui_click", envelope(highpass(noise(0.04), 0.5), 0.0005, 120), 0.4)

    # (O fundo musical não é mais um ruído de ambiente: é a trilha de tools/generate_music.py.)

    # Termita: rugido crepitante de metal fundindo (alto: atrai zumbis de longe).
    roar = lowpass(noise(2.6), 0.12)
    sizzle = highpass(noise(2.6), 0.45)
    crack = [0.0] * n_samples(2.6)
    for _ in range(220):
        start = rng.randrange(len(crack) - 120)
        amp = rng.uniform(0.4, 1.0)
        for k in range(rng.randint(10, 60)):
            crack[start + k] += amp * rng.uniform(-1, 1) * math.exp(-k / 10)
    burn = mix(roar, sizzle, crack, gains=[0.9, 0.35, 0.7])
    save("thermite", [x * min(1.0, i / (0.08 * RATE)) * math.exp(-0.6 * i / RATE) for i, x in enumerate(burn)], 0.9)

    # Minigames: garrafa de CO2 estourando (estalo seco + chiado do gás) e faísca do fusível.
    pop = mix(envelope(lowpass(noise(0.5), 0.35), 0.0005, 18), envelope(tone(120, 0.3, sweep_to=50), 0.001, 14),
              envelope(highpass(noise(0.6), 0.5), 0.01, 4), gains=[1.0, 0.8, 0.35])
    save("bottle_pop", pop, 0.9)
    zap = [0.0] * n_samples(0.45)
    for _ in range(60):
        start = rng.randrange(len(zap) - 300)
        for k in range(rng.randint(30, 200)):
            zap[start + k] += rng.uniform(-1, 1) * math.exp(-k / 40)
    buzz = tone(120, 0.45, "square")
    save("spark_zap", envelope(mix(zap, buzz, gains=[0.9, 0.25]), 0.001, 5), 0.8)


if __name__ == "__main__":
    print(f"Gerando sons em {OUT_DIR}")
    build_all()
