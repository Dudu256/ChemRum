"""Gera a trilha sonora do jogo: "Cinzas", uma peça original para ronroco e violoncelo.

Uso:  python tools/generate_music.py        (precisa de numpy: pip install numpy)

O numpy só é necessário para GERAR a música; o jogo em si continua usando apenas
o pygame-ce. O resultado é assets/music/theme.wav (estéreo, 22 050 Hz), um loop
de ~2 minutos que emenda sem corte: a cauda do reverb do final é somada ao início.

Instrumentação (tudo sintetizado, nenhuma amostra externa):
  * ronroco/violão de nylon: síntese aditiva de corda pinçada, com harmônicos que
    decaem mais rápido quanto mais agudos, leve inarmonicidade e ataque de dedo;
    cada nota é um PAR de cordas levemente desafinado (como as ordens duplas do
    ronroco/charango), e as cordas graves ganham uma corda oitavada;
  * deslizes (slides) na melodia: a nota nasce um tom abaixo e escorrega;
  * violoncelo grave com arco: dente-de-serra filtrado, vibrato lento;
  * reverb de convolução estéreo (resposta ao impulso sintética de ~3 s).

Forma (63 BPM, 4/4, Mi menor modal): Intro (4) · A (8) · B (8) · A' (8) · Coda (4).
"""
import wave
from pathlib import Path

import numpy as np

SR = 22050
BPM = 63
BEAT = 60 / BPM
BAR = 4 * BEAT
TAIL = 8.0   # s renderizados além do loop (cauda das notas + reverb), depois dobrados no início
OUT_FILE = Path(__file__).resolve().parent.parent / "assets" / "music" / "theme.wav"

rng = np.random.default_rng(1984)   # semente fixa: a mesma música a cada geração

PITCH_CLASS = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6,
               "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def midi(name: str) -> int:
    """'F#3' -> 54."""
    return 12 * (int(name[-1]) + 1) + PITCH_CLASS[name[:-1]]


def hz(note) -> float:
    m = midi(note) if isinstance(note, str) else note
    return 440.0 * 2 ** ((m - 69) / 12)


# ----------------------------------------------------------------------
# Instrumentos
# ----------------------------------------------------------------------
def pluck(freq, dur, slide_from=None, bright=1.0):
    """Corda de nylon pinçada (síntese aditiva)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    if slide_from:
        f = freq + (slide_from - freq) * np.exp(-np.maximum(t - 0.02, 0) / 0.04)
    else:
        f = np.full(n, freq)
    phase = 2 * np.pi * np.cumsum(f) / SR
    base_decay = 0.5 + freq / 650          # cordas agudas morrem mais rápido
    pluck_pos = 0.17                        # perto do cavalete: timbre mais "anasalado"
    out = np.zeros(n)
    for k in range(1, int(min(16, 0.42 * SR / freq)) + 1):
        stretch = k * np.sqrt(1 + 0.00012 * k * k)      # inarmonicidade da corda
        amp = abs(np.sin(np.pi * k * pluck_pos)) / k ** 0.95
        decay = base_decay * (1 + 0.32 * (k - 1) ** 1.25) / bright
        out += amp * np.exp(-decay * t) * np.sin(stretch * phase)
    out *= 1 - np.exp(-t / 0.0025)          # ataque do dedo (sem estalo)
    # Ruído da unha/dedo na corda, bem curto e abafado.
    m = int(0.025 * SR)
    finger = np.convolve(rng.standard_normal(m), np.ones(6) / 6, "same") * np.exp(-t[:m] / 0.005)
    out[:m] += 0.05 * finger
    fade = min(n, int(0.08 * SR))
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def bowed(freq, dur):
    """Violoncelo grave com arco: entra devagar, respira e some devagar."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    vibrato = 1 + 0.0035 * np.sin(2 * np.pi * 4.6 * t) * np.clip((t - 0.6) / 1.5, 0, 1)
    phase = 2 * np.pi * np.cumsum(freq * vibrato) / SR
    out = np.zeros(n)
    for k in range(1, 12):
        if k * freq > 2400:
            break
        out += np.sin(k * phase) / k ** 1.35
    attack = np.clip(t / 1.6, 0, 1) ** 1.6
    release = np.clip((dur - t) / 2.0, 0, 1) ** 1.4
    breath = 1 + 0.1 * np.sin(2 * np.pi * 0.21 * t)
    bow_noise = np.convolve(rng.standard_normal(n), np.ones(24) / 24, "same") * 0.05
    return (out + bow_noise) * attack * release * breath


# ----------------------------------------------------------------------
# Mesa de mixagem
# ----------------------------------------------------------------------
def place(buf, start, mono, pan, gain):
    """Soma um som mono no buffer estéreo (pan de -1 a 1, potência constante)."""
    i = max(0, int(start * SR))
    seg = mono[: buf.shape[1] - i] * gain
    angle = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    buf[0, i:i + len(seg)] += seg * np.cos(angle)
    buf[1, i:i + len(seg)] += seg * np.sin(angle)


