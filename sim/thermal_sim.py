"""First-order thermal simulator with fault injection for 12-24 V DC EV connector prototype."""

from dataclasses import dataclass, field
from typing import Dict, Optional
import numpy as np


@dataclass
class SimConfig:
    dt: float = 1.0
    t_amb_c: float = 25.0
    v_supply: float = 24.0
    r_c1_ohm: float = 0.004       # Healthy contact 1 resistance
    r_c2_ohm: float = 0.004       # Healthy contact 2 resistance
    r_cable_ohm: float = 0.006    # Cable entry resistance
    c_th_contact: float = 45.0    # Thermal capacitance (J/K)
    r_th_contact: float = 8.0     # Thermal resistance to ambient (K/W)
    c_th_cable: float = 80.0
    r_th_cable: float = 10.0
    hw_cutoff_c: float = 80.0     # Hardware thermal switch (KSD9700)
    noise_std_c: float = 0.15


@dataclass
class FaultConfig:
    loose_contact: bool = False
    loose_factor: float = 4.5
    overcurrent: bool = False
    overcurrent_a: float = 45.0
    blocked_cooling: bool = False
    cooling_factor: float = 2.5
    hot_ambient: bool = False
    hot_ambient_c: float = 45.0
    sensor_open: bool = False
    sensor_short: bool = False
    sensor_stuck: bool = False
    stuck_relay: bool = False
    firmware_hang: bool = False


class ThermalSimulator:
    """Simulates connector temperatures, voltage, current, and hardware cutoff."""

    def __init__(self, cfg: Optional[SimConfig] = None, faults: Optional[FaultConfig] = None, seed: int = 42):
        self.cfg = cfg or SimConfig()
        self.faults = faults or FaultConfig()
        self.rng = np.random.default_rng(seed)
        self.reset()

    def reset(self):
        t0 = self.faults.hot_ambient_c if self.faults.hot_ambient else self.cfg.t_amb_c
        self.t_c1 = t0
        self.t_c2 = t0
        self.t_cable = t0
        self.t_amb = t0
        self.hw_cutoff_tripped = False
        self.relay_closed = True
        self.stuck_value: Optional[float] = None
        self.time_s = 0.0

    def step(self, i_cmd_a: float, relay_cmd_closed: bool = True) -> Dict[str, float]:
        """Advance simulation by dt seconds."""
        dt = self.cfg.dt
        self.time_s += dt

        # Hardware thermal cutoff works even if firmware hangs
        if max(self.t_c1, self.t_c2) >= self.cfg.hw_cutoff_c:
            self.hw_cutoff_tripped = True

        # Relay state (stuck_relay ignores open command)
        if not self.faults.stuck_relay:
            self.relay_closed = relay_cmd_closed

        # Actual current
        if self.hw_cutoff_tripped or not self.relay_closed:
            i_actual = 0.0
        elif self.faults.overcurrent:
            i_actual = max(i_cmd_a, self.faults.overcurrent_a)
        else:
            i_actual = max(0.0, i_cmd_a)

        # Effective resistances & cooling
        r_c1 = self.cfg.r_c1_ohm * (self.faults.loose_factor if self.faults.loose_contact else 1.0)
        r_c2 = self.cfg.r_c2_ohm
        r_th_c = self.cfg.r_th_contact * (self.faults.cooling_factor if self.faults.blocked_cooling else 1.0)
        r_th_cab = self.cfg.r_th_cable * (self.faults.cooling_factor if self.faults.blocked_cooling else 1.0)

        # First-order thermal ODE: C * dT/dt = I^2 * R - (T - T_amb) / R_th
        dt_c1 = ((i_actual ** 2) * r_c1 - (self.t_c1 - self.t_amb) / r_th_c) / self.cfg.c_th_contact
        dt_c2 = ((i_actual ** 2) * r_c2 - (self.t_c2 - self.t_amb) / r_th_c) / self.cfg.c_th_contact
        dt_cab = ((i_actual ** 2) * self.cfg.r_cable_ohm - (self.t_cable - self.t_amb) / r_th_cab) / self.cfg.c_th_cable

        self.t_c1 += dt_c1 * dt
        self.t_c2 += dt_c2 * dt
        self.t_cable += dt_cab * dt

        # Sensor readings with noise and sensor faults
        n = lambda: float(self.rng.normal(0.0, self.cfg.noise_std_c))
        s_c1 = self.t_c1 + n()
        if self.faults.sensor_open:
            s_c1 = -40.0
        elif self.faults.sensor_short:
            s_c1 = 150.0
        elif self.faults.sensor_stuck:
            if self.stuck_value is None:
                self.stuck_value = s_c1
            s_c1 = self.stuck_value

        v_drop = i_actual * (r_c1 + r_c2)
        v_load = max(0.0, self.cfg.v_supply - v_drop) if (self.relay_closed and not self.hw_cutoff_tripped) else 0.0

        return {
            "time_s": self.time_s,
            "t_c1": s_c1,
            "t_c2": self.t_c2 + n(),
            "t_cable": self.t_cable + n(),
            "t_amb": self.t_amb + n(),
            "t_c1_true": self.t_c1,
            "current_a": i_actual,
            "voltage_v": v_load,
            "v_drop_v": v_drop,
            "relay_closed": float(self.relay_closed),
            "hw_cutoff": float(self.hw_cutoff_tripped),
        }
