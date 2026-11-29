"""Generates the plots and measured numbers used in the paper.

Run from the repo root:  python paper/scripts/make_figures.py
Latency and watchdog measurements start their own bridge processes on ports
9200-9203, so a running game or bridge on 9000/9001 is not disturbed.
Writes PDFs into paper/figures/ and the numbers into paper/figures/measurements.json.
"""

from __future__ import annotations

import json
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bridge"))
from haptics import map_bearing, select_target, strength_for_distance, Target  # noqa: E402
from main import Bridge, SimulatorOutput, load_config  # noqa: E402

OUT = ROOT / "paper" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
CONFIG = load_config(ROOT / "bridge" / "config.json")
SIX = CONFIG["profiles"]["six"]["motor_angles_deg"]

# One column of an IEEE two-column page is about 3.5 in wide.
COL_W = 3.45
plt.rcParams.update({
    "font.family": "serif", "font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.linewidth": 0.6, "lines.linewidth": 1.1,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})
PALETTE = ["#2a6f97", "#e07a1f", "#3a9d5d", "#c0392b", "#7b5ea7", "#8c6d31", "#555555", "#d4a017"]


# --- 1. motor mapping --------------------------------------------------------

def fig_mapping():
    bearings = np.linspace(0, 360, 721)[:-1]
    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 2.6), sharex=True)
    for ax, mode, title in ((axes[0], "nearest", "(a) nearest motor"), (axes[1], "interpolated", "(b) interpolated motors")):
        levels = np.array([map_bearing(b, SIX, 1.0, mode) for b in bearings])
        for i in range(len(SIX)):
            ax.plot(bearings, levels[:, i], color=PALETTE[i], label=f"M{i + 1}")
        ax.set_ylim(-0.05, 1.08)
        ax.set_ylabel("Level")
        ax.set_title(title, fontsize=8, loc="left", pad=2)
        ax.set_xticks(range(0, 361, 60))
    axes[1].set_xlabel("Target bearing relative to view (deg)")
    axes[0].legend(ncol=6, loc="upper center", bbox_to_anchor=(0.5, 1.42), frameon=False, handlelength=1.2,
                   columnspacing=0.8)
    fig.savefig(OUT / "mapping.pdf")
    plt.close(fig)


# --- 2. distance strength ----------------------------------------------------

def fig_strength():
    s = CONFIG["strength"]
    d = np.linspace(0, 14, 300)
    st = [strength_for_distance(x, s["near_m"], s["far_m"], s["min"], s["max"]) for x in d]
    fig, ax = plt.subplots(figsize=(COL_W, 1.55))
    ax.plot(d, st, color=PALETTE[0])
    ax.axvline(10, color="#999999", ls=":", lw=0.8)
    ax.text(10.2, 0.85, "spawn radius\n10 m", fontsize=6.5, color="#555555")
    ax.axvline(1, color="#999999", ls=":", lw=0.8)
    ax.text(1.2, 0.35, "contact\n1 m", fontsize=6.5, color="#555555")
    ax.set_xlabel("Horizontal distance to selected target (m)")
    ax.set_ylabel("Cue strength")
    ax.set_ylim(0, 1.05)
    fig.savefig(OUT / "strength.pdf")
    plt.close(fig)


# --- 3. threat selection with and without hysteresis -------------------------

def fig_selection():
    """Two drones approach at slightly different speeds; their times to
    contact cross repeatedly because one has a speed wobble."""
    t = np.arange(0, 6, 0.05)
    ttc_a = 6.5 - t
    ttc_b = 6.4 - t + 0.35 * np.sin(2 * np.pi * t / 1.3)
    picked_h, picked_n = [], []
    current = None
    for a, b in zip(ttc_a, ttc_b):
        targets = [Target("A", 90.0, a * 1.5 + 1, max(a, 0)), Target("B", 250.0, b * 1.5 + 1, max(b, 0))]
        sel = select_target(targets, current)
        current = sel.id
        picked_h.append(0 if sel.id == "A" else 1)
        picked_n.append(0 if a <= b else 1)
    sw_h = int(np.sum(np.abs(np.diff(picked_h))))
    sw_n = int(np.sum(np.abs(np.diff(picked_n))))
    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 2.3), sharex=True, gridspec_kw={"height_ratios": [2, 1.2]})
    axes[0].plot(t, ttc_a, color=PALETTE[0], label="drone A")
    axes[0].plot(t, ttc_b, color=PALETTE[1], label="drone B")
    axes[0].set_ylabel("Time to contact (s)")
    axes[0].legend(frameon=False, loc="upper right")
    axes[1].step(t, np.array(picked_n) + 0.06, where="post", color="#999999", label=f"min TTC only ({sw_n} switches)")
    axes[1].step(t, picked_h, where="post", color=PALETTE[3], label=f"with 20% hysteresis ({sw_h} switches)")
    axes[1].set_yticks([0, 1], ["A", "B"])
    axes[1].set_ylim(-0.3, 2.7)
    axes[1].set_xlabel("Time (s)")
    axes[1].set_ylabel("Selected")
    axes[1].legend(frameon=False, loc="upper left", ncol=1, fontsize=6.5)
    fig.savefig(OUT / "selection.pdf")
    plt.close(fig)
    return {"switches_hysteresis": sw_h, "switches_naive": sw_n}


