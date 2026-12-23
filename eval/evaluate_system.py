"""Evaluate Intelligent Predictive/Derating Controller vs Simple Fixed-Temp Cutoff (Simulated)."""

from sim.thermal_sim import ThermalSimulator, SimConfig, FaultConfig
from protection.controller import ProtectionController


def run_episode(faults: FaultConfig, use_intelligent: bool, steps: int = 300):
    sim = ThermalSimulator(SimConfig(noise_std_c=0.1), faults, seed=42)
    ctrl = ProtectionController()
    peak_temp = 0.0
    charge_ah = 0.0
    first_alert_t = None
    trip_t = None

    for t in range(1, steps + 1):
        i_cmd = 30.0
        if use_intelligent:
            out = sim.step(i_cmd if t == 1 else res["i_limit_a"], relay_cmd_closed=(True if t == 1 else res["relay_closed"]))
            res = ctrl.update(out)
            if res["state"] != "NORMAL" and first_alert_t is None:
                first_alert_t = t
            if res["state"] == "SHUTDOWN" and trip_t is None:
                trip_t = t
        else:
            # Simple fixed-temperature cutoff at 75 C (50 K above 25 C)
            relay_ok = trip_t is None
            out = sim.step(i_cmd if relay_ok else 0.0, relay_cmd_closed=relay_ok)
            if out["t_c1"] >= 75.0 and trip_t is None:
                trip_t = t
                first_alert_t = t

        peak_temp = max(peak_temp, out["t_c1_true"])
        charge_ah += out["current_a"] / 3600.0

    return {
        "peak_temp_c": peak_temp,
        "first_alert_s": first_alert_t,
        "trip_s": trip_t,
        "charge_ah": charge_ah,
    }


def main():
    scenarios = {
        "Normal (30A)": FaultConfig(),
        "Loose Contact (4.5x R)": FaultConfig(loose_contact=True, loose_factor=4.5),
        "Blocked Cooling (2.5x Rth)": FaultConfig(blocked_cooling=True, cooling_factor=2.5),
        "Hot Ambient (45C)": FaultConfig(hot_ambient=True, hot_ambient_c=45.0),
    }
    print("=== SIMULATED EVALUATION: Intelligent Controller vs Fixed-Temp Cutoff (75 C) ===")
    for name, fc in scenarios.items():
        r_int = run_episode(fc, use_intelligent=True)
        r_fix = run_episode(fc, use_intelligent=False)
        lead = (r_fix["trip_s"] - r_int["first_alert_s"]) if (r_fix["trip_s"] and r_int["first_alert_s"]) else 0
        print(f"\nScenario: {name}")
        print(f"  Intelligent : Peak={r_int['peak_temp_c']:.1f}C | Alert={r_int['first_alert_s']}s | Trip={r_int['trip_s']}s | Charge={r_int['charge_ah']:.3f}Ah")
        print(f"  Fixed Cutoff: Peak={r_fix['peak_temp_c']:.1f}C | Alert={r_fix['first_alert_s']}s | Trip={r_fix['trip_s']}s | Charge={r_fix['charge_ah']:.3f}Ah | LeadTime={lead}s")


if __name__ == "__main__":
    main()
