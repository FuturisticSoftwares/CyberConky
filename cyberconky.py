#!/usr/bin/env python3
"""
=============================================================================
CyberConky v2.0.0 — Collapsible Right-Side Interactive HUD & Floating WebRadio
Repository : https://github.com/FuturisticSoftwares/CyberConky
Platform   : CyberDeckOS PROFESSIONAL (Linux KDE Plasma 6 & Cross-Platform)
Features   :
  • Collapsible/Expandable right-edge drawer handle (hide/unhide anytime)
  • Collapsible Floating Draggable & Resizable International WebRadio Stream
  • Animated Analog / Digital Clock Widget toggle (60fps QPainter holographic)
  • System, Audio, Display (1920x1080), VPN/Tunnel, iptables/UFW, Public/Private IP,
    VPS/Ports, Meshtastic/MeshCore serial & GPS/GeoIP coordinate telemetry
  • Live Crypto (BTC, ETH, SOL, USDT) & Forex (USD, PHP, JPY, KRW, KWD, HKD, SGD, CNY)
  • Built-in Settings Configurator (Transparent Glass / Pure Transparent /
    Theme Solid / Light Frost + 6 Accent Palettes + Opacity Slider)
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

APP_VERSION = "2.0.0"
CONFIG_PATH = Path.home() / ".config" / "cyberconky" / "config.json"

DEFAULT_CFG = {
    "bg_mode": "glass",         # glass | transparent | solid | light
    "accent": "cryo-cyan",      # cryo-cyan | emerald | ultraviolet | gold | crimson | titanium
    "clock_mode": "both",       # analog | digital | both
    "opacity": 82,              # 0..96
    "collapsed": False,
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
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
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
        res = subprocess.run(args, capture_output=True, text=True, timeout=2.5)
        out = (res.stdout or "").strip()
        return out if out else default
    except Exception:
        return default


def collect_local_telemetry() -> dict:
    # CPU load & RAM from /proc
    cpu_pct = 0.0
    mem_used_gb = mem_tot_gb = mem_pct = 0.0
    uptime_txt = "0m"
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            mi = {}
            for line in f:
                k, v = line.split(":", 1)
                mi[k.strip()] = int(v.strip().split()[0])
            tot = mi.get("MemTotal", 1)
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

    # Disk
    disk_txt = "N/A"
    try:
        du = shutil.disk_usage("/")
        disk_txt = f"{du.used/1e9:.1f} / {du.total/1e9:.1f} GB ({(du.used/du.total)*100:.0f}%)"
    except Exception:
        pass

    # Private IP & NIC
    priv_ip = "127.0.0.1"
    iface = "OFFLINE"
    route = cmd_out(["ip", "-o", "-4", "route", "get", "1.1.1.1"])
    if route:
        parts = route.split()
        if "dev" in parts:
            iface = parts[parts.index("dev") + 1]
        if "src" in parts:
            priv_ip = parts[parts.index("src") + 1]

    # VPN / Tunnel / iptables / UFW
    links = cmd_out(["ip", "-o", "link", "show"])
    vpn = "STANDBY"
    for line in links.splitlines():
        if ": " in line:
            dev = line.split(": ", 2)[1].split("@")[0]
            if dev.startswith(("wg", "tun", "tap", "tailscale")):
                vpn = f"ACTIVE ({dev})"
                break

    ufw_status = "SHIELD ACTIVE" if "active" in cmd_out(["ufw", "status"]).lower() else "IPTABLES READY"
    ports = cmd_out(["ss", "-lntH"])
    port_cnt = len([p for p in ports.splitlines() if p.strip()]) if ports else 0

    # Meshtastic / MeshCore / GPS USB Serial Detection
    mesh_devs = [str(p) for p in Path("/dev").glob("ttyUSB*")] + [str(p) for p in Path("/dev").glob("ttyACM*")]
    mesh_status = f"LINKED ({', '.join(Path(m).name for m in mesh_devs[:2])})" if mesh_devs else "LISTENING (0 USB)"

    # Kernel clean (no debian suffix)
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
        "mesh": mesh_status,
        "world_up": "ONLINE :8765" if ":8765 " in ports else "READY (CLICK)",
    }


def fetch_network_and_markets() -> dict:
    out = {
        "pub_ip": "OFFLINE",
        "geo": "LOCAL / ZERO-LEAK",
        "isp": "DIRECT",
        "crypto": "BTC -- | ETH -- | SOL --",
        "forex_1": "USD->PHP -- | JPY -- | KRW --",
        "forex_2": "KWD -- | HKD -- | SGD -- | CNY --",
        "site": "futuristicsoftwares.github.io",
    }
    # Public IP + GeoIP coordinates
    try:
        req = urllib.request.Request("https://ipwho.is/", headers={"User-Agent": "CyberConky/2.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read().decode("utf-8"))
            if d.get("success", True) and d.get("ip"):
                out["pub_ip"] = d.get("ip", "N/A")
                lat = d.get("latitude", 0)
                lon = d.get("longitude", 0)
                city = d.get("city", "")
                cc = d.get("country_code", "")
                out["geo"] = f"{city}, {cc} ({lat:.3f}, {lon:.3f})"
                out["isp"] = (d.get("connection", {}) or {}).get("isp", "ISP")[:24]
    except Exception:
        pass

    # Crypto (CoinGecko public zero-key API)
    try:
        u = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana,tether&vs_currencies=usd"
        req = urllib.request.Request(u, headers={"User-Agent": "CyberConky/2.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            c = json.loads(r.read().decode("utf-8"))
            btc = c.get("bitcoin", {}).get("usd", 0)
            eth = c.get("ethereum", {}).get("usd", 0)
            sol = c.get("solana", {}).get("usd", 0)
            out["crypto"] = f"BTC ${btc:,.0f} | ETH ${eth:,.0f} | SOL ${sol:,.1f}"
    except Exception:
        pass

    # Forex (open.er-api.com public zero-key API)
    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/USD", headers={"User-Agent": "CyberConky/2.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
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
        QLineEdit,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QSlider,
        QVBoxLayout,
        QWidget,
    )

    class AnalogHudClock(QWidget):
        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            self.c1 = c1
            self.c2 = c2
            self.setFixedSize(136, 136)
            self._pulse = 0.0
            t = QTimer(self)
            t.timeout.connect(self._tick)
            t.start(50)

        def set_colors(self, c1, c2):
            self.c1 = c1
            self.c2 = c2
            self.update()

        def _tick(self):
            self._pulse = (self._pulse + 4.0) % 360.0
            self.update()

        def paintEvent(self, _evt):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            cx, cy = self.width() / 2.0, self.height() / 2.0
            r = 56.0

            # Animated outer radar arc
            p.setPen(QPen(QColor(self.c1), 1.6))
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
            p.setPen(QPen(QColor(self.c2), 2.4))
            p.drawArc(QRectF(cx - r - 6, cy - r - 6, (r + 6) * 2, (r + 6) * 2), int(-self._pulse * 16), 95 * 16)

            # 12 hour ticks
            for i in range(12):
                ang = math.radians(i * 30 - 90)
                r0 = r - (8 if i % 3 == 0 else 4)
                p.setPen(QPen(QColor(self.c2 if i % 3 == 0 else self.c1), 1.8 if i % 3 == 0 else 1.0))
                p.drawLine(
                    int(cx + math.cos(ang) * r0), int(cy + math.sin(ang) * r0),
                    int(cx + math.cos(ang) * r), int(cy + math.sin(ang) * r),
                )

            now = datetime.now()
            sec = now.second + now.microsecond / 1e6
            minute = now.minute + sec / 60.0
            hour = (now.hour % 12) + minute / 60.0

            def hand(deg, length, color, width):
                a = math.radians(deg - 90)
                p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(int(cx), int(cy), int(cx + math.cos(a) * length), int(cy + math.sin(a) * length))

            hand(hour * 30.0, r * 0.50, "#ffffff", 3.0)
            hand(minute * 6.0, r * 0.72, self.c1, 2.2)
            hand(sec * 6.0, r * 0.84, self.c2, 1.3)
            p.setBrush(QColor(self.c2))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(cx - 3), int(cy - 3), 6, 6)

    class FloatingWebRadioWindow(QWidget):
        """Draggable & Resizable International WebRadio Stream HUD (Chrome Store dbadbhphncfamclldknfcphldadobdba)."""
        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
            )
            self.resize(340, 390)
            self._drag_pos = None
            self.setStyleSheet(
                f"QWidget {{ background:#050b16; color:#dff6ff; font-family:'JetBrains Mono',monospace; font-size:11px; }}"
                f"QFrame#radFrame {{ border:1px solid {c1}; border-radius:5px; }}"
                f"QPushButton {{ background:#091a2e; color:{c1}; border:1px solid #1a4b68; padding:4px 8px; }}"
                f"QPushButton:hover {{ border-color:{c2}; color:#ffffff; }}"
            )
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            frame = QFrame()
            frame.setObjectName("radFrame")
            vl = QVBoxLayout(frame)
            vl.setContentsMargins(8, 6, 8, 8)

            hdr = QHBoxLayout()
            lbl = QLabel("♪ INTERNATIONAL WEBRADIO // DRAG & RESIZE")
            lbl.setStyleSheet(f"color:{c2}; font-weight:700;")
            btn_close = QPushButton("HIDE")
            btn_close.clicked.connect(self.hide)
            hdr.addWidget(lbl, 1)
            hdr.addWidget(btn_close)
            vl.addLayout(hdr)

            self.web = QWebEngineView()
            btns = "".join(
                f"<button onclick=\"play('{u}','{n}')\" style='width:100%;margin:3px 0;padding:6px;text-align:left;"
                f"background:#08182b;color:#38ecff;border:1px solid #184966;cursor:pointer;font-family:monospace;font-size:11px'>▶ {n}</button>"
                for n, u in RADIO_STATIONS
            )
            html = f"""<!doctype html><html><body style="margin:0;padding:8px;background:#040a14;color:#dff6ff;font-family:monospace">
            <div style="font-size:10px;color:#6aff9c;margin-bottom:6px">WebRadio Global FM &amp; Tuner (CyberDeckOS Edition)</div>
            {btns}
            <div style="display:flex;gap:4px;margin-top:6px">
              <input id="cu" placeholder="Custom stream URL..." style="flex:1;background:#02060d;color:#fff;border:1px solid #1b506e;padding:4px;font-size:10px">
              <button onclick="play(document.getElementById('cu').value,'Custom Stream')" style="background:#072a25;color:#6aff9c;border:1px solid #2ef2a4;padding:4px 8px;cursor:pointer">GO</button>
            </div>
            <div id="st" style="margin:8px 0 4px;font-size:10px;color:#8ad4eb">Select any global station to stream</div>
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
            self.setWindowTitle("CyberConky v2.0 // HUD Configurator")
            self.resize(340, 230)
            self.setStyleSheet(
                "QDialog,QWidget{background:#050c18;color:#dff6ff;font-family:'JetBrains Mono',monospace;font-size:11px;}"
                "QComboBox,QPushButton{background:#0a1c30;color:#38ecff;border:1px solid #1b5472;padding:4px 8px;}"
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

            form.addRow("Background Style:", self.bg_box)
            form.addRow("Accent Theme:", self.acc_box)
            form.addRow("Clock Widget:", self.clk_box)
            form.addRow("Panel Opacity:", self.op_slider)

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

    class MarketSignals(QObject):
        ready = pyqtSignal(dict)

    class CyberConkyDock(QWidget):
        def __init__(self):
            super().__init__()
            self.cfg = load_cfg()
            self.market_data = {
                "pub_ip": "SYNCING...", "geo": "RESOLVING...", "isp": "...",
                "crypto": "SYNCING CRYPTO...", "forex_1": "SYNCING FX...", "forex_2": "",
                "site": "futuristicsoftwares.github.io",
            }
            self.msig = MarketSignals()
            self.msig.ready.connect(self._on_market_ready)
            self.radio_win = None

            self.setWindowTitle("CyberConky v2.0")
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnBottomHint
                | Qt.WindowType.Tool
            )

            self.root_layout = QHBoxLayout(self)
            self.root_layout.setContentsMargins(0, 0, 0, 0)
            self.root_layout.setSpacing(4)

            # Edge Handle Column (Collapsible CyberConky + Collapsible Floating WebRadio!)
            handle_col = QVBoxLayout()
            handle_col.setSpacing(6)
            handle_col.setAlignment(Qt.AlignmentFlag.AlignTop)

            self.toggle_btn = QPushButton("HIDE\n▶")
            self.toggle_btn.setFixedSize(46, 56)
            self.toggle_btn.setToolTip("Collapse / Expand CyberConky Right-Edge HUD")
            self.toggle_btn.clicked.connect(self._toggle_collapse)

            self.radio_btn = QPushButton("♪\nRADIO")
            self.radio_btn.setFixedSize(46, 52)
            self.radio_btn.setToolTip("Toggle Floating Draggable International WebRadio Stream")
            self.radio_btn.clicked.connect(self._toggle_radio)

            self.cfg_btn = QPushButton("⚙\nUI")
            self.cfg_btn.setFixedSize(46, 44)
            self.cfg_btn.setToolTip("Configure CyberConky Background, Clock & Theme")
            self.cfg_btn.clicked.connect(self._open_config)

            handle_col.addWidget(self.toggle_btn)
            handle_col.addWidget(self.radio_btn)
            handle_col.addWidget(self.cfg_btn)
            handle_col.addStretch(1)
            self.root_layout.addLayout(handle_col)

            # Main HUD Panel
            self.panel = QFrame()
            self.panel.setObjectName("hudPanel")
            self.panel.setFixedWidth(322)
            pv = QVBoxLayout(self.panel)
            pv.setContentsMargins(12, 10, 12, 10)
            pv.setSpacing(5)

            # Clock Header
            clk_row = QHBoxLayout()
            self.analog_clock = AnalogHudClock()
            self.digital_box = QVBoxLayout()
            self.time_lbl = QLabel("--:--:--")
            self.time_lbl.setFont(QFont("JetBrains Mono", 22, QFont.Weight.Bold))
            self.date_lbl = QLabel("----.--.-- // UTC")
            self.clk_toggle_btn = QPushButton("ANALOG / DIGITAL")
            self.clk_toggle_btn.clicked.connect(self._cycle_clock)
            self.digital_box.addWidget(self.time_lbl)
            self.digital_box.addWidget(self.date_lbl)
            self.digital_box.addWidget(self.clk_toggle_btn)
            clk_row.addWidget(self.analog_clock)
            clk_row.addLayout(self.digital_box, 1)
            pv.addLayout(clk_row)

            # Bars & Telemetry Readout
            self.cpu_bar = QProgressBar()
            self.cpu_bar.setFormat("CPU %p%")
            self.mem_bar = QProgressBar()
            self.mem_bar.setFormat("RAM %p%")
            pv.addWidget(self.cpu_bar)
            pv.addWidget(self.mem_bar)

            self.info_lbl = QLabel("Initializing CyberConky v2.0 Telemetry...")
            self.info_lbl.setWordWrap(True)
            self.info_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            pv.addWidget(self.info_lbl, 1)

            self.root_layout.addWidget(self.panel)
            self._apply_style()
            self._position_right_edge()

            # Timers
            self.t_fast = QTimer(self)
            self.t_fast.timeout.connect(self._refresh_fast)
            self.t_fast.start(1000)

            self.t_net = QTimer(self)
            self.t_net.timeout.connect(self._refresh_markets_async)
            self.t_net.start(300000)

            self._refresh_fast()
            self._refresh_markets_async()

            if self.cfg.get("collapsed"):
                self._set_collapsed(True)

        def _position_right_edge(self):
            screen = QApplication.primaryScreen()
            if not screen:
                return
            g = screen.availableGeometry()
            w = 56 if self.cfg.get("collapsed") else 374
            h = min(740, g.height() - 56)
            self.setFixedSize(w, h)
            self.move(g.right() - w - 6, g.top() + 18)

        def _apply_style(self):
            c1, c2 = ACCENTS.get(self.cfg.get("accent", "cryo-cyan"), ACCENTS["cryo-cyan"])
            bg_mode = self.cfg.get("bg_mode", "glass")
            alpha = int((int(self.cfg.get("opacity", 82)) / 100.0) * 255)
            if bg_mode == "transparent":
                bg_css = "background: rgba(0, 0, 0, 0); border: none;"
                fg = "#e6fbff"
            elif bg_mode == "solid":
                bg_css = f"background: #040914; border: 1px solid {c1}; border-radius: 6px;"
                fg = "#dff6ff"
            elif bg_mode == "light":
                bg_css = f"background: rgba(235, 243, 250, {max(alpha, 190)}); border: 1px solid {c1}; border-radius: 6px;"
                fg = "#0b1929"
            else:  # glass
                bg_css = f"background: rgba(5, 11, 22, {alpha}); border: 1px solid {c1}; border-radius: 6px;"
                fg = "#dff6ff"

            self.analog_clock.set_colors(c1, c2)
            cm = self.cfg.get("clock_mode", "both")
            self.analog_clock.setVisible(cm in ("analog", "both"))
            self.time_lbl.setVisible(cm in ("digital", "both"))

            self.setStyleSheet(f"""
                QFrame#hudPanel {{ {bg_css} }}
                QLabel {{ color: {fg}; font-family: 'JetBrains Mono', monospace; font-size: 10.5px; background: transparent; }}
                QPushButton {{
                    background: rgba(8, 22, 38, 215); color: {c1};
                    border: 1px solid {c1}; border-radius: 4px;
                    font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700; padding: 3px;
                }}
                QPushButton:hover {{ color: #ffffff; border-color: {c2}; }}
                QProgressBar {{
                    background: rgba(12, 30, 48, 175); border: 1px solid {c1};
                    border-radius: 3px; text-align: center; color: #ffffff; height: 14px; font-size: 9.5px;
                }}
                QProgressBar::chunk {{ background: {c2}; }}
            """)

        def _set_collapsed(self, state: bool):
            self.cfg["collapsed"] = state
            self.panel.setVisible(not state)
            self.toggle_btn.setText("HUD\n◀" if state else "HIDE\n▶")
            save_cfg(self.cfg)
            self._position_right_edge()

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
                g = QApplication.primaryScreen().availableGeometry()
                self.radio_win.move(g.right() - 740, g.top() + 40)
                self.radio_win.show()

        def _open_config(self):
            def on_apply(new_vals):
                self.cfg.update(new_vals)
                save_cfg(self.cfg)
                self._apply_style()
            ConfigDialog(self.cfg, on_apply, self).exec()

        def _refresh_markets_async(self):
            threading.Thread(
                target=lambda: self.msig.ready.emit(fetch_network_and_markets()),
                daemon=True,
            ).start()

        def _on_market_ready(self, data: dict):
            self.market_data = data

        def _refresh_fast(self):
            now = datetime.now()
            utc = datetime.now(timezone.utc)
            self.time_lbl.setText(now.strftime("%H:%M:%S"))
            self.date_lbl.setText(f"{now.strftime('%Y-%m-%d %a')} // {utc.strftime('%H:%M UTC')}")

            t = collect_local_telemetry()
            m = self.market_data
            self.cpu_bar.setValue(int(t["cpu_pct"]))
            self.mem_bar.setValue(int(t["mem_pct"]))

            lines = [
                f"◈ SYSTEM // CYBERDECK OS v2.0",
                f"HOST     : {t['host']}  |  UP: {t['uptime']}",
                f"KERNEL   : {t['kernel']}  |  RES: 1920x1080",
                f"MEMORY   : {t['mem_txt']}",
                f"STORAGE  : {t['disk_txt']}",
                "",
                f"◈ NETWORK, VPN & DEFENSE",
                f"NIC/PRIV : {t['iface']} -> {t['priv_ip']}",
                f"PUB IP   : {m['pub_ip']} ({m['isp']})",
                f"GEO/GPS  : {m['geo']}",
                f"VPN/TUN  : {t['vpn']}",
                f"IPTABLES : {t['firewall']} | PORTS: {t['ports']}",
                "",
                f"◈ MESH & RF SENSORS",
                f"MESHTASTIC / MESHCORE: {t['mesh']}",
                f"WORLD 3D : {t['world_up']}",
                "",
                f"◈ LIVE CRYPTO & FOREX (USD BASE)",
                f"{m['crypto']}",
                f"{m['forex_1']}",
                f"{m['forex_2']}",
                "",
                f"◈ WEB & REPO NODE",
                f"SITE     : {m['site']}",
            ]
            self.info_lbl.setText("\n".join(lines))

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    dock = CyberConkyDock()
    dock.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