# --- 4. in-process bridge cost ----------------------------------------------

def snapshot(seq, session="bench", enabled=True, n_targets=6, damage=0):
    targets = [{"id": f"d{i}", "bearing_deg": (i * 53.0) % 360, "distance_m": 3.0 + i,
                "time_to_contact_s": (2.0 + i) / 1.5} for i in range(n_targets)]
    return json.dumps({"schema_version": 1, "type": "threat_snapshot", "session_id": session, "seq": seq,
                       "source": "game_state", "reference_frame": "camera_yaw", "game_state": "playing",
                       "haptics_enabled": enabled, "haptic_mode": "interpolated", "targets": targets,
                       "damage_count": damage}, separators=(",", ":")).encode()


def bench_bridge(n=20000):
    profile = CONFIG["profiles"]["six"]
    bridge = Bridge(CONFIG, profile, SimulatorOutput(6))
    now = 0.0
    bridge.handle_datagram(snapshot(0, enabled=False), now)
    payloads = [snapshot(i) for i in range(1, n + 1)]
    times = []
    for i, p in enumerate(payloads):
        now += 0.05
        t0 = time.perf_counter_ns()
        bridge.handle_datagram(p, now)
        bridge.tick(now)
        times.append((time.perf_counter_ns() - t0) / 1000.0)
    return {"bridge_us_median": statistics.median(times), "bridge_us_p99": float(np.percentile(times, 99)),
            "bridge_us_max": max(times), "datagram_bytes_6_targets": len(payloads[0])}


# --- 5. end-to-end UDP loop against a real bridge process ---------------------

