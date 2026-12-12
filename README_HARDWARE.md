# AI Humanoid Robot V2 — Hardware, Wiring & Firmware Guide

> **Scope of This Document:** This guide covers physical hardware components, pinouts, 3.3V vs 5V logic-level shifting, power distribution, common grounding, ASCII and Mermaid wiring diagrams, Arduino IDE library installation, firmware flashing, and hardware troubleshooting.  
> For backend software, APIs, dashboard, and Render cloud deployment, see **[README_SERVER.md](./README_SERVER.md)**.

---

## 1. Complete Hardware Component List

| Qty | Component | Role | Logic Voltage |
| :---: | :--- | :--- | :--- |
| 1 | **ESP32 DevKit V1 (ESP32-WROOM-32)** | Primary Wi-Fi, WebSocket, I2S audio, and VAD controller | **3.3V** |
| 1 | **INMP441 MEMS I2S Microphone** | Digital omnidirectional voice input (`I2S_NUM_0` RX) | **3.3V ONLY** |
| 1 | **MAX98357A I2S Class-D Amplifier** | Digital I2S audio amplifier (`I2S_NUM_1` TX) — **Replaces PAM8403** | 3.3V Logic / 5V Power |
| 1 | **Speaker (4Ω 3W or 8Ω 1W–3W)** | Voice output connected directly to MAX98357A terminal | Passive |
| 1 | **Arduino UNO R3 (ATmega328P)** | Dedicated 4-channel servo motion controller | **5V** |
| 4 | **Servo Motors (SG90 / MG90S / MG996R)** | Eye Left/Right, Eye Up/Down, Mouth Jaw, Head Rotation | 5V–6V Power / 5V PWM |
| 1 | **Bidirectional Logic Level Shifter** *(or 1kΩ + 2kΩ resistors)* | Protects 3.3V ESP32 RX2 from 5V Arduino UNO TX | 3.3V <-> 5V |
| 1 | **External 5V DC Power Supply (≥ 3A)** | Powers 4 servos, UNO VIN/5V, and MAX98357A cleanly | 5V DC |
| — | **Breadboard & Jumper Wires** | Interconnects and common ground distribution | — |

> **Important Amplifier Notice:** **PAM8403 is NOT used in AI Humanoid Robot V2.** PAM8403 is an analog amplifier that requires a DAC signal and suffers from severe Wi-Fi ground-loop hum on ESP32. V2 exclusively uses the **MAX98357A digital I2S amplifier** for clean, noise-free digital audio playback.

---

## 2. ESP32 Board Identification

- **Board:** DOIT ESP32 DevKit V1 (30-pin or 38-pin `ESP32-WROOM-32`).
- **Operating Voltage:** **3.3V GPIO logic**. ESP32 pins are **NOT 5V tolerant**.
- **Power Input:** 5V via Micro-USB or `VIN` pin (on-board AMS1117 regulator steps 5V down to 3.3V).
- **Avoided Pins:**
  - `GPIO 6–11`: Connected internally to SPI flash — never connect peripherals here.
  - `GPIO 0, 2, 12, 15`: Boot strapping pins — avoided in our firmware mapping.
  - `GPIO 34–39`: Input-only pins (no internal pull-ups).

---

## 3. INMP441 Pinout

| INMP441 Pin | Function | Voltage / Connection |
| :--- | :--- | :--- |
| `VDD` | Power Supply | **3.3V** (from ESP32 `3V3` pin — NEVER 5V!) |
| `GND` | Ground | Common `GND` |
| `L/R` | Channel Select | Tied to **`GND`** (selects Left I2S channel, matching `I2S_CHANNEL_FMT_ONLY_LEFT`) |
| `WS` | Word Select (LRCLK) | ESP32 `GPIO 25` |
| `SCK` | Serial Clock (BCLK) | ESP32 `GPIO 26` |
| `SD` | Serial Data Out | ESP32 `GPIO 33` |

---

## 4. MAX98357A Pinout

| MAX98357A Pin | Function | Connection |
| :--- | :--- | :--- |
| `VIN` | Power Supply (2.7V–5.5V) | **5V** external PSU (or ESP32 `VIN` if USB powered for light testing) |
| `GND` | Ground | Common `GND` |
| `SD` | Shutdown / Mode Control | ESP32 `GPIO 21` (**HIGH = Unmuted/Active, LOW = Muted** during listening) |
| `GAIN` | Amplifier Gain Select | Leave floating (9 dB default) or connect to `GND` (12 dB) |
| `DIN` | Digital Audio Data In | ESP32 `GPIO 22` |
| `BCLK` | Bit Clock | ESP32 `GPIO 27` |
| `LRC` | Left/Right Clock | ESP32 `GPIO 14` |
| `+` / `-` | Speaker Output Terminals | Speaker `+` and `-` (Class-D bridged output — do NOT ground speaker `-`!) |

