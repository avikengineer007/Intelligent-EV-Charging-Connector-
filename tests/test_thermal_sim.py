"""Unit and fault-injection tests for the thermal simulator."""

from sim.thermal_sim import ThermalSimulator, SimConfig, FaultConfig


def test_healthy_heating_stabilizes():
    sim = ThermalSimulator(SimConfig(noise_std_c=0.0))
    for _ in range(300):
        out = sim.step(20.0)
    # I^2 * R * R_th = 400 * 0.004 * 8 = 12.8 K rise -> ~37.8 C
    assert 30.0 < out["t_c1_true"] < 42.0
    assert out["hw_cutoff"] == 0.0


def test_loose_contact_imbalance():
    sim = ThermalSimulator(SimConfig(noise_std_c=0.0), FaultConfig(loose_contact=True, loose_factor=5.0))
    for _ in range(120):
        out = sim.step(25.0)
    assert out["t_c1_true"] - out["t_c2"] > 15.0


def test_sensor_faults():
    for fault, expected in [("sensor_open", -40.0), ("sensor_short", 150.0)]:
        fc = FaultConfig(**{fault: True})
        sim = ThermalSimulator(SimConfig(noise_std_c=0.0), fc)
        out = sim.step(10.0)
        assert out["t_c1"] == expected


def test_hw_cutoff_on_firmware_hang():
    sim = ThermalSimulator(SimConfig(noise_std_c=0.0, hw_cutoff_c=80.0), FaultConfig(overcurrent=True, overcurrent_a=55.0, firmware_hang=True))
    tripped = False
    for _ in range(400):
        out = sim.step(55.0, relay_cmd_closed=True)
        if out["hw_cutoff"] == 1.0:
            tripped = True
            assert out["current_a"] == 0.0
            break
    assert tripped
