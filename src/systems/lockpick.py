"""Fechadura por dilatação térmica diferencial (GDD §2 "Desafio Detetive").

Física do modelo:
  * O corpo externo é de latão (α ≈ 19×10⁻⁶ K⁻¹) e os pinos são de aço
    (α ≈ 11×10⁻⁶ K⁻¹). Aquecido, o latão dilata mais que o aço e abre uma
    folga entre eles:  ΔL = L0 · (α_latão − α_aço) · ΔT
  * Temperatura:  dT/dt = P·s − k·(T − T_amb)
      P = potência do maçarico (só enquanto o botão está pressionado)
      s = sensibilidade do maçarico (opção de Configurações na Etapa 7)
      k = constante de resfriamento de Newton
  * Zona ideal (180–240 °C): a folga rompe a aderência do óxido e soa o
    "clec". É o momento de aplicar torque.
  * Acima de 260 °C as molas destemperam: a tranca trava até esfriar
    (água = resfriamento rápido; ou espera prolongada).

Esta classe é pura lógica: não desenha nem toca sons. Ela publica eventos
em `events` ("clec", "slip", "jam", "unjam", "quench", "open"), que o jogo
converte em sons, mensagens e efeitos visuais.
"""
import config

CLEC = "clec"
SLIP = "slip"
JAM = "jam"
UNJAM = "unjam"
QUENCH = "quench"
OPEN = "open"


class ThermalLock:
    def __init__(self):
        self.temperature = config.LOCK_AMBIENT_TEMP
        self.heating = False
        self.jammed = False
        self.unlocked = False
        self.overheated_once = False   # usado no multiplicador de eficiência (Etapa 6)
        self.torque_cooldown = 0.0
        self.clec_timer = 0.0           # > 0 durante o pulso visual do "clec"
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
        return config.LOCK_IDEAL_MIN <= self.temperature <= config.LOCK_IDEAL_MAX

    # ------------------------------------------------------------------
    # Simulação
    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        previous = self.temperature
        torch_on = self.heating and not self.jammed and not self.unlocked

        heat_in = config.LOCK_HEAT_RATE * self.sensitivity if torch_on else 0.0
        cooling = config.LOCK_COOLING_K * (self.temperature - config.LOCK_AMBIENT_TEMP)
        self.temperature += (heat_in - cooling) * dt
        self.temperature = max(config.LOCK_AMBIENT_TEMP, self.temperature)

        self.torque_cooldown = max(0.0, self.torque_cooldown - dt)
        self.clec_timer = max(0.0, self.clec_timer - dt)

        if self.unlocked:
            return
        if not self.jammed and self.temperature > config.LOCK_OVERHEAT:
            self.jammed = True
            self.overheated_once = True
            self.events.append(JAM)
        elif self.jammed and self.temperature <= config.LOCK_UNJAM_TEMP:
            self.jammed = False
            self.events.append(UNJAM)
        elif not self.jammed and previous < config.LOCK_IDEAL_MIN <= self.temperature:
            # Cruzou a zona ideal subindo: o óxido se rompe com um estalo.
            self.clec_timer = config.LOCK_CLEC_FLASH
            self.events.append(CLEC)

    # ------------------------------------------------------------------
    # Ações do jogador
    # ------------------------------------------------------------------
    def apply_torque(self) -> bool:
        """Força a chave de tensão. Só abre dentro da zona ideal."""
        if self.unlocked or self.jammed or self.torque_cooldown > 0:
            return False
        if self.in_window:
            self.unlocked = True
            self.heating = False
            self.events.append(OPEN)
            return True
        # Fora da janela a chave escorrega e o mecanismo precisa assentar.
        self.torque_cooldown = config.LOCK_TORQUE_COOLDOWN
        self.events.append(SLIP)
        return False

    def quench(self) -> None:
        """Resfriamento rápido com água."""
        self.temperature = max(config.LOCK_AMBIENT_TEMP, self.temperature - config.LOCK_WATER_COOLING)
        self.events.append(QUENCH)
        if self.jammed and self.temperature <= config.LOCK_UNJAM_TEMP:
            self.jammed = False
            self.events.append(UNJAM)

    def pop_events(self) -> list:
        events, self.events = self.events, []
        return events
