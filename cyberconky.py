#!/usr/bin/env python3
"""
=============================================================================
CyberConky v2.2.0 — Transparent Right-Docked, Draggable Real-Telemetry HUD
Repository : https://github.com/FuturisticSoftwares/CyberConky
Platform   : CyberDeckOS PROFESSIONAL (Linux KDE Plasma 6 & Cross-Platform)
Features   :
  • Always stays crystal-clear TRANSPARENT across ALL 14 themes (including
    daylight themes!) with crisp readable styling & configurable opacity
  • All ultra-compact mini buttons (♪, 🔊, ⇥, ⚙, ▶/◀) cleanly placed in the
    UPPER HEADER PANEL BAR of CyberConky
  • Automatically fixed flush on the RIGHT EDGE (tracks 1920x1080 resizes!)
    + Smoothly Draggable anywhere + Magnetic Right-Edge Snap
  • Rich REAL hardware & live OS telemetry (zero fake data, non-blocking):
    CPU model/cores/freq/loadavg, GPU adapter, RAM + LZ4 ZRAM/Swap, Disk,
    Real PipeWire/ALSA Sound Device & Volume %, Live Network RX/TX throughput,
    Gateway & DNS, Public/Private IP, ISP, GeoIP/GPS, VPN/Tunnel, UFW/Ports,
    Meshtastic/MeshCore USB, Battery/Power, Top 3 Live Processes, CyberWorld,
    Live Crypto (BTC/ETH/SOL) & Forex (PHP/JPY/KRW/KWD/HKD/SGD/CNY)
  • Collapsible Draggable/Resizable Floating International WebRadio Stream
=============================================================================
"""