---

## 5. Arduino UNO Pinout

| UNO Pin | Function | Connected To |
| :--- | :--- | :--- |
| `D2` | SoftwareSerial `RX` (9600 baud) | ESP32 `GPIO 17` (`TX2`) |
| `D3` | SoftwareSerial `TX` (9600 baud) | **Voltage Divider / Level Shifter** -> ESP32 `GPIO 16` (`RX2`) |
| `D5` | Servo PWM — Head Rotation | Head Servo Signal (Orange/Yellow) |
| `D6` | Servo PWM — Mouth Jaw | Mouth Servo Signal (Orange/Yellow) |
| `D9` | Servo PWM — Eye Left/Right | Eye L/R Servo Signal (Orange/Yellow) |
| `D10` | Servo PWM — Eye Up/Down | Eye U/D Servo Signal (Orange/Yellow) |
| `5V` | 5V Logic Power | Regulated 5V rail (or USB during testing) |
| `GND` | Ground | **Common Ground** with ESP32, Servos, and External 5V PSU |

*(Hardware `D0`/`D1` remain completely free for USB Serial Monitor debugging and sketch upload.)*

---

## 6. Servo Motor Pin Mapping

| Servo Role | UNO Pin | Wire Colors (Typical) | Safe Angle Range in Firmware |
| :--- | :---: | :--- | :--- |
| **Eye Left / Right** | `D9` | Signal: Orange/Yellow, `+5V`: Red, `GND`: Brown/Black | `60°` – `120°` (Center `90°`) |
| **Eye Up / Down** | `D10` | Signal: Orange/Yellow, `+5V`: Red, `GND`: Brown/Black | `65°` – `115°` (Center `90°`) |
| **Mouth Movement** | `D6` | Signal: Orange/Yellow, `+5V`: Red, `GND`: Brown/Black | `85°` Closed – `125°` Open |
| **Head Rotation** | `D5` | Signal: Orange/Yellow, `+5V`: Red, `GND`: Brown/Black | `45°` – `135°` (Center `90°`) |

> **Warning:** Powering 4 servos directly from the Arduino UNO `5V` pin while on USB will cause brownouts and microcontroller resets. Always power servo `Red (+)` wires from an **external 5V ≥ 3A DC power supply** sharing a **common `GND`** with the UNO and ESP32.

---

## 7. ESP32 Microphone Connections (INMP441 -> `I2S_NUM_0`)

- `INMP441 VDD` -> `ESP32 3V3` (3.3V regulated output)
- `INMP441 GND` -> `ESP32 GND`
- `INMP441 L/R` -> `ESP32 GND` *(Must not be left floating; floating causes unpredictable L/R slot switching)*
- `INMP441 SCK` -> `ESP32 GPIO 26`
- `INMP441 WS`  -> `ESP32 GPIO 25`
- `INMP441 SD`  -> `ESP32 GPIO 33`

---

## 8. ESP32 Amplifier Connections (MAX98357A -> `I2S_NUM_1`)

- `MAX98357A VIN` -> `5V Rail`
- `MAX98357A GND` -> `Common GND`
- `MAX98357A BCLK` -> `ESP32 GPIO 27`
- `MAX98357A LRC`  -> `ESP32 GPIO 14`
- `MAX98357A DIN`  -> `ESP32 GPIO 22`
- `MAX98357A SD`   -> `ESP32 GPIO 21` *(Firmware pulls HIGH while speaking and LOW while listening to eliminate hiss and acoustic feedback)*
- `MAX98357A GAIN` -> Unconnected (9 dB) or `GND` (12 dB)

---

## 9. Speaker Connections

- Connect the speaker's positive lead (`+`) to the **`+`** terminal of MAX98357A's screw block.
- Connect the speaker's negative lead (`-`) to the **`-`** terminal of MAX98357A's screw block.
- **Never** connect speaker `-` to system `GND` — MAX98357A uses a filterless Bridge-Tied Load (BTL) output; shorting `-` to `GND` will permanently damage the IC.

