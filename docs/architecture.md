# System Architecture

## 1. Safety Boundary & Prototype Scope
- **Operating Voltage**: 12–24 V DC only (benchtop power supply with current limit).
- **Load**: Resistive heater / electronic DC load simulating contact and cable heating.
- **Prohibited**: No mains AC (110/230 V), no high-voltage DC, no connection to or modification of real EVSEs or vehicles.

## 2. Layered Protection Architecture
1. **Hardware Thermal Cutoff (Layer 0 — Firmware-Independent)**
   - A normally-closed bimetallic thermal switch (e.g., KSD9700 80 °C) or analog comparator + latching circuit wired in series with the main contactor/relay coil.
   - Cuts power even if the MCU hangs, firmware crashes, or PWM MOSFET shorts.
2. **Independent Contactor/Relay Cutoff (Layer 1 — MCU Digital Output)**
   - Dedicated GPIO drives a relay/contactor module (active-high or fail-safe) to physically open the DC load path on `SHUTDOWN` or sensor/relay fault.
3. **PWM Current Regulation (Layer 2 — Smooth Derating)**
   - Low-side/high-side MOSFET driven by MCU PWM regulates load current smoothly during `DERATE`.
   - Simulates **IEC 61851-1 / SAE J1772** Control Pilot (1 kHz PWM): duty cycle maps to maximum allowed current; below **6 A**, charging is stopped rather than requesting < 6 A.
4. **Predictive & Fault-Detection Layer (Layer 3 — Firmware / ML)**
   - Samples & filters temperatures ($T_{c1}, T_{c2}, T_{cable}, T_{amb}$), current ($I$), and voltage ($V$).
   - Computes $\Delta T = T - T_{amb}$, rate of rise ($dT/dt$), contact imbalance ($|T_{c1} - T_{c2}|$), and estimated contact resistance ($R_{est}$).
   - Forecasts temperature 30–120 s ahead. ML may **lower** the current limit, but **never** override a hard protection limit.

## 3. Configurable Thresholds (Reference: IEC 62196-1)
> **Note**: IEC 62196-1 specifies a 50 K maximum temperature rise above ambient for terminals under rated load. Every threshold below is configurable and **flagged for verification against the current standard**.

| Parameter | Default Value | Unit | Verification Flag |
| :--- | :--- | :--- | :--- |
| `MAX_TEMP_RISE_K` | 50.0 | K | Verify against IEC 62196-1 (50 K terminal rise ref) |
| `WARN_TEMP_RISE_K` | 35.0 | K | Verify against application thermal margin |
| `DERATE_TEMP_RISE_K` | 42.0 | K | Verify against application thermal margin |
| `SHUTDOWN_TEMP_RISE_K` | 50.0 | K | Verify against IEC 62196-1 |
| `HYSTERESIS_K` | 3.0 | K | Verify against sensor noise & cycling |
| `MAX_ABS_TEMP_C` | 85.0 | °C | Verify against connector/insulation rating |
| `MAX_IMBALANCE_K` | 10.0 | K | Verify against contact asymmetry tolerance |
| `MAX_RATE_OF_RISE_K_S` | 0.5 | K/s | Verify against transient load profile |
| `MIN_PILOT_CURRENT_A` | 6.0 | A | IEC 61851-1 / SAE J1772 minimum |
| `MAX_PILOT_CURRENT_A` | 32.0 | A | Prototype scaled / simulated rating |
| `PREDICT_HORIZON_S` | 60.0 | s | Configurable 30–120 s |

## 4. State Machine
- **NORMAL**: $\Delta T < 35\text{ K}$, no faults, full requested current.
- **WARNING**: $\Delta T \ge 35\text{ K}$ or predicted $\Delta T(t+H) \ge 42\text{ K}$ or imbalance/rate-of-rise warning. Log event, alert dashboard.
- **DERATE**: $\Delta T \ge 42\text{ K}$ or predicted $\Delta T(t+H) \ge 50\text{ K}$. Smoothly reduce current; if required current $< 6\text{ A}$, transition to `SHUTDOWN`.
- **SHUTDOWN**: $\Delta T \ge 50\text{ K}$, $T \ge 85\text{ }^\circ\text{C}$, critical fault (sensor open/short/stuck, overcurrent, stuck relay). Open relay, set PWM = 0%, **latch** until manual reset.

## 5. Hardware Verification Checklist
- [ ] Physical continuity & isolation test of NTC/digital sensors from power contacts.
- [ ] Hardware thermal cutoff switch trip test (heat gun / thermal chamber) with MCU powered off.
- [ ] Relay cutoff response time measurement on oscilloscope.
- [ ] INA226 / current sensor calibration against benchtop multimeter.
