# PRD: Phantom Defense haptic headband (hardware build)

Version: 28 November 2026. Companion file: `log.md` (progress and remaining work).
Read this file first, then `log.md`, then continue from the "Remaining work" list.

## 1. What this project is

**Phantom Defense** is a first-person defense game in which the player stands at the centre of an arena, and a vibration on the head tells them where an unseen drone is. The player turns the view with the mouse, feels the cue, finds the drone and shoots it.

Two people split the work:

- **A friend built the software** (Godot game, Python bridge, reference ESP32 firmware). Repo: `https://github.com/Aryan886/HaptiGame`. All of it is tested in simulation only.
- **The user builds the hardware**: a headband with six vibration motors, a driver board, an ESP32, and the wiring, then tests and calibrates it against the existing software.

The user has about **2 days** (window started Saturday 28 Nov 2026). The demo date and who judges it are not recorded; ask.

### Demo-day requirement (decided)

A **live demo**: a person wears the headband and plays the game on a Windows laptop, feeling where the drones are. The fallback if hardware fails is `run_demo.bat fake` (software path only) and a recorded backup video.

### Claim boundary (must be respected in anything written or said)

- The project does **not** detect or localize sound. Haptic cues come from the positions of drones the game already knows.
- Vibration conveys direction only. It is **not** vestibular/balance stimulation. **Never** attach electrodes or build any GVS circuit.
- The haptic reference is the virtual camera yaw, not the wearer's physical head orientation (no head tracking).
- Interpolated output (blending two motors) is experimental. Do not claim it creates a perceived position between motors without measuring it.

## 2. System architecture

```
Godot game (Windows) --UDP 127.0.0.1:9000--> Python bridge --USB serial 115200--> ESP32 --> drivers --> 6 coin motors
        ^                                          |
        '------ telemetry UDP 127.0.0.1:9001 ------'
```

- The game never talks to hardware. The bridge picks one threat, converts its bearing into motor levels, and sends full frames.
- Bridge backends: `simulator` (no hardware), `fake` (real serial code against a software firmware model), `serial` (real hardware).
- Repo layout: `game/` (Godot 4.7.2-stable, Compatibility renderer), `bridge/` (`main.py`, `haptics.py`, `serial_output.py`, `fake_device.py`, `config.json`, `requirements.txt`), `firmware/phantom_haptics/phantom_haptics.ino`, `tests/`, `run_demo.bat`, `readme.md`, `phantom_defense_overview.md`, `progress_update.md`.
- Run commands (Windows, from the repo folder):
  - `run_demo.bat` (simulator), `run_demo.bat fake`, `run_demo.bat serial --port COMx`
  - Tests: `python -m unittest discover -s tests -v` (expect 31 passes)
- Game keys: E = enable haptics (off at startup), S = stop immediately, M = nearest/interpolated output, 1-4 scenarios, 5 = direction trial, F1 = haptics widget, Esc = pause, R = restart.
- Godot is expected at `C:\Godot\Godot_v4.7.2-stable_win64.exe` (or set the `GODOT` variable).
- The bridge safety behaviour: output stays off until haptics go disabled-to-enabled; a 250 ms input watchdog; a mismatch between the frame width and firmware channel count is refused. A damage buzz (all motors together, about 300 ms) fires when the player loses health.

## 3. Serial protocol (bridge to ESP32)

Newline-terminated ASCII at 115200 baud.

| Direction | Message | Meaning |
|---|---|---|
| host to device | `HELLO` | Clears output, opens a session. Device replies `READY,6` |
| host to device | `H,<seq>,<duration_ms>,<M1>..<M6>` | One full frame; values 0-255; duration 1-500 ms |
| host to device | `STOP` | Clears all outputs now. Device replies `STOPPED` |
| device to host | `ACK,<seq>` / `ERR,<seq or ->,<reason>` | Frame accepted / rejected |

Firmware rules: outputs start off; each frame expires after its duration; all outputs clear after 500 ms with no valid command; duplicate or stale sequence numbers are rejected and never extend output time. Example: `H,1,150,0,120,0,0,0,0` drives M2 at PWM 120 for 150 ms.

An ACK only means the firmware accepted a frame. It does not prove a motor vibrated.

## 4. Motor layout and mapping

The game's bearing is **clockwise from camera forward**. Motor angles in `bridge/config.json` (profile `six`) are `[0, 60, 120, 180, 240, 300]` with an **identity** `channel_map` `[0,1,2,3,4,5]`. If motors are mounted and wired in this order, no remapping is needed:

