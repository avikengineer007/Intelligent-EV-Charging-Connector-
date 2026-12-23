"""Unit and fault-injection tests for ProtectionController."""

from protection.controller import ProtectionController, State, current_to_pilot_duty


def _sample(t_c1=30.0, t_c2=30.0, t_cable=28.0, t_amb=25.0, i=20.0):
    return {"t_c1": t_c1, "t_c2": t_c2, "t_cable": t_cable, "t_amb": t_amb, "current_a": i, "v_drop_v": i * 0.008}


def test_pilot_duty_6a_floor():
    assert current_to_pilot_duty(5.9) == 0.0
    assert current_to_pilot_duty(6.0) == 10.0
    assert current_to_pilot_duty(30.0) == 50.0


def test_state_progression_and_latch():
    ctrl = ProtectionController()
    assert ctrl.update(_sample(t_c1=40.0, t_c2=40.0))["state"] == State.NORMAL.value
    assert ctrl.update(_sample(t_c1=62.0))["state"] == State.WARNING.value
    for _ in range(10):
        out_d = ctrl.update(_sample(t_c1=70.0, t_c2=70.0))
    assert out_d["state"] == State.DERATE.value
    assert 6.0 <= out_d["i_limit_a"] < 32.0

    # Shutdown latches until manual reset
    for _ in range(10):
        out_s = ctrl.update(_sample(t_c1=78.0, t_c2=78.0))
    assert out_s["state"] == State.SHUTDOWN.value
    assert out_s["relay_closed"] is False
    assert ctrl.update(_sample(t_c1=30.0))["state"] == State.SHUTDOWN.value

    ctrl.manual_reset()
    assert ctrl.update(_sample(t_c1=30.0))["state"] == State.NORMAL.value


def test_sensor_open_trips_shutdown():
    ctrl = ProtectionController()
    out = ctrl.update(_sample(t_c1=-40.0))
    assert out["state"] == State.SHUTDOWN.value
    assert "SENSOR_FAULT" in out["fault_reason"]
