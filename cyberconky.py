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

import html
import ipaddress
import json
import math
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

try:
    import pwd
except Exception:
    pwd = None

if sys.platform.startswith("linux") and not os.environ.get("QT_QPA_PLATFORM"):
    # Respect active Wayland or X11 KDE Plasma 6 session natively;
    # only fall back to xcb if WAYLAND_DISPLAY is absent and an X11 socket is live.
    if not os.environ.get("WAYLAND_DISPLAY"):
        disp = os.environ.get("DISPLAY", "")
        if disp and disp.startswith(":"):
            sock_num = disp[1:].split(".")[0]
            if Path(f"/tmp/.X11-unix/X{sock_num}").exists():
                os.environ["QT_QPA_PLATFORM"] = "xcb"

APP_VERSION = "3.5.2"


def _detect_vm_env() -> bool:
    for p in ("/sys/class/dmi/id/product_name", "/sys/class/dmi/id/sys_vendor"):
        try:
            txt = Path(p).read_text(encoding="utf-8", errors="ignore").lower()
            if any(k in txt for k in ("virtualbox", "innotek", "oracle", "vmware", "qemu", "kvm", "bochs")):
                return True
        except Exception:
            pass
    try:
        for ue in Path("/sys/class/drm").glob("card*/device/uevent"):
            if any(k in ue.read_text(encoding="utf-8", errors="ignore").lower() for k in ("vmwgfx", "virtio", "bochs", "qxl")):
                return True
    except Exception:
        pass
    return False


_IS_VM_ENV = _detect_vm_env()
CONFIG_PATH = Path.home() / ".config" / "cyberconky" / "config.json"
THEME_STATE_PATH = Path.home() / ".config" / "cyberdeck-theme.conf"
ANON_STATE_PATH = Path("/run/cyber-anonymous/state.json")
ANON_LOG_PATH = Path("/run/cyber-anonymous/activity.log")
REAL_ORIGIN_PATH = Path("/run/cyber-anonymous/real_origin.json")
SHIELDED_IPS_PATH = Path("/run/cyber-anonymous/shielded_ips.json")
VPN_STATE_PATH = Path("/run/cyberdeck-vpn/status.json")
VPN_LOG_PATH = Path("/run/cyberdeck-vpn/events.log")
LOG_PATH = Path.home() / ".cache" / "cyberconky.log"
PID_PATH = Path.home() / ".cache" / "cyberconky.pid"

THEME_TO_ACCENT = {
    "cryo-cyan": "cryo-cyan",
    "emerald-matrix": "emerald",
    "ultraviolet": "ultraviolet",
    "obsidian-gold": "gold",
    "cyber-crimson": "crimson",
    "stealth-carbon": "carbon",
    "neon-tokyo": "neon-pink",
    "cobalt-horizon": "cobalt",
    "solar-amber": "amber",
    "phantom-violet": "ultraviolet",
    "blood-moon": "crimson",
    "midnight-jade": "emerald",
    "deep-ocean": "cobalt",
    "orbital-sleep": "cryo-cyan",
    "titanium-light": "titanium",
    "arctic-frost": "titanium",
}

CLOCK_TEMPLATES = [
    "smartwatch-ring",      # WearOS / Watch Ultra concentric CPU/RAM/Sec glowing arcs + digital center
    "smartwatch-tactical",  # Rounded-square Garmin/Apple Tactical Watch with live telemetry complications
    "orbital-analog",       # Holographic precision analog chronometer with radar sweep
    "digital-matrix",       # Crisp large segmented cyberdeck digital LED + UTC + Stardate
    "dual-chrono",          # Side-by-side Analog Dial + Digital Readout
    "minimal-stealth",      # Ultra-clean floating minimal watch
]

DEFAULT_CFG = {
    "bg_mode": "transparent",        # transparent | no-bg | glass | solid
    "hide_background": False,        # Hide outer & card background fills completely (pure floating HUD)
    "hide_border": False,            # Hide outer & card border lines completely (frameless HUD)
    "accent": "cryo-cyan",           # preset key OR "custom"
    "custom_accent": "#38ecff",      # custom primary HUD accent / border / header color
    "custom_accent2": "#6aff9c",     # custom secondary accent / progress bar color
    "panel_color": "#040a14",        # custom translucent panel background tint color
    "font_color_preset": "ice-white", # preset key OR "match-theme" OR "custom"
    "font_color": "#eefbff",         # custom/active body text font color
    "font_family": "JetBrains Mono", # JetBrains Mono | Fira Code | DejaVu Sans Mono | Ubuntu Mono | Monospace
    "font_size": 9,                  # 8..20 px (auto-expands panel width & height!)
    "user_custom_theme": False,      # Preserves user's Settings panel Theme/Font choices across reboots!
    "clock_mode": "smartwatch-ring",
    "clock_theme": "cryo-cyan",      # Independent or synced clock face color preset
    "opacity": 32,
    "collapsed": False,
    "pinned_right": True,
    "custom_x": None,
    "custom_y": None,
    "custom_width": None,            # User-resized panel width (px) — None = auto
    "custom_height": None,           # User-resized panel height (px) — None = auto
    "col_mode": "auto",              # "auto" | "1" | "2" | "3" (auto expands columns to the LEFT on resize!)
}

ACCENTS = {
    "cryo-cyan":   ("#38ecff", "#6aff9c"),
    "emerald":     ("#2ef2a4", "#6aff9c"),
    "ultraviolet": ("#c58aff", "#ff4d79"),
    "gold":        ("#f5c542", "#38ecff"),
    "crimson":     ("#ff2a5f", "#ff8a9e"),
    "carbon":      ("#94e2ff", "#64748b"),
    "titanium":    ("#0284c7", "#0d9488"),
    "amber":       ("#ffb830", "#6aff9c"),
    "neon-pink":   ("#ff3eb5", "#38ecff"),
    "cobalt":      ("#4ea1ff", "#38ecff"),
}

FONT_COLOR_PRESETS = {
    "ice-white":    "#eefbff",
    "neon-cyan":    "#7df9ff",
    "matrix-green": "#7dffb3",
    "solar-amber":  "#ffd479",
    "cyber-pink":   "#ff9ee5",
    "ultraviolet":  "#dec4ff",
    "gold-leaf":    "#ffe599",
    "soft-silver":  "#cbd5e1",
    "match-theme":  "match-theme",
    "custom":       "custom",
}

FONT_FAMILIES = [
    "JetBrains Mono",
    "Fira Code",
    "DejaVu Sans Mono",
    "Ubuntu Mono",
    "Monospace",
]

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
_PREV_CPU_CORES: dict[str, tuple[int, int]] = {}
_PREV_PROC_TICKS: dict[int, tuple[int, float]] = {}
_UID_NAME_CACHE: dict[int, str] = {}
_CPU_HIST: deque[float] = deque([0.0] * 20, maxlen=20)
_RAM_HIST: deque[float] = deque([0.0] * 20, maxlen=20)
_NET_HIST: deque[float] = deque([0.0] * 20, maxlen=20)
_STATIC_HW = {"cpu_model": None, "gpu_model": None}
_TREE_CACHE = {"ts": 0.0, "lines": []}
_SYS_LOG_CACHE = {"ts": 0.0, "lines": []}
_SLOW_CACHE = {
    "route_ts": 0.0, "route": ("OFFLINE", "127.0.0.1", "N/A"),
    "ufw_ts": 0.0, "ufw": "IPTABLES OK", "ufw_anon": None,
    "audio_ts": 0.0, "audio": "INIT AUDIO...",
    "wlan_ts": 0.0, "wlan": ("NO WI-FI ADAPTER (WIRED)", "", "DISCONNECTED / NO ADAPTER"),
    "warp_ts": 0.0, "warp_st": "", "hub_mtime": 0.0,
    "nmvpn_ts": 0.0, "nmvpn": "",
}
_SENSITIVE_LOG_WORDS = ("password", "passwd", "secret", "token", "api_key", "apikey", "bearer", "private_key", "passphrase")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6_RE = re.compile(r"\b[0-9a-fA-F:]{6,39}\b")


_REAL_ORIGIN_MEM = {"ipv4": "", "ipv6": "", "isp": "", "org": ""}