---

## 10. ESP32-to-UNO UART Connections

| ESP32 Pin | Direction | Interface / Protection | Arduino UNO Pin |
| :--- | :---: | :--- | :--- |
| `GPIO 17 (TX2)` | `-->` | Direct wire (`3.3V` is above ATmega328P `3.0V` HIGH threshold) | `Pin 2 (RX)` |
| `GPIO 16 (RX2)` | `<--` | **3.3V Level Shifter OR 1kΩ + 2kΩ Voltage Divider** | `Pin 3 (TX)` |

---

## 11. Logic-Level Shifting (3.3V ESP32 vs 5V Arduino UNO)

- **ESP32 GPIOs operate strictly at 3.3V.**
- **Arduino UNO R3 GPIOs output 5.0V.**
- **NEVER connect Arduino UNO `TX (Pin 3)` directly to ESP32 `RX2 (GPIO 16)`!** Feeding 5V directly into an ESP32 GPIO overstresses the ESD protection diodes and can permanently burn out the UART pin or ESP32 SoC.
- **Required Voltage Divider (if not using a 4-channel I2C/UART level shifter module):**
  ```text
  UNO Pin 3 (TX, 5V) ──[ 1kΩ ]──┬──> ESP32 GPIO 16 (RX2, ~3.33V)
                                  │
                               [ 2kΩ ]
                                  │
                                 GND
  ```
  Formula: `V_out = 5.0V * 2kΩ / (1kΩ + 2kΩ) = 3.33V` (safe for ESP32!).

---

## 12. Power Supply Requirements

- **ESP32 DevKit V1**: 5V @ ≥ 500 mA peak (Wi-Fi TX bursts draw up to ~350–450 mA).
- **MAX98357A + 4Ω 3W Speaker**: 5V @ up to 800 mA peak on loud speech.
- **4× SG90/MG90S Servos**: 5V @ 1.5A–2.5A combined peak when moving simultaneously.
- **Recommended Supply**: One regulated **5V 4A DC power supply** (or separate 5V 3A servo supply + USB power for ESP32/UNO), with a **470µF–1000µF electrolytic capacitor** across the servo `5V` and `GND` rails to absorb servo inrush spikes.

---

## 13. Common-Ground Explanation

Even if you power the ESP32 via USB, the UNO via USB, and the servos via an external 5V brick, **all `GND` lines MUST be tied together** at a common ground bus. Without a shared ground reference, UART serial signals (`TX`/`RX`), I2S clocks, and servo PWM pulses have no common `0V` baseline, resulting in garbled serial data, silent audio, and jittering servos.

---

## 14. Complete Connection Tables

### Master ESP32 DevKit V1 GPIO Table

| ESP32 GPIO | Connected Module & Pin | Peripheral / Signal |
| :---: | :--- | :--- |
| `3V3` | INMP441 `VDD` | 3.3V Mic Power |
| `GND` | Common Ground Bus | Reference 0V |
| `GPIO 26` | INMP441 `SCK` | `I2S_NUM_0` BCLK |
| `GPIO 25` | INMP441 `WS` | `I2S_NUM_0` LRCLK |
| `GPIO 33` | INMP441 `SD` | `I2S_NUM_0` Data In |
| `GPIO 27` | MAX98357A `BCLK` | `I2S_NUM_1` BCLK |
| `GPIO 14` | MAX98357A `LRC` | `I2S_NUM_1` LRCLK |
| `GPIO 22` | MAX98357A `DIN` | `I2S_NUM_1` Data Out |
| `GPIO 21` | MAX98357A `SD` | Amplifier Mute Control |
| `GPIO 17` | Arduino UNO `D2` | `UART2 TX` -> UNO `RX` |
| `GPIO 16` | Divider Midpoint (from UNO `D3`) | `UART2 RX` <- UNO `TX` (3.3V max) |

---

## 15. ASCII Circuit Diagram

