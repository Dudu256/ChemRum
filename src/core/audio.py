"""Áudio real com pygame.mixer (Roteiro Etapa 7).

Carrega todos os .wav de assets/audio/ (gerados por tools/generate_sounds.py
ou trocados por gravações reais com o mesmo nome) e toca:
  * sons do mundo com atenuação pela distância e balanço esquerda/direita;
  * dois canais reservados: ambiente (loop por bioma) e maçarico (loop);
  * três volumes independentes: Geral x Efeitos e Geral x Ambiente.

Se não houver dispositivo de som (ex.: servidor sem placa de áudio), o
gerenciador fica mudo e o jogo continua normalmente.
"""
import pygame

import config

# Origem de um SoundEvent (acústica) -> nome do arquivo de som.
EVENT_SOUNDS = {
    "armadilha": "trap_snap",
    "reacao": "fizz",
    "clec": "lock_clec",
    "chave escorregou": "lock_slip",
    "molas travaram": "lock_jam",
    "vapor": "steam",
    "porta destrancada": "lock_open",
}
FLOOR_STEP = {"grass": "step_grass", "dirt": "step_dirt", "concrete": "step_concrete", "metal": "step_metal"}


def sound_for_event(event) -> str:
    """Nome do som de um evento acústico (passos variam com o piso)."""
    if event.source in ("passo", "pulo"):
        return FLOOR_STEP.get(event.floor, "step_concrete")
    return EVENT_SOUNDS.get(event.source)


class AudioManager:
    def __init__(self, settings, enabled: bool = True):
        self.settings = settings
        self.sounds = {}
        self.enabled = enabled and self._init_mixer()
        self._ambient_name = None
        if self.enabled:
            pygame.mixer.set_num_channels(config.AUDIO_CHANNELS)
            pygame.mixer.set_reserved(2)
            self.ambient_channel = pygame.mixer.Channel(0)
            self.torch_channel = pygame.mixer.Channel(1)
            for path in sorted(config.AUDIO_DIR.glob("*.wav")):
                try:
                    self.sounds[path.stem] = pygame.mixer.Sound(str(path))
                except pygame.error:
                    pass  # arquivo inválido: o jogo segue sem esse som
        self.apply_volumes()

    @staticmethod
    def _init_mixer() -> bool:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(config.AUDIO_RATE, -16, 2, 512)
            return True
        except pygame.error:
            return False

    # --- volumes -------------------------------------------------------
    @property
    def sfx_gain(self) -> float:
        return self.settings.master_volume * self.settings.sfx_volume

    @property
    def ambient_gain(self) -> float:
        return self.settings.master_volume * self.settings.ambient_volume

    def apply_volumes(self) -> None:
        if not self.enabled:
            return
        self.ambient_channel.set_volume(self.ambient_gain)
        self.torch_channel.set_volume(self.sfx_gain * 0.6)

    # --- efeitos -------------------------------------------------------
    def play(self, name: str, volume: float = 1.0, pan: float = 0.0) -> None:
        """Toca um efeito; pan de -1 (esquerda) a 1 (direita)."""
        sound = self.sounds.get(name) if self.enabled else None
        if sound is None:
            return
        channel = sound.play()
        if channel is None:
            return
        gain = max(0.0, min(1.0, volume * self.sfx_gain))
        pan = max(-1.0, min(1.0, pan))
        channel.set_volume(gain * min(1.0, 1 - pan), gain * min(1.0, 1 + pan))

    def play_at(self, name: str, pos, listener, volume: float = 1.0) -> None:
        """Som do mundo: mais baixo de longe e puxado para o lado de onde vem."""
        delta = pygame.Vector2(pos) - pygame.Vector2(listener)
        distance = delta.length()
        if distance >= config.SOUND_MAX_DISTANCE:
            return
        falloff = 1 - distance / config.SOUND_MAX_DISTANCE
        self.play(name, volume * falloff * falloff, delta.x / config.SOUND_PAN_DISTANCE)

    def play_event(self, event, listener) -> None:
        """Converte um SoundEvent da acústica em som real."""
        name = sound_for_event(event)
        if name is None:
            return
        if event.source in ("passo", "pulo"):
            # Quanto maior o raio sonoro (piso x postura), mais alto o passo.
            volume = max(0.15, min(1.0, event.radius / 400))
            self.play(name, volume)
        else:
            self.play_at(name, event.pos, listener)

    # --- loops ---------------------------------------------------------
    def set_torch(self, on: bool) -> None:
        if not self.enabled or "torch_loop" not in self.sounds:
            return
        if on and not self.torch_channel.get_busy():
            self.torch_channel.play(self.sounds["torch_loop"], loops=-1, fade_ms=120)
        elif not on and self.torch_channel.get_busy():
            self.torch_channel.fadeout(150)

    def set_ambient(self, name: str) -> None:
        """Troca o som ambiente (loop) com transição suave."""
        if not self.enabled or name == self._ambient_name:
            return
        self._ambient_name = name
        sound = self.sounds.get(name)
        if sound is None:
            self.ambient_channel.fadeout(600)
            return
        self.ambient_channel.play(sound, loops=-1, fade_ms=1200)

    def pause_loops(self, paused: bool) -> None:
        """Pausa ambiente e maçarico (os cliques do menu continuam tocando)."""
        if not self.enabled:
            return
        for channel in (self.ambient_channel, self.torch_channel):
            channel.pause() if paused else channel.unpause()
