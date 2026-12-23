"""Compare first-order physics thermal prediction vs Linear Regression and small MLP."""

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sim.thermal_sim import ThermalSimulator, SimConfig, FaultConfig


def generate_dataset(horizon_s: int = 60, seed: int = 0):
    rng = np.random.default_rng(seed)
    X, y, y_phys = [], [], []
    scenarios = [
        FaultConfig(),
        FaultConfig(loose_contact=True, loose_factor=4.0),
        FaultConfig(blocked_cooling=True, cooling_factor=2.2),
        FaultConfig(hot_ambient=True, hot_ambient_c=42.0),
        FaultConfig(overcurrent=True, overcurrent_a=38.0),
    ]
    cfg = SimConfig()
    tau = cfg.c_th_contact * cfg.r_th_contact  # 360 s nominal

    for idx, fc in enumerate(scenarios):
        sim = ThermalSimulator(cfg, fc, seed=seed + idx)
        hist = []
        i_cmd = float(rng.uniform(15.0, 32.0))
        for t in range(300):
            if t % 60 == 0:
                i_cmd = float(rng.uniform(12.0, 32.0))
            out = sim.step(i_cmd)
            hist.append(out)

        for t in range(5, len(hist) - horizon_s):
            cur = hist[t]
            prev = hist[t - 5]
            dt_dt = (cur["t_c1"] - prev["t_c1"]) / 5.0
            feat = [
                cur["t_c1"] - cur["t_amb"],
                cur["t_c2"] - cur["t_amb"],
                cur["current_a"],
                cur["current_a"] ** 2,
                dt_dt,
                cur["t_amb"],
            ]
            X.append(feat)
            y.append(hist[t + horizon_s]["t_c1_true"] - hist[t + horizon_s]["t_amb"])

            # First-order physics prediction (nominal parameters)
            dt_now = cur["t_c1"] - cur["t_amb"]
            dt_ss = (cur["current_a"] ** 2) * cfg.r_c1_ohm * cfg.r_th_contact
            pred_phys = dt_ss + (dt_now - dt_ss) * np.exp(-horizon_s / tau)
            y_phys.append(pred_phys)

    return np.array(X), np.array(y), np.array(y_phys)


def evaluate_models():
    X_train, y_train, _ = generate_dataset(horizon_s=60, seed=42)
    X_test, y_test, y_phys_test = generate_dataset(horizon_s=60, seed=99)

    lr = Ridge(alpha=1.0).fit(X_train, y_train)
    mlp = MLPRegressor(hidden_layer_sizes=(16, 8), max_iter=500, random_state=42).fit(X_train, y_train)

    preds = {
        "Physics (1st-order)": y_phys_test,
        "Linear Regression": lr.predict(X_test),
        "Small MLP (16,8)": mlp.predict(X_test),
    }

    print("=== 60s-Ahead Temperature Rise Prediction (Simulated) ===")
    for name, p in preds.items():
        mae = mean_absolute_error(y_test, p)
        rmse = root_mean_squared_error(y_test, p)
        print(f"{name:22s} | MAE: {mae:.3f} K | RMSE: {rmse:.3f} K")


if __name__ == "__main__":
    evaluate_models()