```text
                       +-----------------------------------+
                       |        ESP32 DevKit V1            |
                       |         (3.3V Logic)              |
                       +-----------------------------------+
  INMP441 (3.3V)       |                                   |  MAX98357A (5V VIN)
  +------------+       |                                   |  +----------------+
  | VDD -------+------>| 3V3                       GPIO 27 |->| BCLK           |
  | GND -------+---+   |                           GPIO 14 |->| LRC       (+) -+--> Speaker (+)
  | L/R -------+---+   |                           GPIO 22 |->| DIN       (-) -+--> Speaker (-)
  | SCK <------+-------+ GPIO 26                   GPIO 21 |->| SD (Mute)      |
  | WS  <------+-------+ GPIO 25                           |  | GND -----------+---+
  | SD  -------+------>| GPIO 33                           |  +----------------+   |
  +------------+   |   |                                   |                       |
                   |   | GPIO 17 (TX2)                     |                       |
                   |   |   |                               |                       |
                   |   |   +---------------------> D2 (RX) |  +----------------+   |
                   |   |                           D3 (TX) |  | Arduino UNO R3 |   |
                   |   | GPIO 16 (RX2)               |     |  |   (5V Logic)   |   |
                   |   |   ^                      [1kΩ]    |  |                |   |
                   |   |   |                         |     |  | D9  --> Eye L/R|   |
                   |   |   +-------------------------+     |  | D10 --> Eye U/D|   |
                   |   |                             |     |  | D6  --> Mouth  |   |
                   |   |                          [2kΩ]    |  | D5  --> Head   |   |
                   |   |                             |     |  +----------------+   |
                   |   | GND ------------------------+-----+------- Common GND <---+
                   +---+-------------------------------------------+
```

---

## 16. Mermaid Wiring Diagram

```mermaid
flowchart TB
    subgraph ESP32["ESP32 DevKit V1 (3.3V Logic)"]
        E3V3["3V3"]
        EGND["GND"]
        G26["GPIO 26 (I2S0 SCK)"]
        G25["GPIO 25 (I2S0 WS)"]
        G33["GPIO 33 (I2S0 SD)"]
        G27["GPIO 27 (I2S1 BCLK)"]
        G14["GPIO 14 (I2S1 LRC)"]
        G22["GPIO 22 (I2S1 DIN)"]
        G21["GPIO 21 (SD Mute)"]
        G17["GPIO 17 (TX2)"]
        G16["GPIO 16 (RX2)"]
    end

    subgraph MIC["INMP441 Mic (3.3V)"]
        MVDD["VDD"]
        MGND["GND & L/R"]
        MSCK["SCK"]
        MWS["WS"]
        MSD["SD"]
    end

    subgraph AMP["MAX98357A Amp (5V)"]
        AVIN["VIN (5V)"]
        AGND["GND"]
        ABCLK["BCLK"]
        ALRC["LRC"]
        ADIN["DIN"]
        ASD["SD"]
        SPK["Speaker + / -"]
    end

    subgraph UNO["Arduino UNO R3 (5V Logic)"]
        UD2["D2 (RX)"]
        UD3["D3 (TX 5V)"]
        UD9["D9 (Eye L/R)"]
        UD10["D10 (Eye U/D)"]
        UD6["D6 (Mouth)"]
        UD5["D5 (Head)"]
    end

    DIV["1kΩ + 2kΩ Voltage Divider<br/>5V -> 3.33V"]
    PSU["External 5V >= 3A PSU"]

    E3V3 --> MVDD
    G26 --> MSCK
    G25 --> MWS
    MSD --> G33

    G27 --> ABCLK
    G14 --> ALRC
    G22 --> ADIN
    G21 --> ASD
    AMP --> SPK

    G17 --> UD2
    UD3 --> DIV --> G16

    PSU --> AVIN
    PSU -->|"5V Servo Power Rail"| UD9
    EGND --- MGND --- AGND --- PSU
```

---

## 17. I2S Microphone Explanation

The **INMP441** is a bottom-port digital MEMS microphone communicating via standard Philips I2S on ESP32's **`I2S_NUM_0`** peripheral in Master RX mode:
- Sampling rate: **16,000 Hz**
- Bit format: **32-bit I2S frames** carrying 24-bit signed audio data
- Firmware applies a `+12 dB` bit-shift (`>> 14`), DC offset removal, and 16-bit clamping (`int16_t`) before running Voice Activity Detection (VAD) and streaming `pcm_s16le` chunks over WebSocket.

---

## 18. I2S Speaker Explanation

The **MAX98357A** is a digital I2S Class-D mono amplifier running on ESP32's completely separate **`I2S_NUM_1`** peripheral in Master TX mode:
- Because `I2S_NUM_0` (RX) and `I2S_NUM_1` (TX) are independent hardware DMA peripherals on ESP32-WROOM-32, there is **zero I2S driver ownership conflict**.
- The server transcodes Edge TTS speech into `16000 Hz, 16-bit signed mono PCM`, which the ESP32 writes directly to `i2s_write(I2S_NUM_1, ...)` with no MP3 decoding overhead on the microcontroller.

