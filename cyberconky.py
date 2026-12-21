#!/usr/bin/env python3
"""
=============================================================================
CyberConky v2.1.0 — Auto-Right-Docked, Draggable & Lightweight Tactical HUD
Repository : https://github.com/FuturisticSoftwares/CyberConky
Platform   : CyberDeckOS PROFESSIONAL (Linux KDE Plasma 6 & Cross-Platform)
Features   :
  • Automatically anchored & fixed flush on the RIGHT EDGE of the screen
    (tracks resolution changes such as 1024x768 -> 1920x1080 automatically!)
  • Smoothly Draggable anywhere via top grip bar or mini rail + Magnetic Snap
    back to the right edge + 1-click Pin-Right button (⇥)
  • Ultra-compact mini HUD buttons (24x24px) for Hide/Show, WebRadio, Pin & UI
  • Zero-lag background worker thread (no blocking subprocess on GUI thread!)
  • Lightweight 1Hz Analog / Digital Clock toggle (20x lower CPU on VMs!)
  • Live System, Auto Audio Driver/Sink status, VPN/Tunnel, iptables/UFW,
    Public/Private IP, GeoIP/GPS, Meshtastic/MeshCore, Crypto & Forex ticker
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

# Prefer XCB on Linux so explicit right-edge coordinates & magnetic docking
# work deterministically even inside KDE Plasma 6 Wayland (via XWayland) and X11.
if sys.platform.startswith("linux") and not os.environ.get("QT_QPA_PLATFORM"):
    if os.environ.get("DISPLAY"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"

APP_VERSION = "2.1.0"
CONFIG_PATH = Path.home() / ".config" / "cyberconky" / "config.json"

DEFAULT_CFG = {
    "bg_mode": "glass",         # glass | transparent | solid | light
    "accent": "cryo-cyan",      # cryo-cyan | emerald | ultraviolet | gold | crimson | titanium
    "clock_mode": "both",       # analog | digital | both
    "opacity": 78,              # 0..96
    "collapsed": False,
    "pinned_right": True,       # Auto-lock flush to right side of screen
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


def load_cfg() -> dict:
    cfg = dict(DEFAULT_CFG)
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
    except Exception:
        pass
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


def collect_local_telemetry() -> dict:
    cpu_pct = 0.0
    mem_used_gb = mem_tot_gb = mem_pct = 0.0
    uptime_txt = "0m"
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
    except Exception:
        pass

    try:
        with open("/proc/loadavg", "r", encoding="utf-8") as f:
            l1 = float(f.read().split()[0])
            cores = os.cpu_count() or 2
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

    priv_ip = "127.0.0.1"
    iface = "OFFLINE"
    route = cmd_out(["ip", "-o", "-4", "route", "get", "1.1.1.1"])
    if route:
        parts = route.split()
        if "dev" in parts:
            iface = parts[parts.index("dev") + 1]
        if "src" in parts:
            priv_ip = parts[parts.index("src") + 1]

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

    # Audio status via PipeWire wpctl / pactl
    audio_txt = "AUTO-DETECT"
    vol = cmd_out(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    if vol:
        parts = vol.split()
        try:
            pct = int(round(float(parts[1]) * 100))
            muted = "MUTED" if "[MUTED]" in vol else f"{pct}% ON"
            audio_txt = f"PIPEWIRE {muted}"
        except Exception:
            audio_txt = vol[:22]
    else:
        cards = cmd_out(["aplay", "-l"])
        if "card " in cards:
            audio_txt = "ALSA READY"

    # Meshtastic / MeshCore / GPS USB Serial Detection
    mesh_devs = [str(p) for p in Path("/dev").glob("ttyUSB*")] + [str(p) for p in Path("/dev").glob("ttyACM*")]
    mesh_status = f"LINKED ({', '.join(Path(m).name for m in mesh_devs[:2])})" if mesh_devs else "LISTENING (0 USB)"

    kern = platform.release().split("+")[0]

    return {
        "host": socket.gethostname(),
        "kernel": kern,
        "uptime": uptime_txt,
        "cpu_pct": cpu_pct,
        "mem_txt": f"{mem_used_gb:.2f}/{mem_tot_gb:.2f} GB ({mem_pct:.0f}%)",
        "mem_pct": mem_pct,
        "disk_txt": disk_txt,
        "iface": iface,
        "priv_ip": priv_ip,
        "vpn": vpn,
        "firewall": ufw_status,
        "ports": port_cnt,
        "audio": audio_txt,
        "mesh": mesh_status,
        "world_up": "ONLINE :8765" if ":8765 " in ports else "READY",
    }


def fetch_network_and_markets() -> dict:
    out = {
        "pub_ip": "OFFLINE",
        "geo": "LOCAL / ZERO-LEAK",
        "isp": "DIRECT",
        "crypto": "BTC -- | ETH -- | SOL --",
        "forex_1": "PHP -- | JPY -- | KRW --",
        "forex_2": "KWD -- | HKD -- | SGD -- | CNY --",
        "site": "futuristicsoftwares.github.io",
    }
    try:
        req = urllib.request.Request("https://ipwho.is/", headers={"User-Agent": "CyberConky/2.1"})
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
        req = urllib.request.Request(u, headers={"User-Agent": "CyberConky/2.1"})
        with urllib.request.urlopen(req, timeout=5) as r:
            c = json.loads(r.read().decode("utf-8"))
            btc = c.get("bitcoin", {}).get("usd", 0)
            eth = c.get("ethereum", {}).get("usd", 0)
            sol = c.get("solana", {}).get("usd", 0)
            out["crypto"] = f"BTC ${btc:,.0f} | ETH ${eth:,.0f} | SOL ${sol:,.1f}"
    except Exception:
        pass

    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/USD", headers={"User-Agent": "CyberConky/2.1"})
        with urllib.request.urlopen(req, timeout=5) as r:
            fx = json.loads(r.read().decode("utf-8")).get("rates", {})
            if fx:
                out["forex_1"] = f"PHP {fx.get('PHP',0):.2f} | JPY {fx.get('JPY',0):.1f} | KRW {fx.get('KRW',0):.0f}"
                out["forex_2"] = f"KWD {fx.get('KWD',0):.3f} | HKD {fx.get('HKD',0):.2f} | SGD {fx.get('SGD',0):.2f} | CNY {fx.get('CNY',0):.2f}"
    except Exception:
        pass

    return out


def run_gui() -> int:
    from PyQt6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, pyqtSignal
    from PyQt6.QtGui import QColor, QFont, QPainter, QPen
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import (
        QApplication,
        QComboBox,
        QDialog,
        QFormLayout,
        QFrame,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QSlider,
        QVBoxLayout,
        QWidget,
    )

    class AnalogHudClock(QWidget):
        """Lightweight 1 Hz Holographic Analog Clock (zero VM CPU overhead)."""
        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            self.c1 = c1
            self.c2 = c2
            self.setFixedSize(98, 98)
            self._pulse = 0.0

        def set_colors(self, c1, c2):
            self.c1 = c1
            self.c2 = c2
            self.update()

        def step_tick(self):
            if self.isVisible():
                self._pulse = (self._pulse + 18.0) % 360.0
                self.update()

        def paintEvent(self, _evt):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            cx, cy = self.width() / 2.0, self.height() / 2.0
            r = 40.0

            p.setPen(QPen(QColor(self.c1), 1.4))
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
            p.setPen(QPen(QColor(self.c2), 2.0))
            p.drawArc(QRectF(cx - r - 4, cy - r - 4, (r + 4) * 2, (r + 4) * 2), int(-self._pulse * 16), 85 * 16)

            for i in range(12):
                ang = math.radians(i * 30 - 90)
                r0 = r - (6 if i % 3 == 0 else 3)
                p.setPen(QPen(QColor(self.c2 if i % 3 == 0 else self.c1), 1.5 if i % 3 == 0 else 0.9))
                p.drawLine(
                    int(cx + math.cos(ang) * r0), int(cy + math.sin(ang) * r0),
                    int(cx + math.cos(ang) * r), int(cy + math.sin(ang) * r),
                )

            now = datetime.now()
            sec = now.second
            minute = now.minute + sec / 60.0
            hour = (now.hour % 12) + minute / 60.0

            def hand(deg, length, color, width):
                a = math.radians(deg - 90)
                p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(int(cx), int(cy), int(cx + math.cos(a) * length), int(cy + math.sin(a) * length))

            hand(hour * 30.0, r * 0.50, "#ffffff", 2.4)
            hand(minute * 6.0, r * 0.72, self.c1, 1.8)
            hand(sec * 6.0, r * 0.84, self.c2, 1.1)
            p.setBrush(QColor(self.c2))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(cx - 2.5), int(cy - 2.5), 5, 5)

    class FloatingWebRadioWindow(QWidget):
        """Draggable & Resizable International WebRadio Stream HUD."""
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
                wh = self.windowHandle()
                if wh and wh.startSystemMove():
                    return
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

        def mouseMoveEvent(self, e):
            if self._drag_pos is not None:
                self.move(e.globalPosition().toPoint() - self._drag_pos)

        def mouseReleaseEvent(self, _e):
            self._drag_pos = None

    class ConfigDialog(QDialog):
        def __init__(self, cfg: dict, on_apply, parent=None):
            super().__init__(parent)
            self.setWindowTitle("CyberConky v2.1 // HUD Settings")
            self.resize(310, 215)
            self.setStyleSheet(
                "QDialog,QWidget{background:#050c18;color:#dff6ff;font-family:'JetBrains Mono',monospace;font-size:10.5px;}"
                "QComboBox,QPushButton{background:#0a1c30;color:#38ecff;border:1px solid #1b5472;padding:3px 7px;}"
            )
            form = QFormLayout(self)
            self.bg_box = QComboBox()
            self.bg_box.addItems(["glass", "transparent", "solid", "light"])
            self.bg_box.setCurrentText(cfg["bg_mode"])

            self.acc_box = QComboBox()
            self.acc_box.addItems(list(ACCENTS.keys()))
            self.acc_box.setCurrentText(cfg["accent"])

            self.clk_box = QComboBox()
            self.clk_box.addItems(["both", "analog", "digital"])
            self.clk_box.setCurrentText(cfg["clock_mode"])

            self.op_slider = QSlider(Qt.Orientation.Horizontal)
            self.op_slider.setRange(0, 96)
            self.op_slider.setValue(int(cfg["opacity"]))

            form.addRow("Background:", self.bg_box)
            form.addRow("Accent:", self.acc_box)
            form.addRow("Clock:", self.clk_box)
            form.addRow("Opacity:", self.op_slider)

            btn = QPushButton("APPLY & SAVE")
            btn.clicked.connect(lambda: (
                on_apply({
                    "bg_mode": self.bg_box.currentText(),
                    "accent": self.acc_box.currentText(),
                    "clock_mode": self.clk_box.currentText(),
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
                "host": socket.gethostname(),
                "kernel": platform.release().split("+")[0],
                "uptime": "...",
                "cpu_pct": 0.0,
                "mem_txt": "...",
                "mem_pct": 0.0,
                "disk_txt": "...",
                "iface": "...",
                "priv_ip": "...",
                "vpn": "STANDBY",
                "firewall": "READY",
                "ports": 0,
                "audio": "INIT...",
                "mesh": "LISTENING",
                "world_up": "READY",
            }
            self.market_data = {
                "pub_ip": "SYNCING...", "geo": "RESOLVING...", "isp": "...",
                "crypto": "BTC/ETH/SOL SYNC...", "forex_1": "FX SYNC...", "forex_2": "",
                "site": "futuristicsoftwares.github.io",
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

            self.root_layout = QHBoxLayout(self)
            self.root_layout.setContentsMargins(0, 0, 0, 0)
            self.root_layout.setSpacing(3)

            # Ultra-Compact Mini Edge Button Strip (24x24px sleek buttons!)
            handle_col = QVBoxLayout()
            handle_col.setContentsMargins(0, 4, 0, 0)
            handle_col.setSpacing(3)
            handle_col.setAlignment(Qt.AlignmentFlag.AlignTop)

            self.toggle_btn = QPushButton("▶")
            self.toggle_btn.setFixedSize(24, 24)
            self.toggle_btn.setToolTip("Collapse / Expand CyberConky HUD")
            self.toggle_btn.clicked.connect(self._toggle_collapse)

            self.radio_btn = QPushButton("♪")
            self.radio_btn.setFixedSize(24, 24)
            self.radio_btn.setToolTip("Toggle Floating International WebRadio")
            self.radio_btn.clicked.connect(self._toggle_radio)

            self.pin_btn = QPushButton("⇥")
            self.pin_btn.setFixedSize(24, 24)
            self.pin_btn.setToolTip("Snap & Lock Flush to Right Screen Edge")
            self.pin_btn.clicked.connect(self._snap_right_edge)

            self.cfg_btn = QPushButton("⚙")
            self.cfg_btn.setFixedSize(24, 24)
            self.cfg_btn.setToolTip("Configure CyberConky Style, Clock & Opacity")
            self.cfg_btn.clicked.connect(self._open_config)

            handle_col.addWidget(self.toggle_btn)
            handle_col.addWidget(self.radio_btn)
            handle_col.addWidget(self.pin_btn)
            handle_col.addWidget(self.cfg_btn)
            handle_col.addStretch(1)
            self.root_layout.addLayout(handle_col)

            # Main Sleek Compact Right-Side HUD Panel
            self.panel = QFrame()
            self.panel.setObjectName("hudPanel")
            self.panel.setFixedWidth(292)
            pv = QVBoxLayout(self.panel)
            pv.setContentsMargins(9, 6, 9, 8)
            pv.setSpacing(4)

            # Slim Draggable Grip Header (Drag anywhere; Double-Click to snap Right!)
            grip_row = QHBoxLayout()
            grip_row.setContentsMargins(0, 0, 0, 2)
            grip_row.setSpacing(4)
            self.grip_lbl = QLabel("⋮⋮ CYBERCONKY v2.1 // DRAG OR PIN RIGHT")
            self.grip_lbl.setCursor(Qt.CursorShape.OpenHandCursor)
            self.grip_lbl.setStyleSheet("font-size: 8.5px; font-weight: 700; letter-spacing: 0.4px;")
            self.audio_fix_btn = QPushButton("🔊")
            self.audio_fix_btn.setFixedSize(20, 18)
            self.audio_fix_btn.setToolTip("Auto-Detect & Unmute Audio Driver (85%)")
            self.audio_fix_btn.clicked.connect(self._trigger_audio_fix)
            grip_row.addWidget(self.grip_lbl, 1)
            grip_row.addWidget(self.audio_fix_btn)
            pv.addLayout(grip_row)

            # Clock Header
            clk_row = QHBoxLayout()
            clk_row.setSpacing(6)
            self.analog_clock = AnalogHudClock()
            self.digital_box = QVBoxLayout()
            self.digital_box.setSpacing(2)
            self.time_lbl = QLabel("--:--:--")
            self.time_lbl.setFont(QFont("JetBrains Mono", 18, QFont.Weight.Bold))
            self.date_lbl = QLabel("----.--.-- // UTC")
            self.date_lbl.setStyleSheet("font-size: 9px;")
            self.clk_toggle_btn = QPushButton("CLOCK MODE")
            self.clk_toggle_btn.setFixedHeight(19)
            self.clk_toggle_btn.clicked.connect(self._cycle_clock)
            self.digital_box.addWidget(self.time_lbl)
            self.digital_box.addWidget(self.date_lbl)
            self.digital_box.addWidget(self.clk_toggle_btn)
            clk_row.addWidget(self.analog_clock)
            clk_row.addLayout(self.digital_box, 1)
            pv.addLayout(clk_row)

            # Compact CPU & RAM Meters
            self.cpu_bar = QProgressBar()
            self.cpu_bar.setFormat("CPU %p%")
            self.mem_bar = QProgressBar()
            self.mem_bar.setFormat("RAM %p%")
            pv.addWidget(self.cpu_bar)
            pv.addWidget(self.mem_bar)

            # Telemetry Readout
            self.info_lbl = QLabel("Initializing CyberConky v2.1...")
            self.info_lbl.setWordWrap(True)
            self.info_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            pv.addWidget(self.info_lbl, 1)

            self.root_layout.addWidget(self.panel)
            self._apply_style()

            # Track screen resolution changes (e.g., 1024x768 -> 1920x1080 on VirtualBox boot!)
            scr = QApplication.primaryScreen()
            if scr:
                scr.geometryChanged.connect(self._on_screen_changed)
                scr.availableGeometryChanged.connect(self._on_screen_changed)

            # Lightweight 1 Hz clock timer (zero subprocess calls!)
            self.t_clock = QTimer(self)
            self.t_clock.timeout.connect(self._tick_clock)
            self.t_clock.start(1000)

            # Background local telemetry worker every 3s (never blocks UI!)
            self.t_local = QTimer(self)
            self.t_local.timeout.connect(self._refresh_local_async)
            self.t_local.start(3000)

            # Network & markets worker every 5 min
            self.t_net = QTimer(self)
            self.t_net.timeout.connect(self._refresh_markets_async)
            self.t_net.start(300000)

            # Periodic screen-edge watchdog (re-docks if VirtualBox resizes late)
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
            max_h = (g.height() - 28) if g else 660
            if self.cfg.get("collapsed"):
                return 26, 114
            return 320, min(635, max(460, max_h))

        def _apply_position(self):
            g = self._screen_avail()
            if not g:
                return
            self._last_screen_geom = g
            w, h = self._panel_dims()
            self.setFixedSize(w, h)
            if self.cfg.get("pinned_right", True) or self.cfg.get("custom_x") is None:
                x = g.right() - w - 4
                y = g.top() + 10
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
                target_x = g.right() - w - 4
                if abs(self.x() - target_x) > 8:
                    self._apply_position()

        # Smooth Dragging Anywhere + Magnetic Snap to Right Screen Edge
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
                    # Magnetic snap flush to right side!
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
            bg_mode = self.cfg.get("bg_mode", "glass")
            alpha = int((int(self.cfg.get("opacity", 78)) / 100.0) * 255)
            if bg_mode == "transparent":
                bg_css = "background: rgba(0, 0, 0, 0); border: none;"
                fg = "#e6fbff"
            elif bg_mode == "solid":
                bg_css = f"background: #040914; border: 1px solid {c1}; border-radius: 5px;"
                fg = "#dff6ff"
            elif bg_mode == "light":
                bg_css = f"background: rgba(235, 243, 250, {max(alpha, 190)}); border: 1px solid {c1}; border-radius: 5px;"
                fg = "#0b1929"
            else:
                bg_css = f"background: rgba(5, 11, 22, {alpha}); border: 1px solid {c1}; border-radius: 5px;"
                fg = "#dff6ff"

            self.analog_clock.set_colors(c1, c2)
            cm = self.cfg.get("clock_mode", "both")
            self.analog_clock.setVisible(cm in ("analog", "both"))
            self.time_lbl.setVisible(cm in ("digital", "both"))

            self.setStyleSheet(f"""
                QFrame#hudPanel {{ {bg_css} }}
                QLabel {{ color: {fg}; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; background: transparent; }}
                QPushButton {{
                    background: rgba(7, 20, 36, 220); color: {c1};
                    border: 1px solid {c1}; border-radius: 3px;
                    font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700; padding: 0px;
                }}
                QPushButton:hover {{ color: #ffffff; border-color: {c2}; background: rgba(14, 38, 62, 240); }}
                QProgressBar {{
                    background: rgba(12, 30, 48, 175); border: 1px solid {c1};
                    border-radius: 3px; text-align: center; color: #ffffff; height: 12px; font-size: 8.5px;
                }}
                QProgressBar::chunk {{ background: {c2}; }}
            """)

        def _set_collapsed(self, state: bool, persist: bool = True):
            self.cfg["collapsed"] = state
            self.panel.setVisible(not state)
            self.toggle_btn.setText("◀" if state else "▶")
            if persist:
                save_cfg(self.cfg)
            self._apply_position()

        def _toggle_collapse(self):
            self._set_collapsed(not self.cfg.get("collapsed", False))

        def _cycle_clock(self):
            order = ["both", "analog", "digital"]
            cur = self.cfg.get("clock_mode", "both")
            self.cfg["clock_mode"] = order[(order.index(cur) + 1) % len(order)]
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
                    subprocess.run(["/usr/local/bin/cyberdeck-audio-init"], timeout=8, check=False)
                else:
                    subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], timeout=3, check=False)
                    subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.85"], timeout=3, check=False)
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
            now = datetime.now()
            utc = datetime.now(timezone.utc)
            self.time_lbl.setText(now.strftime("%H:%M:%S"))
            self.date_lbl.setText(f"{now.strftime('%Y-%m-%d %a')} // {utc.strftime('%H:%M UTC')}")
            self.analog_clock.step_tick()

        def _render_info(self):
            t = self.local_data
            m = self.market_data
            self.cpu_bar.setValue(int(t["cpu_pct"]))
            self.mem_bar.setValue(int(t["mem_pct"]))

            g = self._screen_avail()
            res_txt = f"{g.width()}x{g.height()}" if g else "1920x1080"

            lines = [
                f"◈ SYSTEM // CYBERDECK OS v2.1",
                f"HOST   : {t['host']}  | UP: {t['uptime']}",
                f"KERNEL : {t['kernel']} | {res_txt}",
                f"RAM    : {t['mem_txt']}",
                f"DISK   : {t['disk_txt']}",
                f"AUDIO  : {t['audio']}",
                "",
                f"◈ NETWORK, VPN & DEFENSE",
                f"NIC/IP : {t['iface']} -> {t['priv_ip']}",
                f"PUB IP : {m['pub_ip']} ({m['isp']})",
                f"GEO    : {m['geo']}",
                f"VPN    : {t['vpn']} | {t['firewall']} ({t['ports']}p)",
                "",
                f"◈ MESH & ORBITAL NODE",
                f"MESH   : {t['mesh']}",
                f"WORLD  : {t['world_up']}",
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
    # Re-apply right-edge dock once window manager finishes mapping the window
    QTimer.singleShot(350, dock._apply_position)
    QTimer.singleShot(1500, dock._apply_position)
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