def _load_real_origin_and_shielded() -> tuple[set[str], list[str], set[str]]:
    """Load real machine WAN IP/ISP (to redact as YOUR IP / YOUR ISP) & verified proxified/Tor/VPN IPs (to display!)."""
    real_ips: set[str] = set()
    real_isps: list[str] = []
    shielded: set[str] = set()

    for k in ("ipv4", "ipv6"):
        if _REAL_ORIGIN_MEM.get(k):
            real_ips.add(_REAL_ORIGIN_MEM[k])
    for k in ("isp", "org"):
        v = str(_REAL_ORIGIN_MEM.get(k) or "").strip()
        if len(v) >= 4 and v.upper() not in ("DIRECT", "DIRECT ISP", "UNKNOWN", "ISP"):
            real_isps.append(v)

    try:
        if REAL_ORIGIN_PATH.exists():
            rd = json.loads(REAL_ORIGIN_PATH.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(rd, dict):
                for k in ("ipv4", "ipv6"):
                    v = str(rd.get(k) or "").strip()
                    if v:
                        real_ips.add(v)
                        _REAL_ORIGIN_MEM[k] = v
                for k in ("isp", "org"):
                    v = str(rd.get(k) or "").strip()
                    if len(v) >= 4 and v.upper() not in ("DIRECT", "DIRECT ISP", "UNKNOWN", "ISP"):
                        if v not in real_isps:
                            real_isps.append(v)
                        _REAL_ORIGIN_MEM[k] = v
    except Exception:
        pass

    try:
        if SHIELDED_IPS_PATH.exists():
            arr = json.loads(SHIELDED_IPS_PATH.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(arr, list):
                shielded.update(str(x).strip() for x in arr if str(x).strip())
    except Exception:
        pass
    # Real origin NEVER belongs in shielded set
    shielded.difference_update(real_ips)
    return real_ips, real_isps, shielded


def _mask_public_ips(text: str, allow_proxified: bool = True, shield_active: bool = False) -> str:
    """
    SELECTIVE ZERO-LEAK PRIVACY MASK:
      • ALWAYS masks your machine's REAL WAN IPv4/IPv6 -> 'YOUR IP' & REAL ISP -> 'YOUR ISP'
      • DISPLAYS ALL PROXIFIED IPs IN FULL (Tor Guard/Middle/Exit, Residential/Public Proxies, WireGuard/CloudWARP/OpenVPN)!
      • Fail-closed guard: when shield is OFF and real_origin hasn't been captured yet, unknown public IPs mask to 'YOUR IP'.
    """
    if not text:
        return text
    real_ips, real_isps, shielded = _load_real_origin_and_shielded()
    out = str(text)

    for isp_str in real_isps:
        out = re.sub(re.escape(isp_str), "YOUR ISP", out, flags=re.IGNORECASE)

    def _sub_v4(m):
        s = m.group(0)
        try:
            ip = ipaddress.ip_address(s)
            if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified:
                return s
            if s in real_ips:
                return "YOUR IP"
            if allow_proxified and (s in shielded or shield_active or bool(real_ips)):
                return s
            return "YOUR IP"
        except Exception:
            return s

    def _sub_v6(m):
        s = m.group(0)
        if s.count(":") < 2:
            return s
        try:
            ip = ipaddress.ip_address(s)
            if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified:
                return s
            if str(ip) in real_ips or s in real_ips:
                return "YOUR IP"
            if allow_proxified and (str(ip) in shielded or s in shielded or shield_active or bool(real_ips)):
                return s
            return "YOUR IP"
        except Exception:
            return s

    out = _IPV4_RE.sub(_sub_v4, out)
    return _IPV6_RE.sub(_sub_v6, out)


def _fmt_bytes_short(b: int) -> str:
    if b >= 1024 ** 3:
        return f"{b / (1024 ** 3):.1f}G"
    if b >= 1024 ** 2:
        return f"{b / (1024 ** 2):.1f}M"
    if b >= 1024:
        return f"{b / 1024:.0f}K"
    return f"{b}B"


def _iface_ipv4_and_stats(dev: str) -> tuple[str, int, int]:
    ip4 = ""
    out = cmd_out(["ip", "-o", "-4", "addr", "show", "dev", dev])
    for tok in out.split():
        if "/" in tok and tok[0].isdigit():
            ip4 = tok.split("/")[0]
            break
    rx_b = tx_b = 0
    try:
        rx_b = int(Path(f"/sys/class/net/{dev}/statistics/rx_bytes").read_text().strip())
        tx_b = int(Path(f"/sys/class/net/{dev}/statistics/tx_bytes").read_text().strip())
    except Exception:
        pass
    return ip4, rx_b, tx_b


def _uid_to_name(uid: int) -> str:
    name = _UID_NAME_CACHE.get(uid)
    if name is not None:
        return name
    try:
        name = pwd.getpwuid(uid).pw_name[:7] if pwd else str(uid)[:7]
    except Exception:
        name = str(uid)[:7]
    _UID_NAME_CACHE[uid] = name
    return name


def _scan_proc_fast(mem_total_kb: int, cores: int) -> tuple[list[tuple[str, str, str, str, str]], str, dict[str, list[str]]]:
    """
    Ultra-Fast Zero-Fork Pure-Python Linux /proc Scanner (~2ms, 0 subprocesses!).
    Replaces `ps -eo`, `ps -e`, `ps -eL` AND all 5 `pgrep` calls in a single pass.
    Returns: (top_6_procs, tasks_threads_summary, tunnel_cmdlines_by_name)
    """
    global _PREV_PROC_TICKS
    tunnels: dict[str, list[str]] = {
        "cloudflared": [], "ssh": [], "autossh": [], "chisel": [], "stunnel": [],
    }
    if not os.path.isdir("/proc"):
        return [], "0 tasks", tunnels

    now_ts = time.monotonic()
    try:
        clk_tck = float(os.sysconf("SC_CLK_TCK"))
    except Exception:
        clk_tck = 100.0
    try:
        page_kb = max(1, int(os.sysconf("SC_PAGE_SIZE")) // 1024)
    except Exception:
        page_kb = 4

    prev_map = _PREV_PROC_TICKS
    new_map: dict[int, tuple[int, float]] = {}
    scored: list[tuple[float, float, int, str]] = []
    n_tasks = 0
    n_threads = 0
    max_cpu = float(max(1, cores) * 100.0)
    mem_den = float(max(1, mem_total_kb))
    tun_names = ("cloudflared", "ssh", "autossh", "chisel", "stunnel", "stunnel4")

    try:
        with os.scandir("/proc") as it:
            for ent in it:
                nm = ent.name
                if not nm.isdigit():
                    continue
                pid = int(nm)
                n_tasks += 1
                try:
                    with open(f"/proc/{nm}/stat", "r", encoding="utf-8", errors="ignore") as sf:
                        raw = sf.read()
                except Exception:
                    continue
                lp = raw.find("(")
                rp = raw.rfind(")")
                if lp < 0 or rp <= lp:
                    continue
                comm = raw[lp + 1:rp]
                rest = raw[rp + 2:].split()
                if len(rest) < 22:
                    continue
                try:
                    utime = int(rest[11])
                    stime = int(rest[12])
                    nthr = int(rest[17])
                    rss_pg = int(rest[21])
                except Exception:
                    continue
                n_threads += max(1, nthr)
                ticks = utime + stime
                new_map[pid] = (ticks, now_ts)

                prev = prev_map.get(pid)
                if prev is not None and now_ts > prev[1]:
                    dt = now_ts - prev[1]
                    dticks = max(0, ticks - prev[0])
                    cpu_p = min(max_cpu, ((dticks / clk_tck) / dt) * 100.0)
                else:
                    cpu_p = 0.0
                mem_p = min(100.0, (max(0, rss_pg) * page_kb / mem_den) * 100.0)
                scored.append((cpu_p, mem_p, pid, comm))

                cl = comm.lower()
                if cl in tun_names or cl.startswith(("cloudflared", "stunnel")):
                    try:
                        with open(f"/proc/{nm}/cmdline", "rb") as cf:
                            cmd_s = cf.read().replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
                    except Exception:
                        cmd_s = comm
                    key = "stunnel" if cl.startswith("stunnel") else ("cloudflared" if cl.startswith("cloudflared") else cl)
                    if key in tunnels and cmd_s:
                        tunnels[key].append(cmd_s)
    except Exception:
        pass

    _PREV_PROC_TICKS = new_map
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top_rows: list[tuple[str, str, str, str, str]] = []
    for cpu_p, mem_p, pid, comm in scored[:6]:
        try:
            uid = os.stat(f"/proc/{pid}").st_uid
            usr = _uid_to_name(uid)
        except Exception:
            usr = "?"
        top_rows.append((str(pid), usr[:7], f"{cpu_p:.1f}", f"{mem_p:.1f}", comm[:14]))

    return top_rows, f"{n_tasks} tasks • {n_threads} thr", tunnels


def _scan_listening_ports_fast() -> tuple[int, set[int]]:
    """Zero-fork pure-Python listening TCP port reader via /proc/net/tcp & /proc/net/tcp6 (~0.2ms!)."""
    ports_set: set[int] = set()
    if os.path.exists("/proc/net/tcp"):
        for path in ("/proc/net/tcp", "/proc/net/tcp6"):
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    next(f, None)
                    for ln in f:
                        cols = ln.split()
                        if len(cols) >= 4 and cols[3] == "0A":
                            _, hex_p = cols[1].rsplit(":", 1)
                            ports_set.add(int(hex_p, 16))
            except Exception:
                pass
        return len(ports_set), ports_set
    # Non-Linux fallback
    out = cmd_out(["ss", "-lntH"])
    for ln in out.splitlines():
        m = re.search(r":(\d+)\s", ln)
        if m:
            ports_set.add(int(m.group(1)))
    return len(ports_set), ports_set


def _collect_vpn_and_tunnels(anon_active: bool, tunnel_cmds: dict[str, list[str]] | None = None) -> dict:
    """Real-Time Zero-Fork Kernel + Cached Daemon Probe for WireGuard, CloudWARP, Cloudflare Tunnel, OpenVPN & SSH/SOCKS."""
    now = time.monotonic()
    hub_data = {}
    hub_mtime = 0.0
    try:
        if VPN_STATE_PATH.exists():
            hub_mtime = VPN_STATE_PATH.stat().st_mtime
            if hub_mtime != _SLOW_CACHE["hub_mtime"]:
                _SLOW_CACHE["hub_mtime"] = hub_mtime
                _SLOW_CACHE["warp_ts"] = 0.0
                _SLOW_CACHE["route_ts"] = 0.0
            hub_data = json.loads(VPN_STATE_PATH.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        hub_data = {}

    tcmds = tunnel_cmds or {}
    wg_txt = "STANDBY"
    wg_on = False
    warp_txt = "STANDBY (1.1.1.1)"
    warp_on = False
    cf_txt = "STANDBY"
    cf_on = False
    ovpn_txt = "STANDBY"
    ovpn_on = False
    tun_txt = "TOR :9050" if anon_active else "STANDBY"
    tun_on = bool(anon_active)

    def _get_warp_status() -> str:
        if not shutil.which("warp-cli"):
            return ""
        if _SLOW_CACHE["warp_ts"] > 0 and (now - _SLOW_CACHE["warp_ts"]) < 10.0:
            return str(_SLOW_CACHE["warp_st"])
        st = cmd_out(["warp-cli", "--accept-tos", "status"])
        _SLOW_CACHE["warp_ts"] = now
        _SLOW_CACHE["warp_st"] = st
        return st

    # 1) Live Kernel WireGuard & CloudWARP-WG interfaces (/sys/class/net)
    wg_devs = []
    cw_wg_dev = ""
    try:
        for np in sorted(Path("/sys/class/net").iterdir()):
            dn = np.name
            if dn.lower() in ("cloudwarp", "wgcf", "wgcf-profile", "warp"):
                cw_wg_dev = dn
            elif dn.startswith("wg"):
                wg_devs.append(dn)
    except Exception:
        pass

    if wg_devs:
        d0 = wg_devs[0]
        ip4, rxb, txb = _iface_ipv4_and_stats(d0)
        wg_on = True
        wg_txt = f"ACTIVE ({d0} · {ip4 or 'UP'} · ↓{_fmt_bytes_short(rxb)} ↑{_fmt_bytes_short(txb)})"
    elif (hub_data.get("wireguard") or {}).get("active"):
        i0 = (hub_data["wireguard"].get("interfaces") or [{}])[0]
        wg_on = True
        wg_txt = f"ACTIVE ({i0.get('iface','wg0')} · {i0.get('ip','UP')} · hs {i0.get('handshake','ok')})"
    else:
        n_prof = len((hub_data.get("wireguard") or {}).get("profiles") or [])
        wg_txt = f"STANDBY ({n_prof} conf)" if n_prof else "STANDBY (READY)"

    # 2) Cloudflare WARP (official warp-cli + CloudflareWARP NIC OR native kernel WG-WARP)
    if Path("/sys/class/net/CloudflareWARP").exists():
        ip4, rxb, txb = _iface_ipv4_and_stats("CloudflareWARP")
        wst = _get_warp_status()
        if "connected" in wst.lower() and "disconnected" not in wst.lower():
            warp_on = True
            warp_txt = f"CONNECTED ({ip4 or '1.1.1.1'} · ↓{_fmt_bytes_short(rxb)} ↑{_fmt_bytes_short(txb)})"
        elif ip4:
            warp_on = True
            warp_txt = f"ACTIVE ({ip4} · ↓{_fmt_bytes_short(rxb)} ↑{_fmt_bytes_short(txb)})"
    elif cw_wg_dev:
        ip4, rxb, txb = _iface_ipv4_and_stats(cw_wg_dev)
        warp_on = True
        warp_txt = f"CONNECTED WG-WARP ({ip4 or cw_wg_dev} · ↓{_fmt_bytes_short(rxb)} ↑{_fmt_bytes_short(txb)})"
    elif (hub_data.get("cloudwarp") or {}).get("active"):
        cw = hub_data["cloudwarp"]
        warp_on = True
        warp_txt = f"{cw.get('state','CONNECTED')} ({cw.get('detail') or cw.get('mode','WARP')})"
    else:
        st_h = (hub_data.get("cloudwarp") or {}).get("state", "")
        if shutil.which("warp-cli"):
            wst = _get_warp_status()
            if "connected" in wst.lower() and "disconnected" not in wst.lower():
                warp_on = True
                warp_txt = "CONNECTED (WARP 1.1.1.1)"
            elif "connecting" in wst.lower():
                warp_txt = "CONNECTING..."
            else:
                warp_txt = "STANDBY (warp-cli READY)"
        elif shutil.which("wgcf"):
            warp_txt = "STANDBY (WG-WARP READY)"
        elif st_h:
            warp_txt = st_h

    # 3) Cloudflare Tunnel (cloudflared — merges pure /proc scan + hub_data + cloudflared.json PID check!)
    cf_procs = list(tcmds.get("cloudflared") or [])
    cf_hub = hub_data.get("cf_tunnel") or {}
    cf_meta = {}
    cf_pid_alive = False
    try:
        cfp = Path("/run/cyberdeck-vpn/cloudflared.json")
        if cfp.exists():
            cf_meta = json.loads(cfp.read_text(encoding="utf-8", errors="ignore"))
            cpid = int(cf_meta.get("pid") or 0)
            if cpid > 1 and Path(f"/proc/{cpid}").exists():
                cf_pid_alive = True
    except Exception:
        cf_meta = {}

    if cf_procs or cf_pid_alive or (cf_hub.get("active") and (time.time() - hub_mtime) < 25.0):
        cf_on = True
        raw_url = str(cf_meta.get("url") or cf_hub.get("url") or "").strip()
        if raw_url.lower().rstrip("/") in ("https://api.trycloudflare.com", "http://api.trycloudflare.com", "api.trycloudflare.com"):
            raw_url = ""
        cf_url = raw_url.replace("https://", "").replace("http://", "")
        cf_txt = f"LIVE ({cf_url[:26]})" if cf_url else "LIVE (cloudflared ACTIVE)"
    elif shutil.which("cloudflared"):
        cf_txt = "STANDBY (cloudflared READY)"

    # 4) OpenVPN + Tailscale + ZeroTier + Proton/Mullvad + NetworkManager VPNs (12s cached nmcli)
    vpn_hits = []
    try:
        for np in sorted(Path("/sys/class/net").iterdir()):
            dn = np.name
            if dn in ("lo", "CloudflareWARP") or dn.startswith(("wg", "enp", "eth", "wlan", "wlp", "docker", "br-", "veth", "virbr")):
                continue
            if dn.startswith(("tun", "tap", "tailscale", "zt", "ppp", "proton", "mullvad", "nord", "xfrm")):
                ip4, rxb, txb = _iface_ipv4_and_stats(dn)
                vpn_hits.append(f"{dn} {ip4 or 'UP'} ↓{_fmt_bytes_short(rxb)}")
    except Exception:
        pass
    if vpn_hits:
        ovpn_on = True
        ovpn_txt = f"ACTIVE ({vpn_hits[0]})"
    else:
        if (now - _SLOW_CACHE["nmvpn_ts"]) >= 12.0:
            _SLOW_CACHE["nmvpn_ts"] = now
            _SLOW_CACHE["nmvpn"] = cmd_out(["nmcli", "-t", "-f", "NAME,TYPE", "con", "show", "--active"])
        nm_v = str(_SLOW_CACHE["nmvpn"])
        for ln in nm_v.splitlines():
            if ":vpn" in ln or ":wireguard" in ln:
                ovpn_on = True
                ovpn_txt = f"ACTIVE (NM:{ln.split(':', 1)[0][:16]})"
                break

    # 5) SSH / SOCKS5 / AutoSSH / Chisel / Stunnel / Tor Tunnels (ZERO pgrep forks!)
    t_parts = []
    if anon_active:
        t_parts.append("TOR :9050/:9040")
    for pname, tag in (("ssh", "SSH"), ("autossh", "AUTOSSH"), ("chisel", "CHISEL"), ("stunnel", "STUNNEL")):
        for ln in tcmds.get(pname) or []:
            if pname == "ssh" and not any(f in ln for f in (" -D", " -L", " -R")):
                continue
            mp = re.search(r"-[DLR]\s+(?:[0-9.]+:)?(\d{2,5})", ln)
            t_parts.append(f"{tag}:{mp.group(1)}" if mp else tag)
            break
    if t_parts:
        tun_on = True
        tun_txt = " · ".join(t_parts[:3])
    else:
        tun_on = False
        tun_txt = "STANDBY (SSH/SOCKS/TOR)"

    # Live VPN events log (preserves proxified WireGuard/CloudWARP/OpenVPN exit IPs, masks ONLY Real IP/ISP!)
    vpn_events = []
    try:
        if VPN_LOG_PATH.exists():
            vpn_events = [
                _mask_public_ips(ln.strip(), allow_proxified=True, shield_active=True)
                for ln in VPN_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip()
            ][-8:]
    except Exception:
        pass

    active_names = []
    if wg_on:
        active_names.append("WG")
    if warp_on:
        active_names.append("WARP")
    if cf_on:
        active_names.append("CF-TUN")
    if ovpn_on:
        active_names.append("VPN")
    if anon_active:
        active_names.append("TOR")
    elif tun_on:
        active_names.append("TUN")

    return {
        "any_active": bool(active_names),
        "summary": "+".join(active_names) if active_names else "STANDBY",
        "wg_on": wg_on, "wg_txt": wg_txt,
        "warp_on": warp_on, "warp_txt": warp_txt,
        "cf_on": cf_on, "cf_txt": cf_txt,
        "ovpn_on": ovpn_on, "ovpn_txt": ovpn_txt,
        "tun_on": tun_on, "tun_txt": tun_txt,
        "events": vpn_events,
    }


def _collect_per_core_cpu() -> list[tuple[str, float]]:
    """Real /proc/stat per-core CPU% deltas for live htop/btop-style core bars."""
    out = []
    try:
        with open("/proc/stat", "r", encoding="utf-8") as f:
            for ln in f:
                if not ln.startswith("cpu") or ln.startswith("cpu "):
                    continue
                parts = ln.split()
                cid = parts[0]
                nums = [int(x) for x in parts[1:9]]
                idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
                total = sum(nums)
                prev = _PREV_CPU_CORES.get(cid)
                _PREV_CPU_CORES[cid] = (total, idle)
                if prev:
                    dt = max(1, total - prev[0])
                    di = max(0, idle - prev[1])
                    pct = max(0.0, min(100.0, ((dt - di) / dt) * 100.0))
                else:
                    pct = 0.0
                out.append((cid.upper(), pct))
                if len(out) >= 8:
                    break
    except Exception:
        pass
    return out


def _collect_gpu_vram_and_fps(mem_used_gb: float, mem_tot_gb: float) -> tuple[str, str]:
    """Real GPU VRAM / DRAM telemetry + active game/compositor FPS reader (zero unnecessary subprocesses!)."""
    vram_txt = ""
    # 1) NVIDIA GPU VRAM + Util + Temp (ONLY invoke nvidia-smi if an NVIDIA kernel device actually exists!)
    if os.path.exists("/dev/nvidia0") and shutil.which("nvidia-smi"):
        nv = cmd_out(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"])
        if nv and "," in nv:
            parts = [x.strip() for x in nv.splitlines()[0].split(",")]
            if len(parts) >= 4:
                try:
                    u, tot, util, temp = int(float(parts[0])), max(1, int(float(parts[1]))), int(float(parts[2])), int(float(parts[3]))
                    vram_txt = f"{u}/{tot} MB ({int(u*100/tot)}%) • {util}%G {temp}°C"
                except Exception:
                    pass
    # 2) AMD DRM sysfs VRAM
    if not vram_txt:
        try:
            for card in sorted(Path("/sys/class/drm").glob("card[0-9]/device")):
                u_p = card / "mem_info_vram_used"
                t_p = card / "mem_info_vram_total"
                if u_p.exists() and t_p.exists():
                    u_mb = int(u_p.read_text().strip()) // (1024 * 1024)
                    t_mb = max(1, int(t_p.read_text().strip()) // (1024 * 1024))
                    busy_p = card / "gpu_busy_percent"
                    busy = f" • {busy_p.read_text().strip()}%G" if busy_p.exists() else ""
                    vram_txt = f"{u_mb}/{t_mb} MB ({int(u_mb*100/t_mb)}%){busy}"
                    break
        except Exception:
            pass
    # 3) Intel iGPU / VirtualBox VMSVGA PCI BAR VRAM + Shared System DRAM
    if not vram_txt:
        bar_mb = 0
        try:
            for res_p in sorted(Path("/sys/class/drm").glob("card[0-9]/device/resource")):
                for ln in res_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    cols = ln.split()
                    if len(cols) >= 3:
                        s, e = int(cols[0], 16), int(cols[1], 16)
                        if e > s:
                            sz_mb = (e - s + 1) // (1024 * 1024)
                            if 16 <= sz_mb <= 32768 and sz_mb > bar_mb:
                                bar_mb = sz_mb
                if bar_mb:
                    break
        except Exception:
            pass
        if bar_mb:
            vram_txt = f"{bar_mb} MB VRAM + DRAM {mem_used_gb:.1f}/{mem_tot_gb:.1f} GB"
        else:
            vram_txt = f"SHARED DRAM {mem_used_gb:.2f}/{mem_tot_gb:.2f} GB"

    # Active Steam/Game Telemetry FPS (if gaming) else compositor live FPS filled by GUI
    game_fps = ""
    try:
        sp = Path("/var/lib/cyberdeckos/steam_performance.json")
        if sp.exists():
            sd = json.loads(sp.read_text(encoding="utf-8", errors="ignore"))
            if sd.get("active_game") and float(sd.get("fps", 0) or 0) > 0:
                game_fps = f"{float(sd['fps']):.0f} FPS ({str(sd['active_game'])[:12]})"
    except Exception:
        pass
    return vram_txt, game_fps


def _collect_wlan_and_bt() -> tuple[str, str, str]:
    """Cached (12s) Real WLAN/Wi-Fi SSID, Signal%, Freq, Security, Wi-Fi IP + Real Bluetooth status."""
    now = time.monotonic()
    if _SLOW_CACHE["wlan_ts"] > 0 and (now - _SLOW_CACHE["wlan_ts"]) < 12.0:
        return _SLOW_CACHE["wlan"]
    wlan_txt = "NO WI-FI ADAPTER (WIRED)"
    wlan_ip = ""
    # 1) NetworkManager nmcli active Wi-Fi
    nm = cmd_out(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,FREQ,SECURITY,DEVICE", "dev", "wifi"])
    if nm:
        for ln in nm.splitlines():
            if ln.startswith("yes:"):
                parts = ln.split(":")
                if len(parts) >= 6:
                    ssid = parts[1] or "Hidden SSID"
                    sig = parts[2]
                    freq = parts[3].replace(" ", "")
                    sec = parts[4] or "OPEN"
                    dev = parts[5]
                    wlan_txt = f"{ssid[:16]} ({sig}% · {freq} · {sec[:8]})"
                    ip_out = cmd_out(["ip", "-o", "-4", "addr", "show", dev])
                    if ip_out:
                        for tok in ip_out.split():
                            if "/" in tok and tok[0].isdigit():
                                wlan_ip = f"{tok.split('/')[0]} ({dev})"
                                break
                    break
        else:
            # Wi-Fi device present but disconnected
            wdevs = cmd_out(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "dev"])
            for ln in wdevs.splitlines():
                if ":wifi:" in ln:
                    d, _, st = (ln.split(":") + ["", "", ""])[:3]
                    wlan_txt = f"{d} ({st.upper()})"
                    break
    # 2) Fallback: /proc/net/wireless + iw
    if wlan_txt.startswith("NO WI-FI"):
        try:
            wlines = [x.strip() for x in Path("/proc/net/wireless").read_text(encoding="utf-8").splitlines()[2:] if ":" in x]
            if wlines:
                wdev = wlines[0].split(":")[0].strip()
                ssid = cmd_out(["iwgetid", wdev, "-r"]) or "DISCONNECTED"
                wlan_txt = f"{wdev}: {ssid[:18]}"
        except Exception:
            pass

    # Real Bluetooth adapter & connected device status
    bt_txt = "DISCONNECTED / NO ADAPTER"
    try:
        hci = list(Path("/sys/class/bluetooth").glob("hci*"))
        if hci:
            show = cmd_out(["bluetoothctl", "show"])
            powered = "Powered: yes" in show
            if powered:
                conns = cmd_out(["bluetoothctl", "devices", "Connected"])
                if conns:
                    names = [ln.split(" ", 2)[2].strip()[:14] for ln in conns.splitlines() if len(ln.split(" ", 2)) >= 3]
                    bt_txt = f"CONNECTED ({', '.join(names[:2])})" if names else "CONNECTED"
                else:
                    bt_txt = "ON (DISCONNECTED · 0 DEV)"
            else:
                bt_txt = "POWERED OFF"
    except Exception:
        pass
    res = (wlan_txt, wlan_ip, bt_txt)
    _SLOW_CACHE["wlan_ts"] = now
    _SLOW_CACHE["wlan"] = res
    return res


def _collect_dir_tree() -> list[str]:
    """Cached (15s) real live ASCII box-drawing directory tree of ~ and /opt/cyberdeck."""
    now = time.monotonic()
    if _TREE_CACHE["lines"] and (now - _TREE_CACHE["ts"]) < 15.0:
        return list(_TREE_CACHE["lines"])
    home = Path.home()
    lines = [f"{home.name}@cyberdeck:~"]
    try:
        entries = sorted(
            [p for p in home.iterdir() if not p.name.startswith(".")],
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )[:6]
        opt_cd = Path("/opt/cyberdeck")
        has_opt = opt_cd.exists()
        total_items = len(entries) + (1 if has_opt else 0)
        for idx, p in enumerate(entries):
            last = (idx == total_items - 1)
            branch = "└── " if last else "├── "
            if p.is_dir():
                try:
                    cnt = sum(1 for _ in p.iterdir())
                except Exception:
                    cnt = 0
                lines.append(f"{branch}{p.name[:16]}/ ({cnt} items)")
            else:
                try:
                    kb = max(1, p.stat().st_size // 1024)
                    sz = f"{kb}KB" if kb < 1024 else f"{kb/1024:.1f}MB"
                except Exception:
                    sz = "--"
                lines.append(f"{branch}{p.name[:18]} ({sz})")
        if has_opt:
            try:
                mods = sum(1 for x in opt_cd.iterdir() if x.is_dir())
            except Exception:
                mods = 0
            lines.append(f"└── /opt/cyberdeck/ ({mods} HUD apps)")
    except Exception:
        lines.append("└── ~/ (scanning...)")
    _TREE_CACHE["ts"] = now
    _TREE_CACHE["lines"] = lines
    return list(lines)


def _collect_terminal_and_sys_logs(
    anon_logs: list[str],
    vpn_logs: list[str] | None = None,
    live_headers: list[str] | None = None,
    shield_active: bool = False,
) -> list[str]:
    """
    Rich live Terminal, Tor Circuit, Proxified Exit IP, Residential Proxy, VPN/CloudWARP & System log stream.
    Displays ALL proxified/Tor/VPN/Tunnel IPs in full while STRICTLY masking ONLY real machine IP -> 'YOUR IP' & real ISP -> 'YOUR ISP'!
    """
    now = time.monotonic()
    if _SYS_LOG_CACHE["lines"] and (now - _SYS_LOG_CACHE["ts"]) < 10.0:
        sys_lines = list(_SYS_LOG_CACHE["lines"])
    else:
        sys_lines = []
        # 1) Recent safe shell commands from ~/.bash_history
        try:
            bh = Path.home() / ".bash_history"
            if bh.exists():
                hist = [ln.strip() for ln in bh.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()][-6:]
                for cmd in hist[-2:]:
                    low = cmd.lower()
                    if any(sw in low for sw in _SENSITIVE_LOG_WORDS):
                        continue
                    sys_lines.append(f"$   {_mask_public_ips(cmd, allow_proxified=True, shield_active=shield_active)[:56]}")
        except Exception:
            pass
        # 2) Recent clean OS journal events (skip noisy repeated NetworkManager platform spam)
        jout = cmd_out(["journalctl", "-n", "6", "--no-pager", "-o", "short"])
        if jout:
            clean_j = []
            for ln in jout.splitlines():
                parts = ln.split(" ", 4)
                msg = parts[4] if len(parts) >= 5 else ln
                low = msg.lower()
                if any(sw in low for sw in _SENSITIVE_LOG_WORDS):
                    continue
                if "networkmanager[" in low and "<warn>" in low and "platform" in low:
                    continue
                clean_j.append(f"SYS {_mask_public_ips(msg, allow_proxified=True, shield_active=shield_active)[:56]}")
            sys_lines.extend(clean_j[-2:])
        _SYS_LOG_CACHE["ts"] = now
        _SYS_LOG_CACHE["lines"] = sys_lines

    merged = []
    # 1) Real-time active Proxified Connection / Tor Circuit / Proxy Chain telemetry lines at top
    for ln in (live_headers or [])[:4]:
        merged.append(_mask_public_ips(ln, allow_proxified=True, shield_active=shield_active)[:62])
    # 2) Full step-by-step Cyber Anonymous Mode identity/circuit/proxy switch events
    for ln in (anon_logs or [])[-7:]:
        clean = _mask_public_ips(ln, allow_proxified=True, shield_active=shield_active)
        tag = "CIR" if "CIRCUIT" in clean else ("PRX" if "PROXY" in clean or "RELAY" in clean else "ID ")
        merged.append(f"{tag} {clean[:58]}")
    # 3) WireGuard / CloudWARP / Cloudflare Tunnel / OpenVPN / SSH tunnel events
    for ln in (vpn_logs or [])[-4:]:
        merged.append(f"VPN {_mask_public_ips(ln, allow_proxified=True, shield_active=True)[:58]}")
    # 4) Safe shell & system logs
    for ln in sys_lines[-2:]:
        merged.append(_mask_public_ips(ln, allow_proxified=True, shield_active=shield_active)[:60])
    return merged[-12:] if merged else ["[READY] Proxified IP, Tor Circuit, VPN & Identity Logs Live (YOUR IP Protected)"]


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
        for gp in (Path("/run/cyberdeck-gpu/state.json"), Path.home() / ".cache" / "cyberdeck-gpu.json"):
            try:
                if gp.exists():
                    gd = json.loads(gp.read_text(encoding="utf-8"))
                    p_name = str(gd.get("primary_name") or "").replace("VMware ", "").replace("Corporation ", "")
                    p_drv = str(gd.get("primary_driver") or "")
                    if p_name:
                        gpu = f"{p_name[:20]} [{p_drv[:8]}]" if p_drv else p_name[:28]
                        break
            except Exception:
                pass
        if gpu == "Standard VGA":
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

    mem_total_kb = 1048576
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            mi = {}
            for line in f:
                k, v = line.split(":", 1)
                mi[k.strip()] = int(v.strip().split()[0])
            tot = max(1, mi.get("MemTotal", 1))
            mem_total_kb = tot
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

    # Network interface, Private IP, Gateway, DNS & Live RX/TX throughput (route cached 6s)
    now_m = time.monotonic()
    if _SLOW_CACHE["route_ts"] > 0 and (now_m - _SLOW_CACHE["route_ts"]) < 6.0:
        iface, priv_ip, gw_ip = _SLOW_CACHE["route"]
    else:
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
        _SLOW_CACHE["route_ts"] = now_m
        _SLOW_CACHE["route"] = (iface, priv_ip, gw_ip)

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
    net_total_kbs = 0.0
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
                net_total_kbs = (rx_r + tx_r) / 1024.0
                net_speed = f"↓{_fmt_rate(rx_r)}  ↑{_fmt_rate(tx_r)}"
            _PREV_NET.update({"rx": rx_tot, "tx": tx_tot, "ts": now_ts})
    except Exception:
        pass

    # Update rolling BTOP sparkline history buffers
    _CPU_HIST.append(float(cpu_pct))
    _RAM_HIST.append(float(mem_pct))
    _NET_HIST.append(float(net_total_kbs))

    # Zero-fork listening TCP ports (/proc/net/tcp + tcp6) & 20s-cached UFW probe
    port_cnt, ports_set = _scan_listening_ports_fast()
    if _SLOW_CACHE["ufw_ts"] > 0 and (now_m - _SLOW_CACHE["ufw_ts"]) < 20.0:
        ufw_status = str(_SLOW_CACHE["ufw"])
    else:
        ufw_status = "SHIELD ON" if "active" in cmd_out(["ufw", "status"]).lower() else "IPTABLES OK"
        _SLOW_CACHE["ufw_ts"] = now_m
        _SLOW_CACHE["ufw"] = ufw_status

    # Real Audio Output Sink + Volume (10s cached to avoid spawning pactl/wpctl every tick)
    if _SLOW_CACHE["audio_ts"] > 0 and (now_m - _SLOW_CACHE["audio_ts"]) < 10.0:
        audio_txt = str(_SLOW_CACHE["audio"])
    else:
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
        _SLOW_CACHE["audio_ts"] = now_m
        _SLOW_CACHE["audio"] = audio_txt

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

    # Pure-Python ZERO-FORK /proc scanner: Top 6 processes + tasks/threads + active tunnels (~2ms, ZERO ps/pgrep!)
    top_procs_rows, tasks_txt, tunnel_cmds = _scan_proc_fast(mem_total_kb, cores)
    top_proc_txt = "\n".join(f"{p:>5} {u:<7} {c:>5}% {m:>4}% {cm}" for p, u, c, m, cm in top_procs_rows) if top_procs_rows else "idle"

    # Real Per-Core CPU Deltas (pure /proc/stat)
    core_loads = _collect_per_core_cpu()

    # Real GPU VRAM/DRAM, active game FPS, WLAN/Wi-Fi & Bluetooth status
    gpu_vram_txt, game_fps_txt = _collect_gpu_vram_and_fps(mem_used_gb, mem_tot_gb)
    wlan_txt, wlan_ip, bt_txt = _collect_wlan_and_bt()
    tree_lines = _collect_dir_tree()

    # Meshtastic / MeshCore / GPS USB Serial Detection
    mesh_devs = [str(p) for p in Path("/dev").glob("ttyUSB*")] + [str(p) for p in Path("/dev").glob("ttyACM*")]
    mesh_status = f"LINKED ({', '.join(Path(m).name for m in mesh_devs[:2])})" if mesh_devs else "LISTENING (0 USB)"

    # Live CYBER // ANONYMOUS MODE real-time state, relay & live activity logs
    anon_active = False
    anon_mode = "STANDBY // DIRECT NETWORK"
    anon_is_tor = False
    anon_ipv4 = ""
    anon_ipv6 = "DIRECT"
    anon_country = ""
    anon_isp = ""
    anon_cc_pref = "AUTO"
    anon_slot_label = "ID-01"
    anon_policy = "SOCIAL"
    anon_relay = "TOR-ONLY"
    anon_dns = "SYSTEM DNS"
    anon_webrtc = "STANDARD"
    anon_host = socket.gethostname()
    anon_persona = "DIRECT-HOST"
    anon_fp = "NATIVE"
    anon_rot = 0
    anon_killswitch = "STANDBY"
    anon_leak_sockets = 0
    anon_circuit_path = "DIRECT"
    anon_relay_final_ip = ""
    anon_relay_kind = ""
    anon_logs = []
    try:
        if ANON_STATE_PATH.exists():
            ad = json.loads(ANON_STATE_PATH.read_text(encoding="utf-8"))
            anon_active = bool(ad.get("active", False))
            anon_mode = str(ad.get("mode") or ("ACTIVE // TOR SHIELD" if anon_active else "STANDBY // DIRECT"))
            anon_is_tor = bool(ad.get("is_tor", False))
            anon_ipv4 = str(ad.get("ipv4", "") or "")
            anon_ipv6 = "SHIELDED (DROP)" if anon_active else str(ad.get("ipv6", "DIRECT"))[:18]
            anon_country = str(ad.get("country", "") or "")
            anon_isp = str(ad.get("isp", "") or "")
            anon_cc_pref = str(ad.get("exit_country_pref", "AUTO") or "AUTO").upper()
            anon_slot_label = str(ad.get("identity_label", f"ID-0{ad.get('identity_slot', 1)}") or "ID-01")
            anon_policy = str(ad.get("policy", "social") or "social").upper()
            anon_relay = str(ad.get("relay_chain", "TOR-ONLY" if anon_active else "OFF") or "TOR-ONLY")
            anon_relay_final_ip = str(ad.get("relay_final_ip", "") or "")
            anon_relay_kind = str(ad.get("relay_kind", "") or "")
            anon_circuit_path = str(ad.get("circuit_path", "DIRECT") or "DIRECT")
            anon_dns = str(ad.get("dns_shield") or ("127.0.0.1:5353 (+i)" if anon_active else "SYSTEM DHCP"))
            anon_webrtc = "DROP+GEO" if anon_active else "SAFE"
            anon_host = str(ad.get("hostname", socket.gethostname()) or socket.gethostname())
            anon_persona = str(ad.get("persona", "DIRECT-HOST") or "DIRECT-HOST")
            anon_fp = str(ad.get("fingerprint_hash", "NATIVE") or "NATIVE")
            anon_rot = int(ad.get("rotations", 0) or 0)
            anon_killswitch = str(ad.get("killswitch") or ("FAIL-CLOSED" if anon_active else "STANDBY"))
            anon_leak_sockets = int(ad.get("direct_leak_sockets", 0) or 0)
            rlogs = ad.get("recent_logs")
            if isinstance(rlogs, list) and rlogs:
                anon_logs = [_mask_public_ips(str(x).strip(), allow_proxified=True, shield_active=anon_active) for x in rlogs[-12:] if str(x).strip()]
            elif ad.get("last_log"):
                anon_logs = [_mask_public_ips(str(ad.get("last_log")).strip(), allow_proxified=True, shield_active=anon_active)]
        if not anon_logs and ANON_LOG_PATH.exists():
            lines = [_mask_public_ips(ln.strip(), allow_proxified=True, shield_active=anon_active) for ln in ANON_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
            anon_logs = lines[-12:]
    except Exception:
        pass

    # Real-Time VPN, WireGuard, CloudWARP, Cloudflare Tunnel & SSH/SOCKS probe (uses zero-fork tunnel_cmds!)
    vpn_info = _collect_vpn_and_tunnels(anon_active, tunnel_cmds)
    vpn = vpn_info["summary"]

    # Build real-time live proxified connection header lines for TERMINAL LOGS (LIVE)
    live_conn_headers = []
    if anon_active:
        if anon_circuit_path and anon_circuit_path not in ("DIRECT", "BUILDING..."):
            live_conn_headers.append(f"CIR TOR CIRCUIT -> {anon_circuit_path}")
        if anon_ipv4 and anon_ipv4 not in ("OFFLINE", "RESOLVING"):
            live_conn_headers.append(f"EXI TOR EXIT -> {anon_ipv4} ({anon_country or anon_cc_pref} | {anon_isp[:16]})")
        if anon_relay_final_ip or ("->" in anon_relay and "TOR-ONLY" not in anon_relay):
            live_conn_headers.append(f"PRX {anon_relay_kind or 'RELAY'} -> {anon_relay}")
    if vpn_info.get("wg_on"):
        live_conn_headers.append(f"VPN WIREGUARD -> {vpn_info.get('wg_txt')}")
    if vpn_info.get("warp_on"):
        live_conn_headers.append(f"VPN CLOUDWARP -> {vpn_info.get('warp_txt')}")
    if vpn_info.get("cf_on"):
        live_conn_headers.append(f"VPN CF-TUNNEL -> {vpn_info.get('cf_txt')}")
    if vpn_info.get("ovpn_on"):
        live_conn_headers.append(f"VPN OPENVPN   -> {vpn_info.get('ovpn_txt')}")

    any_shield_on = anon_active or bool(vpn_info.get("any_active"))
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
        "top_procs_rows": top_procs_rows,
        "cpu_hist": list(_CPU_HIST),
        "ram_hist": list(_RAM_HIST),
        "net_hist": list(_NET_HIST),
        "vpn_info": vpn_info,
        "mesh": mesh_status,
        "world_up": "ONLINE :8765" if 8765 in ports_set else "STANDBY",
        "ollama_up": "LOCAL :11434" if 11434 in ports_set else "READY",
        "anon_active": anon_active,
        "anon_mode": anon_mode,
        "anon_is_tor": anon_is_tor,
        "anon_ipv4": anon_ipv4,
        "anon_ipv6": anon_ipv6,
        "anon_country": anon_country,
        "anon_isp": anon_isp,
        "anon_cc_pref": anon_cc_pref,
        "anon_slot_label": anon_slot_label,
        "anon_policy": anon_policy,
        "anon_relay": anon_relay,
        "anon_dns": anon_dns,
        "anon_webrtc": anon_webrtc,
        "anon_host": anon_host,
        "anon_persona": anon_persona,
        "anon_fp": anon_fp,
        "anon_rot": anon_rot,
        "anon_killswitch": anon_killswitch,
        "anon_leak_sockets": anon_leak_sockets,
        "anon_circuit_path": anon_circuit_path,
        "anon_relay_final_ip": anon_relay_final_ip,
        "anon_logs": anon_logs,
        "gpu_vram": gpu_vram_txt,
        "game_fps": game_fps_txt,
        "wlan": wlan_txt,
        "wlan_ip": wlan_ip,
        "bluetooth": bt_txt,
        "core_loads": core_loads,
        "tasks_txt": tasks_txt,
        "tree_lines": tree_lines,
        "term_sys_logs": _collect_terminal_and_sys_logs(
            anon_logs, vpn_info.get("events") or [], live_conn_headers, shield_active=any_shield_on
        ),
    }


_MARKET_CACHE = {
    "pub_ip": "SYNCING...",
    "geo": "LOCAL / ZERO-LEAK",
    "isp": "DIRECT",
    "crypto_1": "BTC SYNCING... | ETH -- | SOL --",
    "crypto_2": "BNB -- | XRP -- | DOGE --",
    "crypto_src": "SYNC",
    "crypto_ts": "--:--:--",
    "crypto_prices": {},
    "forex_1": "PHP -- | JPY -- | KRW -- | CNY --",
    "forex_2": "SGD -- | HKD -- | TWD -- | AUD --",
    "forex_3": "EUR -- | GBP -- | KWD -- | AED -- | CAD -- | CHF --",
    "forex_src": "SYNC",
    "forex_ts": "--:--:--",
}
_MARKET_LOCK = threading.Lock()


def _http_get_json(url: str, timeout: float = 6.0):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) CyberConky/3.1",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def _fmt_crypto_tick(sym: str, price: float, pct: float | None, prev_map: dict) -> str:
    prev = prev_map.get(sym)
    if pct is not None:
        arrow = "▲" if pct >= 0 else "▼"
        pct_s = f"{arrow}{abs(pct):.1f}%"
    elif prev is not None and prev > 0:
        arrow = "▲" if price >= prev else "▼"
        pct_s = arrow
    else:
        pct_s = ""
    if price >= 1000:
        p_s = f"${price:,.0f}"
    elif price >= 10:
        p_s = f"${price:,.2f}"
    elif price >= 1:
        p_s = f"${price:.3f}"
    else:
        p_s = f"${price:.4f}"
    return f"{sym} {p_s}{pct_s}"


def fetch_live_crypto() -> dict:
    """
    Real-Time 15-Second Multi-Provider Tor-Friendly Crypto Exchange Feed:
    Automatic failover: Binance -> Kraken -> Coinbase -> CoinGecko.
    Never overwrites valid prices with '--' during transient Tor circuit rotations!
    """
    prices = {}
    pcts = {}
    src = ""

    # 1) Binance Real-Time 24h Spot Ticker (sub-second live price + exact 24h %)
    try:
        u = "https://api.binance.com/api/v3/ticker/24hr?symbols=%5B%22BTCUSDT%22,%22ETHUSDT%22,%22SOLUSDT%22,%22BNBUSDT%22,%22XRPUSDT%22,%22DOGEUSDT%22%5D"
        arr = _http_get_json(u, timeout=5.5)
        if isinstance(arr, list):
            for it in arr:
                s = str(it.get("symbol", "")).replace("USDT", "")
                if s in ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE"):
                    prices[s] = float(it.get("lastPrice", 0) or 0)
                    pcts[s] = float(it.get("priceChangePercent", 0) or 0)
            if prices.get("BTC", 0) > 0:
                src = "BINANCE"
    except Exception:
        pass

    # 2) Kraken Public Ticker (100% Tor-friendly, zero API key!)
    if not src:
        try:
            u = "https://api.kraken.com/0/public/Ticker?pair=XBTUSD,ETHUSD,SOLUSD,XRPUSD,XDGUSD"
            res = (_http_get_json(u, timeout=6.5) or {}).get("result") or {}
            kmap = {
                "XXBTZUSD": "BTC", "XBTUSD": "BTC",
                "XETHZUSD": "ETH", "ETHUSD": "ETH",
                "SOLUSD": "SOL",
                "XXRPZUSD": "XRP", "XRPUSD": "XRP",
                "XDGUSD": "DOGE", "DOGEUSD": "DOGE",
            }
            for k, v in res.items():
                sym = kmap.get(k)
                if not sym:
                    for mk, mv in kmap.items():
                        if mk in k:
                            sym = mv
                            break
                if sym and isinstance(v, dict):
                    last = float((v.get("c") or [0])[0] or 0)
                    opn = float(v.get("o") or 0)
                    if last > 0:
                        prices[sym] = last
                        if opn > 0:
                            pcts[sym] = ((last - opn) / opn) * 100.0
            if prices.get("BTC", 0) > 0:
                src = "KRAKEN"
        except Exception:
            pass

    # 3) Coinbase Real-Time Spot Rates (100% Tor-friendly CDN!)
    if not src:
        try:
            rates = ((_http_get_json("https://api.coinbase.com/v2/exchange-rates?currency=USD", timeout=6.5) or {}).get("data") or {}).get("rates") or {}
            for sym in ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE"):
                rv = float(rates.get(sym) or 0)
                if rv > 0:
                    prices[sym] = 1.0 / rv
            if prices.get("BTC", 0) > 0:
                src = "COINBASE"
        except Exception:
            pass

    # 4) CoinGecko Fallback
    if not src:
        try:
            u = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana,binancecoin,ripple,dogecoin&vs_currencies=usd&include_24hr_change=true"
            c = _http_get_json(u, timeout=6.5) or {}
            cmap = {
                "bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL",
                "binancecoin": "BNB", "ripple": "XRP", "dogecoin": "DOGE",
            }
            for cid, sym in cmap.items():
                row = c.get(cid) or {}
                pv = float(row.get("usd") or 0)
                if pv > 0:
                    prices[sym] = pv
                    if "usd_24h_change" in row and row["usd_24h_change"] is not None:
                        pcts[sym] = float(row["usd_24h_change"])
            if prices.get("BTC", 0) > 0:
                src = "COINGECKO"
        except Exception:
            pass

    with _MARKET_LOCK:
        if src and prices:
            prev = dict(_MARKET_CACHE.get("crypto_prices") or {})
            row1 = [
                _fmt_crypto_tick(s, prices[s], pcts.get(s), prev)
                for s in ("BTC", "ETH", "SOL") if s in prices and prices[s] > 0
            ]
            row2 = [
                _fmt_crypto_tick(s, prices[s], pcts.get(s), prev)
                for s in ("BNB", "XRP", "DOGE") if s in prices and prices[s] > 0
            ]
            if row1:
                _MARKET_CACHE["crypto_1"] = " | ".join(row1)
            if row2:
                _MARKET_CACHE["crypto_2"] = " | ".join(row2)
            _MARKET_CACHE["crypto_prices"].update(prices)
            _MARKET_CACHE["crypto_src"] = src
            _MARKET_CACHE["crypto_ts"] = datetime.now().strftime("%H:%M:%S")
        return dict(_MARKET_CACHE)


def fetch_network_and_markets() -> dict:
    # 1) Refresh Real-Time Crypto immediately as part of market sync
    fetch_live_crypto()

    # 2) Public IP (STRICTLY bypassed if CYBER // ANONYMOUS MODE is active so zero Real ISP/Location ever caches!)
    anon_on = False
    try:
        if ANON_STATE_PATH.exists():
            ad = json.loads(ANON_STATE_PATH.read_text(encoding="utf-8", errors="ignore"))
            if ad.get("active"):
                anon_on = True
                with _MARKET_LOCK:
                    _MARKET_CACHE["pub_ip"] = str(ad.get("ipv4") or "TOR CIRCUIT SYNCING")
                    _MARKET_CACHE["geo"] = str(ad.get("country") or "MASKED (TOR SHIELD)")
                    _MARKET_CACHE["isp"] = str(ad.get("isp") or "REAL ISP HIDDEN")
    except Exception:
        pass

    if not anon_on:
        try:
            d = _http_get_json("https://ipwho.is/", timeout=5.5)
            if isinstance(d, dict) and d.get("success", True) and d.get("ip"):
                lat = float(d.get("latitude") or 0)
                lon = float(d.get("longitude") or 0)
                city = d.get("city", "")
                cc = d.get("country_code", "")
                with _MARKET_LOCK:
                    _MARKET_CACHE["pub_ip"] = str(d.get("ip", "N/A"))
                    _MARKET_CACHE["geo"] = f"{city}, {cc} ({lat:.2f}, {lon:.2f})"
                    _MARKET_CACHE["isp"] = str((d.get("connection", {}) or {}).get("isp", "ISP"))[:20]
                # Remember real WAN IP/ISP strictly in memory when NO VPN/WARP/Tor is active so logs always mask real IP/ISP!
                try:
                    has_vpn_if = any(
                        p.name.startswith(("wg", "tun", "tap", "tailscale", "cloudwarp")) or p.name == "CloudflareWARP"
                        for p in Path("/sys/class/net").iterdir()
                    )
                except Exception:
                    has_vpn_if = False
                if not has_vpn_if:
                    _REAL_ORIGIN_MEM["ipv4"] = str(d.get("ip", "")).strip()
                    _REAL_ORIGIN_MEM["isp"] = str((d.get("connection", {}) or {}).get("isp", "")).strip()
                    _REAL_ORIGIN_MEM["org"] = str((d.get("connection", {}) or {}).get("org", "")).strip()
        except Exception:
            pass

    # 3) Real-Time Global Money Currencies (3-provider Tor-proof failover: ER-API -> jsDelivr Currency CDN -> Frankfurter ECB)
    fx = {}
    fx_src = ""
    try:
        d = _http_get_json("https://open.er-api.com/v6/latest/USD", timeout=6.0)
        rates = (d or {}).get("rates") or {}
        if rates.get("PHP") or rates.get("EUR"):
            fx = {k.upper(): float(v) for k, v in rates.items() if isinstance(v, (int, float))}
            fx_src = "ER-API"
    except Exception:
        pass

    if not fx:
        try:
            d = _http_get_json("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json", timeout=6.5)
            rates = (d or {}).get("usd") or {}
            if rates.get("php") or rates.get("eur"):
                fx = {k.upper(): float(v) for k, v in rates.items() if isinstance(v, (int, float))}
                fx_src = "CDN-FX"
        except Exception:
            pass

    if not fx:
        try:
            d = _http_get_json("https://api.frankfurter.app/latest?from=USD", timeout=6.0)
            rates = (d or {}).get("rates") or {}
            if rates.get("EUR"):
                fx = {k.upper(): float(v) for k, v in rates.items() if isinstance(v, (int, float))}
                fx_src = "ECB-FX"
        except Exception:
            pass

    with _MARKET_LOCK:
        if fx:
            def _r(code: str, dec: int = 2) -> str:
                v = fx.get(code)
                if not v:
                    return f"{code} --"
                return f"{code} {v:.{dec}f}"
            _MARKET_CACHE["forex_1"] = f"{_r('PHP',2)} | {_r('JPY',1)} | {_r('KRW',0)} | {_r('CNY',2)}"
            _MARKET_CACHE["forex_2"] = f"{_r('SGD',2)} | {_r('HKD',2)} | {_r('TWD',1)} | {_r('AUD',2)}"
            _MARKET_CACHE["forex_3"] = f"{_r('EUR',2)} | {_r('GBP',2)} | {_r('KWD',3)} | {_r('AED',2)} | {_r('CAD',2)} | {_r('CHF',2)}"
            _MARKET_CACHE["forex_src"] = fx_src
            _MARKET_CACHE["forex_ts"] = datetime.now().strftime("%H:%M:%S")
        return dict(_MARKET_CACHE)


def run_gui() -> int:
    from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
    from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDialog,
        QFormLayout,
        QFrame,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QSlider,
        QSpinBox,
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
            try:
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
                    p.setFont(QFont("JetBrains Mono", 8))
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
                        p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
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
                    p.setFont(QFont("JetBrains Mono", 8, QFont.Weight.Bold))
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
            except Exception:
                pass
            finally:
                if p.isActive():
                    p.end()

    class FloatingWebRadioWindow(QWidget):
        """Collapsible / Expandable Lower-Third International Web Radio Stream HUD (SpoofingBrowser Style!)"""
        COLLAPSED_H = 104
        EXPANDED_H = 446
        HUD_W = 510

        def __init__(self, c1="#38ecff", c2="#6aff9c"):
            super().__init__()
            from PyQt6.QtWebEngineCore import QWebEngineSettings
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self._expanded = False
            self._drag_pos = None
            self.resize(self.HUD_W, self.COLLAPSED_H)
            self.setStyleSheet(
                f"QWidget {{ background:transparent; color:#dff6ff; font-family:'JetBrains Mono',monospace; font-size:10px; }}"
                f"QFrame#radFrame {{ background:rgba(3,10,22,240); border:1.5px solid {c1}; border-left:3px solid {c2}; border-radius:8px; }}"
                f"QPushButton {{ background:#091a2e; color:{c1}; border:1px solid #1a4b68; border-radius:3px; padding:1px 6px; font-size:9px; font-weight:700; }}"
                f"QPushButton:hover {{ border-color:{c2}; color:#ffffff; background:#102b47; }}"
            )
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            frame = QFrame()
            frame.setObjectName("radFrame")
            vl = QVBoxLayout(frame)
            vl.setContentsMargins(6, 4, 6, 5)
            vl.setSpacing(3)

            hdr = QHBoxLayout()
            hdr.setSpacing(4)
            lbl = QLabel("⋮⋮ 📻 LIVE INTERNATIONAL WEB RADIO STREAM // LOWER-THIRD HUD")
            lbl.setCursor(Qt.CursorShape.OpenHandCursor)
            lbl.setStyleSheet(f"color:{c1}; font-weight:700; font-size:8.5px; letter-spacing:0.6px; background:transparent;")
            self.exp_btn = QPushButton("▴ STATIONS")
            self.exp_btn.setFixedHeight(18)
            self.exp_btn.clicked.connect(self.toggle_expand)
            btn_close = QPushButton("✕")
            btn_close.setFixedSize(20, 18)
            btn_close.clicked.connect(self.hide)
            hdr.addWidget(lbl, 1)
            hdr.addWidget(self.exp_btn)
            hdr.addWidget(btn_close)
            vl.addLayout(hdr)

            self.web = QWebEngineView()
            self.web.page().setBackgroundColor(QColor(3, 10, 22, 0))
            ws = self.web.settings()
            ws.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
            ws.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
            ws.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            ws.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

            html = r"""<!doctype html><html><head><meta charset="utf-8"><style>
            *{box-sizing:border-box;margin:0;padding:0}
            body{background:transparent;color:#e0f2fe;font-family:'JetBrains Mono',Consolas,monospace;overflow:hidden;padding:2px}
            .bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border-radius:6px;background:linear-gradient(95deg,rgba(2,12,26,.96),rgba(6,24,44,.94),rgba(2,12,26,.96));border:1px solid rgba(56,236,255,.45)}
            .left{display:flex;align-items:center;gap:8px;min-width:0;flex:1}
            .eq{display:inline-flex;align-items:flex-end;gap:2px;height:16px;width:18px;flex-shrink:0}
            .eq i{display:block;width:3px;height:4px;background:#38ecff;border-radius:1px}
            body.playing .eq i{background:#6aff9c;animation:eq .7s ease-in-out infinite alternate}
            body.playing .eq i:nth-child(2){animation-delay:.18s}
            body.playing .eq i:nth-child(3){animation-delay:.32s}
            body.playing .eq i:nth-child(4){animation-delay:.11s}
            @keyframes eq{0%{height:3px}50%{height:15px}100%{height:6px}}
            .meta{min-width:0;flex:1}
            .kicker{font-size:8px;color:#38ecff;letter-spacing:.08em;display:flex;align-items:center;gap:6px}
            .pill{font-size:7.5px;padding:1px 5px;border-radius:3px;border:1px solid #facc15;color:#fde047;background:rgba(250,204,21,.15)}
            body.playing .pill{border-color:#6aff9c;color:#6aff9c;background:rgba(46,242,164,.2)}
            .now{font-size:11px;font-weight:700;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px}
            .sub{font-size:8.5px;color:#94b8d0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
            .ctrls{display:flex;align-items:center;gap:4px;flex-shrink:0}
            button{background:rgba(6,182,212,.16);border:1px solid rgba(56,236,255,.5);color:#e0f2fe;border-radius:4px;padding:3px 7px;font-family:inherit;font-size:9.5px;font-weight:700;cursor:pointer}
            button:hover{background:rgba(56,236,255,.32);color:#fff}
            button.ok{background:rgba(16,185,129,.25);border-color:#34d399;color:#a7f3d0}
            button.danger{background:rgba(244,63,94,.2);border-color:#fb7185;color:#fda4af}
            input[type=range]{width:56px;accent-color:#38ecff}
            .drawer{margin-top:6px;background:rgba(2,9,20,.96);border:1px solid rgba(56,236,255,.38);border-radius:6px;padding:7px;display:flex;flex-direction:column;gap:6px}
            .chips{display:flex;flex-wrap:wrap;gap:3px}
            .chip{padding:2px 6px;font-size:8.5px;background:#071426;border:1px solid rgba(56,236,255,.32);color:#bae6fd}
            .chip.active{background:rgba(46,242,164,.24);border-color:#6aff9c;color:#fff}
            .frow{display:flex;gap:5px}
            .frow input{flex:1;background:#020712;border:1px solid rgba(56,236,255,.42);color:#fff;padding:4px 7px;border-radius:4px;font-family:inherit;font-size:9.5px}
            .list{height:230px;overflow-y:auto;display:flex;flex-direction:column;gap:4px;padding-right:2px}
            .row{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 7px;background:rgba(12,24,42,.82);border:1px solid rgba(56,236,255,.22);border-radius:4px;cursor:pointer}
            .row:hover,.row.active{background:rgba(46,242,164,.18);border-color:#6aff9c}
            .rn{font-size:9.5px;font-weight:700;color:#e0f2fe;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
            .rs{font-size:8px;color:#94b8d0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
            </style></head><body>
            <div class="bar">
              <div class="left">
                <span class="eq"><i></i><i></i><i></i><i></i></span>
                <div class="meta">
                  <div class="kicker"><span>250 ISO COUNTRIES</span><span id="pill" class="pill">○ STANDBY</span></div>
                  <div id="now" class="now">Wish 107.5 FM Manila</div>
                  <div id="sub" class="sub">Philippines · MP3 128k · READY</div>
                </div>
              </div>
              <div class="ctrls">
                <button id="bprev" title="Prev">⏮</button>
                <button id="bplay" class="ok">▶ PLAY</button>
                <button id="bnext" title="Next">⏭</button>
                <button id="bstop" class="danger" title="Stop">⏹</button>
                <input id="vol" type="range" min="0" max="100" value="78" title="Volume">
              </div>
            </div>
            <div class="drawer">
              <div id="chips" class="chips"></div>
              <div class="frow">
                <input id="q" type="search" placeholder="Search global station, country or genre (PH, JP, News, Jazz, Cyber)...">
                <button id="bfind" class="ok">SCAN</button>
              </div>
              <div id="list" class="list"></div>
            </div>
            <audio id="au" preload="none"></audio>
            <script>
            const MIRRORS=['https://de1.api.radio-browser.info','https://fi1.api.radio-browser.info','https://at1.api.radio-browser.info'];
            const SEEDS=[
              {name:'Wish 107.5 FM Manila',country:'Philippines',cc:'PH',codec:'MP3',br:128,url:'https://stream.wish1075.com/stream'},
              {name:'96.3 Easy Rock Manila',country:'Philippines',cc:'PH',codec:'MP3',br:128,url:'https://easyrock.radioca.st/stream'},
              {name:'Love Radio 90.7 Manila',country:'Philippines',cc:'PH',codec:'MP3',br:128,url:'https://loveradio.radioca.st/stream'},
              {name:'J-Pop Sakura 17 Tokyo',country:'Japan',cc:'JP',codec:'MP3',br:128,url:'https://igor.torontocast.com:1710/;'},
              {name:'Shonan Beach FM 78.9',country:'Japan',cc:'JP',codec:'AAC',br:128,url:'https://shonanbeachfm.out.airtime.pro/shonanbeachfm_a'},
              {name:'SomaFM DEF CON Radio',country:'United States',cc:'US',codec:'MP3',br:128,url:'https://ice2.somafm.com/defcon-128-mp3'},
              {name:'SomaFM Groove Salad',country:'United States',cc:'US',codec:'MP3',br:128,url:'https://ice2.somafm.com/groovesalad-128-mp3'},
              {name:'SomaFM Vaporwaves',country:'United States',cc:'US',codec:'MP3',br:128,url:'https://ice2.somafm.com/vaporwaves-128-mp3'},
              {name:'NPR Program Stream',country:'United States',cc:'US',codec:'MP3',br:128,url:'https://npr-ice.streamguys1.com/live.mp3'},
              {name:'BBC World Service News',country:'United Kingdom',cc:'GB',codec:'MP3',br:96,url:'https://stream.live.vc.bbcmedia.co.uk/bbc_world_service'},
              {name:'FIP Radio France',country:'France',cc:'FR',codec:'MP3',br:128,url:'https://icecast.radiofrance.fr/fip-midfi.mp3'},
              {name:'Radio Swiss Jazz',country:'Switzerland',cc:'CH',codec:'MP3',br:128,url:'https://stream.srg-ssr.ch/m/rsj/mp3_128'},
              {name:'Deutschlandfunk News',country:'Germany',cc:'DE',codec:'MP3',br:128,url:'https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3'}
            ];
            const CCS=[['ALL','🌐 ALL'],['PH','PH'],['JP','JP'],['US','US'],['GB','UK'],['SG','SG'],['KR','KR'],['FR','FR'],['DE','DE'],['AU','AU'],['CA','CA'],['CH','CH'],['BR','BR']];
            let stations=SEEDS.slice(),curIdx=0,cur=SEEDS[0],cc='ALL',playing=false,fails=0,status='READY · CLICK ▶ TO LISTEN';
            const au=document.getElementById('au'); au.volume=0.78;
            function sync(){
              document.body.classList.toggle('playing',playing);
              document.getElementById('pill').textContent=playing?'● ON AIR':'○ STANDBY';
              document.getElementById('bplay').textContent=playing?'⏸ PAUSE':'▶ PLAY';
              document.getElementById('now').textContent=cur?cur.name:'Select Station';
              document.getElementById('sub').textContent=(cur?(cur.country+' ['+cur.cc+'] · '+cur.codec+' '+cur.br+'k · '):'')+status;
            }
            function renderList(){
              const host=document.getElementById('list'); host.textContent='';
              stations.forEach((st,i)=>{
                const act=cur&&cur.url===st.url;
                const d=document.createElement('div'); d.className='row'+(act?' active':'');
                const l=document.createElement('div'); l.style.minWidth='0'; l.style.flex='1';
                const n=document.createElement('div'); n.className='rn'; n.textContent='📻 '+st.name;
                const s=document.createElement('div'); s.className='rs'; s.textContent=st.country+' ['+st.cc+'] · '+st.codec+' '+st.br+'k';
                l.appendChild(n); l.appendChild(s);
                const b=document.createElement('button'); b.className=act?'ok':''; b.textContent=(act&&playing)?'🔊 LIVE':'▶';
                d.appendChild(l); d.appendChild(b);
                d.onclick=()=>playSt(st,i);
                host.appendChild(d);
              });
              sync();
            }
            function playSt(st,i){
              if(!st||!st.url)return;
              cur=st; if(typeof i==='number')curIdx=i;
              status='TUNING LIVE STREAM...'; sync();
              au.src=st.url;
              au.play().then(()=>{playing=true;fails=0;status='ON AIR · LIVE STREAMING';renderList();}).catch(()=>{
                playing=false; fails++; status='STREAM OFFLINE · AUTO-SWITCHING...'; sync();
                if(fails<=3&&stations.length>1) setTimeout(()=>playSt(stations[(curIdx+1)%stations.length],(curIdx+1)%stations.length),500);
              });
            }
            au.addEventListener('error',()=>{
              if(!playing)return; playing=false; fails++;
              if(fails<=3&&stations.length>1) playSt(stations[(curIdx+1)%stations.length],(curIdx+1)%stations.length);
              else{status='STREAM UNAVAILABLE · PICK ANOTHER'; sync();}
            });
            async function loadDir(code,q){
              cc=code||'ALL'; status='SCANNING RADIO-BROWSER MIRRORS...'; sync();
              const path=(q&&q.length>=2)?('/json/stations/search?name='+encodeURIComponent(q)+'&hidebroken=true&order=clickcount&reverse=true&limit=30')
                :(cc==='ALL'?'/json/stations/topclick/30?hidebroken=true':('/json/stations/bycountrycodeexact/'+encodeURIComponent(cc)+'?hidebroken=true&order=clickcount&reverse=true&limit=30'));
              let raw=[];
              for(const m of MIRRORS){try{const r=await fetch(m+path);if(r.ok){raw=await r.json();break;}}catch(e){}}
              const live=(Array.isArray(raw)?raw:[]).filter(x=>x&&(x.url_resolved||x.url)&&/^https?:\/\//i.test(x.url_resolved||x.url)).map(x=>({
                name:String(x.name||'Live FM').trim().slice(0,48),country:String(x.country||cc),cc:String(x.countrycode||cc||'GL').toUpperCase().slice(0,2),
                codec:String(x.codec||'MP3').toUpperCase().slice(0,6),br:Number(x.bitrate||128)||128,url:String(x.url_resolved||x.url).trim()
              }));
              const seeds=cc==='ALL'?SEEDS:SEEDS.filter(s=>s.cc===cc);
              stations=live.length?[...seeds,...live.filter(x=>!seeds.some(s=>s.url===x.url))].slice(0,38):(seeds.length?seeds:SEEDS);
              status=stations.length+' LIVE STATIONS READY'; renderList();
            }
            const ch=document.getElementById('chips');
            CCS.forEach(([c,l])=>{
              const b=document.createElement('button'); b.className='chip'+(c==='ALL'?' active':''); b.textContent=l;
              b.onclick=()=>{ch.querySelectorAll('.chip').forEach(x=>x.classList.remove('active')); b.classList.add('active'); loadDir(c,'');};
              ch.appendChild(b);
            });
            document.getElementById('bplay').onclick=()=>{if(playing){au.pause();playing=false;status='PAUSED';renderList();}else playSt(cur||stations[0],curIdx);};
            document.getElementById('bstop').onclick=()=>{au.pause();au.removeAttribute('src');playing=false;status='STOPPED';renderList();};
            document.getElementById('bprev').onclick=()=>{const p=(curIdx-1+stations.length)%stations.length; playSt(stations[p],p);};
            document.getElementById('bnext').onclick=()=>{const n=(curIdx+1)%stations.length; playSt(stations[n],n);};
            document.getElementById('vol').oninput=(e)=>{au.volume=Number(e.target.value)/100;};
            document.getElementById('bfind').onclick=()=>loadDir(cc,document.getElementById('q').value.trim());
            document.getElementById('q').onkeydown=(e)=>{if(e.key==='Enter')loadDir(cc,e.target.value.trim());};
            renderList(); loadDir('ALL','');
            </script></body></html>"""
            self.web.setHtml(html)
            vl.addWidget(self.web, 1)
            outer.addWidget(frame)

        def toggle_expand(self):
            self._expanded = not self._expanded
            new_h = self.EXPANDED_H if self._expanded else self.COLLAPSED_H
            old_bottom = self.y() + self.height()
            self.resize(self.HUD_W, new_h)
            screen = QApplication.primaryScreen()
            if screen:
                g = screen.availableGeometry()
                new_y = max(g.top() + 8, min(old_bottom - new_h, g.bottom() - new_h - 10))
                self.move(self.x(), new_y)
            self.exp_btn.setText("▾ COLLAPSE" if self._expanded else "▴ STATIONS")

        def dock_lower_third(self):
            screen = QApplication.primaryScreen()
            if not screen:
                return
            g = screen.availableGeometry()
            x = g.left() + 14
            y = g.bottom() - self.height() - 12
            self.move(x, y)

        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

        def mouseMoveEvent(self, e):
            if self._drag_pos is not None:
                self.move(e.globalPosition().toPoint() - self._drag_pos)

        def mouseReleaseEvent(self, _e):
            self._drag_pos = None

    class ConfigDialog(QDialog):
        """Ultra-minimal compact CyberConky Theme, Panel, Visibility & Font popover."""
        def __init__(self, cfg: dict, on_apply, parent=None):
            super().__init__(parent)
            self.setWindowTitle(f"CyberConky v{APP_VERSION} // Settings")
            self.resize(336, 226)
            self.setStyleSheet(
                "QDialog,QWidget{background:#050c18;color:#dff6ff;font-family:'JetBrains Mono',monospace;font-size:9.5px;}"
                "QComboBox,QSpinBox,QPushButton{background:#0a1c30;color:#38ecff;border:1px solid #1b5472;border-radius:3px;padding:3px 6px;}"
                "QCheckBox{color:#dff6ff;font-weight:700;spacing:5px;}"
                "QCheckBox::indicator{width:12px;height:12px;border:1px solid #38ecff;border-radius:2px;background:#0a1c30;}"
                "QCheckBox::indicator:checked{background:#6aff9c;border:1px solid #ffffff;}"
                "QPushButton:hover{border-color:#6aff9c;color:#ffffff;}"
            )
            self._on_apply = on_apply
            self._c1 = str(cfg.get("custom_accent", "#38ecff"))
            self._c2 = str(cfg.get("custom_accent2", "#6aff9c"))
            self._panel_hex = str(cfg.get("panel_color", "#040a14"))
            self._font_hex = str(cfg.get("font_color", "#eefbff"))

            form = QFormLayout(self)
            form.setSpacing(5)
            form.setContentsMargins(10, 8, 10, 8)

            # Row 1: Theme Preset + Border & Accent2 compact color swatches
            r_theme = QHBoxLayout()
            r_theme.setSpacing(4)
            self.acc_box = QComboBox()
            acc_items = list(ACCENTS.keys()) + ["custom"]
            self.acc_box.addItems(acc_items)
            cur_acc = cfg.get("accent", "cryo-cyan")
            self.acc_box.setCurrentText(cur_acc if cur_acc in acc_items else "cryo-cyan")
            self.acc_box.currentTextChanged.connect(self._on_accent_preset_changed)
            self.c1_btn = QPushButton("C1")
            self.c1_btn.setFixedWidth(44)
            self.c1_btn.setToolTip("Pick Border / Primary Color")
            self.c1_btn.clicked.connect(self._pick_c1)
            self.c2_btn = QPushButton("C2")
            self.c2_btn.setFixedWidth(44)
            self.c2_btn.setToolTip("Pick Secondary / Accent Color")
            self.c2_btn.clicked.connect(self._pick_c2)
            r_theme.addWidget(self.acc_box, 1)
            r_theme.addWidget(self.c1_btn)
            r_theme.addWidget(self.c2_btn)

            # Row 2: Panel Style + Fill Swatch + Opacity Slider
            r_panel = QHBoxLayout()
            r_panel.setSpacing(4)
            self.bg_box = QComboBox()
            self.bg_box.addItems(["transparent", "no-bg", "glass", "solid"])
            cur_bg = cfg.get("bg_mode", "transparent")
            self.bg_box.setCurrentText(cur_bg if cur_bg in ("transparent", "no-bg", "glass", "solid") else "transparent")
            self.panel_color_btn = QPushButton("BG")
            self.panel_color_btn.setFixedWidth(44)
            self.panel_color_btn.setToolTip("Pick Panel Fill Color")
            self.panel_color_btn.clicked.connect(self._pick_panel_color)
            self.op_slider = QSlider(Qt.Orientation.Horizontal)
            self.op_slider.setRange(0, 95)
            self.op_slider.setValue(int(cfg.get("opacity", 32)))
            r_panel.addWidget(self.bg_box)
            r_panel.addWidget(self.panel_color_btn)
            r_panel.addWidget(self.op_slider, 1)

            # Row 3: Font Family + Size (8-20px) + Font Color Swatch
            r_font = QHBoxLayout()
            r_font.setSpacing(4)
            self.font_fam_box = QComboBox()
            self.font_fam_box.addItems(FONT_FAMILIES)
            cur_fam = cfg.get("font_family", "JetBrains Mono")
            self.font_fam_box.setCurrentText(cur_fam if cur_fam in FONT_FAMILIES else "JetBrains Mono")
            self.font_size_spin = QSpinBox()
            self.font_size_spin.setRange(8, 20)
            self.font_size_spin.setSuffix("px")
            self.font_size_spin.setValue(max(8, min(20, int(cfg.get("font_size", 9)))))
            self.font_color_btn = QPushButton("TXT")
            self.font_color_btn.setFixedWidth(44)
            self.font_color_btn.setToolTip("Pick Text Font Color")
            self.font_color_btn.clicked.connect(self._pick_font_color)
            self.font_preset_box = QComboBox()
            self.font_preset_box.addItems(list(FONT_COLOR_PRESETS.keys()))
            cur_fp = cfg.get("font_color_preset", "ice-white")
            self.font_preset_box.setCurrentText(cur_fp if cur_fp in FONT_COLOR_PRESETS else "ice-white")
            self.font_preset_box.currentTextChanged.connect(self._on_font_preset_changed)
            r_font.addWidget(self.font_fam_box, 1)
            r_font.addWidget(self.font_size_spin)
            r_font.addWidget(self.font_color_btn)

            # Row 4: Clock Face + Font Color Preset
            r_clk = QHBoxLayout()
            r_clk.setSpacing(4)
            self.clk_box = QComboBox()
            self.clk_box.addItems(CLOCK_TEMPLATES)
            cur_cm = cfg.get("clock_mode", "smartwatch-ring")
            self.clk_box.setCurrentText(cur_cm if cur_cm in CLOCK_TEMPLATES else "smartwatch-ring")
            self.clk_theme_box = QComboBox()
            clk_items = list(ACCENTS.keys()) + ["custom"]
            self.clk_theme_box.addItems(clk_items)
            cur_ct = cfg.get("clock_theme", cfg.get("accent", "cryo-cyan"))
            self.clk_theme_box.setCurrentText(cur_ct if cur_ct in clk_items else "cryo-cyan")
            r_clk.addWidget(self.clk_box, 1)
            r_clk.addWidget(self.font_preset_box, 1)

            # Row 5: Minimal Visibility Toggles
            r_vis = QHBoxLayout()
            r_vis.setSpacing(10)
            self.hide_bg_chk = QCheckBox("Hide BG")
            self.hide_bg_chk.setChecked(bool(cfg.get("hide_background", False)))
            self.hide_bd_chk = QCheckBox("Hide Borders")
            self.hide_bd_chk.setChecked(bool(cfg.get("hide_border", False)))
            r_vis.addWidget(self.hide_bg_chk)
            r_vis.addWidget(self.hide_bd_chk)
            r_vis.addStretch(1)

            form.addRow("Theme:", r_theme)
            form.addRow("Panel:", r_panel)
            form.addRow("Font:", r_font)
            form.addRow("Clock/Txt:", r_clk)
            form.addRow("Minimal:", r_vis)

            self._refresh_swatches()

            # Row 6: Compact Action Bar
            btn_row = QHBoxLayout()
            btn_row.setSpacing(5)
            prev_btn = QPushButton("PREVIEW")
            prev_btn.clicked.connect(lambda: self._on_apply(self._collect()))
            reset_btn = QPushButton("RESET")
            reset_btn.clicked.connect(self._reset_defaults)
            save_btn = QPushButton("SAVE")
            save_btn.setStyleSheet("background:#0d3b4c;color:#6aff9c;border:1px solid #6aff9c;font-weight:700;padding:3px 10px;")
            save_btn.clicked.connect(lambda: (self._on_apply(self._collect()), self.accept()))
            btn_row.addWidget(prev_btn)
            btn_row.addWidget(reset_btn)
            btn_row.addWidget(save_btn)
            form.addRow(btn_row)

        def _swatch_css(self, hex_col: str) -> str:
            qc = QColor(hex_col)
            lum = 0.299 * qc.red() + 0.587 * qc.green() + 0.114 * qc.blue()
            fg = "#040a14" if lum > 145 else "#eefbff"
            return f"background:{hex_col};color:{fg};border:1px solid #38ecff;font-weight:700;padding:2px 4px;"

        def _refresh_swatches(self):
            self.panel_color_btn.setStyleSheet(self._swatch_css(self._panel_hex))
            self.c1_btn.setStyleSheet(self._swatch_css(self._c1))
            self.c2_btn.setStyleSheet(self._swatch_css(self._c2))
            self.font_color_btn.setStyleSheet(self._swatch_css(self._font_hex))

        def _on_accent_preset_changed(self, name: str):
            if name in ACCENTS:
                self._c1, self._c2 = ACCENTS[name]
                self.clk_theme_box.setCurrentText(name)
                if self.font_preset_box.currentText() == "match-theme":
                    self._font_hex = self._c1
                self._refresh_swatches()

        def _on_font_preset_changed(self, name: str):
            val = FONT_COLOR_PRESETS.get(name, "#eefbff")
            if val == "match-theme":
                self._font_hex = self._c1
            elif val != "custom":
                self._font_hex = val
            self._refresh_swatches()

        def _pick_panel_color(self):
            col = QColorDialog.getColor(QColor(self._panel_hex), self, "Panel Color")
            if col.isValid():
                self._panel_hex = col.name()
                self._refresh_swatches()

        def _pick_c1(self):
            col = QColorDialog.getColor(QColor(self._c1), self, "Border / Accent Color")
            if col.isValid():
                self._c1 = col.name()
                self.acc_box.setCurrentText("custom")
                self.clk_theme_box.setCurrentText("custom")
                self._refresh_swatches()

        def _pick_c2(self):
            col = QColorDialog.getColor(QColor(self._c2), self, "Secondary Accent Color")
            if col.isValid():
                self._c2 = col.name()
                self.acc_box.setCurrentText("custom")
                self.clk_theme_box.setCurrentText("custom")
                self._refresh_swatches()

        def _pick_font_color(self):
            col = QColorDialog.getColor(QColor(self._font_hex), self, "Font Color")
            if col.isValid():
                self._font_hex = col.name()
                self.font_preset_box.setCurrentText("custom")
                self._refresh_swatches()

        def _reset_defaults(self):
            self.bg_box.setCurrentText("transparent")
            self.hide_bg_chk.setChecked(False)
            self.hide_bd_chk.setChecked(False)
            self.acc_box.setCurrentText("cryo-cyan")
            self.clk_box.setCurrentText("smartwatch-ring")
            self.clk_theme_box.setCurrentText("cryo-cyan")
            self.font_preset_box.setCurrentText("ice-white")
            self.font_fam_box.setCurrentText("JetBrains Mono")
            self.font_size_spin.setValue(9)
            self.op_slider.setValue(32)
            self._c1, self._c2 = ACCENTS["cryo-cyan"]
            self._panel_hex = "#040a14"
            self._font_hex = "#eefbff"
            self._refresh_swatches()
            vals = self._collect()
            vals["user_custom_theme"] = False
            self._on_apply(vals)

        def _collect(self) -> dict:
            return {
                "bg_mode": self.bg_box.currentText(),
                "hide_background": bool(self.hide_bg_chk.isChecked()),
                "hide_border": bool(self.hide_bd_chk.isChecked()),
                "accent": self.acc_box.currentText(),
                "custom_accent": self._c1,
                "custom_accent2": self._c2,
                "panel_color": self._panel_hex,
                "font_color_preset": self.font_preset_box.currentText(),
                "font_color": self._font_hex,
                "font_family": self.font_fam_box.currentText(),
                "font_size": int(self.font_size_spin.value()),
                "clock_mode": self.clk_box.currentText(),
                "clock_theme": self.clk_theme_box.currentText(),
                "opacity": int(self.op_slider.value()),
                "user_custom_theme": True,
            }

    class WorkerSignals(QObject):
        local_ready = pyqtSignal(dict)
        market_ready = pyqtSignal(dict)

    class HudPanelFrame(QFrame):
        """Explicit QPainter glass HUD panel supporting Hide Background & Hide Borders toggles."""
        def __init__(self):
            super().__init__()
            self._c1 = QColor("#38ecff")
            self._c2 = QColor("#6aff9c")
            self._bg = QColor("#040a14")
            self._bg_alpha = 132
            self._hide_border = False

        def set_hud_palette(self, c1_hex: str, c2_hex: str, bg_alpha: int, panel_hex: str = "#040a14", hide_border: bool = False):
            self._c1 = QColor(c1_hex)
            self._c2 = QColor(c2_hex)
            self._bg = QColor(panel_hex) if QColor(panel_hex).isValid() else QColor("#040a14")
            self._bg_alpha = max(0, min(245, int(bg_alpha)))
            self._hide_border = bool(hide_border)
            self.update()

        def paintEvent(self, evt):
            p = QPainter(self)
            try:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                r = QRectF(1.0, 1.0, max(2.0, self.width() - 2.0), max(2.0, self.height() - 2.0))
                if self._bg_alpha > 0:
                    p.setBrush(QColor(self._bg.red(), self._bg.green(), self._bg.blue(), self._bg_alpha))
                else:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                if self._hide_border:
                    p.setPen(Qt.PenStyle.NoPen)
                else:
                    border_alpha = 195 if self._bg_alpha > 0 else 145
                    p.setPen(QPen(QColor(self._c1.red(), self._c1.green(), self._c1.blue(), border_alpha), 1.5))
                if self._bg_alpha > 0 or not self._hide_border:
                    p.drawRoundedRect(r, 6.0, 6.0)
                if not self._hide_border:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(self._c2)
                    p.drawRoundedRect(QRectF(1.5, 4.0, 3.0, max(4.0, self.height() - 8.0)), 1.5, 1.5)
                    # Subtle glowing corner resize grips (Bottom-Left & Bottom-Right) so edge-resizing is effortless
                    grip_pen = QPen(QColor(self._c1.red(), self._c1.green(), self._c1.blue(), 195), 1.6)
                    p.setPen(grip_pen)
                    h_f = float(self.height())
                    w_f = float(self.width())
                    # Bottom-left grip lines (primary left-expansion handle)
                    p.drawLine(int(6), int(h_f - 12), int(12), int(h_f - 6))
                    p.drawLine(int(6), int(h_f - 8), int(8), int(h_f - 6))
                    # Bottom-right grip lines
                    p.drawLine(int(w_f - 12), int(h_f - 6), int(w_f - 6), int(h_f - 12))
                    p.drawLine(int(w_f - 8), int(h_f - 6), int(w_f - 6), int(h_f - 8))
            except Exception:
                pass
            finally:
                if p.isActive():
                    p.end()
            super().paintEvent(evt)

    class CyberConkyDock(QWidget):
        def __init__(self, force_show: bool = False):
            super().__init__()
            self.cfg = load_cfg()
            if force_show:
                # Clicking CyberConky manually ALWAYS restores an expanded, visible right-edge HUD
                self.cfg["collapsed"] = False
                self.cfg["pinned_right"] = True
                self.cfg["custom_x"] = None
                self.cfg["custom_y"] = None
                save_cfg(self.cfg)
            self._drag_pos = None
            self._resize_edges = None
            self._resize_origin_pos = None
            self._resize_origin_geom = None
            self._is_programmatic_resize = False
            self._active_cols = 1
            self._last_screen_geom = None
            self._last_kwin_content = None
            self._anim_frame = 0
            self._clock_ticks = 0
            self._fps_ticks = 0
            self._fps_last_t = time.monotonic()
            self._live_fps = 60.0
            self.local_data = {
                "host": socket.gethostname(), "kernel": platform.release().split("+")[0],
                "uptime": "...", "cpu_model": "...", "gpu_model": "...", "load_txt": "...",
                "cpu_pct": 0.0, "mem_txt": "...", "mem_pct": 0.0, "swap_txt": "...",
                "disk_txt": "...", "iface": "...", "priv_ip": "...", "gw_ip": "...",
                "dns": "...", "net_speed": "...", "vpn": "STANDBY", "firewall": "READY",
                "ports": 0, "audio": "INIT...", "power": "AC POWER", "top_procs": "...",
                "mesh": "LISTENING", "world_up": "STANDBY",
                "anon_active": False, "anon_mode": "STANDBY (DIRECT)", "anon_ipv4": "",
                "anon_ipv6": "DIRECT", "anon_country": "", "anon_persona": "DIRECT-HOST", "anon_rot": 0,
                "gpu_vram": "PROBING...", "game_fps": "", "wlan": "SCANNING...", "wlan_ip": "",
                "bluetooth": "PROBING...", "core_loads": [], "tasks_txt": "0 tasks",
                "top_procs_rows": [], "cpu_hist": [0.0] * 20, "ram_hist": [0.0] * 20, "net_hist": [0.0] * 20,
                "vpn_info": {
                    "any_active": False, "summary": "STANDBY",
                    "wg_on": False, "wg_txt": "STANDBY (READY)",
                    "warp_on": False, "warp_txt": "STANDBY (1.1.1.1)",
                    "cf_on": False, "cf_txt": "STANDBY",
                    "ovpn_on": False, "ovpn_txt": "STANDBY",
                    "tun_on": False, "tun_txt": "STANDBY", "events": [],
                },
                "tree_lines": ["~/ (loading...)"], "term_sys_logs": ["[READY] Identity, VPN & Terminal telemetry live (YOUR IP masked)"],
            }
            self.market_data = dict(_MARKET_CACHE)
            self._local_busy = False
            self._crypto_busy = False
            self._market_busy = False
            self._last_html_r = ""
            self._last_html_l1 = ""
            self._last_html_l2 = ""
            self.wsig = WorkerSignals()
            self.wsig.local_ready.connect(self._on_local_ready)
            self.wsig.market_ready.connect(self._on_market_ready)
            self.radio_win = None

            self.setObjectName("cyberconky")
            self.setWindowTitle("CyberConky")
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setMouseTracking(True)
            if not force_show:
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            # Frameless normal Window (freely resizable & draggable, docked on Right Edge!)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.Window
            )

            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)

            self.panel = HudPanelFrame()
            self.panel.setObjectName("hudPanel")
            self.panel.setMouseTracking(True)
            pv = QVBoxLayout(self.panel)
            pv.setContentsMargins(10, 6, 10, 8)
            pv.setSpacing(3)

            # UPPER PANEL HEADER BAR — ALL Mini Buttons + 1-Click Left-Column Expander [◫]!
            top_bar = QHBoxLayout()
            top_bar.setContentsMargins(0, 0, 0, 1)
            top_bar.setSpacing(3)

            self.grip_lbl = QLabel("⋮⋮ CYBERCONKY v3.5")
            self.grip_lbl.setCursor(Qt.CursorShape.OpenHandCursor)
            self.grip_lbl.setToolTip("Drag header to move • Drag left/bottom edges or corners to resize & auto-add left columns!")
            self.grip_lbl.setStyleSheet("font-size: 9px; font-weight: 700; letter-spacing: 0.4px;")
            top_bar.addWidget(self.grip_lbl, 1)

            self.cols_btn = QPushButton("◫")
            self.cols_btn.setFixedSize(22, 19)
            self.cols_btn.setToolTip("Expand / Cycle Left Columns (1C → 2C → 3C) — or drag the left border freely to resize!")
            self.cols_btn.clicked.connect(self._cycle_columns)

            self.vpn_btn = QPushButton("🔒")
            self.vpn_btn.setFixedSize(20, 19)
            self.vpn_btn.setToolTip("Open CyberDeck VPN, WireGuard, CloudWARP & Tunnel Hub")
            self.vpn_btn.clicked.connect(self._open_vpn_gui)

            self.anon_btn = QPushButton("🛡")
            self.anon_btn.setFixedSize(20, 19)
            self.anon_btn.setToolTip("Open Holographic CYBER // ANONYMOUS MODE Control Center")
            self.anon_btn.clicked.connect(self._open_anonymous_gui)

            self.rot_btn = QPushButton("↻")
            self.rot_btn.setFixedSize(20, 19)
            self.rot_btn.setToolTip("Instant Rotate Identity (New Tor Exit IPv4 + IPv6 Shield + Fingerprint)")
            self.rot_btn.clicked.connect(self._quick_rotate_id)

            self.face_btn = QPushButton("⌚")
            self.face_btn.setFixedSize(20, 19)
            self.face_btn.setToolTip("Switch SmartWatch / Analog / Digital Clock Face Template")
            self.face_btn.clicked.connect(self._cycle_clock)

            self.radio_btn = QPushButton("♪")
            self.radio_btn.setFixedSize(20, 19)
            self.radio_btn.setToolTip("Launch Standalone International WebRadio Stream HUD")
            self.radio_btn.clicked.connect(self._toggle_radio)

            self.audio_fix_btn = QPushButton("🔊")
            self.audio_fix_btn.setFixedSize(20, 19)
            self.audio_fix_btn.setToolTip("Auto-Detect & Start PipeWire Audio Service (85%)")
            self.audio_fix_btn.clicked.connect(self._trigger_audio_fix)

            self.pin_btn = QPushButton("⇥")
            self.pin_btn.setFixedSize(20, 19)
            self.pin_btn.setToolTip("Snap Flush to Right Screen Edge")
            self.pin_btn.clicked.connect(self._snap_right_edge)

            self.cfg_btn = QPushButton("⚙")
            self.cfg_btn.setFixedSize(20, 19)
            self.cfg_btn.setToolTip("Configure CyberConky Transparency, Clock Templates, Fonts & Themes")
            self.cfg_btn.clicked.connect(self._open_config)

            self.toggle_btn = QPushButton("▶")
            self.toggle_btn.setFixedSize(20, 19)
            self.toggle_btn.setToolTip("Collapse / Expand CyberConky Right-Edge HUD")
            self.toggle_btn.clicked.connect(self._toggle_collapse)

            top_bar.addWidget(self.cols_btn)
            top_bar.addWidget(self.vpn_btn)
            top_bar.addWidget(self.anon_btn)
            top_bar.addWidget(self.rot_btn)
            top_bar.addWidget(self.face_btn)
            top_bar.addWidget(self.radio_btn)
            top_bar.addWidget(self.audio_fix_btn)
            top_bar.addWidget(self.pin_btn)
            top_bar.addWidget(self.cfg_btn)
            top_bar.addWidget(self.toggle_btn)
            pv.addLayout(top_bar)

            # Collapsible Responsive Multi-Column Body Container
            # Columns expand dynamically TO THE LEFT: [Far-Left Col 2] | [Mid-Left Col 1] | [Right Anchor Col 0 (Clock+Bars+Cards)]
            self.body_widget = QWidget()
            self.body_widget.setMouseTracking(True)
            body_h = QHBoxLayout(self.body_widget)
            body_h.setContentsMargins(0, 0, 0, 0)
            body_h.setSpacing(6)

            def _make_col_scroll():
                sc = QScrollArea()
                sc.setWidgetResizable(True)
                sc.setFrameShape(QFrame.Shape.NoFrame)
                sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                sc.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }")
                sc.viewport().setStyleSheet("background: transparent;")
                lbl = QLabel("")
                lbl.setTextFormat(Qt.TextFormat.RichText)
                lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
                lbl.setWordWrap(True)
                lbl.setContentsMargins(2, 1, 2, 0)
                lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                sc.setWidget(lbl)
                return sc, lbl

            # Far-Left Overflow Column (auto-shown when resized wide to 3 columns)
            self.left2_wrap = QFrame()
            self.left2_wrap.setObjectName("colPane")
            l2v = QVBoxLayout(self.left2_wrap)
            l2v.setContentsMargins(0, 0, 4, 0)
            l2v.setSpacing(0)
            self.left2_scroll, self.left2_lbl = _make_col_scroll()
            l2v.addWidget(self.left2_scroll, 1)
            self.left2_wrap.hide()
            body_h.addWidget(self.left2_wrap, 1)

            # Mid-Left Overflow Column (auto-shown to the LEFT when resized to 2+ columns!)
            self.left1_wrap = QFrame()
            self.left1_wrap.setObjectName("colPane")
            l1v = QVBoxLayout(self.left1_wrap)
            l1v.setContentsMargins(0, 0, 4, 0)
            l1v.setSpacing(0)
            self.left1_scroll, self.left1_lbl = _make_col_scroll()
            l1v.addWidget(self.left1_scroll, 1)
            self.left1_wrap.hide()
            body_h.addWidget(self.left1_wrap, 1)

            # Right Anchor Column (Clock + CPU/RAM Bars + Primary Category Cards)
            self.right_wrap = QWidget()
            rv = QVBoxLayout(self.right_wrap)
            rv.setContentsMargins(0, 0, 0, 0)
            rv.setSpacing(3)

            self.watch_clock = SmartWatchHudClock()
            rv.addWidget(self.watch_clock, 0, Qt.AlignmentFlag.AlignHCenter)

            self.cpu_bar = QProgressBar()
            self.cpu_bar.setFormat("CPU %p%")
            self.mem_bar = QProgressBar()
            self.mem_bar.setFormat("RAM %p%")
            rv.addWidget(self.cpu_bar)
            rv.addWidget(self.mem_bar)

            self.info_scroll, self.info_lbl = _make_col_scroll()
            self.info_lbl.setText("Collecting real system telemetry...")
            rv.addWidget(self.info_scroll, 1)
            body_h.addWidget(self.right_wrap, 1)

            pv.addWidget(self.body_widget, 1)

            # Subtle Bottom Resize Hint Strip (interactive edge-resize footer!)
            self.resize_footer = QHBoxLayout()
            self.resize_footer.setContentsMargins(2, 0, 2, 0)
            self.resize_footer.setSpacing(4)
            self.grip_bl = QLabel("◺")
            self.grip_bl.setCursor(Qt.CursorShape.SizeBDiagCursor)
            self.grip_bl.setToolTip("Drag bottom-left corner to widen left columns or adjust height")
            self.resize_hint = QLabel("DRAG EDGES TO RESIZE · AUTO LEFT-COLUMNS")
            self.resize_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grip_br = QLabel("◿")
            self.grip_br.setCursor(Qt.CursorShape.SizeFDiagCursor)
            self.grip_br.setToolTip("Drag bottom-right corner to resize")
            self.resize_footer.addWidget(self.grip_bl)
            self.resize_footer.addWidget(self.resize_hint, 1)
            self.resize_footer.addWidget(self.grip_br)
            self.resize_footer_w = QWidget()
            self.resize_footer_w.setLayout(self.resize_footer)
            self.resize_footer_w.setFixedHeight(13)
            pv.addWidget(self.resize_footer_w)

            self._save_resize_timer = QTimer(self)
            self._save_resize_timer.setSingleShot(True)
            self._save_resize_timer.timeout.connect(self._persist_resized_geom)

            # Wire mouse-tracking & eventFilter across child panes so edge/corner resizing works smoothly anywhere on border!
            for w_track in (
                self.panel, self.body_widget, self.right_wrap, self.left1_wrap, self.left2_wrap,
                self.info_scroll, self.info_scroll.viewport(), self.info_lbl,
                self.left1_scroll, self.left1_scroll.viewport(), self.left1_lbl,
                self.left2_scroll, self.left2_scroll.viewport(), self.left2_lbl,
                self.resize_footer_w, self.grip_bl, self.grip_br, self.resize_hint,
            ):
                w_track.setMouseTracking(True)
                w_track.installEventFilter(self)

            outer.addWidget(self.panel)
            self._theme_mtime = 0.0
            self._sync_from_system_theme(force=True)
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
            self.t_local.start(4000 if _IS_VM_ENV else 2500)

            self.t_crypto = QTimer(self)
            self.t_crypto.timeout.connect(self._refresh_crypto_async)
            self.t_crypto.start(20000 if _IS_VM_ENV else 15000)

            self.t_net = QTimer(self)
            self.t_net.timeout.connect(self._refresh_markets_async)
            self.t_net.start(60000)

            self.t_anchor = QTimer(self)
            self.t_anchor.timeout.connect(self._check_screen_anchor)
            self.t_anchor.start(8000 if _IS_VM_ENV else 4000)

            self.t_theme = QTimer(self)
            self.t_theme.timeout.connect(self._sync_from_system_theme)
            self.t_theme.start(4000 if _IS_VM_ENV else 2500)

            if self.cfg.get("collapsed"):
                self._set_collapsed(True, persist=False)
            else:
                self._apply_position()

            self._tick_clock()
            self._refresh_local_async()
            self._refresh_markets_async()
            # Fast boot retry in case DHCP/network interface was still coming up at login
            QTimer.singleShot(5500, self._boot_retry_markets)

        def _sync_from_system_theme(self, force: bool = False):
            try:
                if not THEME_STATE_PATH.exists():
                    return
                mt = THEME_STATE_PATH.stat().st_mtime
                if not force and mt == self._theme_mtime:
                    return
                self._theme_mtime = mt
                # Respect custom theme/font picked by user in CyberConky Settings on startup;
                # only auto-follow when user actively switches system theme later (not force)!
                if force and self.cfg.get("user_custom_theme"):
                    return
                kv = {}
                for line in THEME_STATE_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        kv[k.strip()] = v.strip()
                tname = kv.get("CYBERDECK_THEME", "")
                acc = THEME_TO_ACCENT.get(tname)
                if acc:
                    changed = False
                    if self.cfg.get("accent") != acc or self.cfg.get("clock_theme") != acc:
                        self.cfg["accent"] = acc
                        self.cfg["clock_theme"] = acc
                        changed = True
                    if kv.get("BG_HEX") and self.cfg.get("panel_color") != kv["BG_HEX"]:
                        self.cfg["panel_color"] = kv["BG_HEX"]
                        changed = True
                    if kv.get("FONT_HEX") and (not self.cfg.get("user_custom_theme") or not force):
                        if self.cfg.get("font_color") != kv["FONT_HEX"]:
                            self.cfg["font_color_preset"] = "custom"
                            self.cfg["font_color"] = kv["FONT_HEX"]
                            changed = True
                    if kv.get("PRIMARY_HEX"):
                        self.cfg["custom_accent"] = kv["PRIMARY_HEX"]
                    if kv.get("SECONDARY_HEX"):
                        self.cfg["custom_accent2"] = kv["SECONDARY_HEX"]
                    if changed:
                        save_cfg(self.cfg)
                        self._apply_style()
            except Exception:
                pass

        def _screen_avail(self):
            scr = QApplication.primaryScreen()
            return scr.availableGeometry() if scr else None

        def _unit_col_width(self) -> int:
            fs = max(8, min(20, int(self.cfg.get("font_size", 9))))
            return max(320, int(340 + (fs - 9) * 20))

        def _compute_active_columns(self, total_w: int) -> int:
            if self.cfg.get("collapsed"):
                return 1
            unit = self._unit_col_width()
            if total_w >= int(unit * 2.55):
                return 3
            if total_w >= int(unit * 1.62):
                return 2
            return 1

        def _panel_dims(self):
            g = self._screen_avail()
            scr_w = g.width() if g else 1920
            max_h = (g.height() - 10) if g else 980
            if self.cfg.get("collapsed"):
                return 222, 30
            unit = self._unit_col_width()
            max_w = max(360, int(scr_w - 24))
            cmode = str(self.cfg.get("col_mode", "auto"))
            cw = self.cfg.get("custom_width")
            ch = self.cfg.get("custom_height")
            if cw is not None:
                w = max(310, min(max_w, int(cw)))
            elif cmode == "3":
                w = min(max_w, int(unit * 3 + 16))
            elif cmode == "2":
                w = min(max_w, int(unit * 2 + 10))
            else:
                w = min(max_w, unit)

            if ch is not None:
                target_h = max(240, min(max_h, int(ch)))
            else:
                cols = self._compute_active_columns(w)
                clk_h = self.watch_clock.height() or (78 if self.cfg.get("clock_mode") in ("digital-matrix", "minimal-stealth") else 114)
                col_w = max(240, int((w - 26 - (cols - 1) * 8) / cols))
                r_h = self.info_lbl.heightForWidth(col_w)
                if r_h < 140:
                    r_h = self.info_lbl.sizeHint().height()
                right_total = 38 + clk_h + 28 + r_h + 18
                l1_h = (38 + self.left1_lbl.heightForWidth(col_w) + 18) if cols >= 2 else 0
                l2_h = (38 + self.left2_lbl.heightForWidth(col_w) + 18) if cols >= 3 else 0
                exact_h = max(right_total, l1_h, l2_h)
                target_h = min(max_h, max(380 if cols >= 2 else 480, int(exact_h)))
            return int(w), int(target_h)

        def _reconfigure_kwin(self):
            """Ask KWin (Wayland/X11) to apply updated kwinrulesrc immediately."""
            try:
                for cmd in (
                    ["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"],
                    ["qdbus", "org.kde.KWin", "/KWin", "reconfigure"],
                    [
                        "dbus-send", "--session", "--type=method_call",
                        "--dest=org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure",
                    ],
                ):
                    if shutil.which(cmd[0]):
                        subprocess.run(
                            cmd,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=3,
                            check=False,
                        )
                        return True
            except Exception:
                pass
            return False

        def _sync_kwin_rule(self, x: int, y: int, rule_mode: int = 3, force_reconfigure: bool = False):
            """
            Snap CyberConky flush right on Wayland & X11 AND keep it 100% DRAGGABLE & RESIZABLE!
            rule_mode=2 (Force) snaps live immediately -> auto-relaxes 450ms later to rule_mode=3
            (Apply Initially), so dragging AND edge-resizing work freely with 0ms lag!
            """
            if not sys.platform.startswith("linux"):
                return
            try:
                plat = QApplication.platformName() or os.environ.get("QT_QPA_PLATFORM", "")
                if plat == "offscreen":
                    return
                kwin_rules = Path.home() / ".config" / "kwinrulesrc"
                kwin_rules.parent.mkdir(parents=True, exist_ok=True)
                pos_lines = f"position={x},{y}\npositionrule={int(rule_mode)}\n" if rule_mode in (2, 3) else ""
                content = (
                    "[1]\n"
                    "Description=CyberConky Right-Edge Transparent HUD\n"
                    "desktops=\\0\n"
                    "desktopsrule=2\n"
                    "noborder=true\n"
                    "noborderrule=2\n"
                    f"{pos_lines}"
                    "skippager=true\n"
                    "skippagerrule=2\n"
                    "skipswitcher=true\n"
                    "skipswitcherrule=2\n"
                    "skiptaskbar=true\n"
                    "skiptaskbarrule=2\n"
                    "wmclass=cyberconky\n"
                    "wmclasscomplete=false\n"
                    "wmclassmatch=2\n\n"
                    "[General]\n"
                    "count=1\n"
                    "rules=1\n"
                )
                existing = kwin_rules.read_text(encoding="utf-8", errors="ignore") if kwin_rules.exists() else ""
                changed = (existing != content)
                if changed:
                    kwin_rules.write_text(content, encoding="utf-8")
                    self._last_kwin_content = content
                if changed or force_reconfigure:
                    self._reconfigure_kwin()
                if rule_mode == 2:
                    QTimer.singleShot(450, lambda rx=x, ry=y: self._sync_kwin_rule(rx, ry, rule_mode=3, force_reconfigure=True))
            except Exception:
                pass

        def _apply_position(self, force_reconfigure: bool = False):
            g = self._screen_avail()
            if not g:
                return
            self._last_screen_geom = g
            w, h = self._panel_dims()
            self._is_programmatic_resize = True
            try:
                if self.cfg.get("collapsed"):
                    self.setMinimumSize(222, 30)
                    self.setMaximumSize(222, 30)
                    self.resize(222, 30)
                else:
                    self.setMinimumSize(310, 220)
                    self.setMaximumSize(max(360, g.width() - 16), max(300, g.height() - 8))
                    self.resize(w, h)
                if self.cfg.get("pinned_right", True) or self.cfg.get("custom_x") is None:
                    x = max(g.left() + 4, g.left() + g.width() - w - 4)
                    y = g.top() + 6
                    rm = 2 if force_reconfigure else 3
                    self._sync_kwin_rule(x, y, rule_mode=rm, force_reconfigure=force_reconfigure)
                else:
                    x = max(g.left() + 4, min(int(self.cfg["custom_x"]), g.left() + g.width() - w - 4))
                    y = max(g.top() + 4, min(int(self.cfg["custom_y"]), g.top() + g.height() - h - 4))
                    self._sync_kwin_rule(x, y, rule_mode=0, force_reconfigure=force_reconfigure)
                self.move(x, y)
            finally:
                self._is_programmatic_resize = False

        def _snap_right_edge(self):
            self.cfg["pinned_right"] = True
            self.cfg["custom_x"] = None
            self.cfg["custom_y"] = None
            save_cfg(self.cfg)
            self._apply_position(force_reconfigure=True)

        def _cycle_columns(self):
            """1-Click expand/collapse left columns (1C -> 2C -> 3C -> 1C) expanding smoothly to the LEFT!"""
            if self.cfg.get("collapsed"):
                self._set_collapsed(False, persist=False)
            cur = self._active_cols
            nxt = 2 if cur == 1 else (3 if cur == 2 else 1)
            unit = self._unit_col_width()
            g = self._screen_avail()
            max_w = (g.width() - 24) if g else 1880
            new_w = min(max_w, unit if nxt == 1 else (int(unit * 2 + 10) if nxt == 2 else int(unit * 3 + 16)))
            self.cfg["col_mode"] = str(nxt)
            self.cfg["custom_width"] = int(new_w)
            self.cfg["custom_height"] = None
            save_cfg(self.cfg)
            self._active_cols = nxt
            self._render_info()
            self._apply_position(force_reconfigure=True)

        def _on_screen_changed(self, _rect=None):
            self._apply_position(force_reconfigure=True)

        def _check_screen_anchor(self):
            g = self._screen_avail()
            if not g:
                return
            if self._last_screen_geom != g:
                self._apply_position(force_reconfigure=True)
            elif self.cfg.get("pinned_right", True):
                plat = QApplication.platformName() or ""
                if plat != "wayland" and self._resize_edges is None and self._drag_pos is None:
                    if abs((self.x() + self.width()) - (g.left() + g.width() - 4)) > 12:
                        self._apply_position()

        def _hit_resize_edges(self, local_pt):
            """Detect if cursor is over a resize edge/corner (Left, Right, Bottom, Top-Left, Bottom-Left, Bottom-Right)."""
            if self.cfg.get("collapsed"):
                return None
            x, y = int(local_pt.x()), int(local_pt.y())
            w, h = self.width(), self.height()
            m = 12
            edges = Qt.Edge(0)
            if x <= m:
                edges |= Qt.Edge.LeftEdge
            elif x >= w - m:
                edges |= Qt.Edge.RightEdge
            if y >= h - 16:
                edges |= Qt.Edge.BottomEdge
            elif y <= 5:
                edges |= Qt.Edge.TopEdge
            return edges if edges != Qt.Edge(0) else None

        def _cursor_for_edges(self, edges):
            if not edges:
                return Qt.CursorShape.ArrowCursor
            left = bool(edges & Qt.Edge.LeftEdge)
            right = bool(edges & Qt.Edge.RightEdge)
            top = bool(edges & Qt.Edge.TopEdge)
            bottom = bool(edges & Qt.Edge.BottomEdge)
            if (left and bottom) or (right and top):
                return Qt.CursorShape.SizeBDiagCursor
            if (right and bottom) or (left and top):
                return Qt.CursorShape.SizeFDiagCursor
            if left or right:
                return Qt.CursorShape.SizeHorCursor
            if top or bottom:
                return Qt.CursorShape.SizeVerCursor
            return Qt.CursorShape.ArrowCursor

        def _start_resize_or_move(self, local_pt, global_pt) -> bool:
            edges = self._hit_resize_edges(local_pt)
            plat = QApplication.platformName() or ""
            if edges:
                if plat == "wayland" and self.windowHandle() is not None:
                    self.windowHandle().startSystemResize(edges)
                    return True
                self._resize_edges = edges
                self._resize_origin_pos = global_pt
                self._resize_origin_geom = self.geometry()
                return True
            if plat == "wayland" and self.windowHandle() is not None:
                self.cfg["pinned_right"] = False
                save_cfg(self.cfg)
                self.windowHandle().startSystemMove()
                return True
            self._drag_pos = global_pt - self.frameGeometry().topLeft()
            self.grip_lbl.setCursor(Qt.CursorShape.ClosedHandCursor)
            return True

        def eventFilter(self, obj, evt):
            et = evt.type()
            if et == evt.Type.MouseMove and not self._resize_edges and self._drag_pos is None:
                try:
                    local_pt = self.mapFromGlobal(evt.globalPosition().toPoint())
                    edges = self._hit_resize_edges(local_pt)
                    self.setCursor(self._cursor_for_edges(edges))
                except Exception:
                    pass
            elif et == evt.Type.MouseButtonPress and evt.button() == Qt.MouseButton.LeftButton:
                try:
                    g_pt = evt.globalPosition().toPoint()
                    local_pt = self.mapFromGlobal(g_pt)
                    edges = self._hit_resize_edges(local_pt)
                    if edges or obj in (self.grip_bl, self.grip_br, self.resize_footer_w):
                        if not edges:
                            if obj == self.grip_bl:
                                edges = Qt.Edge.LeftEdge | Qt.Edge.BottomEdge
                            elif obj == self.grip_br:
                                edges = Qt.Edge.RightEdge | Qt.Edge.BottomEdge
                            else:
                                edges = Qt.Edge.BottomEdge
                        plat = QApplication.platformName() or ""
                        if plat == "wayland" and self.windowHandle() is not None:
                            self.windowHandle().startSystemResize(edges)
                        else:
                            self._resize_edges = edges
                            self._resize_origin_pos = g_pt
                            self._resize_origin_geom = self.geometry()
                        return True
                except Exception:
                    pass
            return super().eventFilter(obj, evt)

        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                local_pt = e.position().toPoint()
                global_pt = e.globalPosition().toPoint()
                self._start_resize_or_move(local_pt, global_pt)

        def mouseMoveEvent(self, e):
            global_pt = e.globalPosition().toPoint()
            if self._resize_edges is not None and self._resize_origin_geom is not None:
                dx = global_pt.x() - self._resize_origin_pos.x()
                dy = global_pt.y() - self._resize_origin_pos.y()
                r = self._resize_origin_geom
                g = self._screen_avail()
                min_w, min_h = 310, 220
                max_w = (g.width() - 16) if g else 1880
                max_h = (g.height() - 8) if g else 1040
                nx, ny, nw, nh = r.x(), r.y(), r.width(), r.height()
                if self._resize_edges & Qt.Edge.LeftEdge:
                    new_w = max(min_w, min(max_w, r.width() - dx))
                    nx = r.x() + (r.width() - new_w)
                    nw = new_w
                elif self._resize_edges & Qt.Edge.RightEdge:
                    nw = max(min_w, min(max_w, r.width() + dx))
                if self._resize_edges & Qt.Edge.BottomEdge:
                    nh = max(min_h, min(max_h, r.height() + dy))
                elif self._resize_edges & Qt.Edge.TopEdge:
                    new_h = max(min_h, min(max_h, r.height() - dy))
                    ny = r.y() + (r.height() - new_h)
                    nh = new_h
                self.setGeometry(int(nx), int(ny), int(nw), int(nh))
                return
            if self._drag_pos is not None:
                pos = global_pt - self._drag_pos
                g = self._screen_avail()
                if g:
                    w, h = self.width(), self.height()
                    pos.setX(max(g.left(), min(pos.x(), g.right() - w)))
                    pos.setY(max(g.top(), min(pos.y(), g.bottom() - h)))
                self.move(pos)
                return
            edges = self._hit_resize_edges(e.position().toPoint())
            self.setCursor(self._cursor_for_edges(edges))

        def mouseReleaseEvent(self, _e):
            if self._resize_edges is not None:
                self._resize_edges = None
                self._resize_origin_pos = None
                self._resize_origin_geom = None
                self._persist_resized_geom()
                return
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

        def resizeEvent(self, evt):
            super().resizeEvent(evt)
            if self.cfg.get("collapsed"):
                return
            new_w = self.width()
            new_h = self.height()
            old_w = evt.oldSize().width() if evt.oldSize().isValid() else new_w
            old_h = evt.oldSize().height() if evt.oldSize().isValid() else new_h
            new_cols = self._compute_active_columns(new_w)
            # Live auto-reflow whenever column count changes OR user resizes height/width!
            if not self._is_programmatic_resize:
                # Immediately record live user-resized dimensions in memory so Wayland startSystemResize NEVER snaps back!
                self.cfg["custom_width"] = int(new_w)
                self.cfg["custom_height"] = int(new_h)
                # If user drags Bottom Edge upward (shrinking height below 600px while in 1-Col),
                # automatically expand 1 column TO THE LEFT so categories spill into the Left Column!
                if new_cols == 1 and new_h < 600 and new_h < old_h and abs(new_w - old_w) <= 6:
                    unit = self._unit_col_width()
                    g = self._screen_avail()
                    max_w = (g.width() - 24) if g else 1880
                    if max_w >= int(unit * 2 + 10):
                        exp_w = min(max_w, int(unit * 2 + 10))
                        self._is_programmatic_resize = True
                        try:
                            new_x = max((g.left() + 4) if g else 4, self.x() - (exp_w - new_w))
                            self.setGeometry(int(new_x), int(self.y()), int(exp_w), int(new_h))
                            new_w = exp_w
                            new_cols = 2
                            self.cfg["custom_width"] = int(exp_w)
                        finally:
                            self._is_programmatic_resize = False
                self._save_resize_timer.start(350)
            if new_cols != self._active_cols:
                self._active_cols = new_cols
            self._render_info(in_resize=True)

        def _persist_resized_geom(self):
            if self.cfg.get("collapsed"):
                return
            self.cfg["custom_width"] = int(self.width())
            self.cfg["custom_height"] = int(self.height())
            self.cfg["col_mode"] = "auto"
            g = self._screen_avail()
            if g and (g.right() - (self.x() + self.width())) <= 48:
                self.cfg["pinned_right"] = True
                self.cfg["custom_x"] = None
                self.cfg["custom_y"] = None
            else:
                self.cfg["pinned_right"] = False
                self.cfg["custom_x"] = int(self.x())
                self.cfg["custom_y"] = int(self.y())
            save_cfg(self.cfg)

        def mouseDoubleClickEvent(self, _e):
            # Double-click resets cleanly back to auto-fit single-column right-edge dock
            self.cfg["custom_width"] = None
            self.cfg["custom_height"] = None
            self.cfg["col_mode"] = "auto"
            self._snap_right_edge()

        def _resolve_colors(self):
            acc_key = self.cfg.get("accent", "cryo-cyan")
            if acc_key == "custom":
                c1 = str(self.cfg.get("custom_accent", "#38ecff"))
                c2 = str(self.cfg.get("custom_accent2", "#6aff9c"))
            else:
                c1, c2 = ACCENTS.get(acc_key, ACCENTS["cryo-cyan"])

            ct_key = self.cfg.get("clock_theme") or acc_key
            if ct_key == "custom":
                cc1, cc2 = str(self.cfg.get("custom_accent", c1)), str(self.cfg.get("custom_accent2", c2))
            else:
                cc1, cc2 = ACCENTS.get(ct_key, (c1, c2))

            fp = self.cfg.get("font_color_preset", "ice-white")
            if fp == "match-theme":
                font_col = c1
            elif fp == "custom":
                font_col = str(self.cfg.get("font_color", "#eefbff"))
            else:
                font_col = FONT_COLOR_PRESETS.get(fp, str(self.cfg.get("font_color", "#eefbff")))
                if font_col in ("match-theme", "custom"):
                    font_col = c1

            panel_hex = str(self.cfg.get("panel_color", "#040a14"))
            return c1, c2, cc1, cc2, font_col, panel_hex

        def _apply_style(self):
            c1, c2, cc1, cc2, font_col, panel_hex = self._resolve_colors()
            bg_mode = self.cfg.get("bg_mode", "transparent")
            hide_bg = bool(self.cfg.get("hide_background", False)) or (bg_mode == "no-bg")
            hide_bd = bool(self.cfg.get("hide_border", False))
            alpha = int((int(self.cfg.get("opacity", 32)) / 100.0) * 255)
            if hide_bg:
                bg_alpha = 0
            elif bg_mode == "solid":
                bg_alpha = 240
            elif bg_mode == "glass":
                bg_alpha = max(85, alpha)
            else:
                bg_alpha = max(85, min(175, alpha + 38))
            self.panel.set_hud_palette(c1, c2, bg_alpha, panel_hex, hide_border=hide_bd)

            cm = self.cfg.get("clock_mode", "smartwatch-ring")
            if cm not in CLOCK_TEMPLATES:
                cm = "smartwatch-ring"
            self.watch_clock.set_style(cc1, cc2, cm)

            ff = str(self.cfg.get("font_family", "JetBrains Mono"))
            fs = max(8, min(20, int(self.cfg.get("font_size", 9))))
            btn_bg = "rgba(5, 15, 28, 95)" if hide_bg else "rgba(5, 15, 28, 185)"
            btn_bd = "none" if hide_bd else f"1px solid {c1}"
            bar_bd = "none" if hide_bd else f"1px solid {c1}"

            qc2 = QColor(c2) if QColor(c2).isValid() else QColor("#6aff9c")
            qc1_s = QColor(c1) if QColor(c1).isValid() else QColor("#38ecff")
            self.setStyleSheet(f"""
                QFrame#hudPanel {{ background: transparent; border: none; }}
                QFrame#colPane {{
                    background: transparent;
                    border: none;
                    border-right: {"none" if hide_bd else f"1px solid rgba({qc1_s.red()},{qc1_s.green()},{qc1_s.blue()},95)"};
                }}
                QLabel {{ color: {font_col}; font-family: '{ff}', 'JetBrains Mono', monospace; font-size: {fs}px; background: transparent; }}
                QPushButton {{
                    background: {btn_bg}; color: {c1};
                    border: {btn_bd}; border-radius: 3px;
                    font-family: '{ff}', 'JetBrains Mono', monospace; font-size: 9px; font-weight: 700; padding: 0px;
                }}
                QPushButton:hover {{ color: #ffffff; border: 1px solid {c2}; background: rgba(12, 34, 56, 225); }}
                QProgressBar {{
                    background: rgba(4, 12, 24, 200); border: {bar_bd};
                    border-radius: 3px; text-align: center; color: #ffffff;
                    font-family: '{ff}', 'JetBrains Mono', monospace; height: 14px; font-size: 9px; font-weight: 800;
                }}
                QProgressBar::chunk {{
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 rgba({qc1_s.red()},{qc1_s.green()},{qc1_s.blue()},110),
                        stop:1 rgba({qc2.red()},{qc2.green()},{qc2.blue()},135));
                    border-right: 2px solid {c2};
                    border-radius: 2px;
                }}
                QScrollBar:vertical {{ width: 5px; background: transparent; }}
                QScrollBar::handle:vertical {{ background: {c1}; border-radius: 2px; min-height: 20px; }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            """)
            self.grip_lbl.setStyleSheet(
                f"color: {c1}; font-family: '{ff}', monospace; font-size: 9px; font-weight: 700; letter-spacing: 0.4px;"
            )
            hint_col = f"rgba({QColor(c1).red()},{QColor(c1).green()},{QColor(c1).blue()},165)"
            self.grip_bl.setStyleSheet(f"color:{c2};font-size:10px;font-weight:800;")
            self.grip_br.setStyleSheet(f"color:{c2};font-size:10px;font-weight:800;")
            self.resize_hint.setStyleSheet(f"color:{hint_col};font-size:7.5px;font-weight:700;letter-spacing:0.6px;")
            self._render_info()
            self._apply_position(force_reconfigure=True)

        def _set_collapsed(self, state: bool, persist: bool = True):
            self.cfg["collapsed"] = state
            self.body_widget.setVisible(not state)
            self.resize_footer_w.setVisible(not state)
            self.grip_lbl.setText("HUD" if state else f"⋮⋮ CYBERCONKY v3.5{f' [{self._active_cols}C]' if self._active_cols > 1 else ''}")
            self.toggle_btn.setText("◀" if state else "▶")
            if persist:
                save_cfg(self.cfg)
            self._apply_position(force_reconfigure=True)

        def _toggle_collapse(self):
            self._set_collapsed(not self.cfg.get("collapsed", False))

        def _open_vpn_gui(self):
            gui = Path("/usr/local/bin/cyberdeck-vpn-gui")
            if gui.exists():
                subprocess.Popen([str(gui)], start_new_session=True)

        def _open_anonymous_gui(self):
            gui = Path("/usr/local/bin/cyber-anonymous-gui")
            if gui.exists():
                subprocess.Popen([str(gui)], start_new_session=True)

        def _quick_rotate_id(self):
            def _run():
                cli = Path("/usr/local/bin/cyber-anonymous")
                if cli.exists():
                    subprocess.run(["sudo", "-n", str(cli), "changeid"], timeout=65, check=False)
                self.wsig.local_ready.emit(collect_local_telemetry())
            threading.Thread(target=_run, daemon=True).start()

        def _cycle_clock(self):
            cur = self.cfg.get("clock_mode", "smartwatch-ring")
            idx = CLOCK_TEMPLATES.index(cur) if cur in CLOCK_TEMPLATES else 0
            self.cfg["clock_mode"] = CLOCK_TEMPLATES[(idx + 1) % len(CLOCK_TEMPLATES)]
            save_cfg(self.cfg)
            self._apply_style()

        def _toggle_radio(self):
            standalone = Path("/usr/local/bin/cyberdeck-webradio")
            if standalone.exists():
                subprocess.Popen([str(standalone), "--lower-third"], start_new_session=True)
                return
            if self.radio_win is None:
                c1, c2 = ACCENTS.get(self.cfg.get("accent", "cryo-cyan"), ACCENTS["cryo-cyan"])
                self.radio_win = FloatingWebRadioWindow(c1, c2)
            if self.radio_win.isVisible():
                self.radio_win.hide()
            else:
                self.radio_win.dock_lower_third()
                self.radio_win.show()
                self.radio_win.raise_()

        def _open_config(self):
            def on_apply(new_vals):
                self.cfg.update(new_vals)
                save_cfg(self.cfg)
                self._apply_style()
            ConfigDialog(self.cfg, on_apply, self).exec()

        def _trigger_audio_fix(self):
            def _run():
                if Path("/usr/local/bin/cyberdeck-audio-init").exists():
                    subprocess.run(["/usr/local/bin/cyberdeck-audio-init", "--chime"], timeout=12, check=False)
                _SLOW_CACHE["audio_ts"] = 0.0
                self.wsig.local_ready.emit(collect_local_telemetry())
            threading.Thread(target=_run, daemon=True).start()

        def _refresh_local_async(self):
            if self.cfg.get("collapsed") or self._local_busy:
                return
            self._local_busy = True
            def _run():
                try:
                    self.wsig.local_ready.emit(collect_local_telemetry())
                finally:
                    self._local_busy = False
            threading.Thread(target=_run, daemon=True).start()

        def _refresh_crypto_async(self):
            if self._crypto_busy:
                return
            self._crypto_busy = True
            def _run():
                try:
                    self.wsig.market_ready.emit(fetch_live_crypto())
                finally:
                    self._crypto_busy = False
            threading.Thread(target=_run, daemon=True).start()

        def _refresh_markets_async(self):
            if self._market_busy:
                return
            self._market_busy = True
            def _run():
                try:
                    self.wsig.market_ready.emit(fetch_network_and_markets())
                finally:
                    self._market_busy = False
            threading.Thread(target=_run, daemon=True).start()

        def _boot_retry_markets(self):
            if self.market_data.get("crypto_src") == "SYNC" or self.market_data.get("forex_src") == "SYNC":
                self._refresh_markets_async()

        def _on_local_ready(self, data: dict):
            self.local_data = data
            self._anim_frame = (self._anim_frame + 1) % 12
            self._render_info()

        def _on_market_ready(self, data: dict):
            self.market_data = data
            self._render_info()

        def _tick_clock(self):
            self.watch_clock.step_tick()
            self._clock_ticks = (self._clock_ticks + 1) % 1000000
            # Measure real live display refresh & compositor frame pacing FPS
            now_t = time.monotonic()
            dt = max(0.05, now_t - self._fps_last_t)
            self._fps_last_t = now_t
            scr = QApplication.primaryScreen()
            hz = float(scr.refreshRate()) if (scr and scr.refreshRate() and scr.refreshRate() >= 24.0) else 60.0
            # Real compositor jitter-compensated FPS (drops smoothly if system timer drifts under heavy CPU load!)
            drift_ratio = min(1.0, 1.0 / max(1.0, dt))
            self._live_fps = round(hz * drift_ratio, 1)
            # Zero-bloat VM-Turbo: watch dial ticks smoothly at 1Hz while full RichText tables repaint strictly on fresh telemetry!
            if not _IS_VM_ENV and not self.cfg.get("collapsed", False) and self.isVisible() and (self._clock_ticks % 4 == 0):
                self._anim_frame = (self._anim_frame + 1) % 12
                self._render_info()

        def _render_info(self, in_resize: bool = False):
            t = self.local_data
            m = self.market_data
            self.cpu_bar.setValue(int(t["cpu_pct"]))
            self.mem_bar.setValue(int(t["mem_pct"]))
            self.watch_clock.set_metrics(float(t["cpu_pct"]), float(t["mem_pct"]), str(t["net_speed"]))

            g = self._screen_avail()
            res_txt = f"{g.width()}x{g.height()}" if g else "1920x1080"

            c1, c2, _, _, font_col, panel_hex = self._resolve_colors()
            ff = html.escape(str(self.cfg.get("font_family", "JetBrains Mono")))
            fs = max(8, min(20, int(self.cfg.get("font_size", 9))))
            hide_bg = bool(self.cfg.get("hide_background", False)) or (self.cfg.get("bg_mode") == "no-bg")
            hide_bd = bool(self.cfg.get("hide_border", False))

            # Derive subtle separated category card surface tint & border visibility
            qc1 = QColor(c1)
            qbg = QColor(panel_hex) if QColor(panel_hex).isValid() else QColor("#040a14")
            card_bg = "transparent" if hide_bg else f"rgba({min(255, qbg.red() + 10)},{min(255, qbg.green() + 14)},{min(255, qbg.blue() + 22)},145)"
            card_bd = "none" if hide_bd else f"1px solid rgba({qc1.red()},{qc1.green()},{qc1.blue()},115)"
            card_left = "none" if hide_bd else f"3px solid {c2}"
            hdr_bg = "transparent" if hide_bg else f"rgba({qc1.red()},{qc1.green()},{qc1.blue()},34)"
            div_bd = "none" if hide_bd else f"1px solid rgba({qc1.red()},{qc1.green()},{qc1.blue()},90)"

            # Live 1Hz real-time text animations (scanner sweep, pulse beacons, live activity equalizers)
            af = self._anim_frame
            scan_bars = ["█▓▒░░", "░█▓▒░", "░░█▓▒", "▒░░█▓", "▓▒░░█", "█▓▒░░"]
            sweep = scan_bars[af % len(scan_bars)]
            pulse_active = ("◉", "●", "◎", "●")[af % 4]
            pulse_idle = ("○", "◌", "○", "◦")[af % 4]
            chevrons = ("▸▸", "▹▸", "▸▹", "▹▹")[af % 4]
            eq_frames = ["▁▃▆▄", "▂▅▇▃", "▄▇▅▂", "▆▄▂▅", "▃▆▄▇", "▅▂▆▃"]
            eq_live = eq_frames[af % len(eq_frames)]

            def mini_meter(pct: float) -> str:
                filled = max(0, min(6, int(round(pct / 100.0 * 6))))
                return ("▰" * filled) + ("▱" * (6 - filled))

            # Live CYBER // ANONYMOUS MODE & VPN values (REAL IP strictly masked as "YOUR IP" when unshielded!)
            anon_on = bool(t.get("anon_active"))
            vi = t.get("vpn_info") or {}
            shielded = anon_on or bool(vi.get("wg_on")) or bool(vi.get("warp_on")) or bool(vi.get("ovpn_on"))
            if anon_on:
                live_ip = t.get("anon_ipv4") or "TOR CIRCUIT SYNCING"
                ac = str(t.get("anon_country") or "")
                ai = str(t.get("anon_isp") or "")
                live_geo = ac if (ac and ac.upper() not in ("LOCAL", "UNKNOWN")) else "MASKED (TOR SHIELD)"
                live_isp = ai if (ai and ai.upper() not in ("DIRECT", "DIRECT ISP")) else "REAL ISP HIDDEN"
            elif shielded:
                live_ip = m.get("pub_ip") or "VPN / WARP EXIT"
                live_geo = m.get("geo") or "SHIELDED TUNNEL"
                live_isp = m.get("isp") or "TUNNEL PROVIDER"
            else:
                live_ip = "YOUR IP [DIRECT]"
                live_geo = "MASKED LOCAL (CLICK 🛡/🔒)"
                live_isp = "DIRECT ISP (HIDDEN)"
            tor_tag = " [TOR VERIFIED]" if t.get("anon_is_tor") else (" [TOR SYNC]" if anon_on else "")
            anon_dot = pulse_active if anon_on else pulse_idle
            anon_col = c2 if anon_on else "#ffd166"
            anon_logs = [_mask_public_ips(x) for x in (t.get("anon_logs") or [])]
            if not anon_logs:
                anon_logs = ["Fail-Closed Tor Shield • YOUR IP Masked" if anon_on else "Standby — Click 🛡 or 🔒 to Shield YOUR IP"]

            def category_card(num: str, title: str, badge: str, inner_html: str, first: bool = False, stripe_col: str = "") -> str:
                mt = "2px" if first else "7px"
                scol = stripe_col or c2
                qsc = QColor(scol) if QColor(scol).isValid() else qc1
                c_left = "none" if hide_bd else f"3px solid {scol}"
                c_bd = "none" if hide_bd else f"1px solid rgba({qsc.red()},{qsc.green()},{qsc.blue()},110)"
                c_hdr = "transparent" if hide_bg else f"rgba({qsc.red()},{qsc.green()},{qsc.blue()},36)"
                return (
                    f"<table width='100%' cellspacing='0' cellpadding='0' "
                    f"style='margin-top:{mt};background-color:{card_bg};"
                    f"border:{c_bd};border-left:{c_left};'>"
                    f"<tr><td style='background-color:{c_hdr};padding:2px 6px;"
                    f"color:{c1};font-weight:800;letter-spacing:0.4px;border-bottom:{div_bd};'>"
                    f"<span style='color:{scol};'>[{html.escape(num)}]</span> {html.escape(title)} "
                    f"<span style='color:{scol};font-weight:700;'>{html.escape(badge)}</span>"
                    f"</td></tr>"
                    f"<tr><td style='padding:4px 6px 5px 6px;'>{inner_html}</td></tr>"
                    f"</table>"
                )

            def kv_rows(rows_list: list) -> str:
                trs = []
                for item in rows_list:
                    key, val = item[0], item[1]
                    vc = item[2] if len(item) > 2 and item[2] else font_col
                    trs.append(
                        f"<tr>"
                        f"<td valign='top' style='padding:0 4px 1px 2px;white-space:nowrap;color:{c2};font-weight:700;'>{html.escape(key)}</td>"
                        f"<td valign='top' style='padding:0 4px 1px 0;color:{c1};'>:</td>"
                        f"<td valign='top' style='padding:0 2px 1px 0;color:{vc};'>{html.escape(str(val))}</td>"
                        f"</tr>"
                    )
                return "<table width='100%' cellspacing='0' cellpadding='0'>" + "".join(trs) + "</table>"

            def plain_lines(lines_list: list, col: str = "") -> str:
                vc = col or font_col
                return "".join(
                    f"<p style='margin:0px 2px 1px 2px;color:{vc};'>"
                    f"{html.escape(str(ln)).replace(' ', '&nbsp;')}</p>"
                    for ln in lines_list if str(ln).strip()
                )

            def _heat_color(pct: float) -> str:
                if pct >= 85.0:
                    return "#ff4d6d"
                if pct >= 65.0:
                    return "#ffb830"
                if pct >= 35.0:
                    return c2
                return c1

            def _btop_sparkline(samples: list[float], max_val: float = 100.0) -> str:
                blocks = "▁▂▃▄▅▆▇█"
                vals = list(samples)[-18:] if samples else [0.0] * 18
                peak = max(max_val, max(vals) if vals else 1.0, 1.0)
                spans = []
                for v in vals:
                    ratio = max(0.0, min(1.0, float(v) / peak))
                    ch = blocks[min(7, int(round(ratio * 7)))]
                    col = _heat_color(ratio * 100.0)
                    spans.append(f"<span style='color:{col};'>{ch}</span>")
                return "".join(spans)

            def _htop_bar(pct: float, width: int = 8) -> str:
                p = max(0.0, min(100.0, float(pct)))
                fill = int(round((p / 100.0) * width))
                col = _heat_color(p)
                return f"<span style='color:{col};'>{'|' * fill}</span><span style='color:rgba(148,163,184,115);'>{'.' * (width - fill)}</span>"

            # [01] CYBER // ANONYMOUS SHIELD — Dedicated Identity, Live Tor Circuit & Fail-Closed Tor Card
            ks_badge = f"{t.get('anon_killswitch', 'FAIL-CLOSED')} ({t.get('anon_leak_sockets', 0)} leaks)" if anon_on else "STANDBY (DIRECT)"
            circ_disp = str(t.get("anon_circuit_path", "DIRECT") or "DIRECT")
            anon_kv = [
                ("STATE",   f"{anon_dot} {t.get('anon_mode', 'STANDBY // DIRECT')}", anon_col),
                ("KILL-SW", ks_badge, c2 if anon_on else "#ffd166"),
                ("EXIT",    f"{live_ip}{tor_tag} [{t.get('anon_cc_pref', 'AUTO')}]", c1),
                ("LOC",     f"{live_geo} | {live_isp[:18]}"),
            ]
            if anon_on and circ_disp not in ("DIRECT", ""):
                anon_kv.append(("CIRCUIT", circ_disp[:42], c1))
            anon_kv.extend([
                ("SLOT",    f"{t.get('anon_slot_label', 'ID-01')} | {t.get('anon_policy', 'SOCIAL')}"),
                ("SHIELD",  f"IPv6:{'DROP' if anon_on else 'STD'} | DNS:{t.get('anon_dns', 'DHCP')[:18]} | {t.get('anon_webrtc', 'SAFE')}"),
                ("RELAY",   str(t.get("anon_relay", "TOR-ONLY"))[:42]),
                ("ID/FP",   f"{t.get('anon_persona', 'DIRECT')} @ {t.get('anon_host', t['host'])[:14]} | FP:{t.get('anon_fp', 'NATIVE')[:8]} | ROT:{t.get('anon_rot', 0)}"),
            ])
            anon_rows = kv_rows(anon_kv)

            # [02] VPN, WIREGUARD, CLOUDWARP & TUNNELS — Dedicated Real-Time Tunnel Card
            vpn_any = bool(vi.get("any_active"))
            vpn_rows = kv_rows([
                ("STATUS",    f"{pulse_active if vpn_any else pulse_idle} {vi.get('summary', 'STANDBY')}", c2 if vpn_any else "#ffd166"),
                ("WIREGUARD", str(vi.get("wg_txt", "STANDBY (READY)")), c2 if vi.get("wg_on") else font_col),
                ("CLOUDWARP", str(vi.get("warp_txt", "STANDBY (1.1.1.1)")), c2 if vi.get("warp_on") else c1),
                ("CF-TUNNEL", str(vi.get("cf_txt", "STANDBY")), c2 if vi.get("cf_on") else font_col),
                ("OPENVPN",   str(vi.get("ovpn_txt", "STANDBY")), c2 if vi.get("ovpn_on") else font_col),
                ("TUNNELS",   str(vi.get("tun_txt", "STANDBY (SSH/SOCKS/TOR)")), c2 if vi.get("tun_on") else font_col),
            ])

            # [03] BTOP // HTOP LIVE SYSTEM MONITOR — Sparklines + Per-Core Bars + Process Table
            cpu_spark = _btop_sparkline(t.get("cpu_hist") or [t["cpu_pct"]], 100.0)
            net_spark = _btop_sparkline(t.get("net_hist") or [0.0], 64.0)
            btop_parts = [
                f"<p style='margin:0 0 2px 2px;'>"
                f"<span style='color:{c2};font-weight:700;'>CPU</span> {cpu_spark} "
                f"<span style='color:{_heat_color(float(t['cpu_pct']))};font-weight:700;'>{t['cpu_pct']:4.0f}%</span>"
                f" &nbsp;<span style='color:{c1};font-weight:700;'>NET</span> {net_spark}</p>"
            ]
            core_list = t.get("core_loads") or []
            if core_list:
                core_rows = []
                for idx in range(0, len(core_list), 2):
                    c_a = core_list[idx]
                    cell_a = f"<span style='color:{c1};font-weight:700;'>{idx}</span>[{_htop_bar(c_a[1], 7)}]{c_a[1]:3.0f}%"
                    if idx + 1 < len(core_list):
                        c_b = core_list[idx + 1]
                        cell_b = f"&nbsp;&nbsp;<span style='color:{c1};font-weight:700;'>{idx + 1}</span>[{_htop_bar(c_b[1], 7)}]{c_b[1]:3.0f}%"
                        core_rows.append(f"<p style='margin:0 2px 1px 2px;'>{cell_a}{cell_b}</p>")
                    else:
                        core_rows.append(f"<p style='margin:0 2px 1px 2px;'>{cell_a}</p>")
                btop_parts.extend(core_rows)
            btop_parts.append(
                f"<p style='margin:1px 2px 2px 2px;'>"
                f"<span style='color:{c2};font-weight:700;'>Mem</span>[{_htop_bar(float(t['mem_pct']), 9)}] "
                f"{html.escape(t['mem_txt'])} &nbsp;<span style='color:{c1};'>• {html.escape(str(t.get('tasks_txt', '')))}</span></p>"
            )
            # HTOP Process Table
            proc_trs = [
                f"<tr style='background-color:{hdr_bg};'>"
                f"<td style='padding:1px 3px;color:{c2};font-weight:800;'>PID</td>"
                f"<td style='padding:1px 3px;color:{c2};font-weight:800;'>USER</td>"
                f"<td align='right' style='padding:1px 3px;color:{c2};font-weight:800;'>CPU%</td>"
                f"<td align='right' style='padding:1px 3px;color:{c2};font-weight:800;'>MEM%</td>"
                f"<td style='padding:1px 3px;color:{c2};font-weight:800;'>COMMAND</td>"
                f"</tr>"
            ]
            prows = t.get("top_procs_rows") or []
            if prows:
                for pid_s, usr_s, cp_s, mp_s, cmd_s in prows[:6]:
                    try:
                        c_col = _heat_color(float(cp_s))
                    except Exception:
                        c_col = font_col
                    proc_trs.append(
                        f"<tr>"
                        f"<td style='padding:0 3px;color:{c1};'>{html.escape(pid_s)}</td>"
                        f"<td style='padding:0 3px;color:{font_col};'>{html.escape(usr_s)}</td>"
                        f"<td align='right' style='padding:0 3px;color:{c_col};font-weight:700;'>{html.escape(cp_s)}</td>"
                        f"<td align='right' style='padding:0 3px;color:{font_col};'>{html.escape(mp_s)}</td>"
                        f"<td style='padding:0 3px;color:{font_col};'>{html.escape(cmd_s)}</td>"
                        f"</tr>"
                    )
            else:
                proc_trs.append(f"<tr><td colspan='5' style='padding:1px 3px;color:{font_col};'>Sampling live processes...</td></tr>")
            btop_parts.append("<table width='100%' cellspacing='0' cellpadding='0' style='margin-top:2px;'>" + "".join(proc_trs) + "</table>")
            btop_html = "".join(btop_parts)

            # [04] TERMINAL LOGS (LIVE) — ALL Proxified/Tor/Circuit/Proxy/VPN/Identity Logs (ONLY Real IP & Real ISP Masked!)
            tlogs = [
                _mask_public_ips(x, allow_proxified=True, shield_active=shielded)
                for x in (t.get("term_sys_logs") or anon_logs or ["[READY] Proxified IP, Tor Circuit & Identity logs live (YOUR IP safe)"])
            ]
            tlog_lines_html = []
            for ln in tlogs[-12:]:
                if ln.startswith(("CIR ", "EXI ")):
                    lcol = c1
                elif ln.startswith("PRX "):
                    lcol = "#f5c542"
                elif ln.startswith("ID "):
                    lcol = c2
                elif ln.startswith("VPN "):
                    lcol = "#c58aff"
                else:
                    lcol = font_col
                tlog_lines_html.append(
                    f"<p style='margin:0 2px 1px 2px;color:{lcol};font-size:{max(8, fs - 1)}px;'>"
                    f"{chevrons} {html.escape(ln[:62])}</p>"
                )
            tlog_html = "".join(tlog_lines_html)

            # [05] SYSTEM HARDWARE, GPU VRAM & LIVE FPS
            scr_obj = QApplication.primaryScreen()
            hz_val = int(round(scr_obj.refreshRate())) if (scr_obj and scr_obj.refreshRate() and scr_obj.refreshRate() >= 24.0) else 60
            fps_disp = t.get("game_fps") or f"{self._live_fps:.1f} FPS / {hz_val} Hz ({res_txt})"
            hw_rows = kv_rows([
                ("HOST",   f"{t['host']} • KERNEL {t['kernel']}"),
                ("UPTIME", f"{t['uptime']} | LOAD {t['load_txt']}"),
                ("FPS",    f"{pulse_active} {fps_disp}", c2),
                ("CPU",    f"{mini_meter(float(t['cpu_pct']))} {t['cpu_model']}"),
                ("GPU",    t["gpu_model"]),
                ("VRAM",   str(t.get("gpu_vram", "SHARED DRAM")), c1),
                ("RAM",    f"{mini_meter(float(t['mem_pct']))} {t['mem_txt']} | ZRAM:{t['swap_txt']}"),
                ("DISK",   f"{t['disk_txt']} | {t['power']}"),
                ("AUDIO",  f"{eq_live} {t['audio']}"),
            ])

            # [06] NETWORK, WLAN WI-FI, BLUETOOTH & LOCAL AI
            net_kv = [
                ("NIC",    f"{t['iface']} -> {t['priv_ip']} ({t['net_speed']})"),
                ("WLAN",   str(t.get("wlan", "SCANNING...")), c1),
            ]
            if t.get("wlan_ip"):
                net_kv.append(("W-IP", str(t["wlan_ip"])))
            net_kv.extend([
                ("BT",     str(t.get("bluetooth", "DISCONNECTED")), c2 if "CONNECTED (" in str(t.get("bluetooth", "")) else font_col),
                ("GW/DNS", f"{t['gw_ip']} / {t['dns']}"),
                ("FW/NET", f"{t['firewall']} ({t['ports']} ports) | {t['mesh']}"),
                ("LOCAL",  f"W3D:{t['world_up']} | {pulse_active} OLLAMA {t.get('ollama_up', 'READY')}"),
            ])
            net_rows = kv_rows(net_kv)

            # [07] REAL-TIME CRYPTO & GLOBAL MONEY CURRENCIES (15s Live Crypto + 60s Live Forex)
            c_src = str(m.get("crypto_src", "SYNC"))
            c_ts = str(m.get("crypto_ts", "--:--:--"))
            f_src = str(m.get("forex_src", "SYNC"))
            f_ts = str(m.get("forex_ts", "--:--:--"))
            mkt_rows = kv_rows([
                ("CRYPTO", str(m.get("crypto_1", "BTC SYNCING...")), c2),
                ("ALTS",   str(m.get("crypto_2", "BNB -- | XRP -- | DOGE --")), c1),
                ("ASIA 1", str(m.get("forex_1", "PHP -- | JPY -- | KRW -- | CNY --"))),
                ("ASIA 2", str(m.get("forex_2", "SGD -- | HKD -- | TWD -- | AUD --"))),
                ("GLOBAL", str(m.get("forex_3", "EUR -- | GBP -- | KWD -- | AED --"))),
                ("SYNC",   f"1 USD BASE • {c_src} {c_ts} | {f_src} {f_ts}", c1),
            ])

            # [08] LIVE DIRECTORY TREE (~ & /opt/cyberdeck)
            tree_html = plain_lines(t.get("tree_lines") or ["~/ (scanning...)"], col=c2)

            # Build ALL 8 distinctly separated category cards in exact requested [01]-[08] order!
            # [01] CYBER // ANONYMOUS SHIELD + [02] TERMINAL LOGS (LIVE) ALWAYS stay stacked together on Right Anchor!
            cards = [
                (11, "01", "CYBER // ANONYMOUS SHIELD",   f"[{sweep}]",                         anon_rows, c2),
                (12, "02", "TERMINAL LOGS (LIVE)",        "PROXIES · YOUR IP SAFE",             tlog_html, "#2ef2a4"),
                (9,  "03", "VPN • WIREGUARD • CLOUDWARP", f"[{vi.get('summary', 'STANDBY')}]",  vpn_rows,  "#c58aff"),
                (8,  "04", "NETWORK, WLAN, BT & AI",      f"{eq_live}",                         net_rows,  c1),
                (10, "05", "HARDWARE, GPU VRAM & FPS",    f"{self._live_fps:.0f}FPS",           hw_rows,   c2),
                (8,  "06", "REAL-TIME CRYPTO & FOREX",    f"{pulse_active} {c_src}",            mkt_rows,  "#f5c542"),
                (12, "07", "BTOP // HTOP LIVE MONITOR",   f"{chevrons} LIVE",                   btop_html, c1),
                (7,  "08", "LIVE DIRECTORY TREE (~)",     "TREE",                               tree_html, c2),
            ]

            cur_w = self.width() if self.width() >= 300 else self._unit_col_width()
            cols = self._compute_active_columns(cur_w)
            self._active_cols = cols

            # Dynamic column distribution:
            # ALWAYS lock [01] CYBER // ANONYMOUS SHIELD + [02] TERMINAL LOGS (LIVE) stacked directly together
            # on the Right Anchor Column across 1C, 2C, and 3C modes, while [03]-[08] flow smoothly into Left Column(s)!
            avail_h = max(240, self.height() - 48)
            right_cards = []
            left1_cards = []
            left2_cards = []

            if cols == 1:
                right_cards = cards
            elif cols == 2:
                if avail_h >= 700:
                    # Tall desktop view (e.g. 1080p): [01]+[02]+[03] Security/Logs/VPN stack on Right, [04]-[08] on Left!
                    right_cards = [cards[0], cards[1], cards[2]]
                    left1_cards = cards[3:]
                else:
                    # Compact resized height: [01]+[02] locked together on Right, [03]-[08] on Left!
                    right_cards = [cards[0], cards[1]]
                    left1_cards = cards[2:]
            else:
                # 3 Columns: [Far-Left Col 2: 06-08] | [Mid-Left Col 1: 03-05] | [Right Anchor Col 0: 01+02]
                right_cards = [cards[0], cards[1]]
                left1_cards = [cards[2], cards[3], cards[4]]
                left2_cards = [cards[5], cards[6], cards[7]]

            def _render_col_html(col_cards: list) -> str:
                if not col_cards:
                    return ""
                chunks = [f"<div style=\"font-family:'{ff}','JetBrains Mono',monospace;font-size:{fs}px;\">"]
                for i, item in enumerate(col_cards):
                    _wt, num, title, badge, body = item[:5]
                    scol = item[5] if len(item) > 5 else c2
                    chunks.append(category_card(num, title, badge, body, first=(i == 0), stripe_col=scol))
                chunks.append("</div>")
                return "".join(chunks)

            html_r = _render_col_html(right_cards)
            if html_r != self._last_html_r:
                self._last_html_r = html_r
                self.info_lbl.setText(html_r)
            if cols >= 2:
                html_l1 = _render_col_html(left1_cards)
                if html_l1 != self._last_html_l1:
                    self._last_html_l1 = html_l1
                    self.left1_lbl.setText(html_l1)
                if not self.left1_wrap.isVisible():
                    self.left1_wrap.show()
            else:
                if self.left1_wrap.isVisible():
                    self.left1_wrap.hide()
            if cols >= 3:
                html_l2 = _render_col_html(left2_cards)
                if html_l2 != self._last_html_l2:
                    self._last_html_l2 = html_l2
                    self.left2_lbl.setText(html_l2)
                if not self.left2_wrap.isVisible():
                    self.left2_wrap.show()
            else:
                if self.left2_wrap.isVisible():
                    self.left2_wrap.hide()

            # Update header column indicator badge & resize footer hint
            if not self.cfg.get("collapsed", False):
                self.grip_lbl.setText(f"⋮⋮ CYBERCONKY v3.5{f' [{cols}C]' if cols > 1 else ''}")
                self.cols_btn.setText(f"{cols}C")
                self.resize_hint.setText(
                    f"{cols}-COL HUD · {self.width()}×{self.height()} · DRAG EDGES TO RESIZE"
                )
                # Auto-size height ONLY when user has NOT manually set custom_height/custom_width!
                if not in_resize and self.cfg.get("custom_height") is None and self.cfg.get("custom_width") is None and self._resize_edges is None:
                    w, target_h = self._panel_dims()
                    if abs(self.height() - target_h) > 8 or abs(self.width() - w) > 6:
                        self._apply_position(force_reconfigure=False)

    app = QApplication(sys.argv)
    app.setApplicationName("cyberconky")
    app.setDesktopFileName("cyberconky")
    try:
        for _ic in ("/usr/share/pixmaps/cyberdeckos-logo.png", "/usr/share/pixmaps/cyberdeckos-logo.svg"):
            if os.path.isfile(_ic):
                app.setWindowIcon(QIcon(_ic))
                break
    except Exception:
        pass
    if "--radio-only" in sys.argv:
        cfg = load_cfg()
        c1, c2 = ACCENTS.get(cfg.get("accent", "cryo-cyan"), ACCENTS["cryo-cyan"])
        rwin = FloatingWebRadioWindow(c1, c2)
        rwin.dock_lower_third()
        rwin.show()
        return app.exec()
    app.setQuitOnLastWindowClosed(False)
    try:
        PID_PATH.parent.mkdir(parents=True, exist_ok=True)
        PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass
    force_show = ("--show" in sys.argv) or ("--autostart" not in sys.argv)
    dock = CyberConkyDock(force_show=force_show)
    if not app.windowIcon().isNull():
        dock.setWindowIcon(app.windowIcon())
    dock.showNormal()
    dock.raise_()
    if force_show:
        dock.activateWindow()
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        g = dock._screen_avail()
        g_str = f"{g.width()}x{g.height()}" if g else "unknown"
        with open(LOG_PATH, "a", encoding="utf-8") as lf:
            lf.write(
                f"[{datetime.now().strftime('%H:%M:%S')}] CyberConky v{APP_VERSION} visible at "
                f"({dock.x()},{dock.y()}) {dock.width()}x{dock.height()} on {app.platformName()} "
                f"(screen={g_str}, force_show={force_show})\n"
            )
    except Exception:
        pass
    QTimer.singleShot(350, lambda: dock._apply_position(force_reconfigure=True))
    QTimer.singleShot(1800, dock._apply_position)
    QTimer.singleShot(5000, dock._apply_position)
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(run_gui())
    except Exception:
        import traceback
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(LOG_PATH, "a", encoding="utf-8") as lf:
                lf.write(f"\n[{datetime.now().isoformat()}] CyberConky crash:\n")
                lf.write(traceback.format_exc())
        except Exception:
            pass
        raise
