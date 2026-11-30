"""Fechadura por dilatação térmica diferencial (GDD §2 "Desafio Detetive").

Física do modelo:
  * O corpo externo é de latão (α ≈ 19×10⁻⁶ K⁻¹) e os pinos são de aço
    (α ≈ 11×10⁻⁶ K⁻¹). Aquecido, o latão dilata mais que o aço e abre uma
    folga entre eles:  ΔL = L0 · (α_latão − α_aço) · ΔT
  * Inércia térmica: a chama aquece primeiro a superfície; o calor chega ao
    corpo do cilindro com atraso. O que já está "a caminho" (heat_buffer)
    continua entrando depois que o maçarico é desligado — é preciso soltar
    ANTES de chegar na temperatura desejada.
        dQ/dt = P·s − r·Q          (Q = calor a caminho, em °C)
        dT/dt = r·Q − k·(T − T_amb)  (r = LOCK_HEAT_LAG, k = Newton)
  * O resfriamento ao ar é lento (cilindro maciço de latão): sem água,
    esperar a tranca esfriar custa dezenas de segundos.
  * Zona ideal: a espessura do óxido muda de fechadura para fechadura, então
    a faixa em que a folga rompe a aderência é sorteada. O jogador só a
    descobre ao ouvir o "clec" (cruzar o início da faixa subindo).
  * Girar a chave exige manter o torque por LOCK_TURN_TIME segundos dentro
    da zona; sair dela no meio do giro faz a chave escorregar.
  * Acima da zona (+ margem) as molas destemperam: a tranca trava até
    esfriar (água = resfriamento rápido; ou espera prolongada).

Esta classe é pura lógica: não desenha nem toca sons. Ela publica eventos
em `events` ("clec", "slip", "jam", "unjam", "quench", "open"), que o jogo
converte em sons, mensagens e efeitos visuais.
"""
import math
import random

import config

CLEC = "clec"
SLIP = "slip"
JAM = "jam"
UNJAM = "unjam"
QUENCH = "quench"
OPEN = "open"


class ThermalLock:
    def __init__(self, seed=None):
        rng = random.Random(seed)
        self.ideal_min = round(rng.uniform(*config.LOCK_WINDOW_START_RANGE))
        self.ideal_max = self.ideal_min + config.LOCK_WINDOW_WIDTH
        self.overheat = self.ideal_max + config.LOCK_OVERHEAT_MARGIN
        self.temperature = config.LOCK_AMBIENT_TEMP
        self.heat_buffer = 0.0          # °C que a chama já entregou à superfície e ainda vão entrar
        self.heating = False
        self.torquing = False           # jogador segurando a chave de tensão
        self.turn_progress = 0.0        # 0 → 1: giro da chave
        self.window_known = False       # a zona ideal só aparece depois do primeiro "clec"
        self.jammed = False
        self.unlocked = False
        self.overheated_once = False   # usado no multiplicador de eficiência (Etapa 6)
        self.torque_cooldown = 0.0
        self.clec_timer = 0.0           # > 0 durante o pulso visual do "clec"
        self._torque_armed = False      # precisa soltar a tecla antes de tentar de novo
        self.events = []
        self.sensitivity = config.TORCH_SENSITIVITY  # ajustável nas Configurações

    # ------------------------------------------------------------------
    # Grandezas físicas
    # ------------------------------------------------------------------
    @property
    def delta_t(self) -> float:
        return self.temperature - config.LOCK_AMBIENT_TEMP

    @staticmethod
    def gap_at(temperature: float) -> float:
        """Folga entre latão e aço, em micrômetros, para uma temperatura."""
        delta_t = temperature - config.LOCK_AMBIENT_TEMP
        delta_alpha = config.ALPHA_BRASS - config.ALPHA_STEEL
        return config.LOCK_CYLINDER_MM * delta_alpha * delta_t * 1000.0  # mm -> µm

    @property
    def gap_um(self) -> float:
        return self.gap_at(self.temperature)

    @property
    def in_window(self) -> bool:
        return self.ideal_min <= self.temperature <= self.ideal_max

    @property
    def torch_on(self) -> bool:
        return self.heating and not self.jammed and not self.unlocked

    # ------------------------------------------------------------------
    # Simulação
    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        previous = self.temperature
        if self.torch_on:
            self.heat_buffer += config.LOCK_HEAT_RATE * self.sensitivity * dt
        transfer = self.heat_buffer * (1 - math.exp(-config.LOCK_HEAT_LAG * dt))
        self.heat_buffer -= transfer
        cooling = config.LOCK_COOLING_K * (self.temperature - config.LOCK_AMBIENT_TEMP) * dt
        self.temperature = max(config.LOCK_AMBIENT_TEMP, self.temperature + transfer - cooling)

        self.torque_cooldown = max(0.0, self.torque_cooldown - dt)
        self.clec_timer = max(0.0, self.clec_timer - dt)

        if self.unlocked:
            return
        if not self.jammed and self.temperature > self.overheat:
            self.jammed = True
            self.overheated_once = True
            self.turn_progress = 0.0
            self.events.append(JAM)
        elif self.jammed and self.temperature <= config.LOCK_UNJAM_TEMP:
            self.jammed = False
            self.events.append(UNJAM)
        elif not self.jammed and previous < self.ideal_min <= self.temperature:
            # Cruzou o início da zona subindo: o óxido se rompe com um estalo.
            self.clec_timer = config.LOCK_CLEC_FLASH
            self.window_known = True
            self.events.append(CLEC)
        self._update_turn(dt)

    def _update_turn(self, dt: float) -> None:
        """Torque segurado: gira dentro da zona; fora dela a chave escorrega."""
        if not self.torquing:
            self._torque_armed = True
            self.turn_progress = max(0.0, self.turn_progress - dt / config.LOCK_TURN_TIME * 1.5)  # mola volta
            return
        if self.jammed or self.torque_cooldown > 0 or not self._torque_armed:
            return
        if self.in_window:
            self.turn_progress += dt / config.LOCK_TURN_TIME
            if self.turn_progress >= 1.0:
                self.turn_progress = 1.0
                self.unlocked = True
                self.heating = False
                self.heat_buffer = 0.0
                self.events.append(OPEN)
            return
        # Fora da janela a chave escorrega e o mecanismo precisa assentar.
        self.turn_progress = 0.0
        self.torque_cooldown = config.LOCK_TORQUE_COOLDOWN
        self._torque_armed = False
        self.events.append(SLIP)

    # ------------------------------------------------------------------
    # Ações do jogador
    # ------------------------------------------------------------------
    def release_torque(self) -> None:
        """Ao entrar no minigame a tecla de interagir (E) ainda pode estar apertada."""
        self.torquing = False
        self._torque_armed = False

    def quench(self) -> None:
        """Resfriamento rápido com água (também tira o calor acumulado na superfície)."""
        self.temperature = max(config.LOCK_AMBIENT_TEMP, self.temperature - config.LOCK_WATER_COOLING)
        self.heat_buffer = 0.0
        self.events.append(QUENCH)
        if self.jammed and self.temperature <= config.LOCK_UNJAM_TEMP:
            self.jammed = False
            self.events.append(UNJAM)

    def pop_events(self) -> list:
        events, self.events = self.events, []
        return events
