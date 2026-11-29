# Phantom Defense: 360° haptics demo

You stay at the centre of an arena. A vibration tells you where a drone is, and you turn to find it and shoot. The full specification and its recorded decisions are in [phantom_defense_overview.md](phantom_defense_overview.md).

**Status (29 Nov 2026):** the six-motor headband is built (see *Hardware as built* below). The serial handshake (`READY,6`, `ACK`, `STOPPED`, `ERR,<n>,stale_seq`) and one HW-517 channel were bench-tested on the board. The firmware in `firmware/` was updated afterwards to match the as-built wiring (M6 on GPIO 23); flash this version before the demo.

Haptic cues come from the positions of drones the game already knows about. **The project does not detect or localize sound.**

## Requirements

- Windows, with Godot **4.7.2-stable** at `C:\Godot\` (set `GODOT` to use another path).
- Python 3.12. The simulator uses only the standard library.
- Serial hardware needs pyserial: `python -m pip install -r bridge/requirements.txt`.

## Run

```bat
run_demo.bat              :: simulator bridge, then the game
run_demo.bat fake         :: serial code path against an in-process fake device
run_demo.bat serial --port COM5
run_demo.bat simulator --profile eight
```

To start the two parts by hand, run `python bridge/main.py --backend simulator` first, then open `game/` in Godot or run `C:\Godot\Godot_v4.7.2-stable_win64.exe --path game`. The game also runs without the bridge; the HUD then shows **bridge unavailable**.

The game opens on a **title screen**. **Start guided demo** runs scenarios 1 → 2 → 3 → 4, each with an intro card (what to do, what to feel), play, then a results screen with **Next**. The scenario list starts any scenario with its intro card; keys 1–5 start one directly from anywhere.

Haptics are **off at startup**. Press **E** to enable them. An amber **HAPTICS OFF · PRESS E** strip stays on screen until you do.

## Controls

| Key | Action |
|---|---|
| Mouse / left click | Turn and look / shoot (in the trial: submit a direction) |
| 1 | Hidden target (stationary) |
| 2 | Orbiting target |
| 3 | Approaching target (hidden) |
| 4 | 60 s survival round |
| 5 | Direction trial (24 targets, invisible, logged; widget forced off) |
| Shift + 5 | Practice trial (8 targets, widget shown, true direction shown after each click; also on the title screen) |
| E / S | Enable haptics / stop haptics immediately |
| M | Switch between nearest-motor (default) and interpolated-motor output |
| H | Toggle hidden mode and restart the scenario |
| F1 | Haptics widget: off → motors only → full debug (drone dots, selected bearing, telemetry). Ignored in both trials |
| Esc | Pause menu (Resume, Restart, Controls, Title) or resume |
| R | Restart with a new session (haptics turn off) |

The **haptics widget** (bottom right) is a top-down head wearing the headband: the nose marks camera forward and the motors sit where the bridge's layout puts them, growing and glowing with their commanded level. It starts as motors only. In scenarios 1 and 3 on real serial hardware it starts off, so the audience feels rather than reads the cue; F1 still shows it.

When a drone reaches you, every motor buzzes together for about 300 ms (the widget lights all motors red), then the direction cue resumes. The buzz is decided by the bridge and obeys S, the watchdog and arming like any other output.

Trial results are saved as CSV files (`trial_*.csv`, or `practice_*.csv` for the practice version) in `%APPDATA%\Godot\app_userdata\Phantom Defense\trials\`. The results screen shows the exact path when a trial ends. The `practice` column marks practice runs and `dashboard_visible` records whether the widget was on screen at each response (always `false` in the real trial).

## Recovery

- **Output stopped and won't come back:** press **S**, then **E**. The bridge stays disarmed after startup, a new session, a stale or invalid input, a link reconnect, or loss of window focus, until it sees haptics go from disabled to enabled again.
- **ESP32 reset during play** (brownout, usually during the all-motor damage buzz on USB power): the bridge logs `no session (ESP32 reset?)` or a brownout message and sends `HELLO` again by itself. Output stays off until you press **S**, then **E**. If it keeps happening, lower `damage_pulse.level` or use a USB 3 port.
- **"bridge unavailable":** the bridge isn't running, or hasn't sent telemetry in the last 250 ms. Check the bridge console window.
- **"telemetry socket error":** another game instance is already using UDP port 9001.
- **Bridge prints "cannot bind":** another bridge is already using UDP port 9000.

## Checks

```bash
python -m unittest discover -s tests -v                                   # bridge: fixtures, validation, watchdog, serial/fake device
C:/Godot/Godot_v4.7.2-stable_win64_console.exe --headless --path game --script ../tests/verify_directions.gd
C:/Godot/Godot_v4.7.2-stable_win64_console.exe --headless --path game --script ../tests/game_checks.gd
python bridge/main.py &   # then:
C:/Godot/Godot_v4.7.2-stable_win64_console.exe --headless --path game --script ../tests/integration_smoke.gd
```

Both `bridge/` and the game check themselves against the same fixtures in `tests/direction_cases.json`. Headless checks don't replace testing the rendered game by hand or testing on hardware.

## Hardware as built

Classic ESP32 30-pin DevKit (Arduino board **ESP32 Dev Module**, Arduino-ESP32 core **3.x**, built for 3.3.12), powered and driven over one USB cable from the laptop that runs the game and the bridge. ESP32 VIN → slide switch → MP1584 buck set to 3.08 V → +3V motor rail. Every channel is a low-side switch that turns its motor on when the GPIO is high.

| Motor | Angle | Position | Switch | GPIO | Plug pin |
|---|---|---|---|---|---|
| M1 | 0 | forehead centre | HW-517 #1 | 25 | 2 |
| M2 | 60 | front right | HW-517 #2 | 26 | 3 |
| M3 | 120 | back right | 2N2222 #1 | 27 | 4 |
| M4 | 180 | back centre | 2N2222 #2 | 32 | 5 |
| M5 | 240 | back left | 2N2222 #3 | 33 | 6 |
| M6 | 300 | front left | 2N2222 #4 | 23 | 7 |

Plug pin 1 is the shared +3V red wire. Each 2N2222 has 1 kΩ from GPIO to base and 10 kΩ from base to GND; the HW-517 has a built-in TRIG pull-down. Each motor has a 1N5819 flyback diode, band toward +3V.

## Bringing up hardware

1. Flash `firmware/phantom_haptics/phantom_haptics.ino` with board **ESP32 Dev Module** on core 3.x (the sketch refuses to compile on 2.x). Keep the slide switch off until the board is flashed.
2. Open a serial monitor at 115200 baud, newline line ending. Check that `HELLO` returns `READY,6`. Then test **every channel on its own**, for example `H,1,400,255,0,0,0,0,0` for M1 up to `H,6,400,0,0,0,0,0,255` for M6 (sequence numbers must rise; send `HELLO` to reset them). Each should return `ACK,<n>`, run for about 400 ms and stop by itself. Check that `STOP` returns `STOPPED`. Nobody wears the headband until all six pass.
3. Close the serial monitor (it holds the port). Pass the port with `--port COMx`, or set `serial.port` in `bridge/config.json`. On the wearer, confirm that each motor sits where the table above says; fix `channel_map` only if two are swapped.
4. With the wearer, set `channel_min` (startup threshold) and `channel_max` (comfortable cap) per channel; the 2N2222 channels may feel slightly weaker than the HW-517 ones. Then check the damage buzz: six motors at level 1.0 with `total_max` 2.0 give about 0.33 each (PWM 85), so confirm all six start, and that the ESP32 doesn't reset.
5. Run `run_demo.bat serial --port COMx`. The dashboard should show `serial ready` and an advancing ACK sequence. An ACK means the firmware accepted a frame; it doesn't prove that a motor vibrated.

## Known limitations

- Bench-verified so far: the serial handshake and one HW-517 channel (GPIO 25). Not yet verified: the 2N2222 channels, all six motors together on USB power, and how the motors feel. The firmware uses the core's default `analogWrite()` PWM (8-bit, about 1 kHz).
- No export yet, because the Godot export templates aren't installed. `game/export_presets.cfg` is ready; install the templates for 4.7.2, then export to `game/export/phantom_defense.exe`. `run_demo.bat` uses the export once it exists.
- The haptic reference is camera yaw, not your physical head orientation.
- Interpolated output blends the commanded levels of two motors. Whether wearers feel a position between the motors has to be measured with the trial.