def start_bridge(backend, listen, telem):
    cfg = json.loads((ROOT / "bridge" / "config.json").read_text())
    cfg["network"]["listen_port"] = listen
    cfg["network"]["telemetry_port"] = telem
    tmp = Path(tempfile.mkdtemp()) / "config.json"
    tmp.write_text(json.dumps(cfg))
    proc = subprocess.Popen([sys.executable, str(ROOT / "bridge" / "main.py"), "--backend", backend,
                             "--config", str(tmp)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    return proc


def open_sockets(listen, telem):
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", telem))
    rx.setblocking(False)
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        rx.ioctl(socket.SIO_UDP_CONNRESET, False)
    return tx, rx, ("127.0.0.1", listen)


def drain(rx):
    out = []
    while True:
        try:
            data, _ = rx.recvfrom(65535)
        except (BlockingIOError, ConnectionResetError):
            return out
        out.append((time.perf_counter(), json.loads(data)))


def measure_loop(backend, listen, telem, seconds=30.0):
    """Game-side view: time from sending snapshot k until the first telemetry
    echoing input_seq >= k with nonzero commanded output."""
    proc = start_bridge(backend, listen, telem)
    tx, rx, dest = open_sockets(listen, telem)
    session = f"lat_{backend}"
    try:
        tx.sendto(snapshot(0, session, enabled=False, n_targets=1), dest)
        time.sleep(0.1)  # under the 250 ms watchdog, or the bridge disarms
        sent = {}
        lat = []
        seq = 1
        t_end = time.perf_counter() + seconds
        next_send = time.perf_counter()
        while time.perf_counter() < t_end:
            now = time.perf_counter()
            if now >= next_send:
                tx.sendto(snapshot(seq, session, n_targets=1), dest)
                sent[seq] = now
                seq += 1
                next_send += 0.05
            for t_rx, msg in drain(rx):
                k = msg.get("input_seq")
                if msg.get("output_enabled") and k in sent:
                    lat.append((t_rx - sent.pop(k)) * 1000)
                    for old in [s for s in sent if s < k]:
                        sent.pop(old)
            time.sleep(0.0005)
        return lat
    finally:
        proc.terminate()
        tx.close()
        rx.close()


def measure_watchdog(backend, listen, telem, trials=25):
    """Stop sending (simulated game crash) and time until telemetry reports output off."""
    proc = start_bridge(backend, listen, telem)
    tx, rx, dest = open_sockets(listen, telem)
    results = []
    try:
        for trial in range(trials):
            session = f"wd_{backend}_{trial}"
            tx.sendto(snapshot(0, session, enabled=False, n_targets=1), dest)
            seq = 1
            t_end = time.perf_counter() + 0.6
            while time.perf_counter() < t_end:
                tx.sendto(snapshot(seq, session, n_targets=1), dest)
                t_stop = time.perf_counter()  # time of the last snapshot
                seq += 1
                time.sleep(0.05)
            drain(rx)
            off = None
            while time.perf_counter() - t_stop < 1.5 and off is None:
                for t_rx, msg in drain(rx):
                    if msg.get("session_id") == session and not msg.get("output_enabled"):
                        off = (t_rx - t_stop) * 1000
                        break
                time.sleep(0.0005)
            if off is not None:
                results.append(off)
            time.sleep(0.2)
        return results
    finally:
        proc.terminate()
        tx.close()
        rx.close()


def fig_latency(lat_sim, lat_fake):
    fig, ax = plt.subplots(figsize=(COL_W, 1.7))
    for data, color, label in ((lat_sim, PALETTE[0], "simulator backend"), (lat_fake, PALETTE[1], "serial path, emulated device")):
        x = np.sort(data)
        y = np.arange(1, len(x) + 1) / len(x)
        ax.plot(x, y, color=color, label=f"{label} (n={len(x)})")
    ax.axvline(50, color="#999999", ls=":", lw=0.8)
    ax.text(49, 0.3, "one 20 Hz\ntick", fontsize=6.5, color="#555555", ha="right")
    ax.set_xlabel("Snapshot sent $\\rightarrow$ motor command reported (ms)")
    ax.set_ylabel("Cumulative fraction")
    ax.set_ylim(0, 1.02)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=1)
    fig.savefig(OUT / "latency_cdf.pdf")
    plt.close(fig)


def fig_fps():
    # Rendered measurements recorded in progress_update.md (1280x720, V-Sync off, scenario 4).
    labels = ["6 drones\non screen", "6 drones\noff screen", "6 drones\nhidden"]
    lo = [167, 266, 349]
    hi = [189, 266, 349]
    fig, ax = plt.subplots(figsize=(COL_W, 1.55))
    x = np.arange(len(labels))
    ax.bar(x, hi, color=PALETTE[0], width=0.55)
    ax.bar(x[:1], lo[:1], color="#7fb0cf", width=0.55)
    for i, (a, b) in enumerate(zip(lo, hi)):
        ax.text(i, b + 6, f"{a}-{b}" if a != b else f"{b}", ha="center", fontsize=7)
    ax.axhline(60, color=PALETTE[3], ls="--", lw=0.8)
    ax.text(0.5, 68, "60 FPS\ntarget", fontsize=6.5, color=PALETTE[3], ha="center")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Frames per second")
    ax.set_ylim(0, 400)
    fig.savefig(OUT / "fps.pdf")
    plt.close(fig)


def summary(xs):
    return {"n": len(xs), "median": statistics.median(xs), "p95": float(np.percentile(xs, 95)),
            "min": min(xs), "max": max(xs), "mean": statistics.mean(xs)}


def main():
    m = {}
    fig_mapping()
    fig_strength()
    fig_fps()
    m["selection"] = fig_selection()
    m["bridge_cost"] = bench_bridge()
    print("bridge cost", m["bridge_cost"])
    lat_sim = measure_loop("simulator", 9200, 9201)
    lat_fake = measure_loop("fake", 9202, 9203)
    m["loop_simulator_ms"] = summary(lat_sim)
    m["loop_fake_serial_ms"] = summary(lat_fake)
    fig_latency(lat_sim, lat_fake)
    wd_sim = measure_watchdog("simulator", 9200, 9201)
    wd_fake = measure_watchdog("fake", 9202, 9203)
    m["watchdog_simulator_ms"] = summary(wd_sim)
    m["watchdog_fake_serial_ms"] = summary(wd_fake)
    (OUT / "measurements.json").write_text(json.dumps(m, indent=2))
    print(json.dumps(m, indent=2))


if __name__ == "__main__":
    main()