---

## 19. ESP32 Firmware Pin Definitions

Located in [`firmware/esp32_brain/config.h`](./firmware/esp32_brain/config.h):

```c
#define MIC_I2S_PORT      I2S_NUM_0
#define MIC_I2S_SCK_PIN   26
#define MIC_I2S_WS_PIN    25
#define MIC_I2S_SD_PIN    33

#define SPK_I2S_PORT      I2S_NUM_1
#define SPK_I2S_BCLK_PIN  27
#define SPK_I2S_LRC_PIN   14
#define SPK_I2S_DIN_PIN   22
#define SPK_SD_MUTE_PIN   21

#define UNO_UART_RX_PIN   16
#define UNO_UART_TX_PIN   17
```

---

## 20. Arduino Firmware Configuration

Located in [`firmware/arduino_motion/arduino_motion.ino`](./firmware/arduino_motion/arduino_motion.ino):
- Uses built-in `Servo.h` and `SoftwareSerial.h` at `9600` baud on Pins `2` (RX) and `3` (TX).
- Mechanical angle limits (`EYE_LR_MIN/MAX`, `EYE_UD_MIN/MAX`, `MOUTH_CLOSED/OPEN`, `HEAD_MIN/MAX`) can be tuned at the top of the sketch to match your physical 3D-printed/mechanical linkages without exceeding servo stall limits.

---

## 21. Library Installation

Install these exact tested versions in Arduino IDE:

1. **ESP32 Board Core**: **esp32 by Espressif Systems v2.0.17** (via Boards Manager).  
   *(Note: Core v2.0.17 uses `<driver/i2s.h>` natively and is 100% compatible with `Links2004/WebSockets`. If using Core 3.x, legacy `<driver/i2s.h>` emits deprecation warnings unless migrated to `ESP_I2S.h`.)*
2. **WebSockets**: **WebSockets by Markus Sattler (Links2004) v2.4.1** (via Library Manager).
3. **ArduinoJson**: **ArduinoJson by Benoit Blanchon v7.2.0** (or any v7.x, via Library Manager).
4. **Arduino UNO Libraries**: `Servo` and `SoftwareSerial` (both pre-installed with Arduino AVR Boards core).

---

## 22. Arduino IDE Setup

- **For ESP32**:
  - Board: `DOIT ESP32 DEVKIT V1`
  - Upload Speed: `921600` (drop to `115200` if upload fails)
  - Flash Frequency: `80MHz`
  - Partition Scheme: `Default 4MB with spiffs`
- **For Arduino UNO**:
  - Board: `Arduino Uno`
  - Port: Select the UNO's USB COM port.

---

## 23. Firmware Upload

1. Open `firmware/arduino_motion/arduino_motion.ino` -> select `Arduino Uno` -> click **Upload**.
2. Open `firmware/esp32_brain/esp32_brain.ino` -> edit `config.h` (see Sections 25–27) -> select `DOIT ESP32 DEVKIT V1` -> click **Upload** (hold `BOOT` button if serial sync stalls).

---

## 24. Hardware Testing

1. **UNO Servo Test**: Open Arduino Serial Monitor at `115200` baud and type `HEAD_NOD`, `SPEAK_START`, `SPEAK_STOP`, `IDLE`. Verify smooth servo motion without binding.
2. **ESP32 Audio & Network Test**: Open ESP32 Serial Monitor at `115200` baud. Confirm:
   - `[I2S] INMP441 microphone initialized on I2S_NUM_0`
   - `[I2S] MAX98357A amplifier initialized on I2S_NUM_1`
   - `[WIFI] Connected! IP=...`
   - `[WS] Authenticated! Continuous listening active.`
3. Speak clearly ~30–50 cm from the INMP441. Confirm `[VAD] Speech started` -> `[VAD] Speech ended` -> `[TTS] Receiving response` -> speaker playback -> `[TTS] Playback completed. Resuming microphone listening.`

---

## 25. Wi-Fi Configuration

In `firmware/esp32_brain/config.h`:

```c
#define WIFI_SSID     "YourWiFiNetworkName"
#define WIFI_PASSWORD "YourWiFiPassword"
```
*(ESP32 supports 2.4 GHz 802.11 b/g/n Wi-Fi only—do not use a 5 GHz-only SSID.)*

