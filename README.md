# Intelligent EV Charging Connector with Thermal Fault Prevention

> **Safety Boundary**: This project is a **low-voltage DC prototype (12–24 V DC)** using resistive heaters or a current-limited DC load to reproduce contact heating. It is **not** intended for mains AC or high-voltage EV connections. Do **not** modify any real EV charger or vehicle.

## Overview
An embedded + ML-assisted thermal fault prevention system for an EV charging connector prototype. It monitors contact, cable-entry, and ambient temperatures along with current and voltage, predicts overheating 30–120 s ahead, and smoothly derates or cuts charging current before thermal damage occurs.

## Project Stages
1. **Architecture** (current stage) — System design, wiring diagram, BOM (INR), configurable thresholds.
2. **Thermal Simulator** — First-order thermal model with fault injection.
3. **Prediction** — Physics model vs. Linear Regression vs. small Neural Network.
4. **Protection Logic & Tests** — State machine (`NORMAL`, `WARNING`, `DERATE`, `SHUTDOWN`), Control Pilot PWM simulation (IEC 61851-1 / SAE J1772, 6 A minimum), unit & fault-injection tests.
5. **Firmware** — ESP32 firmware with hardware watchdog, PWM regulation, and independent relay cutoff.
6. **Dashboard** — Live telemetry and event log viewer.
7. **Evaluation & Report** — Comparison against fixed-temperature cutoff (all simulated results labeled as simulated).

## Limitations & Standards Disclaimer
- **No compliance or certification is claimed.**
- The 50 K terminal temperature-rise limit from **IEC 62196-1** is used strictly as a reference baseline; every threshold is configurable and flagged for verification against the current applicable standard.
- All thermal, fault-injection, and Control Pilot results in software are **simulated** until verified on physical 12–24 V DC hardware.