def course(buf, start, note, vel, dur, pan, slide=None, bright=1.0):
    """Uma ordem dupla do ronroco: duas cordas quase iguais, tocadas a 4 ms uma da outra."""
    f = hz(note)
    sf = hz(slide) if slide else None
    for detune, dt, dp, g in ((1.0012, 0.0, -0.12, 1.0), (0.9988, 0.004, 0.12, 0.85)):
        place(buf, start + dt, pluck(f * detune, dur, sf * detune if sf else None, bright), pan + dp, vel * g)
    if midi(note) < midi("A3"):          # cordas graves têm uma corda oitavada
        place(buf, start + 0.002, pluck(2 * f, dur * 0.7, 2 * sf if sf else None, bright), pan, vel * 0.28)


def humanize(seconds):
    return seconds + rng.normal(0, 0.008)


# ----------------------------------------------------------------------
# Partitura
# ----------------------------------------------------------------------
CHORDS = {                 # [baixo, vozes do grave para o agudo]
    "Em9":   ["E2", "B2", "F#3", "G3", "B3"],
    "Em":    ["E2", "B2", "E3", "G3", "B3"],
    "Cmaj9": ["C3", "G3", "B3", "D4", "E4"],
    "G6":    ["G2", "D3", "G3", "B3", "E4"],
    "D/F#":  ["F#2", "D3", "A3", "D4", "E4"],
    "Am7":   ["A2", "E3", "G3", "C4", "E4"],
    "Bsus4": ["B2", "F#3", "B3", "E4", "F#4"],
    "G/B":   ["B2", "G3", "B3", "D4", "E4"],
}

# Dedilhado: (tempo em batidas, voz do acorde, intensidade)
ROLLING = [(0, 0, 1.0), (0.5, 2, 0.55), (1, 3, 0.65), (1.5, 4, 0.5),
           (2, 1, 0.7), (2.5, 3, 0.55), (3, 4, 0.6), (3.5, 2, 0.45)]
SPARSE = [(0, 0, 0.9), (1, 3, 0.55), (2, 4, 0.5), (3, 2, 0.45)]
LAST = [(0, 0, 0.8), (1.5, 4, 0.4)]

# Melodias: (compasso da seção, batida, nota, deslize a partir de)
MELODY_A = [
    (0, 0, "G4", None), (0, 1.5, "F#4", None), (0, 2.5, "E4", None),
    (1, 1, "G4", None), (1, 2, "B4", "A4"),
    (2, 0, "D5", "C5"), (2, 2.5, "B4", None),
    (3, 0, "A4", None), (3, 2, "F#4", None),
    (4, 0, "E4", None), (4, 1.5, "G4", None), (4, 2.5, "B4", None),
    (5, 0, "C5", "B4"), (5, 2.5, "B4", None),
    (6, 0, "A4", None), (6, 1.5, "G4", None), (6, 2.5, "E4", None),
    (7, 0, "F#4", "E4"),
]
MELODY_B = [
    (0, 0, "E5", "D5"), (0, 2.5, "D5", None),
    (1, 0, "B4", None), (1, 2, "D5", None),
    (2, 0, "C5", None), (2, 1.5, "B4", None), (2, 2.5, "A4", None),
    (3, 0, "B4", None), (3, 2.5, "G4", None),
    (4, 0, "E5", None), (4, 2, "G5", "F#5"),
    (5, 0, "F#5", None), (5, 2, "D5", None),
    (6, 0, "E5", None), (6, 1.5, "C5", None), (6, 2.5, "A4", None),
    (7, 0, "B4", "A4"),
]
MELODY_A2 = [
    (0, 0, "G4", None), (0, 2.5, "E4", None),
    (1, 2, "B4", "A4"),
    (2, 0, "D5", None), (2, 2.5, "B4", None),
    (3, 0, "A4", None),
    (4, 0, "E4", None), (4, 2.5, "B4", None),
    (5, 0, "C5", "B4"),
    (6, 0, "A4", None), (6, 2.5, "G4", None),
    (7, 0, "F#4", None), (7, 2, "E4", None),
]

A_CHORDS = ["Em9", "Cmaj9", "G6", "D/F#", "Em9", "Cmaj9", "Am7", "Bsus4"]
B_CHORDS = ["Cmaj9", "G/B", "Am7", "Em", "Cmaj9", "G/B", "Am7", "Bsus4"]

