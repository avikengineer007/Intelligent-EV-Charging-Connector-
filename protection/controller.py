"""Protection state machine, Control Pilot PWM simulation, and fault detection."""

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional


class State(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    DERATE = "DERATE"
    SHUTDOWN = "SHUTDOWN"


@dataclass
class Thresholds:
    # Reference: IEC 62196-1 50 K terminal temperature-rise limit (verify against current standard)
    warn_rise_k: float = 35.0
    derate_rise_k: float = 42.0
    shutdown_rise_k: float = 50.0
    hysteresis_k: float = 3.0
    max_abs_temp_c: float = 85.0
    max_imbalance_k: float = 10.0
    max_rate_of_rise_k_s: float = 0.5
    min_pilot_current_a: float = 6.0   # IEC 61851-1 / SAE J1772 minimum
    max_pilot_current_a: float = 32.0
    overcurrent_a: float = 36.0
    ema_alpha: float = 0.3


def current_to_pilot_duty(current_a: float) -> float:
    """IEC 61851-1 / SAE J1772 Control Pilot PWM duty (%) for 6A-51A range."""
    if current_a < 6.0:
        return 0.0  # Stop charging rather than request < 6 A
    return min(85.0, max(10.0, current_a / 0.6))


class ProtectionController:
    def __init__(self, thresh: Optional[Thresholds] = None):
        self.t = thresh or Thresholds()
        self.state = State.NORMAL
        self.latched_shutdown = False
        self.fault_reason = ""
        self.t_filt: Optional[Dict[str, float]] = None
        self.prev_t_max: Optional[float] = None
        self.stuck_count = 0
        self.last_raw_c1: Optional[float] = None

    def manual_reset(self):
        self.latched_shutdown = False
        self.fault_reason = ""
        self.state = State.NORMAL
        self.stuck_count = 0
        self.t_filt = None
        self.prev_t_max = None

    def update(self, sample: Dict[str, float], predicted_rise_60s: Optional[float] = None, dt: float = 1.0) -> Dict[str, float]:
        if self.latched_shutdown:
            return self._output(0.0, False, 0.0, 0.0, 0.0, 0.0)

        # Sensor sanity checks (open / short / stuck)
        for key in ("t_c1", "t_c2", "t_cable", "t_amb"):
            val = sample[key]
            if val < -20.0 or val > 130.0:
                return self._trip(f"SENSOR_FAULT_{key.upper()}")

        if self.last_raw_c1 is not None and abs(sample["t_c1"] - self.last_raw_c1) < 1e-6 and sample["current_a"] > 5.0:
            self.stuck_count += 1
            if self.stuck_count >= 30:
                return self._trip("SENSOR_STUCK_T_C1")
        else:
            self.stuck_count = 0
        self.last_raw_c1 = sample["t_c1"]

        # Overcurrent check
        if sample["current_a"] > self.t.overcurrent_a:
            return self._trip("OVERCURRENT")

        # EMA filtering
        keys = ("t_c1", "t_c2", "t_cable", "t_amb")
        if self.t_filt is None:
            self.t_filt = {k: sample[k] for k in keys}
        else:
            a = self.t.ema_alpha
            for k in keys:
                self.t_filt[k] = a * sample[k] + (1.0 - a) * self.t_filt[k]

        t_max = max(self.t_filt["t_c1"], self.t_filt["t_c2"], self.t_filt["t_cable"])
        rise_k = t_max - self.t_filt["t_amb"]
        imbalance_k = abs(self.t_filt["t_c1"] - self.t_filt["t_c2"])
        rate_k_s = (t_max - self.prev_t_max) / dt if self.prev_t_max is not None else 0.0
        self.prev_t_max = t_max

        i_meas = max(sample["current_a"], 0.1)
        r_est_ohm = sample.get("v_drop_v", 0.0) / i_meas

        # Hard shutdown limits
        if rise_k >= self.t.shutdown_rise_k or t_max >= self.t.max_abs_temp_c:
            return self._trip("THERMAL_LIMIT_EXCEEDED")

        # State transitions with hysteresis
        pred_warn = predicted_rise_60s is not None and predicted_rise_60s >= self.t.derate_rise_k
        pred_derate = predicted_rise_60s is not None and predicted_rise_60s >= self.t.shutdown_rise_k

        if rise_k >= self.t.derate_rise_k or pred_derate:
            self.state = State.DERATE
        elif self.state == State.DERATE and rise_k >= (self.t.derate_rise_k - self.t.hysteresis_k):
            self.state = State.DERATE
        elif rise_k >= self.t.warn_rise_k or imbalance_k >= self.t.max_imbalance_k or rate_k_s >= self.t.max_rate_of_rise_k_s or pred_warn:
            self.state = State.WARNING
        elif self.state == State.WARNING and rise_k >= (self.t.warn_rise_k - self.t.hysteresis_k):
            self.state = State.WARNING
        else:
            self.state = State.NORMAL

        # Smooth derating
        if self.state == State.DERATE:
            span = max(1.0, self.t.shutdown_rise_k - self.t.derate_rise_k)
            frac = min(1.0, max(0.0, (rise_k - self.t.derate_rise_k) / span))
            i_limit = self.t.max_pilot_current_a * (1.0 - 0.85 * frac)
            if i_limit < self.t.min_pilot_current_a:
                return self._trip("DERATE_BELOW_6A_MIN")
        else:
            i_limit = self.t.max_pilot_current_a

        return self._output(i_limit, True, rise_k, imbalance_k, rate_k_s, r_est_ohm)

    def _trip(self, reason: str) -> Dict[str, float]:
        self.state = State.SHUTDOWN
        self.latched_shutdown = True
        self.fault_reason = reason
        return self._output(0.0, False, 0.0, 0.0, 0.0, 0.0)

    def _output(self, i_limit: float, relay_closed: bool, rise_k: float, imbalance_k: float, rate_k_s: float, r_est_ohm: float) -> Dict[str, float]:
        return {
            "state": self.state.value,
            "i_limit_a": i_limit,
            "pilot_duty_pct": current_to_pilot_duty(i_limit),
            "relay_closed": relay_closed,
            "fault_reason": self.fault_reason,
            "rise_k": rise_k,
            "imbalance_k": imbalance_k,
            "rate_k_s": rate_k_s,
            "r_est_ohm": r_est_ohm,
        }