| Motor | Angle | Position on the head | Planned driver | GPIO (classic ESP32) |
|---|---|---|---|---|
| M1 | 0 | forehead centre | HW-517 board | 25 |
| M2 | 60 | front right | HW-517 board | 26 |
| M3 | 120 | back right | 2N2222 | 27 |
| M4 | 180 | back centre | 2N2222 | 32 |
| M5 | 240 | back left | 2N2222 | 33 |
| M6 | 300 | front left | 2N2222 | 23 |

Verify every channel individually on the bench anyway, and record any difference in `channel_map`.

The patched firmware selects pins by chip at compile time:
- Classic ESP32 (`ESP32 Dev Module`): `{25, 26, 27, 32, 33, 23}`
- ESP32-S3: `{4, 5, 6, 7, 15, 16}`

## 5. Hardware requirements and parts

### 5.1 Controller (confirmed)
- ESP32 "ESP32 Dev Module" (classic ESP32, inferred from a successful upload with that board selected; confirm the shield marking, e.g. ESP32-WROOM-32). The user first said "ESP32-S3", then corrected it.
- Arduino-ESP32 core **3.3.12** installed (`analogWrite()` needs core 3.x).
- The patched firmware compiled (281,939 bytes, 21% flash) and passed the serial handshake tests on the board.

### 5.2 Switching and power parts
| Part | Status |
|---|---|
| 2 x HW-517 dual-MOSFET trigger-switch boards (sold as "2 CH"; photos show **one channel per board**: one VIN+/VIN- block, one OUT+/OUT- block, one GND and one TRIG/PWM pin) | owned |
| MP1584 buck converter | owned; output **set to 3.08 V** with nothing connected |
| 6 x coin/pancake ERM motors, about 3 V, 60-100 mA | owned |
| 1 x Schottky diode (marked W5819, likely 1N5819) | owned (6 are needed in total) |
| Multimeter | owned; the user is a beginner with it |
| Soldering iron | owned; the user has soldered before |
| Power bank or 5 V USB supply (separate from the laptop) | owned |
| 5 x 2N2222 transistors | bought by the friend (instead of IRLZ44N) |
| Diodes (5+ more), 10 kΩ resistors (8), 220 Ω or 330-470 Ω resistors, slide switch (at least 1 A), perfboard, female headers, 8-core ribbon cable (1.5-2 m), jumpers, breadboard, heat-shrink, tape, velcro, hot glue, cuttable USB cable or breakout | **unconfirmed; check what the friend actually bought** |
| AO3400A breakouts | **not owned** (the user first said they had them, then corrected) |

Do **not** use IRF520/IRF540 modules or bare IRF540: they are not logic-level and will barely turn on at 3.3 V.

### 5.3 Electrical design

Power chain: power bank 5 V, then a slide switch (physical cut-off), then the MP1584 (3.0 V), then the shared +3 V motor rail.

- **Common ground:** ESP32 GND, MP1584 GND, every HW-517 GND, every transistor emitter must be joined.
- **Per-channel low-side switching, 2N2222:** GPIO, then a base resistor (220-470 Ω, 330 Ω ideal), then Base; 10 kΩ from Base to GND; Emitter to GND; Collector to motor −; motor + to the +3 V rail. A diode across the motor with the band (cathode) on the +3 V side. Pinout varies by manufacturer: the common TO-92 PN2222A is E-B-C with the flat face toward you, but verify against the datasheet. If a channel does not buzz, try swapping C and E.
- **Per-channel, HW-517:** GPIO to TRIG/PWM, ESP32 GND to the board's GND, rail to VIN+/VIN−, motor across OUT+/OUT−. **Unverified:** which output terminal is the switched one (do a continuity check with power off: the pair that beeps is the always-connected side), and whether the board works with a 3 V supply (its usual spec is 5 V and above; test it).
- **Diodes at the controller board, not at the motors:** across each output pin pair at the headband connector, cathode toward +3 V.
- Expect the 2N2222 channels to deliver about 2.8 V (about 0.2 V drop) versus about 3.0 V on the HW-517 channels; trim with `channel_max`.
- Keep `channel_max` at 1.0 with a 3 V rail (the earlier 0.6 advice applied only to a 5 V rail). Re-check the rail voltage under load.
- A power bank may switch off at very low load. Test early; use a USB wall adapter if needed.