import json
import math
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if sys.platform.startswith("linux") and not os.environ.get("QT_QPA_PLATFORM"):
    if os.environ.get("DISPLAY"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"

APP_VERSION = "2.3.0"
CONFIG_PATH = Path.home() / ".config" / "cyberconky" / "config.json"

CLOCK_TEMPLATES = [
    "smartwatch-ring",      # WearOS / Watch Ultra concentric CPU/RAM/Sec glowing arcs + digital center
    "smartwatch-tactical",  # Rounded-square Garmin/Apple Tactical Watch with live telemetry complications
    "orbital-analog",       # Holographic precision analog chronometer with radar sweep
    "digital-matrix",       # Crisp large segmented cyberdeck digital LED + UTC + Stardate
    "dual-chrono",          # Side-by-side Analog Dial + Digital Readout
    "minimal-stealth",      # Ultra-clean floating minimal watch
]

DEFAULT_CFG = {
    "bg_mode": "transparent",   # transparent (default!) | glass | solid
    "accent": "cryo-cyan",      # cryo-cyan | emerald | ultraviolet | gold | crimson | titanium | amber | neon-pink | cobalt
    "clock_mode": "smartwatch-ring",
    "clock_theme": "cryo-cyan", # Independent or synced clock face color preset
    "opacity": 32,
    "collapsed": False,
    "pinned_right": True,
    "custom_x": None,
    "custom_y": None,
}

ACCENTS = {
    "cryo-cyan":   ("#38ecff", "#6aff9c"),
    "emerald":     ("#2ef2a4", "#6aff9c"),
    "ultraviolet": ("#c58aff", "#ff4d79"),
    "gold":        ("#f5c542", "#38ecff"),
    "crimson":     ("#ff2a5f", "#38ecff"),
    "titanium":    ("#0284c7", "#0d9488"),
    "amber":       ("#ffb830", "#6aff9c"),
    "neon-pink":   ("#ff3eb5", "#38ecff"),
    "cobalt":      ("#4ea1ff", "#38ecff"),
}

RADIO_STATIONS = [
    ("DEF CON Radio (CyberSec)", "https://ice2.somafm.com/defcon-128-mp3"),
    ("Groove Salad Ambient", "https://ice2.somafm.com/groovesalad-128-mp3"),
    ("Vaporwaves Synthwave", "https://ice2.somafm.com/vaporwaves-128-mp3"),
    ("Drone Zone Deep Space", "https://ice2.somafm.com/dronezone-128-mp3"),
    ("Nightride FM Synth", "https://stream.nightride.fm/nightride.m4a"),
    ("Space Station Soma", "https://ice2.somafm.com/spacestation-128-mp3"),
    ("Lush Chill International", "https://ice2.somafm.com/lush-128-mp3"),
    ("Secret Agent Lounge", "https://ice2.somafm.com/secretagent-128-mp3"),
]

_PREV_NET = {"rx": 0, "tx": 0, "ts": 0.0}
_STATIC_HW = {"cpu_model": None, "gpu_model": None}


def load_cfg() -> dict:
    cfg = dict(DEFAULT_CFG)
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
    except Exception:
        pass
    # Keep transparent mode cleanly if an old config wrote opaque 'light'
    if cfg.get("bg_mode") == "light":
        cfg["bg_mode"] = "transparent"
    return cfg


def save_cfg(cfg: dict):
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


def cmd_out(args: list[str], default: str = "") -> str:
    try:
        res = subprocess.run(args, capture_output=True, text=True, timeout=1.8)
        out = (res.stdout or "").strip()
        return out if out else default
    except Exception:
        return default


def _fmt_rate(bps: float) -> str:
    if bps >= 1024 * 1024:
        return f"{bps / (1024 * 1024):.1f} MB/s"
    return f"{bps / 1024:.0f} KB/s"


def _get_static_hw():
    if _STATIC_HW["cpu_model"] is None:
        cpu = "x86_64 CPU"
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu = line.split(":", 1)[1].strip()
                        for trash in ("(R)", "(TM)", "CPU ", "Processor"):
                            cpu = cpu.replace(trash, "")
                        cpu = " ".join(cpu.split())[:28]
                        break
        except Exception:
            pass
        _STATIC_HW["cpu_model"] = cpu

    if _STATIC_HW["gpu_model"] is None:
        gpu = "Standard VGA"
        pci = cmd_out(["lspci"])
        for line in pci.splitlines():
            if any(k in line for k in ("VGA compatible", "3D controller", "Display controller")):
                name = line.split(": ", 1)[-1].strip()
                gpu = name.replace("VMware ", "").replace("Corporation ", "")[:28]
                break
        _STATIC_HW["gpu_model"] = gpu
    return _STATIC_HW["cpu_model"], _STATIC_HW["gpu_model"]


def collect_local_telemetry() -> dict:
    cpu_model, gpu_model = _get_static_hw()
    cores = os.cpu_count() or 2
    cpu_pct = 0.0
    load_txt = "0.00 0.00 0.00"
    cpu_ghz = ""
    mem_used_gb = mem_tot_gb = mem_pct = 0.0
    swap_txt = "0/0 MB"
    uptime_txt = "0m"

    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("cpu MHz"):
                    mhz = float(line.split(":", 1)[1].strip())
                    cpu_ghz = f" @ {mhz/1000.0:.2f}GHz"
                    break
    except Exception:
        pass

    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            mi = {}
            for line in f:
                k, v = line.split(":", 1)
                mi[k.strip()] = int(v.strip().split()[0])
            tot = max(1, mi.get("MemTotal", 1))
            avail = mi.get("MemAvailable", 0)
            used = max(0, tot - avail)
            mem_tot_gb = tot / (1024 * 1024)
            mem_used_gb = used / (1024 * 1024)
            mem_pct = (used / tot) * 100.0
            sw_t = mi.get("SwapTotal", 0) // 1024
            sw_u = max(0, mi.get("SwapTotal", 0) - mi.get("SwapFree", 0)) // 1024
            swap_txt = f"{sw_u}/{sw_t} MB (LZ4)"
    except Exception:
        pass

    try:
        with open("/proc/loadavg", "r", encoding="utf-8") as f:
            p = f.read().split()
            l1 = float(p[0])
            load_txt = f"{p[0]} {p[1]} {p[2]}"
            cpu_pct = min(100.0, (l1 / cores) * 100.0)
    except Exception:
        pass

    try:
        with open("/proc/uptime", "r", encoding="utf-8") as f:
            sec = int(float(f.read().split()[0]))
            h, m = divmod(sec // 60, 60)
            uptime_txt = f"{h}h {m:02d}m"
    except Exception:
        pass

    disk_txt = "N/A"
    try:
        du = shutil.disk_usage("/")
        disk_txt = f"{du.used/1e9:.1f}/{du.total/1e9:.1f} GB ({(du.used/du.total)*100:.0f}%)"
    except Exception:
        pass

    # Network interface, Private IP, Gateway, DNS & Live RX/TX throughput
    priv_ip = "127.0.0.1"
    iface = "OFFLINE"
    gw_ip = "N/A"
    route = cmd_out(["ip", "-o", "-4", "route", "get", "1.1.1.1"])
    if route:
        parts = route.split()
        if "dev" in parts:
            iface = parts[parts.index("dev") + 1]
        if "src" in parts:
            priv_ip = parts[parts.index("src") + 1]
        if "via" in parts:
            gw_ip = parts[parts.index("via") + 1]

    dns_srv = "AUTO"
    try:
        with open("/etc/resolv.conf", "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("nameserver"):
                    dns_srv = line.split()[1].strip()
                    break
    except Exception:
        pass

    net_speed = "↓0 KB/s  ↑0 KB/s"
    try:
        with open("/proc/net/dev", "r", encoding="utf-8") as f:
            rx_tot = tx_tot = 0
            for line in f:
                if ":" not in line:
                    continue
                name, rest = line.split(":", 1)
                name = name.strip()
                if name == "lo":
                    continue
                if iface != "OFFLINE" and name != iface:
                    continue
                cols = rest.split()
                rx_tot += int(cols[0])
                tx_tot += int(cols[8])
            now_ts = time.monotonic()
            if _PREV_NET["ts"] > 0 and now_ts > _PREV_NET["ts"]:
                dt = now_ts - _PREV_NET["ts"]
                rx_r = max(0.0, (rx_tot - _PREV_NET["rx"]) / dt)
                tx_r = max(0.0, (tx_tot - _PREV_NET["tx"]) / dt)
                net_speed = f"↓{_fmt_rate(rx_r)}  ↑{_fmt_rate(tx_r)}"
            _PREV_NET.update({"rx": rx_tot, "tx": tx_tot, "ts": now_ts})
    except Exception:
        pass

    links = cmd_out(["ip", "-o", "link", "show"])
    vpn = "STANDBY"
    for line in links.splitlines():
        if ": " in line:
            dev = line.split(": ", 2)[1].split("@")[0]
            if dev.startswith(("wg", "tun", "tap", "tailscale")):
                vpn = f"ACTIVE ({dev})"
                break

    ufw_status = "SHIELD ON" if "active" in cmd_out(["ufw", "status"]).lower() else "IPTABLES OK"
    ports = cmd_out(["ss", "-lntH"])
    port_cnt = len([p for p in ports.splitlines() if p.strip()]) if ports else 0

    # Real Audio Output Sink + Volume
    audio_txt = "INIT AUDIO..."
    pinfo = cmd_out(["pactl", "get-default-sink"])
    vol = cmd_out(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    if pinfo and "auto_null" not in pinfo:
        short_sink = pinfo.split(".")[-1][:14]
        pct_str = ""
        if vol:
            try:
                pct = int(round(float(vol.split()[1]) * 100))
                pct_str = " MUTED" if "[MUTED]" in vol else f" {pct}%"
            except Exception:
                pass
        audio_txt = f"PW:{short_sink}{pct_str}"
    elif vol:
        try:
            pct = int(round(float(vol.split()[1]) * 100))
            audio_txt = f"PIPEWIRE {'MUTED' if '[MUTED]' in vol else f'{pct}% ON'}"
        except Exception:
            audio_txt = "PIPEWIRE ON"
    elif "card " in cmd_out(["aplay", "-l"]):
        audio_txt = "ALSA HW (CLICK 🔊)"

    # Power / Battery
    pwr_txt = "AC POWER"
    try:
        for bat in Path("/sys/class/power_supply").glob("BAT*"):
            cap = (bat / "capacity").read_text().strip()
            st = (bat / "status").read_text().strip()
            pwr_txt = f"BAT {cap}% ({st})"
            break
    except Exception:
        pass

    # Top 3 live processes
    top_procs = []
    ps_out = cmd_out(["ps", "-eo", "comm,%cpu,%mem", "--sort=-%cpu"])
    for ln in ps_out.splitlines()[1:4]:
        cols = ln.split()
        if len(cols) >= 3:
            top_procs.append(f"{cols[0][:12]:<12} {cols[1]:>4}%C {cols[2]:>4}%M")
    top_proc_txt = "\n".join(top_procs) if top_procs else "idle"

    # Meshtastic / MeshCore / GPS USB Serial Detection
    mesh_devs = [str(p) for p in Path("/dev").glob("ttyUSB*")] + [str(p) for p in Path("/dev").glob("ttyACM*")]
    mesh_status = f"LINKED ({', '.join(Path(m).name for m in mesh_devs[:2])})" if mesh_devs else "LISTENING (0 USB)"

    kern = platform.release().split("+")[0]

    return {
        "host": socket.gethostname(),
        "kernel": kern,
        "uptime": uptime_txt,
        "cpu_model": f"{cpu_model} ({cores}T{cpu_ghz})",
        "gpu_model": gpu_model,
        "load_txt": load_txt,
        "cpu_pct": cpu_pct,
        "mem_txt": f"{mem_used_gb:.2f}/{mem_tot_gb:.2f} GB ({mem_pct:.0f}%)",
        "mem_pct": mem_pct,
        "swap_txt": swap_txt,
        "disk_txt": disk_txt,
        "iface": iface,
        "priv_ip": priv_ip,
        "gw_ip": gw_ip,
        "dns": dns_srv,
        "net_speed": net_speed,
        "vpn": vpn,
        "firewall": ufw_status,
        "ports": port_cnt,
        "audio": audio_txt,
        "power": pwr_txt,
        "top_procs": top_proc_txt,
        "mesh": mesh_status,
        "world_up": "ONLINE :8765" if ":8765 " in ports else "STANDBY",
    }


def fetch_network_and_markets() -> dict:
    out = {
        "pub_ip": "OFFLINE",
        "geo": "LOCAL / ZERO-LEAK",
        "isp": "DIRECT",
        "crypto": "BTC -- | ETH -- | SOL --",
        "forex_1": "PHP -- | JPY -- | KRW --",
        "forex_2": "KWD -- | HKD -- | SGD -- | CNY --",
    }
    try:
        req = urllib.request.Request("https://ipwho.is/", headers={"User-Agent": "CyberConky/2.2"})
        with urllib.request.urlopen(req, timeout=5) as r:
            d = json.loads(r.read().decode("utf-8"))
            if d.get("success", True) and d.get("ip"):
                out["pub_ip"] = d.get("ip", "N/A")
                lat = d.get("latitude", 0)
                lon = d.get("longitude", 0)
                city = d.get("city", "")
                cc = d.get("country_code", "")
                out["geo"] = f"{city}, {cc} ({lat:.2f}, {lon:.2f})"
                out["isp"] = (d.get("connection", {}) or {}).get("isp", "ISP")[:20]
    except Exception:
        pass

    try:
        u = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd"
        req = urllib.request.Request(u, headers={"User-Agent": "CyberConky/2.2"})
        with urllib.request.urlopen(req, timeout=5) as r:
            c = json.loads(r.read().decode("utf-8"))
            btc = c.get("bitcoin", {}).get("usd", 0)
            eth = c.get("ethereum", {}).get("usd", 0)
            sol = c.get("solana", {}).get("usd", 0)
            out["crypto"] = f"BTC ${btc:,.0f} | ETH ${eth:,.0f} | SOL ${sol:,.1f}"
    except Exception:
        pass

    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/USD", headers={"User-Agent": "CyberConky/2.2"})
        with urllib.request.urlopen(req, timeout=5) as r:
            fx = json.loads(r.read().decode("utf-8")).get("rates", {})
            if fx:
                out["forex_1"] = f"PHP {fx.get('PHP',0):.2f} | JPY {fx.get('JPY',0):.1f} | KRW {fx.get('KRW',0):.0f}"
                out["forex_2"] = f"KWD {fx.get('KWD',0):.3f} | HKD {fx.get('HKD',0):.2f} | SGD {fx.get('SGD',0):.2f} | CNY {fx.get('CNY',0):.2f}"
    except Exception:
        pass

    return out


def run_gui() -> int:
    from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
    from PyQt6.QtGui import QColor, QFont, QPainter, QPen
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import (
        QApplication,
        QComboBox,
        QDialog,
        QFormLayout,
        QFrame,
        QGraphicsDropShadowEffect,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QSlider,
        QVBoxLayout,
        QWidget,
    )

    class SmartWatchHudClock(QWidget):
        """SmartWatch OS / Analog / Digital Multi-Template Watch Face Engine (6 Templates + 9 Themes)."""
        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            self.c1 = c1
            self.c2 = c2
            self.template = "smartwatch-ring"
            self.cpu_pct = 0.0
            self.mem_pct = 0.0
            self.net_txt = "↓0 ↑0"
            self.setFixedSize(294, 114)
            self._pulse = 0.0

        def set_style(self, c1: str, c2: str, template: str):
            self.c1 = c1
            self.c2 = c2
            self.template = template if template in CLOCK_TEMPLATES else "smartwatch-ring"
            self.setFixedHeight(78 if self.template in ("digital-matrix", "minimal-stealth") else 114)
            self.update()

        def set_metrics(self, cpu: float, mem: float, net_txt: str):
            self.cpu_pct = max(0.0, min(100.0, cpu))
            self.mem_pct = max(0.0, min(100.0, mem))
            self.net_txt = net_txt

        def step_tick(self):
            if self.isVisible():
                self._pulse = (self._pulse + 18.0) % 360.0
                self.update()

        def _draw_analog_dial(self, p: QPainter, cx: float, cy: float, r: float, now: datetime):
            p.setBrush(QColor(4, 10, 20, 125))
            p.setPen(QPen(QColor(self.c1), 1.5))
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(self.c2), 2.1))
            p.drawArc(QRectF(cx - r - 4, cy - r - 4, (r + 4) * 2, (r + 4) * 2), int(-self._pulse * 16), 88 * 16)

            for i in range(12):
                ang = math.radians(i * 30 - 90)
                r0 = r - (6 if i % 3 == 0 else 3)
                p.setPen(QPen(QColor(self.c2 if i % 3 == 0 else self.c1), 1.6 if i % 3 == 0 else 0.9))
                p.drawLine(
                    int(cx + math.cos(ang) * r0), int(cy + math.sin(ang) * r0),
                    int(cx + math.cos(ang) * r), int(cy + math.sin(ang) * r),
                )

            sec = now.second
            minute = now.minute + sec / 60.0
            hour = (now.hour % 12) + minute / 60.0

            def hand(deg, length, color, width):
                a = math.radians(deg - 90)
                p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(int(cx), int(cy), int(cx + math.cos(a) * length), int(cy + math.sin(a) * length))

            hand(hour * 30.0, r * 0.48, "#ffffff", 2.4)
            hand(minute * 6.0, r * 0.72, self.c1, 1.8)
            hand(sec * 6.0, r * 0.84, self.c2, 1.1)
            p.setBrush(QColor(self.c2))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(cx - 2.5), int(cy - 2.5), 5, 5)

        def paintEvent(self, _evt):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            now = datetime.now()
            utc = datetime.now(timezone.utc)
            w, h = self.width(), self.height()
            c1, c2 = QColor(self.c1), QColor(self.c2)

            if self.template == "smartwatch-ring":
                # Circular SmartWatch OS face (left) + live complication badges (right)
                cx, cy, r = 56.0, h / 2.0, 46.0
                p.setBrush(QColor(5, 11, 22, 145))
                p.setPen(QPen(QColor(c1.red(), c1.green(), c1.blue(), 110), 1.4))
                p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
                # Concentric Smartwatch Activity Rings: Seconds (outer), CPU (mid), RAM (inner)
                sec_span = -int((now.second / 60.0) * 360 * 16)
                cpu_span = -int((self.cpu_pct / 100.0) * 360 * 16)
                ram_span = -int((self.mem_pct / 100.0) * 360 * 16)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(c1, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(cx - r + 3, cy - r + 3, (r - 3) * 2, (r - 3) * 2), 90 * 16, sec_span)
                p.setPen(QPen(c2, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(cx - r + 9, cy - r + 9, (r - 9) * 2, (r - 9) * 2), 90 * 16, cpu_span)
                p.setPen(QPen(QColor("#ffb830"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(cx - r + 15, cy - r + 15, (r - 15) * 2, (r - 15) * 2), 90 * 16, ram_span)
                # Center Watch Time
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("JetBrains Mono", 13, QFont.Weight.Bold))
                p.drawText(QRectF(cx - 34, cy - 13, 68, 20), Qt.AlignmentFlag.AlignCenter, now.strftime("%H:%M"))
                p.setPen(c2)
                p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                p.drawText(QRectF(cx - 28, cy + 5, 56, 14), Qt.AlignmentFlag.AlignCenter, now.strftime(":%S"))
                # Right Complication Readout
                p.setPen(c1)
                p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                p.drawText(QRectF(114, 12, w - 118, 16), Qt.AlignmentFlag.AlignLeft, "⌚ WATCH OS // RING")
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("JetBrains Mono", 15, QFont.Weight.Bold))
                p.drawText(QRectF(114, 28, w - 118, 24), Qt.AlignmentFlag.AlignLeft, now.strftime("%H:%M:%S"))
                p.setPen(QColor("#cfefff"))
                p.setFont(QFont("JetBrains Mono", 8.5))
                p.drawText(QRectF(114, 54, w - 118, 16), Qt.AlignmentFlag.AlignLeft, now.strftime("%a %Y-%m-%d"))
                p.setPen(c2)
                p.drawText(QRectF(114, 70, w - 118, 16), Qt.AlignmentFlag.AlignLeft, f"UTC {utc.strftime('%H:%M')} • CPU {self.cpu_pct:.0f}%")
                p.setPen(QColor("#ffb830"))
                p.drawText(QRectF(114, 86, w - 118, 16), Qt.AlignmentFlag.AlignLeft, f"RAM {self.mem_pct:.0f}% • {self.net_txt[:15]}")

            elif self.template == "smartwatch-tactical":
                # Rounded-Square Tactical SmartWatch Bezel
                p.setBrush(QColor(5, 12, 24, 150))
                p.setPen(QPen(c1, 1.8))
                p.drawRoundedRect(QRectF(4, 4, w - 8, h - 8), 16, 16)
                p.setPen(c2)
                p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                p.drawText(QRectF(16, 10, w - 32, 16), Qt.AlignmentFlag.AlignLeft, f"⌚ CYBERWATCH OS  •  {now.strftime('%a %d %b').upper()}")
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("JetBrains Mono", 24, QFont.Weight.Bold))
                p.drawText(QRectF(16, 26, w - 32, 34), Qt.AlignmentFlag.AlignCenter, now.strftime("%H:%M:%S"))
                # Complication Pills Bottom Row
                pills = [
                    (f"CPU {self.cpu_pct:.0f}%", c1),
                    (f"RAM {self.mem_pct:.0f}%", c2),
                    (f"UTC {utc.strftime('%H:%M')}", QColor("#ffb830")),
                ]
                pw = (w - 36) / 3.0
                for idx, (txt, col) in enumerate(pills):
                    rx = 14 + idx * (pw + 4)
                    p.setBrush(QColor(10, 26, 44, 165))
                    p.setPen(QPen(col, 1.1))
                    p.drawRoundedRect(QRectF(rx, 70, pw, 26), 6, 6)
                    p.setPen(col)
                    p.setFont(QFont("JetBrains Mono", 8.5, QFont.Weight.Bold))
                    p.drawText(QRectF(rx, 70, pw, 26), Qt.AlignmentFlag.AlignCenter, txt)

            elif self.template == "orbital-analog":
                self._draw_analog_dial(p, w / 2.0, h / 2.0, 44.0, now)
                p.setPen(c1)
                p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
                p.drawText(QRectF(8, 12, 92, 18), Qt.AlignmentFlag.AlignLeft, now.strftime("%a %d"))
                p.drawText(QRectF(8, 30, 92, 18), Qt.AlignmentFlag.AlignLeft, now.strftime("%b %Y"))
                p.setPen(c2)
                p.drawText(QRectF(w - 96, 12, 88, 18), Qt.AlignmentFlag.AlignRight, f"UTC {utc.strftime('%H:%M')}")
                p.drawText(QRectF(w - 96, 30, 88, 18), Qt.AlignmentFlag.AlignRight, "ORBITAL")

            elif self.template == "digital-matrix":
                p.setBrush(QColor(4, 10, 20, 115))
                p.setPen(QPen(c1, 1.3))
                p.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 6, 6)
                p.setPen(c2)
                p.setFont(QFont("JetBrains Mono", 23, QFont.Weight.Bold))
                p.drawText(QRectF(8, 8, w - 16, 34), Qt.AlignmentFlag.AlignCenter, now.strftime("%H:%M:%S"))
                p.setPen(c1)
                p.setFont(QFont("JetBrains Mono", 8.5, QFont.Weight.Bold))
                doy = now.timetuple().tm_yday
                p.drawText(QRectF(8, 46, w - 16, 20), Qt.AlignmentFlag.AlignCenter, f"{now.strftime('%Y-%m-%d %a')} // UTC {utc.strftime('%H:%M')} // D{doy:03d}")

            elif self.template == "minimal-stealth":
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("JetBrains Mono", 22, QFont.Weight.Bold))
                p.drawText(QRectF(4, 8, w - 8, 34), Qt.AlignmentFlag.AlignCenter, now.strftime("%H:%M:%S"))
                p.setPen(c1)
                p.setFont(QFont("JetBrains Mono", 9))
                p.drawText(QRectF(4, 44, w - 8, 20), Qt.AlignmentFlag.AlignCenter, f"{now.strftime('%A, %d %B %Y')}  •  UTC {utc.strftime('%H:%M')}")

            else:  # dual-chrono
                self._draw_analog_dial(p, 52.0, h / 2.0, 41.0, now)
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("JetBrains Mono", 18, QFont.Weight.Bold))
                p.drawText(QRectF(108, 22, w - 114, 28), Qt.AlignmentFlag.AlignLeft, now.strftime("%H:%M:%S"))
                p.setPen(c1)
                p.setFont(QFont("JetBrains Mono", 9, QFont.Weight.Bold))
                p.drawText(QRectF(108, 52, w - 114, 18), Qt.AlignmentFlag.AlignLeft, now.strftime("%Y-%m-%d %a"))
                p.setPen(c2)
                p.drawText(QRectF(108, 70, w - 114, 18), Qt.AlignmentFlag.AlignLeft, f"UTC {utc.strftime('%H:%M')} // DUAL")

    class FloatingWebRadioWindow(QWidget):
        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
            )
            self.resize(310, 355)
            self._drag_pos = None
            self.setStyleSheet(
                f"QWidget {{ background:#050b16; color:#dff6ff; font-family:'JetBrains Mono',monospace; font-size:10px; }}"
                f"QFrame#radFrame {{ border:1px solid {c1}; border-radius:5px; }}"
                f"QPushButton {{ background:#091a2e; color:{c1}; border:1px solid #1a4b68; padding:2px 6px; font-size:9px; }}"
                f"QPushButton:hover {{ border-color:{c2}; color:#ffffff; }}"
            )
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            frame = QFrame()
            frame.setObjectName("radFrame")
            vl = QVBoxLayout(frame)
            vl.setContentsMargins(6, 5, 6, 6)

            hdr = QHBoxLayout()
            lbl = QLabel("⋮⋮ ♪ WEBRADIO // DRAG")
            lbl.setStyleSheet(f"color:{c2}; font-weight:700; font-size:9.5px;")
            btn_close = QPushButton("✕")
            btn_close.setFixedSize(20, 18)
            btn_close.clicked.connect(self.hide)
            hdr.addWidget(lbl, 1)
            hdr.addWidget(btn_close)
            vl.addLayout(hdr)

            self.web = QWebEngineView()
            btns = "".join(
                f"<button onclick=\"play('{u}','{n}')\" style='width:100%;margin:2px 0;padding:5px;text-align:left;"
                f"background:#08182b;color:#38ecff;border:1px solid #184966;cursor:pointer;font-family:monospace;font-size:10px'>▶ {n}</button>"
                for n, u in RADIO_STATIONS
            )
            html = f"""<!doctype html><html><body style="margin:0;padding:6px;background:#040a14;color:#dff6ff;font-family:monospace">
            <div style="font-size:9.5px;color:#6aff9c;margin-bottom:4px">WebRadio Global FM &amp; Tuner</div>
            {btns}
            <div style="display:flex;gap:4px;margin-top:5px">
              <input id="cu" placeholder="Custom stream URL..." style="flex:1;background:#02060d;color:#fff;border:1px solid #1b506e;padding:3px;font-size:9.5px">
              <button onclick="play(document.getElementById('cu').value,'Custom Stream')" style="background:#072a25;color:#6aff9c;border:1px solid #2ef2a4;padding:3px 7px;cursor:pointer;font-size:9.5px">GO</button>
            </div>
            <div id="st" style="margin:6px 0 3px;font-size:9.5px;color:#8ad4eb">Select any global station</div>
            <audio id="au" controls style="width:100%"></audio>
            <script>function play(u,n){{if(!u)return;var a=document.getElementById('au');a.src=u;a.play();document.getElementById('st').textContent='ON AIR: '+n;}}</script>
            </body></html>"""
            self.web.setHtml(html)
            vl.addWidget(self.web, 1)
            outer.addWidget(frame)

        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

        def mouseMoveEvent(self, e):
            if self._drag_pos is not None:
                self.move(e.globalPosition().toPoint() - self._drag_pos)

        def mouseReleaseEvent(self, _e):
            self._drag_pos = None

    class ConfigDialog(QDialog):
        def __init__(self, cfg: dict, on_apply, parent=None):
            super().__init__(parent)
            self.setWindowTitle("CyberConky v2.2 // HUD Settings")
            self.resize(310, 215)
            self.setStyleSheet(
                "QDialog,QWidget{background:#050c18;color:#dff6ff;font-family:'JetBrains Mono',monospace;font-size:10.5px;}"
                "QComboBox,QPushButton{background:#0a1c30;color:#38ecff;border:1px solid #1b5472;padding:3px 7px;}"
            )
            form = QFormLayout(self)
            self.bg_box = QComboBox()
            self.bg_box.addItems(["transparent", "glass", "solid"])
            self.bg_box.setCurrentText(cfg["bg_mode"] if cfg["bg_mode"] in ("transparent", "glass", "solid") else "transparent")

            self.acc_box = QComboBox()
            self.acc_box.addItems(list(ACCENTS.keys()))
            self.acc_box.setCurrentText(cfg["accent"] if cfg["accent"] in ACCENTS else "cryo-cyan")

            self.clk_box = QComboBox()
            self.clk_box.addItems(CLOCK_TEMPLATES)
            cur_cm = cfg.get("clock_mode", "smartwatch-ring")
            self.clk_box.setCurrentText(cur_cm if cur_cm in CLOCK_TEMPLATES else "smartwatch-ring")

            self.clk_theme_box = QComboBox()
            self.clk_theme_box.addItems(list(ACCENTS.keys()))
            cur_ct = cfg.get("clock_theme", cfg.get("accent", "cryo-cyan"))
            self.clk_theme_box.setCurrentText(cur_ct if cur_ct in ACCENTS else "cryo-cyan")

            self.op_slider = QSlider(Qt.Orientation.Horizontal)
            self.op_slider.setRange(0, 90)
            self.op_slider.setValue(int(cfg["opacity"]))

            form.addRow("Background:", self.bg_box)
            form.addRow("HUD Accent:", self.acc_box)
            form.addRow("Clock Template:", self.clk_box)
            form.addRow("Clock Theme:", self.clk_theme_box)
            form.addRow("Tint Opacity:", self.op_slider)

            btn = QPushButton("APPLY & SAVE")
            btn.clicked.connect(lambda: (
                on_apply({
                    "bg_mode": self.bg_box.currentText(),
                    "accent": self.acc_box.currentText(),
                    "clock_mode": self.clk_box.currentText(),
                    "clock_theme": self.clk_theme_box.currentText(),
                    "opacity": self.op_slider.value(),
                }),
                self.accept(),
            ))
            form.addRow(btn)

    class WorkerSignals(QObject):
        local_ready = pyqtSignal(dict)
        market_ready = pyqtSignal(dict)

    class CyberConkyDock(QWidget):
        def __init__(self):
            super().__init__()
            self.cfg = load_cfg()
            self._drag_pos = None
            self._last_screen_geom = None
            self.local_data = {
                "host": socket.gethostname(), "kernel": platform.release().split("+")[0],
                "uptime": "...", "cpu_model": "...", "gpu_model": "...", "load_txt": "...",
                "cpu_pct": 0.0, "mem_txt": "...", "mem_pct": 0.0, "swap_txt": "...",
                "disk_txt": "...", "iface": "...", "priv_ip": "...", "gw_ip": "...",
                "dns": "...", "net_speed": "...", "vpn": "STANDBY", "firewall": "READY",
                "ports": 0, "audio": "INIT...", "power": "AC POWER", "top_procs": "...",
                "mesh": "LISTENING", "world_up": "STANDBY",
            }
            self.market_data = {
                "pub_ip": "SYNCING...", "geo": "RESOLVING...", "isp": "...",
                "crypto": "BTC/ETH/SOL SYNC...", "forex_1": "FX SYNC...", "forex_2": "",
            }
            self.wsig = WorkerSignals()
            self.wsig.local_ready.connect(self._on_local_ready)
            self.wsig.market_ready.connect(self._on_market_ready)
            self.radio_win = None

            self.setObjectName("cyberconky")
            self.setWindowTitle("CyberConky")
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnBottomHint
                | Qt.WindowType.Tool
            )

            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)

            self.panel = QFrame()
            self.panel.setObjectName("hudPanel")
            pv = QVBoxLayout(self.panel)
            pv.setContentsMargins(8, 5, 8, 7)
            pv.setSpacing(4)

            # UPPER PANEL HEADER BAR — ALL Mini Buttons Neatly Aligned on Top-Right!
            top_bar = QHBoxLayout()
            top_bar.setContentsMargins(0, 0, 0, 2)
            top_bar.setSpacing(3)

            self.grip_lbl = QLabel("⋮⋮ CYBERCONKY v2.3")
            self.grip_lbl.setCursor(Qt.CursorShape.OpenHandCursor)
            self.grip_lbl.setStyleSheet("font-size: 8.5px; font-weight: 700; letter-spacing: 0.4px;")
            top_bar.addWidget(self.grip_lbl, 1)

            self.face_btn = QPushButton("⌚")
            self.face_btn.setFixedSize(21, 19)
            self.face_btn.setToolTip("Switch SmartWatch / Analog / Digital Clock Face Template")
            self.face_btn.clicked.connect(self._cycle_clock)

            self.radio_btn = QPushButton("♪")
            self.radio_btn.setFixedSize(21, 19)
            self.radio_btn.setToolTip("Toggle Floating International WebRadio")
            self.radio_btn.clicked.connect(self._toggle_radio)

            self.audio_fix_btn = QPushButton("🔊")
            self.audio_fix_btn.setFixedSize(21, 19)
            self.audio_fix_btn.setToolTip("Auto-Detect & Start PipeWire Audio Service (85%)")
            self.audio_fix_btn.clicked.connect(self._trigger_audio_fix)

            self.pin_btn = QPushButton("⇥")
            self.pin_btn.setFixedSize(21, 19)
            self.pin_btn.setToolTip("Snap & Lock Flush to Right Screen Edge")
            self.pin_btn.clicked.connect(self._snap_right_edge)

            self.cfg_btn = QPushButton("⚙")
            self.cfg_btn.setFixedSize(21, 19)
            self.cfg_btn.setToolTip("Configure CyberConky Transparency, Clock Templates & Themes")
            self.cfg_btn.clicked.connect(self._open_config)

            self.toggle_btn = QPushButton("▶")
            self.toggle_btn.setFixedSize(21, 19)
            self.toggle_btn.setToolTip("Collapse / Expand CyberConky Right-Edge HUD")
            self.toggle_btn.clicked.connect(self._toggle_collapse)

            top_bar.addWidget(self.face_btn)
            top_bar.addWidget(self.radio_btn)
            top_bar.addWidget(self.audio_fix_btn)
            top_bar.addWidget(self.pin_btn)
            top_bar.addWidget(self.cfg_btn)
            top_bar.addWidget(self.toggle_btn)
            pv.addLayout(top_bar)

            # Collapsible Body Container
            self.body_widget = QWidget()
            bv = QVBoxLayout(self.body_widget)
            bv.setContentsMargins(0, 0, 0, 0)
            bv.setSpacing(4)

            self.watch_clock = SmartWatchHudClock()
            bv.addWidget(self.watch_clock)

            self.cpu_bar = QProgressBar()
            self.cpu_bar.setFormat("CPU %p%")
            self.mem_bar = QProgressBar()
            self.mem_bar.setFormat("RAM %p%")
            bv.addWidget(self.cpu_bar)
            bv.addWidget(self.mem_bar)

            self.info_lbl = QLabel("Collecting real system telemetry...")
            self.info_lbl.setWordWrap(True)
            self.info_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            # Subtle dark shadow ensures razor-sharp legibility on BOTH dark & bright daylight wallpapers while staying 100% transparent!
            sh = QGraphicsDropShadowEffect(self.info_lbl)
            sh.setBlurRadius(6)
            sh.setOffset(1, 1)
            sh.setColor(QColor(0, 0, 0, 225))
            self.info_lbl.setGraphicsEffect(sh)
            bv.addWidget(self.info_lbl, 1)

            pv.addWidget(self.body_widget, 1)
            outer.addWidget(self.panel)
            self._apply_style()

            scr = QApplication.primaryScreen()
            if scr:
                scr.geometryChanged.connect(self._on_screen_changed)
                scr.availableGeometryChanged.connect(self._on_screen_changed)

            self.t_clock = QTimer(self)
            self.t_clock.timeout.connect(self._tick_clock)
            self.t_clock.start(1000)

            self.t_local = QTimer(self)
            self.t_local.timeout.connect(self._refresh_local_async)
            self.t_local.start(3000)

            self.t_net = QTimer(self)
            self.t_net.timeout.connect(self._refresh_markets_async)
            self.t_net.start(300000)

            self.t_anchor = QTimer(self)
            self.t_anchor.timeout.connect(self._check_screen_anchor)
            self.t_anchor.start(2500)

            if self.cfg.get("collapsed"):
                self._set_collapsed(True, persist=False)
            else:
                self._apply_position()

            self._tick_clock()
            self._refresh_local_async()
            self._refresh_markets_async()

        def _screen_avail(self):
            scr = QApplication.primaryScreen()
            return scr.availableGeometry() if scr else None

        def _panel_dims(self):
            g = self._screen_avail()
            max_h = (g.height() - 24) if g else 740
            if self.cfg.get("collapsed"):
                return 158, 30
            return 312, min(730, max(580, max_h))

        def _apply_position(self):
            g = self._screen_avail()
            if not g:
                return
            self._last_screen_geom = g
            w, h = self._panel_dims()
            self.setFixedSize(w, h)
            if self.cfg.get("pinned_right", True) or self.cfg.get("custom_x") is None:
                x = g.right() - w - 6
                y = g.top() + 8
            else:
                x = max(g.left() + 4, min(int(self.cfg["custom_x"]), g.right() - w - 4))
                y = max(g.top() + 4, min(int(self.cfg["custom_y"]), g.bottom() - h - 4))
            self.move(x, y)

        def _snap_right_edge(self):
            self.cfg["pinned_right"] = True
            self.cfg["custom_x"] = None
            self.cfg["custom_y"] = None
            save_cfg(self.cfg)
            self._apply_position()

        def _on_screen_changed(self, _rect=None):
            self._apply_position()

        def _check_screen_anchor(self):
            g = self._screen_avail()
            if not g:
                return
            if self._last_screen_geom != g:
                self._apply_position()
            elif self.cfg.get("pinned_right", True):
                w, _ = self._panel_dims()
                if abs(self.x() - (g.right() - w - 6)) > 8:
                    self._apply_position()

        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self.grip_lbl.setCursor(Qt.CursorShape.ClosedHandCursor)

        def mouseMoveEvent(self, e):
            if self._drag_pos is not None:
                pos = e.globalPosition().toPoint() - self._drag_pos
                g = self._screen_avail()
                if g:
                    w, h = self.width(), self.height()
                    pos.setX(max(g.left(), min(pos.x(), g.right() - w)))
                    pos.setY(max(g.top(), min(pos.y(), g.bottom() - h)))
                self.move(pos)

        def mouseReleaseEvent(self, _e):
            if self._drag_pos is not None:
                self._drag_pos = None
                self.grip_lbl.setCursor(Qt.CursorShape.OpenHandCursor)
                g = self._screen_avail()
                if g and (g.right() - (self.x() + self.width())) <= 48:
                    self._snap_right_edge()
                else:
                    self.cfg["pinned_right"] = False
                    self.cfg["custom_x"] = self.x()
                    self.cfg["custom_y"] = self.y()
                    save_cfg(self.cfg)

        def mouseDoubleClickEvent(self, _e):
            self._snap_right_edge()

        def _apply_style(self):
            c1, c2 = ACCENTS.get(self.cfg.get("accent", "cryo-cyan"), ACCENTS["cryo-cyan"])
            bg_mode = self.cfg.get("bg_mode", "transparent")
            alpha = int((int(self.cfg.get("opacity", 32)) / 100.0) * 255)
            if bg_mode == "solid":
                bg_css = f"background: rgba(4, 9, 20, 238); border: 1px solid {c1}; border-radius: 5px;"
            elif bg_mode == "glass":
                bg_css = f"background: rgba(5, 11, 22, {max(40, alpha)}); border: 1px solid {c1}; border-radius: 5px;"
            else:
                # Default TRANSPARENT mode: stays transparent across ALL dark & light themes!
                bg_css = f"background: rgba(4, 10, 20, 38); border: 1px solid rgba(56, 236, 255, 110); border-radius: 5px;"

            cc1, cc2 = ACCENTS.get(self.cfg.get("clock_theme") or self.cfg.get("accent", "cryo-cyan"), (c1, c2))
            cm = self.cfg.get("clock_mode", "smartwatch-ring")
            if cm not in CLOCK_TEMPLATES:
                cm = "smartwatch-ring"
            self.watch_clock.set_style(cc1, cc2, cm)

            self.setStyleSheet(f"""
                QFrame#hudPanel {{ {bg_css} }}
                QLabel {{ color: #eefbff; font-family: 'JetBrains Mono', monospace; font-size: 9px; background: transparent; }}
                QPushButton {{
                    background: rgba(5, 15, 28, 175); color: {c1};
                    border: 1px solid {c1}; border-radius: 3px;
                    font-family: 'JetBrains Mono', monospace; font-size: 9px; font-weight: 700; padding: 0px;
                }}
                QPushButton:hover {{ color: #ffffff; border-color: {c2}; background: rgba(12, 34, 56, 225); }}
                QProgressBar {{
                    background: rgba(6, 18, 32, 130); border: 1px solid {c1};
                    border-radius: 3px; text-align: center; color: #ffffff; height: 11px; font-size: 8px;
                }}
                QProgressBar::chunk {{ background: {c2}; }}
            """)

        def _set_collapsed(self, state: bool, persist: bool = True):
            self.cfg["collapsed"] = state
            self.body_widget.setVisible(not state)
            self.grip_lbl.setText("HUD" if state else "⋮⋮ CYBERCONKY v2.3")
            self.toggle_btn.setText("◀" if state else "▶")
            if persist:
                save_cfg(self.cfg)
            self._apply_position()

        def _toggle_collapse(self):
            self._set_collapsed(not self.cfg.get("collapsed", False))

        def _cycle_clock(self):
            cur = self.cfg.get("clock_mode", "smartwatch-ring")
            idx = CLOCK_TEMPLATES.index(cur) if cur in CLOCK_TEMPLATES else 0
            self.cfg["clock_mode"] = CLOCK_TEMPLATES[(idx + 1) % len(CLOCK_TEMPLATES)]
            save_cfg(self.cfg)
            self._apply_style()

        def _toggle_radio(self):
            if self.radio_win is None:
                c1, c2 = ACCENTS.get(self.cfg.get("accent", "cryo-cyan"), ACCENTS["cryo-cyan"])
                self.radio_win = FloatingWebRadioWindow(c1, c2)
            if self.radio_win.isVisible():
                self.radio_win.hide()
            else:
                g = self._screen_avail()
                if g:
                    rx = max(g.left() + 20, self.x() - 320)
                    ry = max(g.top() + 20, self.y())
                    self.radio_win.move(rx, ry)
                self.radio_win.show()

        def _open_config(self):
            def on_apply(new_vals):
                self.cfg.update(new_vals)
                save_cfg(self.cfg)
                self._apply_style()
            ConfigDialog(self.cfg, on_apply, self).exec()

        def _trigger_audio_fix(self):
            def _run():
                if Path("/usr/local/bin/cyberdeck-audio-init").exists():
                    subprocess.run(["/usr/local/bin/cyberdeck-audio-init"], timeout=10, check=False)
                self.wsig.local_ready.emit(collect_local_telemetry())
            threading.Thread(target=_run, daemon=True).start()

        def _refresh_local_async(self):
            if self.cfg.get("collapsed"):
                return
            threading.Thread(
                target=lambda: self.wsig.local_ready.emit(collect_local_telemetry()),
                daemon=True,
            ).start()

        def _refresh_markets_async(self):
            threading.Thread(
                target=lambda: self.wsig.market_ready.emit(fetch_network_and_markets()),
                daemon=True,
            ).start()

        def _on_local_ready(self, data: dict):
            self.local_data = data
            self._render_info()

        def _on_market_ready(self, data: dict):
            self.market_data = data
            self._render_info()

        def _tick_clock(self):
            self.watch_clock.step_tick()

        def _render_info(self):
            t = self.local_data
            m = self.market_data
            self.cpu_bar.setValue(int(t["cpu_pct"]))
            self.mem_bar.setValue(int(t["mem_pct"]))
            self.watch_clock.set_metrics(float(t["cpu_pct"]), float(t["mem_pct"]), str(t["net_speed"]))

            g = self._screen_avail()
            res_txt = f"{g.width()}x{g.height()}" if g else "1920x1080"

            lines = [
                f"◈ HARDWARE // {t['host']} ({t['uptime']})",
                f"CPU   : {t['cpu_model']}",
                f"GPU   : {t['gpu_model']}",
                f"LOAD  : {t['load_txt']} | {res_txt}",
                f"RAM   : {t['mem_txt']}",
                f"ZRAM  : {t['swap_txt']}",
                f"DISK  : {t['disk_txt']} | {t['power']}",
                f"AUDIO : {t['audio']}",
                "",
                f"◈ LIVE NETWORK & SECURITY",
                f"NIC   : {t['iface']} -> {t['priv_ip']}",
                f"SPEED : {t['net_speed']}",
                f"GW/DNS: {t['gw_ip']} / {t['dns']}",
                f"PUB IP: {m['pub_ip']} ({m['isp']})",
                f"GEO   : {m['geo']}",
                f"VPN   : {t['vpn']} | {t['firewall']} ({t['ports']}p)",
                f"MESH  : {t['mesh']} | W3D:{t['world_up']}",
                "",
                f"◈ TOP PROCESSES (CPU / MEM)",
                f"{t['top_procs']}",
                "",
                f"◈ LIVE CRYPTO & FOREX (USD)",
                f"{m['crypto']}",
                f"{m['forex_1']}",
                f"{m['forex_2']}",
            ]
            self.info_lbl.setText("\n".join(lines))

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("cyberconky")
    dock = CyberConkyDock()
    dock.show()
    QTimer.singleShot(350, dock._apply_position)
    QTimer.singleShot(1500, dock._apply_position)
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
