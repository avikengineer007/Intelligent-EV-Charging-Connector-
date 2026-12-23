# Wiring Diagram (12–24 V DC Prototype)

> **Safety**: Low-voltage DC (12–24 V) benchtop supply only. Electrically isolate temperature sensors from power contacts using thermally conductive, electrically insulating pads/epoxy (e.g., Kapton tape + thermal epoxy).

```mermaid
flowchart LR
    PSU["12-24V DC Benchtop PSU (Current Limited)"] -->|"+"| FUSE["Inline Fuse"]
    FUSE -->|"+"| RLY["Main Relay / Contactor (NO)"]
    RLY -->|"+"| SHUNT["Current Shunt / INA226"]
    SHUNT -->|"+"| CONTACT1["Power Contact + (Simulated)"]
    CONTACT1 --> LOAD["Resistive Heater / DC Load"]
    LOAD --> MOSFET["Power MOSFET (PWM Current Reg)"]
    MOSFET -->|"-"| CONTACT2["Power Contact - (Simulated)"]
    CONTACT2 -->|"-"| PSU

    subgraph Sensors ["Electrically Isolated Sensors"]
        T1["NTC / DS18B20: Contact +"]
        T2["NTC / DS18B20: Contact -"]
        T3["NTC / DS18B20: Cable Entry"]
        T4["NTC / DS18B20: Ambient"]
    end

    T1 & T2 & T3 & T4 -->|"ADC / 1-Wire"| MCU["ESP32 DevKit"]
    SHUNT -->|"I2C (SDA/SCL)"| MCU

    MCU -->|"GPIO PWM (1kHz)"| MOSFET
    MCU -->|"GPIO Relay Drive"| HW_CUT["Hardware Thermal Cutoff (KSD9700 80C NC)"]
    HW_CUT -->|"Coil Power"| RLY
    MCU -->|"UART / Wi-Fi"| DASH["Dashboard (PC)"]
```

## Pin Mapping (ESP32-WROOM-32 Reference)
| Signal | ESP32 Pin | Notes |
| :--- | :--- | :--- |
| `TEMP_C1` | GPIO 34 (ADC1_CH6) | 10k NTC + 10k pull-up (input only) |
| `TEMP_C2` | GPIO 35 (ADC1_CH7) | 10k NTC + 10k pull-up (input only) |
| `TEMP_CABLE` | GPIO 32 (ADC1_CH4) | 10k NTC + 10k pull-up |
| `TEMP_AMB` | GPIO 33 (ADC1_CH5) | 10k NTC + 10k pull-up |
| `I2C_SDA` | GPIO 21 | INA226 Current & Voltage Sensor |
| `I2C_SCL` | GPIO 22 | INA226 Current & Voltage Sensor |
| `PWM_LOAD` | GPIO 25 | 1 kHz PWM to MOSFET gate driver |
| `PWM_PILOT_SIM` | GPIO 26 | 1 kHz Control Pilot simulation output |
| `RELAY_CTRL` | GPIO 27 | Active-HIGH relay driver (in series with KSD9700) |
| `RESET_BTN` | GPIO 14 | Manual latch reset (active-LOW, internal pull-up) |
| `STATUS_LED` | GPIO 2 | Onboard LED (blink pattern = state) |