# (acordes, dedilhado por compasso, intensidade, melodia, notas do violoncelo por compasso)
SECTIONS = [
    (["Em9", "Em9", "Cmaj9", "Cmaj9"], [SPARSE] * 4, 0.7, [], [None] * 4),
    (A_CHORDS, [ROLLING] * 8, 0.8, MELODY_A, [None] * 8),
    (B_CHORDS, [ROLLING] * 8, 0.9, MELODY_B, ["C2", "B1", "A1", "E2", "C2", "B1", "A1", "B1"]),
    (A_CHORDS, [ROLLING] * 8, 0.8, MELODY_A2, ["E2", "C2", "G1", "F#1", None, None, None, None]),
    (["Em9", "Cmaj9", "Em9", "Em9"], [SPARSE, SPARSE, SPARSE, LAST], 0.65, [], [None] * 4),
]


def render():
    bars = sum(len(chords) for chords, *_ in SECTIONS)
    loop_len = int(bars * BAR * SR)
    buf = np.zeros((2, loop_len + int(TAIL * SR)))
    bar0 = 0
    for chords, patterns, intensity, melody, cello in SECTIONS:
        for b, (name, pattern, cello_note) in enumerate(zip(chords, patterns, cello)):
            t0 = (bar0 + b) * BAR
            voicing = CHORDS[name]
            for beat, voice, accent in pattern:
                late = 0.015 if beat % 1 else 0.0          # contratempos levemente atrasados (rubato)
                vel = intensity * accent * rng.uniform(0.88, 1.04)
                dur = 4.5 if voice == 0 else 3.4
                course(buf, humanize(t0 + beat * BEAT + late), voicing[voice], vel * 0.55, dur,
                       pan=-0.35 + 0.15 * voice)
            if cello_note:
                place(buf, t0 - 0.3, bowed(hz(cello_note), BAR + 1.8), 0.0, 0.16)
        for b, beat, note, slide in melody:
            register = (hz("E4") / hz(note)) ** 0.45      # agudo soa mais alto ao ouvido: compensa
            course(buf, humanize((bar0 + b) * BAR + beat * BEAT), note,
                   0.62 * register * rng.uniform(0.92, 1.05), 4.5, pan=0.1, slide=slide, bright=1.15)
        bar0 += len(chords)
    return buf, loop_len


# ----------------------------------------------------------------------
# Pós-produção
# ----------------------------------------------------------------------
def fft_filter(x, gain_of_freq):
    spectrum = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(spectrum * gain_of_freq(freqs), len(x))


def convolve(x, h):
    n = len(x) + len(h) - 1
    size = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(h, size), size)[:n]


def impulse_response(seconds=3.2, rt60=2.6):
    """Sala de pedra vazia: reflexões iniciais + cauda que escurece com o tempo."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = np.zeros((2, n))
    for ch in range(2):
        bright = rng.standard_normal(n) * np.exp(-6.9 * t / (rt60 * 0.35))
        dark = fft_filter(rng.standard_normal(n), lambda f: 1 / np.sqrt(1 + (f / 1500) ** 2))
        dark *= np.exp(-6.9 * t / rt60)
        tail = 0.35 * bright + dark
        tail *= np.clip(t / 0.03, 0, 1)                   # a cauda cresce depois do pré-atraso
        pre = int(0.028 * SR)
        ir[ch, pre:] = tail[: n - pre]
        for delay, g in ((0.011, 0.6), (0.017, 0.45), (0.026, 0.35), (0.039, 0.25)):
            ir[ch, int(delay * SR * (1 + 0.09 * ch))] += g * 0.25 * rng.choice((-1, 1))
        ir[ch] /= np.sqrt(np.sum(ir[ch] ** 2))
    return ir


def master(buf, loop_len):
    # Corpo do instrumento: corta o subgrave e suaviza o agudo.
    eq = lambda f: (f / 50) ** 2 / (1 + (f / 50) ** 2) / np.sqrt(1 + (f / 6500) ** 2)
    dry = np.array([fft_filter(ch, eq) for ch in buf])
    ir = impulse_response()
    wet = np.array([convolve(dry[ch], ir[ch])[: dry.shape[1]] for ch in range(2)])
    wet *= 0.65 * np.sqrt(np.mean(dry ** 2) / np.mean(wet ** 2))
    mix = dry + wet
    # Loop sem emenda: o que soa depois do fim (cauda) continua soando no começo.
    tail = mix.shape[1] - loop_len
    mix[:, :tail] += mix[:, loop_len:]
    mix = mix[:, :loop_len]
    mix /= np.max(np.abs(mix))
    return np.tanh(1.1 * mix) / np.tanh(1.1) * 0.85        # saturação suave nos picos


def save(stereo):
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    frames = (np.clip(stereo, -1, 1) * 32767).astype("<i2").T.copy()
    with wave.open(str(OUT_FILE), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SR)
        wav.writeframes(frames.tobytes())
    print(f"  {OUT_FILE.name}  ({stereo.shape[1] / SR:.1f} s, {OUT_FILE.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    print("Compondo a trilha...")
    music, length = render()
    save(master(music, length))