### 5.4 Mechanical
- Elastic or fabric sports headband. Motors mounted flat on the **inside**, flat face toward the skin, with tape or glue and a thin fabric layer.
- Wiring harness: **one shared + wire plus six individual return wires (7 wires)**, 8-core ribbon cable, with a connector so the headband can be unplugged. Label every return M1-M6 before mounting.
- Strain-relieve each thin motor lead a few cm from the motor; solder joints get heat-shrink.
- Controller board: ESP32 on female headers, a +3 V rail and a GND rail, four discrete channels, terminals for the HW-517 boards, one 7-pin output connector.

## 6. Software and firmware requirements to complete the hardware

1. Copy the **patched** `phantom_haptics.ino` over `firmware/phantom_haptics/phantom_haptics.ino` in the repo (it must stay in a folder named `phantom_haptics`) and tell the friend. Changes made to the original:
   - pins selected per chip (`CONFIG_IDF_TARGET_ESP32S3` or `CONFIG_IDF_TARGET_ESP32`); the original used `{25, 26, 27, 32, 33, 14}`, and GPIO 14 gives a brief signal at boot, so GPIO 23 replaced it;
   - a compile-time check that the core is 3.x;
   - `LINE_MAX` renamed `LINE_BUF_MAX` (it can clash with a system-header macro).
2. In `bridge/config.json` set `serial.port` to the ESP32's COM port (or pass `--port COMx`). Keep `firmware_channels: 6`.
3. Calibrate `channel_min`, `channel_max` and `total_max` with the wearer; tune `damage_pulse.level` and `duration_ms`.

## 7. Safety requirements

- Never connect motors straight to GPIO pins.
- Physical power cut-off in the motor line.
- Firmware drops all outputs 500 ms after the last valid command; `STOP` works; host crash and cable unplug must silence the motors (test them).
- Do not wear the headband until the bench tests pass.
- Pull-down on every signal line so motors stay off at boot.
- At most two motors active in interpolation, except the brief all-motor damage buzz.

## 8. Acceptance criteria (gates)

| Gate | Test | Status |
|---|---|---|
| A | Repo cloned, `python -m unittest discover -s tests -v` shows 31 passes, `run_demo.bat` and `run_demo.bat fake` open the game | not yet confirmed |
| B | Serial monitor: `HELLO` gives `READY,6`; `H,1,150,0,120,0,0,0,0` gives `ACK,1`; `STOP` gives `STOPPED`; a repeated sequence gives `ERR,<n>,stale_seq` | **passed** |
| C | MP1584 set to about 3.0 V | **done** (3.08 V, no load) |
| D | One HW-517 channel with one motor buzzes on command and stops by itself | pending |
| E | One 2N2222 channel on a breadboard works | pending |
| F | All six channels trigger individually and match the position table | pending |
| G | `run_demo.bat serial --port COMx` shows "serial ready" and advancing ACKs; the game cue reaches the right motor | pending |
| H | Kill the bridge mid-buzz: motors stop within about 500 ms; `S` and unplugging USB both silence them | pending |
| I | Wearer calibration, rehearsal runs, a backup video | pending |

## 9. Risks

| Risk | Mitigation |
|---|---|
| Missing purchased parts | Check the shopping list against what the friend bought before building |
| HW-517 may not work well at 3 V | Test on the bench; if poor, feed it from 5 V and cap its channel with `channel_max` (about 0.6) |
| Transistor pinout wrong | Check the datasheet; swap C/E if a channel is silent |
| Power bank auto-off | Test early; use a wall adapter as a fallback |
| Mounting loosens or wires break | Solder instead of breadboarding, strain relief, heat-shrink |
| Serial reset or handshake issues on Windows | The bridge opens the port with DTR/RTS off and resends `HELLO` for 3 s; test early |
| Software and hardware can't be tested together until late | Run `run_demo.bat fake` as a fallback demo |

## 10. History of corrections (do not repeat these mistakes)

- The HW-517 "2 CH" listing means two MOSFETs on **one** channel.
- The user does **not** own AO3400A boards.
- The board is a classic ESP32, not an S3; the first patched pins (4, 5, 6, 7, 15, 16) were unsafe on the classic chip (GPIO 6-11 are flash pins). The final firmware picks pins per chip.
- The 5 V power bank was replaced as the motor supply by a 3 V buck output, so no PWM cap is needed.

## 11. Open questions

- Demo date, audience and what is judged.
- Which items from the shopping list were actually bought.
- Chip marking on the ESP32 shield; which COM port it uses.
- HW-517: switched terminal, and behaviour at 3 V.
- Whether the friend's repo has any changes since 28 Nov 2026.