---

## 26. Server URL Configuration

In `firmware/esp32_brain/config.h`:

- **Production on Render (WSS/TLS)**:
  ```c
  #define USE_SSL     1
  #define SERVER_HOST "ai-robot-v2-backend.onrender.com"
  #define SERVER_PORT 443
  ```
- **Local LAN Testing (WS)**:
  ```c
  #define USE_SSL     0
  #define SERVER_HOST "192.168.1.50"
  #define SERVER_PORT 8000
  ```

---

## 27. Device Authentication Configuration

1. Open the React Dashboard -> **Devices** -> **Register Device**.
2. Enter `esp32-robot-01` (or your chosen ID) and select **ESP32 Hardware**.
3. Copy the generated `ahr_dev_...` token into `firmware/esp32_brain/config.h`:
   ```c
   #define DEVICE_ID        "esp32-robot-01"
   #define DEVICE_API_TOKEN "ahr_dev_paste_generated_token_here"
   ```

---

## 28. End-to-End Hardware-to-Server Workflow

1. Power on the 5V servo PSU and ESP32/UNO.
2. ESP32 connects to 2.4 GHz Wi-Fi and opens `/ws/device/esp32-robot-01` using `X-Device-Token`.
3. Dashboard immediately shows `esp32-robot-01` as **ONLINE** (`ESP32` badge).
4. INMP441 continuously samples speech (`I2S_NUM_0`). VAD detects speech, streams PCM binary chunks to FastAPI, and stops after 1.2s of silence.
5. ESP32 sends `HEAD_NOD` to UNO while waiting for FastAPI (`STT -> Gemini -> Edge TTS`).
6. FastAPI streams `tts_start` + PCM binary chunks (`I2S_NUM_1`). ESP32 unmutes MAX98357A (`GPIO 21 HIGH`), sends `SPEAK_START` to UNO (mouth servo animates), and plays speech through the speaker.
7. On `tts_end`, ESP32 mutes MAX98357A (`GPIO 21 LOW`), sends `SPEAK_STOP` + `IDLE` to UNO, reports `playback_status: completed`, waits 350 ms echo-guard delay, and automatically resumes listening.

---

## 29. Common Wiring Mistakes

1. **Powering INMP441 with 5V**: Destroys the microphone; always use **3.3V**.
2. **Leaving INMP441 `L/R` floating**: Causes silence or garbled alternating channel noise; tie `L/R` firmly to `GND`.
3. **Connecting UNO `TX` directly to ESP32 `GPIO 16`**: Risks permanent 5V damage to ESP32; always use the `1kΩ + 2kΩ` voltage divider or level shifter.
4. **Grounding MAX98357A Speaker `-` terminal**: Shorts the Class-D BTL output; connect speaker leads strictly to `+` and `-`.
5. **Drawing servo current from UNO 5V USB**: Causes constant UNO/ESP32 brownout resets.
6. **Forgetting common `GND`**: Breaks UART and I2S signaling completely.

---

## 30. Troubleshooting

- **Microphone records silence or static**: Verify `L/R` is connected to `GND`, `VDD` is `3.3V`, and `SCK/WS/SD` match `26/25/33`.
- **VAD triggers constantly in noisy room**: Increase `VAD_NOISE_MARGIN` (e.g., `500`) or `VAD_MIN_THRESHOLD` (e.g., `750`) in `config.h`.
- **Speaker plays nothing**: Check `GPIO 21 -> SD` wiring, `5V` on `MAX98357A VIN`, and verify `BCLK/LRC/DIN` on `27/14/22`.
- **Servos jitter when idle**: Ensure common ground, add a `1000µF` capacitor across the external 5V servo rail, and verify mechanical linkage doesn't bind at min/max angles.
- **ESP32 fails to connect to Render (`USE_SSL = 1`)**: Confirm `SERVER_HOST` has no `https://` prefix and no trailing slash, and `SERVER_PORT` is `443`.

---

## 31. Safety Precautions

- Never hot-plug or rewire I2S, UART, or power lines while circuits are energized.
- Double-check polarity before connecting external 5V DC power supplies.
- Disconnect servo linkages during initial firmware angle calibration so a servo hitting a mechanical hard stop cannot strip gears or overheat.
- Do not drive a 4Ω speaker above its rated wattage; keep MAX98357A `GAIN` at default (floating / 9 dB) for initial tests.
