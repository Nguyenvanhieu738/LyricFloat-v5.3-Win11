# -*- coding: utf-8 -*-
"""
LyricFloat v5 - Lời nhạc góc nhỏ sạch viền + Nhân vật Pixel + Chữ 3D giả + Hoạt ảnh + Kho Packs
- Chạy bằng Python chuẩn (không cần pip install, không cần Spotify API key).
- Đồng bộ trực tiếp Spotify Web (Chrome/Edge) & Spotify Desktop qua Windows GSMTC.
- Hỗ trợ Enhanced LRC (<mm:ss.xx>từng từ) và nội suy thông minh cho file .lrc thường.
- Kho nhân vật & hoạt ảnh trực quan đọc trực tiếp thư mục packs/<id>/manifest.json.
"""

import atexit
import base64
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
from datetime import datetime, timezone
import difflib
import hashlib
import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import tkinter as tk
from tkinter import filedialog, font as tkfont, ttk

APP_NAME = "LyricFloat"
APP_VERSION = "5.3"
CONFIG_SCHEMA = 5
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
CACHE_DIR = os.path.join(BASE_DIR, "cache")
PACKS_DIR = os.path.join(BASE_DIR, "packs")
LOCAL_LYRICS_DIR = os.path.join(BASE_DIR, "local_lyrics")
WATCHER_SCRIPT = os.path.join(BASE_DIR, "media_watcher.ps1")
TRAY_SCRIPT = os.path.join(BASE_DIR, "tray_helper.ps1")
USER_AGENT = f"{APP_NAME}/{APP_VERSION} (Personal Windows 11 Pixel Lyric Overlay)"
LRCLIB_BASE = "https://lrclib.net/api"
NETEASE_SEARCH_URL = "https://music.163.com/api/search/get/web"
NETEASE_LYRIC_URL = "https://music.163.com/api/song/lyric"
KEY_COLOR = "#010101"

DEFAULT_CONFIG = {
    "schema": CONFIG_SCHEMA,
    "x": None,
    "y": None,
    "width": 360,
    "height": 148,
    "auto_height": True,
    "player_filter": "auto",       # "auto" (mọi app) | appId cụ thể
    "lyric_source": "auto",        # "auto" | "netease" | "lrclib"
    "alpha": 0.90,
    "mode": "karaoke",              # "karaoke" (không nền, sạch viền) | "card" (nền mờ)
    "theme": "dark",                # "dark" | "light"
    "color_source": "classic",      # "classic" (Đỏ/Xanh lá mặc định) | "pack" (theo bảng màu nhân vật)
    "active_style": "pill",         # "pill" (nền khối màu) | "text" (chỉ đổi màu chữ)
    "text_3d": "extrude_hard",      # "extrude_hard" | "extrude_soft" | "flat"
    "line_anim": "bounce",          # "bounce" | "slide_up" | "typewriter" | "pop" | "none"
    "word_anim": "karaoke_fill",    # "karaoke_fill" | "word_jump" | "off"
    "mascot_enabled": True,
    "mascot_pack": "mint_slime",
    "random_mascot_on_track": True, # Tự đổi ngẫu nhiên nhân vật mỗi khi sang bài mới
    "mascot_scale": 0,              # 0 => dùng scale mặc định trong manifest.json; 1|2|3 => ghi đè
    "mascot_anchor": "",            # "" => dùng anchor trong manifest.json; "pill_top"|"pill_left"|"corner_right"
    "font_size": 12,
    "font_family": "Segoe UI",
    "lines_count": 3,               # 1 | 3 | 5
    "track_offsets": {},
}

STYLE_3D_LABELS = [
    ("extrude_hard", "3D Khối Đậm", "Xếp 4 lớp khối nổi rõ nét, dễ tạo chiều sâu"),
    ("extrude_soft", "3D Bóng Nổi", "Đổ khối gọn 2 lớp kèm viền sáng mảnh"),
    ("flat",         "2D Phẳng",    "Gọn nhẹ, viền mảnh tối ưu đọc tài liệu"),
]

LINE_ANIM_LABELS = [
    ("bounce",     "Nảy nhịp",  "Bật nhẹ có đàn hồi khi sang câu mới"),
    ("slide_up",   "Trượt lên", "Trượt mượt từ dưới lên vị trí câu hát"),
    ("typewriter", "Gõ chữ",    "Hiện dần từng ký tự ở đầu câu"),
    ("pop",        "Phóng nhẹ", "Bật cỡ chữ nhanh tạo điểm nhấn"),
    ("none",       "Tức thì",   "Không chuyển động khi đổi câu"),
]

WORD_ANIM_LABELS = [
    ("karaoke_fill", "Tô màu từng từ", "Quét màu sáng theo từng từ (hỗ trợ <mm:ss.xx> & nội suy)"),
    ("word_jump",    "Từng từ nhảy",   "Từ đang hát nhún nhẹ lên trên mặt chữ"),
    ("off",          "Theo cả câu",    "Đổi màu toàn bộ câu hát cùng lúc"),
]

ANCHOR_LABELS = [
    ("pill_top",     "Trên mép câu hát"),
    ("pill_left",    "Bên trái câu hát"),
    ("corner_right", "Góc phải khung"),
]

# Win32 constants
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
HWND_TOPMOST = -1

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_SPECS = {
    1: ("toggle_lock",   MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x4C, "Ctrl+Alt+L"),
    2: ("toggle_hide",   MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x48, "Ctrl+Alt+H"),
    3: ("alpha_up",      MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x26, "Ctrl+Alt+Up"),
    4: ("alpha_down",    MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x28, "Ctrl+Alt+Down"),
    5: ("toggle_mode",   MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x42, "Ctrl+Alt+B"),
    6: ("offset_minus",  MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0xDB, "Ctrl+Alt+["),
    7: ("offset_plus",   MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0xDD, "Ctrl+Alt+]"),
    8: ("open_gallery",  MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x47, "Ctrl+Alt+G"),
    9: ("toggle_resize", MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x52, "Ctrl+Alt+R"),
   10: ("random_pack",   MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x4E, "Ctrl+Alt+N"),
   11: ("quit_app",      MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x51, "Ctrl+Alt+Q"),
}

IS_WINDOWS = sys.platform == "win32"


# ---------------------------------------------------------------------------
# Win32 helpers
# ---------------------------------------------------------------------------

def enable_dpi_awareness():
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


if IS_WINDOWS:
    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _get_wlong = getattr(_user32, "GetWindowLongPtrW", _user32.GetWindowLongW)
    _set_wlong = getattr(_user32, "SetWindowLongPtrW", _user32.SetWindowLongW)
    _get_wlong.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_wlong.restype = ctypes.c_ssize_t
    _set_wlong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _set_wlong.restype = ctypes.c_ssize_t
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
    _user32.RegisterHotKey.restype = wintypes.BOOL
    _user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.UnregisterHotKey.restype = wintypes.BOOL
    _user32.PostThreadMessageW.argtypes = [wintypes.DWORD, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostThreadMessageW.restype = wintypes.BOOL


def get_top_hwnd(widget):
    hwnd = widget.winfo_id()
    if not IS_WINDOWS:
        return hwnd
    parent = _user32.GetParent(hwnd)
    return parent if parent != 0 else hwnd


def apply_overlay_exstyle(widget, click_through=False, toolwindow=True, noactivate=False):
    if not IS_WINDOWS:
        return
    hwnd = get_top_hwnd(widget)
    ex = _get_wlong(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_LAYERED
    if toolwindow:
        ex |= WS_EX_TOOLWINDOW
    if click_through:
        ex |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    else:
        ex &= ~WS_EX_TRANSPARENT
        if noactivate:
            ex |= WS_EX_NOACTIVATE
        else:
            ex &= ~WS_EX_NOACTIVATE
    _set_wlong(hwnd, GWL_EXSTYLE, ex)
    _user32.SetWindowPos(
        hwnd, HWND_TOPMOST, 0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
    )


# ---------------------------------------------------------------------------
# Color helpers, Palette & Pure Geometry
# ---------------------------------------------------------------------------

def _darken_hex(hex_col, factor=0.45):
    try:
        h = hex_col.lstrip("#")
        r = max(2, int(int(h[0:2], 16) * factor))
        g = max(2, int(int(h[2:4], 16) * factor))
        b = max(2, int(int(h[4:6], 16) * factor))
        if (r, g, b) == (1, 1, 1):
            r, g, b = 2, 2, 2
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return "#111827"


def _blend_hex(c1, c2, t):
    try:
        a, b = c1.lstrip("#"), c2.lstrip("#")
        r = int(int(a[0:2], 16) * (1 - t) + int(b[0:2], 16) * t)
        g = int(int(a[2:4], 16) * (1 - t) + int(b[2:4], 16) * t)
        bl = int(int(a[4:6], 16) * (1 - t) + int(b[4:6], 16) * t)
        if (r, g, bl) == (1, 1, 1):
            r, g, bl = 2, 2, 2
        return f"#{r:02x}{g:02x}{bl:02x}"
    except Exception:
        return c1


def get_palette(theme="dark", active_style="pill", color_source="classic", pack_palette=None):
    is_dark = (theme == "dark")
    if color_source == "pack" and isinstance(pack_palette, dict) and pack_palette.get("active_bg"):
        inactive = pack_palette.get("inactive", "#FF5252")
        active_bg_val = pack_palette.get("active_bg", "#16A34A")
        active_fg_val = pack_palette.get("active_text", "#FFFFFF")
        shadow = pack_palette.get("shadow", "#05070B")
        card_bg = pack_palette.get("card_bg", "#0F172A")
        accent = pack_palette.get("accent", active_bg_val)
        return {
            "inactive": inactive,
            "active_text": active_fg_val if active_style == "pill" else active_bg_val,
            "active_unsung": _blend_hex(active_fg_val if active_style == "pill" else inactive, active_bg_val if active_style == "pill" else shadow, 0.45),
            "active_bg": active_bg_val if active_style == "pill" else None,
            "active_bg_side": _darken_hex(active_bg_val, 0.52),
            "text_extrude": _darken_hex(active_fg_val if active_style == "pill" else active_bg_val, 0.35),
            "shadow": shadow,
            "card_bg": card_bg,
            "accent": accent,
        }

    if is_dark:
        inactive = "#FF5252"
        green_text = "#4ADE80"
        green_bg = "#16A34A"
        pill_text = "#FFFFFF"
        shadow = "#05070B"
        card_bg = "#0F172A"
        unsung_pill = "#BBF7D0"
        unsung_text = "#F87171"
    else:
        inactive = "#DC2626"
        green_text = "#15803D"
        green_bg = "#16A34A"
        pill_text = "#FFFFFF"
        shadow = "#FFFFFF"
        card_bg = "#F8FAFC"
        unsung_pill = "#DCFCE7"
        unsung_text = "#DC2626"

    return {
        "inactive": inactive,
        "active_text": pill_text if active_style == "pill" else green_text,
        "active_unsung": unsung_pill if active_style == "pill" else unsung_text,
        "active_bg": green_bg if active_style == "pill" else None,
        "active_bg_side": "#0F5132",
        "text_extrude": "#14532D" if active_style == "pill" else "#052E16",
        "shadow": shadow,
        "card_bg": card_bg,
        "accent": "#4ADE80",
    }


def compute_corner_geometry(screen_w, screen_h, width=350, height=144, margin_x=16, margin_bottom=54):
    w = max(230, min(int(width), screen_w - 20))
    h = max(84, min(int(height), screen_h - 40))
    x = max(8, screen_w - w - margin_x)
    y = max(20, screen_h - h - margin_bottom)
    return x, y, w, h


# ---------------------------------------------------------------------------
# Easing functions for Line Transition Animations
# ---------------------------------------------------------------------------

def ease_out_cubic(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t, overshoot=1.9):
    t = max(0.0, min(1.0, t))
    return 1.0 + (overshoot + 1.0) * ((t - 1.0) ** 3) + overshoot * ((t - 1.0) ** 2)


def compute_line_anim_state(line_anim, elapsed):
    """Return (y_offset_px, char_ratio, size_bump, is_animating)."""
    if line_anim == "bounce":
        dur = 0.30
        if elapsed >= dur:
            return 0, 1.0, 0, False
        p = elapsed / dur
        val = ease_out_back(p, 2.2)
        return int(round((1.0 - val) * 14.0)), 1.0, 0, True
    if line_anim == "slide_up":
        dur = 0.26
        if elapsed >= dur:
            return 0, 1.0, 0, False
        p = ease_out_cubic(elapsed / dur)
        return int(round((1.0 - p) * 18.0)), 1.0, 0, True
    if line_anim == "typewriter":
        dur = 0.55
        if elapsed >= dur:
            return 0, 1.0, 0, False
        p = max(0.05, elapsed / dur)
        return 0, p, 0, True
    if line_anim == "pop":
        dur = 0.22
        if elapsed >= dur:
            return 0, 1.0, 0, False
        p = elapsed / dur
        bump = int(round(math.sin(p * math.pi) * 3.0))
        return 0, 1.0, bump, True
    return 0, 1.0, 0, False


# ---------------------------------------------------------------------------
# Enhanced LRC Parsing (<mm:ss.xx>word) & Smart Word Timing
# ---------------------------------------------------------------------------

@dataclass
class WordTiming:
    text: str
    time_sec: float


@dataclass
class LyricLine:
    time_sec: float
    text: str
    words: list = field(default_factory=list)  # list[WordTiming] when enhanced LRC


_TIME_TAG_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_WORD_TAG_RE = re.compile(r"<(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?>")
_META_TAG_RE = re.compile(r"^\[([a-zA-Z]+):(.*)\]$")
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")


def _ts_to_sec(mins_s, secs_s, frac_s):
    mins, secs = int(mins_s), int(secs_s)
    if frac_s is None:
        ms = 0.0
    elif len(frac_s) == 1:
        ms = int(frac_s) * 0.1
    elif len(frac_s) == 2:
        ms = int(frac_s) * 0.01
    else:
        ms = int(frac_s[:3]) * 0.001
    return mins * 60.0 + secs + ms


def parse_lrc(lrc_text):
    """Parse standard LRC and Enhanced LRC (<mm:ss.xx>word) with multi-timestamps & [offset:ms]."""
    if not lrc_text:
        return []
    offset_sec = 0.0
    raw_entries = []
    for raw_line in lrc_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        tags = list(_TIME_TAG_RE.finditer(line))
        if not tags:
            m = _META_TAG_RE.match(line)
            if m and m.group(1).lower() == "offset":
                try:
                    offset_sec = int(m.group(2).strip()) / 1000.0
                except ValueError:
                    pass
            continue
        body = _TIME_TAG_RE.sub("", line).strip()
        word_tags = list(_WORD_TAG_RE.finditer(body))
        parsed_words = []
        if word_tags:
            for idx, wt in enumerate(word_tags):
                w_ts = _ts_to_sec(wt.group(1), wt.group(2), wt.group(3))
                start = wt.end()
                end = word_tags[idx + 1].start() if idx + 1 < len(word_tags) else len(body)
                seg = body[start:end].strip()
                if seg:
                    parsed_words.append(WordTiming(text=seg, time_sec=w_ts))
            clean_txt = _WORD_TAG_RE.sub("", body)
            clean_txt = re.sub(r"\s+", " ", clean_txt).strip()
        else:
            clean_txt = body

        for t in tags:
            ts = _ts_to_sec(t.group(1), t.group(2), t.group(3))
            raw_entries.append((ts, clean_txt, parsed_words))

    parsed = []
    for ts, text, words in raw_entries:
        adj = max(0.0, ts - offset_sec)
        adj_words = [WordTiming(text=w.text, time_sec=max(0.0, w.time_sec - offset_sec)) for w in words]
        parsed.append(LyricLine(time_sec=adj, text=(text if text else "♪"), words=adj_words))
    parsed.sort(key=lambda item: item.time_sec)
    return parsed


def tokenize_line_text(text):
    """Split line into readable tokens for Vietnamese/English words or CJK characters."""
    s = (text or "").strip()
    if not s:
        return []
    if " " in s:
        return [tok for tok in s.split() if tok]
    if _CJK_RE.search(s) and len(s) > 2:
        # Group CJK into 2-char micro tokens so animation reads smoothly without jitter
        return [s[i:i+2] for i in range(0, len(s), 2)]
    return [s]


def compute_word_states(lines, active_idx, current_time):
    """
    Returns (tokens, active_word_idx, join_sep).
    Uses exact Enhanced LRC timestamps if present, otherwise duration-weighted interpolation.
    """
    if active_idx < 0 or active_idx >= len(lines):
        return [], -1, " "
    line = lines[active_idx]
    is_cjk_no_space = (" " not in line.text and bool(_CJK_RE.search(line.text)))
    sep = "" if is_cjk_no_space else " "

    if line.words:
        tokens = [w.text for w in line.words]
        w_idx = 0
        for i, w in enumerate(line.words):
            if current_time >= w.time_sec:
                w_idx = i
            else:
                break
        return tokens, w_idx, sep

    tokens = tokenize_line_text(line.text)
    if not tokens:
        return [], -1, sep
    if len(tokens) == 1:
        return tokens, 0, sep

    start_t = line.time_sec
    if active_idx + 1 < len(lines):
        raw_dur = lines[active_idx + 1].time_sec - start_t
        line_dur = max(0.8, min(raw_dur * 0.88, 6.5))
    else:
        line_dur = max(1.8, min(len(tokens) * 0.45, 5.0))

    elapsed = max(0.0, current_time - start_t)
    # Duration weights: longer words + punctuation pauses get slightly more time
    weights = []
    for tok in tokens:
        w = max(1.0, len(tok) * 0.85)
        if tok.endswith((",", ".", "!", "?", ";", ":")):
            w += 1.2
        weights.append(w)
    total_w = sum(weights)
    ratio = min(0.9999, elapsed / line_dur) if line_dur > 0 else 0.9999
    target = ratio * total_w
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if target < acc:
            return tokens, i, sep
    return tokens, len(tokens) - 1, sep


def find_active_index(lines, current_time):
    if not lines:
        return -1
    lo, hi = 0, len(lines) - 1
    ans = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if lines[mid].time_sec <= current_time:
            ans = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return ans


_PLATFORM_SUFFIX_RE = re.compile(
    r"\s*[-–—|_·•]\s*(?:YouTube(?:\s+Music)?|Spotify|汽水音乐|网易云音乐|QQ音乐|酷狗音乐|酷我音乐|"
    r"Zing\s*MP3|NhacCuaTui|SoundCloud|Apple\s*Music|Bilibili|哔哩哔哩.*|"
    r"VLC\s+media\s+player|PotPlayer|foobar2000|MusicBee|AIMP|Windows\s+Media\s+Player)\s*$",
    flags=re.IGNORECASE,
)
_AUDIO_EXT_RE = re.compile(r"\.(?:mp3|flac|wav|m4a|ogg|aac|wma|opus|mp4|mkv|webm)$", flags=re.IGNORECASE)
_CN_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


def clean_title(title):
    if not title:
        return ""
    s = title.strip()
    for _ in range(2):
        s = _PLATFORM_SUFFIX_RE.sub("", s).strip()
    s = _AUDIO_EXT_RE.sub("", s).strip()
    s = re.sub(
        r"\s*[\(\[【（《]\s*(?:feat\.?|ft\.?|official|lyric|lyrics|music video|mv|audio|remaster(?:ed)?|"
        r"live|ver\.?|version|hd|4k|vietsub|engsub|karaoke|beat|instrumental|prod\.?|"
        r"官方.*|完整版|纯享版|现场版|高清|歌词版|无损|动态歌词).*?[\)\]】）》]",
        "", s, flags=re.IGNORECASE,
    )
    s = re.sub(
        r"\s*(?:\||-)\s*(?:official\s*(?:music\s*)?video|official\s*audio|lyric\s*video|lyrics?|mv|remaster(?:ed)?\s*\d*|live.*|single version|radio edit|acoustic.*)$",
        "", s, flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", s).strip()


def normalize_artist(artist, album=""):
    if not artist:
        return "", (album or "").strip()
    a = artist.strip()
    alb = (album or "").strip()
    for sep in (" • ", " · "):
        if sep in a:
            parts = [p.strip() for p in a.split(sep, 1)]
            a = parts[0]
            if not alb and len(parts) > 1:
                alb = parts[1]
    a = re.sub(r"\s*-\s*Topic$", "", a, flags=re.IGNORECASE)
    a = re.sub(r"\s*(?:Official\s*Channel|Official|VEVO)$", "", a, flags=re.IGNORECASE).strip()
    return a, alb


def parse_track_metadata(raw_title, raw_artist="", raw_album="", app_id="", app_name=""):
    """
    Normalize (title, artist) across Spotify, 汽水音乐, NetEase, QQMusic, YouTube,
    Zing MP3, Bilibili, and local players (VLC/PotPlayer/WMP/foobar2000).
    """
    title = (raw_title or "").strip()
    artist, album = normalize_artist(raw_artist or "", raw_album or "")
    for _ in range(2):
        title = _PLATFORM_SUFFIX_RE.sub("", title).strip()
    title = _AUDIO_EXT_RE.sub("", title).strip()

    if not artist:
        for sep in (" - ", " — ", " – ", " | "):
            if sep in title:
                p1, p2 = [p.strip() for p in title.split(sep, 1)]
                if p1 and p2:
                    low_id = (app_id or "").lower()
                    if any(k in low_id for k in ("soda", "qishui", "cloudmusic", "qqmusic", "kugou", "kwmusic")):
                        title, artist = p1, p2
                    else:
                        artist, title = p1, p2
                    break

    artist, _ = normalize_artist(artist, album)
    return title.strip(), artist.strip()


def is_chinese_track_or_app(title, artist, app_id="", app_name=""):
    low = f"{app_id} {app_name}".lower()
    if any(k in low for k in ("soda", "qishui", "cloudmusic", "netease", "qqmusic", "kugou", "kwmusic", "bilibili", "汽水", "网易", "酷狗")):
        return True
    return bool(_CN_CHAR_RE.search(f"{title} {artist}"))


def primary_artist(artist):
    if not artist:
        return ""
    return re.split(
        r"\s*(?:,|&|/|;|\bfeat\.?|\bft\.?|\bx\b)\s*",
        artist, maxsplit=1, flags=re.IGNORECASE,
    )[0].strip()


def make_track_key(artist, title):
    norm = f"{artist.strip().lower()}::{title.strip().lower()}"
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


def score_candidate(cand, title, artist, duration):
    c_title = (cand.get("trackName") or "").lower()
    c_artist = (cand.get("artistName") or "").lower()
    c_dur = float(cand.get("duration") or 0.0)
    t_sim = difflib.SequenceMatcher(None, title.lower(), c_title).ratio() if title else 0.0
    a_sim = difflib.SequenceMatcher(None, artist.lower(), c_artist).ratio() if artist else 0.0
    score = t_sim * 50.0 + a_sim * 30.0
    if cand.get("syncedLyrics"):
        score += 35.0
    elif cand.get("plainLyrics"):
        score += 10.0
    if duration > 10 and c_dur > 10:
        diff = abs(duration - c_dur)
        if diff <= 3:
            score += 20.0
        elif diff <= 8:
            score += 10.0
        elif diff > 25:
            score -= 15.0
    return score


def parse_iso_utc(value):
    if not value:
        return None
    try:
        s = value.replace("Z", "+00:00")
        s = re.sub(r"(\.\d{6})\d+", r"\1", s)
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def compute_effective_position(msg):
    raw_pos = float(msg.get("position") or 0.0)
    dur = float(msg.get("duration") or 0.0)
    status = msg.get("status") or ""
    if status != "Playing":
        return raw_pos
    lu = parse_iso_utc(msg.get("lastUpdated"))
    sa = parse_iso_utc(msg.get("sampledAt")) or datetime.now(timezone.utc)
    if lu is not None:
        delta = (sa - lu).total_seconds()
        if 0.0 <= delta <= 600.0:
            raw_pos += delta
    if dur > 0:
        raw_pos = min(raw_pos, dur)
    return max(0.0, raw_pos)


def decode_watcher_line(line_bytes):
    text = line_bytes.decode("ascii", errors="ignore").strip()
    if not text:
        return None
    return json.loads(base64.b64decode(text).decode("utf-8"))


# ---------------------------------------------------------------------------
# Pack Manager (Scans packs/<id>/manifest.json + pure Tk PhotoImage slicing)
# ---------------------------------------------------------------------------

class PackManager:
    def __init__(self, packs_dir):
        self.packs_dir = packs_dir
        self.catalog = {}     # id -> manifest dict (with _dir)
        self.order = []       # ordered list of pack ids
        self._img_cache = {}  # (pack_id, scale) -> {"idle": [...], "dance": [...], "preview": PhotoImage, "w": int, "h": int}
        self._keep_raw = []   # prevent GC of source strip PhotoImages temporarily during slice

    def scan(self):
        self.catalog.clear()
        self.order.clear()
        self._img_cache.clear()
        if not os.path.isdir(self.packs_dir):
            return []
        for entry in sorted(os.listdir(self.packs_dir)):
            if entry.startswith("_"):
                continue
            pdir = os.path.join(self.packs_dir, entry)
            manifest_path = os.path.join(pdir, "manifest.json")
            if not os.path.isdir(pdir) or not os.path.isfile(manifest_path):
                continue
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                pid = str(data.get("id") or entry).strip()
                data["id"] = pid
                data["_dir"] = pdir
                data.setdefault("name", pid)
                data.setdefault("subtitle", "")
                data.setdefault("author", "Custom")
                data.setdefault("description", "")
                data.setdefault("tags", [])
                data.setdefault("frame_width", 24)
                data.setdefault("frame_height", 24)
                data.setdefault("scale", 2)
                data.setdefault("fps_idle", 4)
                data.setdefault("fps_dance", 8)
                data.setdefault("anchor", "pill_top")
                data.setdefault("y_offset", 2)
                self.catalog[pid] = data
                self.order.append(pid)
            except Exception:
                continue
        return list(self.order)

    def _slice_strip(self, root, filepath, fw, fh, count, scale):
        sheet = tk.PhotoImage(master=root, file=filepath)
        sw = sheet.width()
        sh = sheet.height()
        frames = []
        eff_fw = fw if fw > 0 else max(1, sw // max(1, count))
        eff_fh = fh if fh > 0 else sh
        eff_count = max(1, min(count, sw // max(1, eff_fw)))
        for i in range(eff_count):
            x0 = i * eff_fw
            x1 = min(sw, x0 + eff_fw)
            fr = tk.PhotoImage(master=root, width=x1 - x0, height=eff_fh)
            fr.tk.call(fr, "copy", sheet, "-from", x0, 0, x1, eff_fh, "-to", 0, 0)
            if scale > 1:
                fr = fr.zoom(scale, scale)
            frames.append(fr)
        return frames, (eff_fw * scale), (eff_fh * scale)

    def _load_state_frames(self, root, manifest, state_name, scale):
        pdir = manifest["_dir"]
        fw = int(manifest.get("frame_width", 24))
        fh = int(manifest.get("frame_height", 24))
        frames_cfg = manifest.get("frames", {})
        spec = frames_cfg.get(state_name)
        if not spec and state_name == "idle":
            spec = frames_cfg.get("dance")
        if not spec and state_name == "dance":
            spec = frames_cfg.get("idle")
        if not spec:
            return [], fw * scale, fh * scale

        # Support either list of individual files or horizontal strip file
        if isinstance(spec, dict) and isinstance(spec.get("files"), list):
            loaded = []
            for fname in spec["files"]:
                fpath = os.path.join(pdir, fname)
                if os.path.isfile(fpath):
                    im = tk.PhotoImage(master=root, file=fpath)
                    if scale > 1:
                        im = im.zoom(scale, scale)
                    loaded.append(im)
            if loaded:
                return loaded, loaded[0].width(), loaded[0].height()
            return [], fw * scale, fh * scale

        if isinstance(spec, dict) and spec.get("file"):
            fpath = os.path.join(pdir, spec["file"])
            count = int(spec.get("count", 1))
            if os.path.isfile(fpath):
                return self._slice_strip(root, fpath, fw, fh, count, scale)

        return [], fw * scale, fh * scale

    def get_pack_sprites(self, root, pack_id, scale_override=0):
        manifest = self.catalog.get(pack_id)
        if not manifest:
            return None
        scale = int(scale_override) if scale_override and int(scale_override) > 0 else int(manifest.get("scale", 2))
        scale = max(1, min(4, scale))
        key = (pack_id, scale)
        if key in self._img_cache:
            return self._img_cache[key]
        try:
            idle_frames, iw, ih = self._load_state_frames(root, manifest, "idle", scale)
            dance_frames, dw, dh = self._load_state_frames(root, manifest, "dance", scale)
            prev_path = os.path.join(manifest["_dir"], manifest.get("preview", "preview.png"))
            if os.path.isfile(prev_path):
                prev_img = tk.PhotoImage(master=root, file=prev_path)
                if scale > 1:
                    prev_img = prev_img.zoom(scale, scale)
            elif dance_frames:
                prev_img = dance_frames[0]
            elif idle_frames:
                prev_img = idle_frames[0]
            else:
                return None

            bundle = {
                "idle": idle_frames or dance_frames,
                "dance": dance_frames or idle_frames,
                "preview": prev_img,
                "w": max(iw, dw) if (idle_frames or dance_frames) else prev_img.width(),
                "h": max(ih, dh) if (idle_frames or dance_frames) else prev_img.height(),
                "scale": scale,
            }
            self._img_cache[key] = bundle
            return bundle
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Multi-Source Lyrics Engine: local_lyrics/ -> LRCLIB <-> NetEase (网易云音乐)
# ---------------------------------------------------------------------------

def _http_get_json(url, timeout=5, headers=None):
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_post_json(url, form_dict, timeout=5, headers=None):
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://music.163.com/",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    data = urllib.parse.urlencode(form_dict).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def load_cache(track_key):
    path = os.path.join(CACHE_DIR, f"{track_key}.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_cache(track_key, data):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        path = os.path.join(CACHE_DIR, f"{track_key}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


_FNAME_STRIP_RE = re.compile(r'[\s\-_.,!?\'"()\[\]【】（）]+')


def _norm_filename_key(s):
    return _FNAME_STRIP_RE.sub("", (s or "").lower())


def find_local_lrc(title, artist=""):
    """Check local_lyrics/ folder first so self-made or offline songs work with zero internet."""
    if not os.path.isdir(LOCAL_LYRICS_DIR):
        return None
    t_norm = _norm_filename_key(clean_title(title) or title)
    a_norm = _norm_filename_key(artist)
    if not t_norm:
        return None
    best_path = None
    best_score = 0.0
    try:
        for fn in os.listdir(LOCAL_LYRICS_DIR):
            if not fn.lower().endswith((".lrc", ".txt")) or fn.startswith("_"):
                continue
            stem = os.path.splitext(fn)[0]
            s_norm = _norm_filename_key(stem)
            if not s_norm:
                continue
            score = 0.0
            if s_norm == t_norm or (a_norm and s_norm in (a_norm + t_norm, t_norm + a_norm)):
                score = 1.0
            elif t_norm in s_norm:
                score = 0.88 if (a_norm and a_norm in s_norm) else 0.78
            else:
                ratio = difflib.SequenceMatcher(None, t_norm, s_norm).ratio()
                if ratio >= 0.80:
                    score = ratio * 0.75
            if score > best_score:
                best_score = score
                best_path = os.path.join(LOCAL_LYRICS_DIR, fn)
        if best_path and best_score >= 0.70:
            with open(best_path, "r", encoding="utf-8-sig", errors="replace") as f:
                content = f.read()
            has_ts = bool(_TIME_TAG_RE.search(content))
            return {
                "trackName": title,
                "artistName": artist,
                "syncedLyrics": content if has_ts else "",
                "plainLyrics": "" if has_ts else content,
                "provider": "Local .lrc",
            }
    except Exception:
        pass
    return None


def _fetch_from_lrclib(title, artist, duration=0.0):
    c_title = clean_title(title)
    c_artist = primary_artist(artist)
    attempts = []
    if artist and title and duration > 10:
        attempts.append({"artist_name": artist, "track_name": title, "duration": str(int(round(duration)))})
    if artist and title:
        attempts.append({"artist_name": artist, "track_name": title})
    if c_artist and c_title and (c_artist != artist or c_title != title):
        attempts.append({"artist_name": c_artist, "track_name": c_title})

    best_plain = None
    for params in attempts:
        url = f"{LRCLIB_BASE}/get?{urllib.parse.urlencode(params)}"
        try:
            res = _http_get_json(url, timeout=4.5)
            if isinstance(res, dict) and (res.get("syncedLyrics") or res.get("plainLyrics")):
                res["provider"] = "LRCLIB"
                if res.get("syncedLyrics"):
                    return res
                best_plain = res
                break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                continue
        except Exception:
            return None

    queries = []
    if c_title and c_artist:
        queries.append(f"{c_title} {c_artist}")
    if title and artist and f"{title} {artist}" not in queries:
        queries.append(f"{title} {artist}")
    if c_title and c_title not in queries:
        queries.append(c_title)

    candidates = []
    for q in queries:
        url = f"{LRCLIB_BASE}/search?{urllib.parse.urlencode({'q': q})}"
        try:
            res = _http_get_json(url, timeout=4.5)
            if isinstance(res, list):
                candidates.extend(res)
                if any(item.get("syncedLyrics") for item in res):
                    break
        except Exception:
            break

    if candidates:
        candidates.sort(key=lambda c: score_candidate(c, c_title or title, c_artist or artist, duration), reverse=True)
        top = candidates[0]
        if top.get("syncedLyrics") or top.get("plainLyrics"):
            top["provider"] = "LRCLIB"
            return top
    return best_plain


def search_netease_songs(query, limit=12):
    """Search NetEase Cloud Music (网易云音乐) — works directly inside China without VPN."""
    q = (query or "").strip()
    if not q:
        return []
    try:
        res = _http_post_json(NETEASE_SEARCH_URL, {"s": q, "type": "1", "offset": "0", "limit": str(limit)}, timeout=5)
        songs = ((res or {}).get("result") or {}).get("songs") or []
        out = []
        for s in songs:
            sid = s.get("id")
            if not sid:
                continue
            artists = ", ".join(a.get("name", "") for a in (s.get("artists") or []) if a.get("name"))
            dur_s = float(s.get("duration") or 0) / 1000.0
            out.append({
                "neteaseId": sid,
                "trackName": s.get("name") or "",
                "artistName": artists,
                "duration": dur_s,
                "provider": "NetEase",
                "syncedLyrics": "",
                "plainLyrics": "",
            })
        return out
    except Exception:
        return []


def fetch_netease_lyric_by_id(song_id):
    try:
        url = f"{NETEASE_LYRIC_URL}?{urllib.parse.urlencode({'id': str(song_id), 'lv': '1', 'kv': '1', 'tv': '-1'})}"
        res = _http_get_json(url, timeout=5, headers={"Referer": "https://music.163.com/", "User-Agent": "Mozilla/5.0"})
        lrc = ((res or {}).get("lrc") or {}).get("lyric") or ""
        if not lrc.strip():
            return "", ""
        if _TIME_TAG_RE.search(lrc):
            return lrc, ""
        return "", lrc
    except Exception:
        return "", ""


def _fetch_from_netease(title, artist, duration=0.0):
    c_title = clean_title(title) or title
    c_artist = primary_artist(artist)
    queries = []
    if c_title and c_artist:
        queries.append(f"{c_title} {c_artist}")
    if c_title and c_title not in queries:
        queries.append(c_title)

    candidates = []
    for q in queries:
        found = search_netease_songs(q, limit=10)
        if found:
            candidates.extend(found)
            break
    if not candidates:
        return None

    candidates.sort(key=lambda c: score_candidate(c, c_title, c_artist or artist, duration), reverse=True)
    for cand in candidates[:3]:
        synced, plain = fetch_netease_lyric_by_id(cand["neteaseId"])
        if synced:
            cand["syncedLyrics"] = synced
            cand["plainLyrics"] = plain
            cand["provider"] = "NetEase"
            return cand
        if plain and not cand.get("plainLyrics"):
            cand["plainLyrics"] = plain
    for cand in candidates[:3]:
        if cand.get("plainLyrics"):
            cand["provider"] = "NetEase"
            return cand
    return None


def fetch_lyrics_for_track(title, artist, duration=0.0, lyric_source="auto", app_id="", app_name=""):
    """Multi-source resolver: local_lyrics/ -> (LRCLIB <-> NetEase based on source & language)."""
    local_hit = find_local_lrc(title, artist)
    if local_hit:
        return local_hit

    prefer_netease = (lyric_source == "netease") or (
        lyric_source == "auto" and is_chinese_track_or_app(title, artist, app_id, app_name)
    )
    order = ("netease", "lrclib") if prefer_netease else ("lrclib", "netease")

    best_plain = None
    for src in order:
        res = _fetch_from_netease(title, artist, duration) if src == "netease" else _fetch_from_lrclib(title, artist, duration)
        if res and res.get("syncedLyrics"):
            return res
        if res and res.get("plainLyrics") and not best_plain:
            best_plain = res

    if not best_plain and artist and title and (not _CN_CHAR_RE.search(title)):
        swapped = _fetch_from_lrclib(artist, title, duration)
        if swapped and (swapped.get("syncedLyrics") or swapped.get("plainLyrics")):
            return swapped

    return best_plain


def search_lrclib(query):
    url = f"{LRCLIB_BASE}/search?{urllib.parse.urlencode({'q': query.strip()})}"
    res = _http_get_json(url, timeout=6)
    if not isinstance(res, list):
        return []
    for item in res:
        item["provider"] = "LRCLIB"
    return res


def search_all_sources(query, lyric_source="auto"):
    """Search both LRCLIB and NetEase concurrently for the manual Search dialog."""
    results = []
    errors = []

    def run_lrc():
        try:
            results.extend(search_lrclib(query)[:20])
        except Exception as e:
            errors.append(f"LRCLIB: {e}")

    def run_ne():
        try:
            results.extend(search_netease_songs(query, limit=15))
        except Exception as e:
            errors.append(f"NetEase: {e}")

    t1 = threading.Thread(target=run_lrc, daemon=True)
    t2 = threading.Thread(target=run_ne, daemon=True)
    t1.start()
    t2.start()
    t1.join(timeout=6.5)
    t2.join(timeout=6.5)

    if lyric_source == "netease":
        results.sort(key=lambda x: (0 if x.get("provider") == "NetEase" else 1))
    else:
        results.sort(key=lambda x: (0 if x.get("syncedLyrics") else 1, 0 if x.get("provider") == "LRCLIB" else 1))
    return results, errors

def get_demo_lyrics():
    lrc = """[00:00.00]<00:00.00>♪ <00:00.40>LyricFloat <00:01.00>v5 <00:01.40>— <00:01.80>Pixel <00:02.30>& <00:02.60>3D <00:02.90>♪
[00:03.40]<00:03.40>Nhân <00:03.75>vật <00:04.10>pixel <00:04.60>nhảy <00:05.05>trên <00:05.40>mép <00:05.75>thanh <00:06.10>lời
[00:06.80]<00:06.80>Chữ <00:07.15>3D <00:07.60>nổi <00:07.95>khối <00:08.35>chạy <00:08.70>từng <00:09.10>chữ
[00:10.00]<00:10.00>Chuột <00:10.35>phải <00:10.75>mở <00:11.10>Kho <00:11.50>nhân <00:11.90>vật <00:12.30>ngay
[00:13.20]<00:13.20>Hỗ <00:13.50>trợ <00:13.85>Spotify, <00:14.40>汽水音乐, <00:15.10>YouTube, <00:15.70>VLC!"""
    return {
        "trackName": "Demo v5 (Enhanced LRC)",
        "artistName": "LyricFloat",
        "syncedLyrics": lrc,
        "plainLyrics": "",
        "isDemo": True,
    }


# ---------------------------------------------------------------------------
# Background workers
# ---------------------------------------------------------------------------

class MediaWatcherThread:
    def __init__(self, out_queue):
        self.out_queue = out_queue
        self.proc = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        if IS_WINDOWS and os.path.isfile(WATCHER_SCRIPT):
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:
                pass

    def _run(self):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", WATCHER_SCRIPT]
        while not self._stop.is_set():
            try:
                self.proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    startupinfo=startupinfo, creationflags=0x08000000,
                )
                assert self.proc.stdout is not None
                for raw_line in self.proc.stdout:
                    if self._stop.is_set():
                        break
                    try:
                        payload = decode_watcher_line(raw_line)
                        if payload:
                            self.out_queue.put(("media", payload))
                    except Exception:
                        continue
            except Exception as e:
                self.out_queue.put(("media_error", str(e)))
            finally:
                if self.proc and self.proc.poll() is None:
                    try:
                        self.proc.terminate()
                    except Exception:
                        pass
            if not self._stop.is_set():
                time.sleep(2.0)


class TrayHelperThread:
    def __init__(self, out_queue):
        self.out_queue = out_queue
        self.proc = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        if IS_WINDOWS and os.path.isfile(TRAY_SCRIPT):
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:
                pass

    def _run(self):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        cmd = [
            "powershell.exe", "-NoProfile", "-STA",
            "-ExecutionPolicy", "Bypass", "-File", TRAY_SCRIPT,
            "-ParentPid", str(os.getpid()),
        ]
        try:
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                startupinfo=startupinfo, creationflags=0x08000000,
            )
            assert self.proc.stdout is not None
            for raw_line in self.proc.stdout:
                if self._stop.is_set():
                    break
                act = raw_line.decode("utf-8", errors="ignore").strip()
                if act:
                    self.out_queue.put(("action", act))
        except Exception:
            pass


class GlobalHotkeyThread:
    def __init__(self, out_queue):
        self.out_queue = out_queue
        self.thread_id = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        if IS_WINDOWS:
            self._thread.start()
            self._ready.wait(timeout=1.5)

    def stop(self):
        if IS_WINDOWS and self.thread_id:
            try:
                _user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass

    def _run(self):
        self.thread_id = _kernel32.GetCurrentThreadId()
        registered = []
        for hk_id, (_action, mods, vk, _label) in HOTKEY_SPECS.items():
            if _user32.RegisterHotKey(None, hk_id, mods, vk):
                registered.append(hk_id)
        self._ready.set()

        msg = wintypes.MSG()
        try:
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    spec = HOTKEY_SPECS.get(int(msg.wParam))
                    if spec:
                        self.out_queue.put(("action", spec[0]))
        finally:
            for hk_id in registered:
                try:
                    _user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Reusable Canvas Renderer (Faux-3D Text + Line/Word Anims + Pixel Mascot)
# ---------------------------------------------------------------------------

class LyricSceneRenderer:
    """Shared renderer used by both the main overlay and the Gallery live preview."""
    def __init__(self):
        self._font_cache = {}

    def get_font(self, root, family, size, weight="normal"):
        key = (family, int(size), weight)
        fnt = self._font_cache.get(key)
        if fnt is None:
            fnt = tkfont.Font(root=root, family=family, size=int(size), weight=weight)
            self._font_cache[key] = fnt
        return fnt

    def draw_rounded_rect(self, canvas, x1, y1, x2, y2, r, fill, outline=""):
        r = min(r, max(1, (x2 - x1) / 2), max(1, (y2 - y1) / 2))
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1
        ]
        return canvas.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=(1 if outline else 0))

    def draw_3d_text(self, canvas, x, y, text, fnt, fill, extrude_col, shadow_col, text_3d, width_px=0, anchor="n", justify="center", outline_flat=True):
        kw = {"font": fnt, "anchor": anchor, "justify": justify}
        if width_px and width_px > 0:
            kw["width"] = width_px

        if text_3d == "extrude_hard":
            # Crisp 4-layer stepped diagonal faux-3D extrusion + tiny top highlight glint
            for off in (4, 3, 2, 1):
                col = shadow_col if off >= 3 else extrude_col
                canvas.create_text(x + off, y + off, text=text, fill=col, **kw)
            canvas.create_text(x - 1, y, text=text, fill=shadow_col, **kw)
            canvas.create_text(x, y - 1, text=text, fill=shadow_col, **kw)
        elif text_3d == "extrude_soft":
            canvas.create_text(x + 2, y + 2, text=text, fill=shadow_col, **kw)
            canvas.create_text(x + 1, y + 1, text=text, fill=extrude_col, **kw)
        elif outline_flat:
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
                canvas.create_text(x + dx, y + dy, text=text, fill=shadow_col, **kw)
        return canvas.create_text(x, y, text=text, fill=fill, **kw)

    def layout_word_lines(self, fnt, tokens, sep, max_width):
        """Wrap word tokens into lines [(token_idx, text, x_rel, width_px), ...]."""
        lines = []
        cur = []
        cur_w = 0
        sep_w = fnt.measure(sep) if sep else 0
        for idx, tok in enumerate(tokens):
            tw = fnt.measure(tok)
            add_w = tw if not cur else (sep_w + tw)
            if cur and cur_w + add_w > max_width:
                lines.append((cur, cur_w))
                cur = [(idx, tok, 0, tw)]
                cur_w = tw
            else:
                xr = 0 if not cur else cur_w + sep_w
                cur.append((idx, tok, xr, tw))
                cur_w += add_w
        if cur:
            lines.append((cur, cur_w))
        return lines

    def render_scene(
        self, root, canvas, cw, ch, display_rows,
        pal, cfg, sprite_img=None, sprite_w=0, sprite_h=0,
        sprite_anchor="pill_top", sprite_y_off=2, sprite_hop=0,
        word_tokens=None, active_word_idx=-1, word_sep=" ",
        line_y_off=0, char_ratio=1.0, size_bump=0,
        toast_text="", resize_mode=False
    ):
        canvas.delete("all")
        if cw < 40 or ch < 24:
            return ch

        is_karaoke = (cfg["mode"] == "karaoke") and (not resize_mode)
        text_3d = cfg.get("text_3d", "extrude_hard")
        word_anim = cfg.get("word_anim", "karaoke_fill")
        fam = cfg.get("font_family", "Segoe UI")
        base_sz = int(cfg.get("font_size", 12))

        f_active = self.get_font(root, fam, max(8, base_sz + size_bump), "bold")
        f_dim = self.get_font(root, fam, max(7, base_sz - 2), "normal")
        f_meta = self.get_font(root, fam, 8, "normal")

        has_sprite = sprite_img is not None
        left_pad = (sprite_w + 8) if (has_sprite and sprite_anchor == "pill_left") else 10
        right_pad = (sprite_w + 8) if (has_sprite and sprite_anchor == "corner_right") else 10
        top_sprite_space = (sprite_h - sprite_y_off + 8) if (has_sprite and sprite_anchor == "pill_top") else 4
        if resize_mode:
            top_sprite_space = max(top_sprite_space, 28)
        elif toast_text:
            top_sprite_space = max(top_sprite_space, 18)

        avail_w = max(90, cw - left_pad - right_pad)
        cx = left_pad + avail_w // 2

        gap = 5
        line_h_act = f_active.metrics("linespace")
        line_h_dim = f_dim.metrics("linespace")

        # Measure each row accurately
        measured = []
        for idx_r, (txt, is_act) in enumerate(display_rows):
            if is_act:
                vis_txt = txt
                use_words = bool(word_anim != "off" and word_tokens)
                if char_ratio < 0.999:
                    n = max(1, int(round(len(txt) * char_ratio)))
                    vis_txt = txt[:n]
                    use_words = False
                if use_words:
                    wrapped = self.layout_word_lines(f_active, word_tokens, word_sep, max(80, avail_w - 20))
                    w_box = max((lw for _toks, lw in wrapped), default=40)
                    h_box = max(line_h_act, len(wrapped) * (line_h_act + 1))
                    measured.append({"kind": "words", "is_act": True, "wrapped": wrapped, "w": w_box, "h": h_box, "orig": idx_r})
                else:
                    it = canvas.create_text(cx, -500, text=vis_txt, font=f_active, width=max(80, avail_w - 20), anchor="n", justify="center")
                    bb = canvas.bbox(it)
                    w_box = (bb[2] - bb[0]) if bb else 60
                    h_box = (bb[3] - bb[1]) if bb else line_h_act
                    canvas.delete(it)
                    measured.append({"kind": "text", "is_act": True, "text": vis_txt, "w": w_box, "h": h_box, "orig": idx_r})
            else:
                it = canvas.create_text(cx, -500, text=txt, font=f_dim, width=max(80, avail_w - 16), anchor="n", justify="center")
                bb = canvas.bbox(it)
                w_box = (bb[2] - bb[0]) if bb else 60
                h_box = (bb[3] - bb[1]) if bb else line_h_dim
                canvas.delete(it)
                measured.append({"kind": "text", "is_act": False, "text": txt, "w": w_box, "h": h_box, "orig": idx_r})

        pill_pad_y = 3 if pal["active_bg"] else 0
        pill_pad_x = 10 if pal["active_bg"] else 2
        extrude_extra = 4 if (pal["active_bg"] and text_3d == "extrude_hard") else (2 if pal["active_bg"] and text_3d == "extrude_soft" else 0)

        def calc_stack_h(rows_list):
            if not rows_list:
                return 0
            h_sum = sum(m["h"] + (pill_pad_y * 2 + extrude_extra if m["is_act"] else 0) for m in rows_list)
            return h_sum + gap * max(0, len(rows_list) - 1)

        full_total_h = calc_stack_h(measured)
        bottom_pad = 10 if resize_mode else 8
        needed_height = top_sprite_space + full_total_h + bottom_pad

        # Anti-clipping protection: if fixed height is too tight, shed farthest inactive rows first
        # so the active sung line NEVER drops off the bottom edge!
        avail_h = max(20, ch - top_sprite_space - bottom_pad)
        visible = list(measured)
        if calc_stack_h(visible) > avail_h and any(m["is_act"] for m in visible):
            while len(visible) > 1 and calc_stack_h(visible) > avail_h:
                act_pos = next((i for i, m in enumerate(visible) if m["is_act"]), 0)
                # Prefer dropping the farthest non-active row (above first if equally far, since above pushes active down!)
                cand_idxs = [i for i, m in enumerate(visible) if not m["is_act"]]
                if not cand_idxs:
                    break
                cand_idxs.sort(key=lambda i: (abs(i - act_pos), 1 if i < act_pos else 0), reverse=True)
                visible.pop(cand_idxs[0])

        total_h = calc_stack_h(visible)
        start_y = top_sprite_space + max(0, (avail_h - total_h) // 2)

        y = start_y
        active_rect = None

        for m in visible:
            if m["is_act"]:
                # Clamp animation offset so active line never clips below ch
                max_ay = max(top_sprite_space, ch - bottom_pad - (m["h"] + pill_pad_y * 2 + extrude_extra))
                ay = min(max_ay, max(2, y + line_y_off))
                px1 = max(6 if resize_mode else 2, cx - m["w"] // 2 - pill_pad_x)
                px2 = min(cw - (6 if resize_mode else 2), cx + m["w"] // 2 + pill_pad_x)
                py1 = ay
                py2 = ay + m["h"] + pill_pad_y * 2
                active_rect = (px1, py1, px2, py2)

                if pal["active_bg"]:
                    if text_3d in ("extrude_hard", "extrude_soft"):
                        depth = 4 if text_3d == "extrude_hard" else 2
                        self.draw_rounded_rect(canvas, px1 + 1, py1 + depth, px2 + 1, py2 + depth, 8, fill=pal["active_bg_side"])
                    self.draw_rounded_rect(canvas, px1, py1, px2, py2, 8, fill=pal["active_bg"])

                if m["kind"] == "words":
                    ly = ay + pill_pad_y
                    for line_toks, lw in m["wrapped"]:
                        lx0 = cx - lw // 2
                        for tok_idx, tok_str, xr, _tw in line_toks:
                            tx = lx0 + xr
                            is_cur = (tok_idx == active_word_idx)
                            is_sung = (tok_idx < active_word_idx)
                            ty = ly - (4 if (word_anim == "word_jump" and is_cur) else 0)
                            tcol = pal["active_text"] if (is_cur or is_sung) else pal["active_unsung"]
                            self.draw_3d_text(
                                canvas, tx, ty, tok_str, f_active, tcol,
                                pal["text_extrude"] if (is_cur or is_sung) else pal["shadow"],
                                pal["shadow"],
                                text_3d if (is_cur or not pal["active_bg"]) else "flat",
                                anchor="nw", justify="left",
                                outline_flat=(is_karaoke and not pal["active_bg"])
                            )
                        ly += line_h_act + 1
                else:
                    self.draw_3d_text(
                        canvas, cx, ay + pill_pad_y, m["text"], f_active,
                        pal["active_text"], pal["text_extrude"], pal["shadow"],
                        text_3d, width_px=max(80, avail_w - 20),
                        outline_flat=(is_karaoke and not pal["active_bg"])
                    )
                y += m["h"] + pill_pad_y * 2 + extrude_extra + gap
            else:
                self.draw_3d_text(
                    canvas, cx, y, m["text"], f_dim,
                    pal["inactive"], _darken_hex(pal["inactive"], 0.45), pal["shadow"],
                    "extrude_soft" if text_3d == "extrude_hard" else "flat",
                    width_px=max(80, avail_w - 16),
                    outline_flat=is_karaoke
                )
                y += m["h"] + gap

        # Draw Pixel Mascot anchored cleanly without overlapping visible lines
        if has_sprite:
            if sprite_anchor == "pill_top" and active_rect is not None:
                px1, py1, px2, _py2 = active_rect
                anchor_y = start_y if len(visible) > 1 else py1
                sx = max(sprite_w // 2 + 2, min(cw - sprite_w // 2 - 2, px2 - sprite_w // 2 - 4))
                sy = max(sprite_h // 2 + 1, anchor_y - sprite_h // 2 + sprite_y_off - sprite_hop)
            elif sprite_anchor == "pill_left":
                sx = left_pad // 2
                ay_mid = ((active_rect[1] + active_rect[3]) // 2) if active_rect else (ch // 2)
                sy = max(sprite_h // 2 + 1, min(ch - sprite_h // 2 - 1, ay_mid - sprite_hop))
            else:
                sx = cw - sprite_w // 2 - 4
                sy = max(sprite_h // 2 + 1, ch - sprite_h // 2 - 4 - sprite_hop)
            canvas.create_image(sx, sy, image=sprite_img, anchor="center")

        if resize_mode:
            # Crisp temporary resize frame + 8 corner/edge handles + live WxH readout + Done button
            canvas.create_rectangle(2, 2, cw - 3, ch - 3, outline="#4ADE80", width=2, dash=(5, 3))
            hs = 4
            handles = [
                (4, 4), (cw // 2, 4), (cw - 5, 4),
                (4, ch // 2), (cw - 5, ch // 2),
                (4, ch - 5), (cw // 2, ch - 5), (cw - 5, ch - 5),
            ]
            for hx, hy in handles:
                canvas.create_rectangle(hx - hs, hy - hs, hx + hs, hy + hs, fill="#4ADE80", outline="#052E16", width=1)
            # Live size badge (top-left)
            badge = f"↔ {cw}×{ch} px • Kéo viền để chỉnh"
            canvas.create_rectangle(8, 6, min(cw - 64, 198), 23, fill="#0B1120", outline="#334155")
            canvas.create_text(13, 14, text=badge, font=f_meta, fill="#4ADE80", anchor="w")
            # Clickable "✓ Xong" button (top-right, tagged so click handler catches it cleanly)
            bx1, by1, bx2, by2 = max(10, cw - 58), 5, cw - 7, 24
            canvas.create_rectangle(bx1, by1, bx2, by2, fill="#16A34A", outline="#4ADE80", width=1, tags=("resize_done",))
            canvas.create_text((bx1 + bx2) // 2, (by1 + by2) // 2, text="✓ Xong", font=f_meta, fill="#FFFFFF", anchor="center", tags=("resize_done",))
        elif toast_text:
            self.draw_3d_text(
                canvas, cx, 1, toast_text[:54], f_meta,
                pal["accent"], "#052E16", pal["shadow"], "flat",
                width_px=max(100, cw - 12), outline_flat=is_karaoke
            )

        return needed_height

# ---------------------------------------------------------------------------
# Gallery Window ("Kho Nhân Vật & Hoạt Ảnh")
# ---------------------------------------------------------------------------

class GalleryWindow:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Kho nhân vật, Hoạt ảnh & Nguồn nhạc — LyricFloat v5.3")
        self.win.geometry("690x540")
        self.win.minsize(640, 480)
        self.win.configure(bg="#0B1120")
        self.win.attributes("-topmost", True)
        self._preview_timer = None
        self._card_imgs = {}   # pack_id -> {"label": lbl, "frames": [...]}
        self._frame_tick = 0
        self._demo_idx = 0
        self._demo_start = time.monotonic()
        self._demo_renderer = LyricSceneRenderer()
        self._demo_lines = parse_lrc(get_demo_lyrics()["syncedLyrics"])

        self._style_ttk()
        self._build_ui()
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._animate_previews()

    def _style_ttk(self):
        st = ttk.Style(self.win)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("LF.TNotebook", background="#0B1120", borderwidth=0)
        st.configure("LF.TNotebook.Tab", background="#1E293B", foreground="#CBD5E1", padding=(14, 7), font=("Segoe UI", 9, "bold"), borderwidth=0)
        st.map("LF.TNotebook.Tab", background=[("selected", "#15803D")], foreground=[("selected", "#FFFFFF")])

    def _build_ui(self):
        hdr = tk.Frame(self.win, bg="#0F172A", padx=16, pady=10)
        hdr.pack(fill="x")
        tk.Label(hdr, text="✦ Kho nhân vật Pixel & Hoạt ảnh 3D", bg="#0F172A", fg="#4ADE80", font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Label(hdr, text="v5.0 • Chọn trực tiếp bằng chuột", bg="#0F172A", fg="#94A3B8", font=("Segoe UI", 9)).pack(side="right")

        nb = ttk.Notebook(self.win, style="LF.TNotebook")
        nb.pack(fill="both", expand=True, padx=10, pady=(8, 10))

        self.nb = nb
        self.tab_packs = tk.Frame(nb, bg="#0B1120")
        self.tab_anim = tk.Frame(nb, bg="#0B1120")
        self.tab_style = tk.Frame(nb, bg="#0B1120")
        self.tab_sources = tk.Frame(nb, bg="#0B1120")

        nb.add(self.tab_packs, text="  Nhân vật Pixel  ")
        nb.add(self.tab_anim, text="  Chữ 3D & Hoạt ảnh  ")
        nb.add(self.tab_style, text="  Màu sắc & Khung  ")
        nb.add(self.tab_sources, text="  Nguồn nhạc & Lời  ")

        self._build_packs_tab()
        self._build_anim_tab()
        self._build_style_tab()
        self._build_sources_tab()

    # -- Tab 1: Pixel Packs Grid --
    def _build_packs_tab(self):
        top_bar = tk.Frame(self.tab_packs, bg="#0B1120", padx=8, pady=6)
        top_bar.pack(fill="x")
        bcfg = {"bg": "#1E293B", "fg": "#E2E8F0", "activebackground": "#334155", "activeforeground": "#4ADE80", "relief": "flat", "bd": 0, "padx": 9, "pady": 4, "font": ("Segoe UI", 8, "bold"), "cursor": "hand2"}

        self.btn_toggle_mascot = tk.Button(top_bar, text="", command=self._toggle_mascot, **{**bcfg, "bg": "#15803D", "fg": "#FFFFFF"})
        self.btn_toggle_mascot.pack(side="left", padx=(0, 5))

        self.btn_random_track = tk.Button(top_bar, text="", command=self._toggle_random_track, **bcfg)
        self.btn_random_track.pack(side="left", padx=(0, 5))

        tk.Button(top_bar, text="🎲 Đổi ngẫu nhiên", command=self._roll_random_now, **{**bcfg, "fg": "#FACC15"}).pack(side="left", padx=(0, 5))
        tk.Button(top_bar, text="📂 packs", command=self._open_packs_folder, **bcfg).pack(side="left", padx=(0, 5))
        tk.Button(top_bar, text="↻ Làm mới", command=self._refresh_packs, **bcfg).pack(side="left")

        self.lbl_pack_count = tk.Label(top_bar, text="", bg="#0B1120", fg="#94A3B8", font=("Segoe UI", 8))
        self.lbl_pack_count.pack(side="right")

        # Scrollable cards canvas (with smooth mousewheel scrolling for 30+ packs)
        wrap = tk.Frame(self.tab_packs, bg="#0B1120")
        wrap.pack(fill="both", expand=True, padx=8)
        self.pack_canvas = tk.Canvas(wrap, bg="#0B1120", highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.pack_canvas.yview)
        self.pack_grid_frame = tk.Frame(self.pack_canvas, bg="#0B1120")
        self.pack_grid_frame.bind("<Configure>", lambda _e: self.pack_canvas.configure(scrollregion=self.pack_canvas.bbox("all")))
        self.pack_canvas.create_window((0, 0), window=self.pack_grid_frame, anchor="nw", width=630)
        self.pack_canvas.configure(yscrollcommand=sb.set)
        self.pack_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def _on_pack_wheel(event):
            try:
                step = -1 if event.delta > 0 else 1
                self.pack_canvas.yview_scroll(step * 2, "units")
            except Exception:
                pass

        self.pack_canvas.bind("<Enter>", lambda _e: self.win.bind_all("<MouseWheel>", _on_pack_wheel))
        self.pack_canvas.bind("<Leave>", lambda _e: self.win.unbind_all("<MouseWheel>"))

        # Bottom placement strip
        bot = tk.Frame(self.tab_packs, bg="#0F172A", padx=12, pady=8)
        bot.pack(fill="x", padx=8, pady=(6, 6))
        tk.Label(bot, text="Vị trí đứng:", bg="#0F172A", fg="#CBD5E1", font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 6))
        self._anchor_btns = {}
        for aid, albl in ANCHOR_LABELS:
            b = tk.Button(bot, text=albl, command=lambda v=aid: self._set_anchor(v), relief="flat", bd=0, padx=8, pady=3, font=("Segoe UI", 8, "bold"), cursor="hand2")
            b.pack(side="left", padx=2)
            self._anchor_btns[aid] = b

        tk.Label(bot, text="Cỡ pixel:", bg="#0F172A", fg="#CBD5E1", font=("Segoe UI", 8, "bold")).pack(side="left", padx=(14, 4))
        self._scale_btns = {}
        for sc in (1, 2, 3):
            b = tk.Button(bot, text=f"{sc}×", command=lambda v=sc: self._set_scale(v), relief="flat", bd=0, padx=8, pady=3, font=("Segoe UI", 8, "bold"), cursor="hand2")
            b.pack(side="left", padx=2)
            self._scale_btns[sc] = b

        self._populate_pack_cards()

    def _populate_pack_cards(self):
        for w in self.pack_grid_frame.winfo_children():
            w.destroy()
        self._card_imgs.clear()

        cfg = self.app.config
        self.btn_toggle_mascot.config(
            text=("● Nhân vật: BẬT" if cfg["mascot_enabled"] else "○ Nhân vật: TẮT"),
            bg=("#15803D" if cfg["mascot_enabled"] else "#334155")
        )
        rnd_on = bool(cfg.get("random_mascot_on_track", True))
        self.btn_random_track.config(
            text=("🎲 Tự đổi bài: BẬT" if rnd_on else "○ Tự đổi bài: TẮT"),
            bg=("#15803D" if rnd_on else "#1E293B"),
            fg=("#FFFFFF" if rnd_on else "#CBD5E1")
        )
        cur_anchor = cfg["mascot_anchor"] or (self.app.packs.catalog.get(cfg["mascot_pack"], {}).get("anchor", "pill_top"))
        for aid, btn in self._anchor_btns.items():
            btn.config(bg=("#15803D" if aid == cur_anchor else "#1E293B"), fg=("#FFFFFF" if aid == cur_anchor else "#CBD5E1"))
        cur_scale = int(cfg["mascot_scale"] or self.app.packs.catalog.get(cfg["mascot_pack"], {}).get("scale", 2))
        for sc, btn in self._scale_btns.items():
            btn.config(bg=("#15803D" if sc == cur_scale else "#1E293B"), fg=("#FFFFFF" if sc == cur_scale else "#CBD5E1"))

        ids = self.app.packs.order
        self.lbl_pack_count.config(text=f"{len(ids)} gói nhân vật sẵn có")

        if not ids:
            tk.Label(self.pack_grid_frame, text="Chưa có gói nhân vật nào trong thư mục packs/.\nXem hướng dẫn trong packs/_HUONG_DAN_THEM_NHAN_VAT.md", bg="#0B1120", fg="#94A3B8", font=("Segoe UI", 9), justify="center").pack(pady=40)
            return

        for idx, pid in enumerate(ids):
            m = self.app.packs.catalog[pid]
            is_sel = (cfg["mascot_pack"] == pid and cfg["mascot_enabled"])
            card = tk.Frame(self.pack_grid_frame, bg="#1E293B", highlightbackground=("#4ADE80" if is_sel else "#334155"), highlightthickness=(2 if is_sel else 1), padx=10, pady=10)
            card.grid(row=idx // 2, column=idx % 2, padx=6, pady=6, sticky="nsew")
            self.pack_grid_frame.grid_columnconfigure(idx % 2, weight=1)

            sprite_bundle = self.app.packs.get_pack_sprites(self.app.root, pid, scale_override=2)
            img_box = tk.Frame(card, bg="#0F172A", width=72, height=72)
            img_box.pack(side="left", padx=(0, 10))
            img_box.pack_propagate(False)
            if sprite_bundle:
                lbl_img = tk.Label(img_box, image=sprite_bundle["preview"], bg="#0F172A")
                lbl_img.pack(expand=True)
                self._card_imgs[pid] = {"label": lbl_img, "frames": sprite_bundle["dance"]}
            else:
                tk.Label(img_box, text="PNG?", bg="#0F172A", fg="#F87171").pack(expand=True)

            info = tk.Frame(card, bg="#1E293B")
            info.pack(side="left", fill="both", expand=True)
            title_row = tk.Frame(info, bg="#1E293B")
            title_row.pack(fill="x")
            tk.Label(title_row, text=m["name"], bg="#1E293B", fg="#F8FAFC", font=("Segoe UI", 10, "bold")).pack(side="left")
            if is_sel:
                tk.Label(title_row, text="ĐANG DÙNG", bg="#15803D", fg="#FFFFFF", font=("Segoe UI", 7, "bold"), padx=5, pady=1).pack(side="right")

            tags_txt = " • ".join(m.get("tags", [])[:3])
            tk.Label(info, text=tags_txt or m.get("subtitle", ""), bg="#1E293B", fg="#4ADE80", font=("Segoe UI", 8), anchor="w").pack(fill="x")
            tk.Label(info, text=m.get("description", ""), bg="#1E293B", fg="#CBD5E1", font=("Segoe UI", 8), wraplength=190, justify="left", anchor="w").pack(fill="x", pady=(2, 6))

            tk.Button(
                info,
                text=("✓ Đang chọn" if is_sel else "Chọn dùng"),
                command=lambda p=pid: self._select_pack(p),
                bg=("#16A34A" if is_sel else "#0F172A"),
                fg=("#FFFFFF" if is_sel else "#4ADE80"),
                activebackground="#15803D", activeforeground="#FFFFFF",
                relief="flat", bd=0, padx=10, pady=3, font=("Segoe UI", 8, "bold"), cursor="hand2"
            ).pack(anchor="w")

    def _select_pack(self, pid):
        self.app.select_pack(pid)
        self._populate_pack_cards()
        self._refresh_style_tab()

    def _toggle_mascot(self):
        self.app.toggle_mascot()
        self._populate_pack_cards()

    def _toggle_random_track(self):
        self.app.toggle_random_mascot()
        self._populate_pack_cards()

    def _roll_random_now(self):
        self.app.roll_random_pack()
        self._populate_pack_cards()
        self._refresh_style_tab()

    def _set_anchor(self, anchor):
        self.app.config["mascot_anchor"] = anchor
        self.app._save_config()
        self.app.force_redraw()
        self._populate_pack_cards()

    def _set_scale(self, sc):
        self.app.config["mascot_scale"] = int(sc)
        self.app._save_config()
        self.app.force_redraw()
        self._populate_pack_cards()

    def _open_packs_folder(self):
        os.makedirs(PACKS_DIR, exist_ok=True)
        try:
            if IS_WINDOWS:
                os.startfile(PACKS_DIR)
            else:
                subprocess.Popen(["xdg-open", PACKS_DIR])
        except Exception:
            pass

    def _refresh_packs(self):
        self.app.reload_packs()
        self._populate_pack_cards()

    # -- Tab 2: Faux-3D & Line / Word Animations --
    def _build_anim_tab(self):
        pad = tk.Frame(self.tab_anim, bg="#0B1120", padx=14, pady=10)
        pad.pack(fill="both", expand=True)

        tk.Label(pad, text="Xem trước trực tiếp:", bg="#0B1120", fg="#94A3B8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.preview_canvas = tk.Canvas(pad, bg="#18181B", height=130, highlightthickness=1, highlightbackground="#334155")
        self.preview_canvas.pack(fill="x", pady=(4, 12))

        self._anim_groups = {}

        def build_group(title, key, options):
            tk.Label(pad, text=title, bg="#0B1120", fg="#4ADE80", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 3))
            row = tk.Frame(pad, bg="#0B1120")
            row.pack(fill="x", pady=(0, 8))
            btns = {}
            for val, lbl, tip in options:
                b = tk.Button(
                    row, text=lbl, command=lambda k=key, v=val: self._set_anim_opt(k, v),
                    relief="flat", bd=0, padx=11, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2"
                )
                b.pack(side="left", padx=(0, 6))
                btns[val] = (b, tip)
            self._anim_groups[key] = btns

        build_group("Kiểu chữ 3D giả", "text_3d", STYLE_3D_LABELS)
        build_group("Hoạt ảnh chuyển câu", "line_anim", LINE_ANIM_LABELS)
        build_group("Hoạt ảnh từng chữ", "word_anim", WORD_ANIM_LABELS)

        self.lbl_anim_tip = tk.Label(pad, text="", bg="#0F172A", fg="#CBD5E1", font=("Segoe UI", 8), padx=10, pady=8, anchor="w", justify="left")
        self.lbl_anim_tip.pack(fill="x", pady=(6, 0))
        self._refresh_anim_buttons()

    def _set_anim_opt(self, key, val):
        self.app.config[key] = val
        self.app._save_config()
        self.app.trigger_line_anim_preview()
        self._demo_start = time.monotonic()
        self._refresh_anim_buttons()

    def _refresh_anim_buttons(self):
        tips = []
        for key, btns in self._anim_groups.items():
            cur = self.app.config.get(key)
            for val, (btn, tip) in btns.items():
                if val == cur:
                    btn.config(bg="#15803D", fg="#FFFFFF")
                    tips.append(tip)
                else:
                    btn.config(bg="#1E293B", fg="#CBD5E1")
        self.lbl_anim_tip.config(text=" • ".join(tips))

    # -- Tab 3: Colors & Frame Settings --
    def _build_style_tab(self):
        pad = tk.Frame(self.tab_style, bg="#0B1120", padx=16, pady=12)
        pad.pack(fill="both", expand=True)

        bcfg = {"bg": "#1E293B", "fg": "#F8FAFC", "activebackground": "#334155", "activeforeground": "#4ADE80", "relief": "flat", "bd": 0, "padx": 10, "pady": 4, "font": ("Segoe UI", 8, "bold"), "cursor": "hand2"}

        # Color source toggle
        tk.Label(pad, text="Bảng màu hiển thị", bg="#0B1120", fg="#4ADE80", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        r1 = tk.Frame(pad, bg="#0B1120")
        r1.pack(fill="x", pady=(4, 10))
        self._btn_cs_classic = tk.Button(r1, text="Đỏ / Xanh lá mặc định", command=lambda: self._set_cfg("color_source", "classic"), **bcfg)
        self._btn_cs_classic.pack(side="left", padx=(0, 6))
        self._btn_cs_pack = tk.Button(r1, text="Theo bảng màu nhân vật", command=lambda: self._set_cfg("color_source", "pack"), **bcfg)
        self._btn_cs_pack.pack(side="left")

        # Active style / background / theme
        r2 = tk.Frame(pad, bg="#0B1120")
        r2.pack(fill="x", pady=(0, 12))
        self._btn_as = tk.Button(r2, text="", command=lambda: self._toggle_and_refresh(self.app.toggle_highlight_style), **bcfg)
        self._btn_as.pack(side="left", padx=(0, 6))
        self._btn_md = tk.Button(r2, text="", command=lambda: self._toggle_and_refresh(self.app.toggle_mode), **bcfg)
        self._btn_md.pack(side="left", padx=(0, 6))
        self._btn_th = tk.Button(r2, text="", command=lambda: self._toggle_and_refresh(self.app.toggle_theme), **bcfg)
        self._btn_th.pack(side="left")

        # Steppers
        tk.Label(pad, text="Kích thước & Đồng bộ", bg="#0B1120", fg="#4ADE80", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(2, 4))

        def add_stepper(label, dec_fn, inc_fn):
            row = tk.Frame(pad, bg="#0B1120")
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label, bg="#0B1120", fg="#CBD5E1", font=("Segoe UI", 9), width=16, anchor="w").pack(side="left")
            tk.Button(row, text="−", command=lambda: self._toggle_and_refresh(dec_fn), width=4, **bcfg).pack(side="left")
            v = tk.Label(row, text="", bg="#0B1120", fg="#F8FAFC", font=("Segoe UI", 9, "bold"), width=9)
            v.pack(side="left", padx=4)
            tk.Button(row, text="+", command=lambda: self._toggle_and_refresh(inc_fn), width=4, **bcfg).pack(side="left")
            return v

        self._lbl_alpha = add_stepper("Độ rõ lớp chữ:", lambda: self.app.adjust_alpha(-0.08), lambda: self.app.adjust_alpha(0.08))
        self._lbl_font = add_stepper("Cỡ chữ:", lambda: self.app.adjust_font(-1), lambda: self.app.adjust_font(1))
        self._lbl_width = add_stepper("Chiều rộng khung:", lambda: self.app.adjust_box_width(-30), lambda: self.app.adjust_box_width(30))
        self._lbl_height = add_stepper("Chiều cao tối thiểu:", lambda: self.app.adjust_box_height(-20), lambda: self.app.adjust_box_height(20))
        self._lbl_offset = add_stepper("Bù nhịp bài này:", lambda: self.app.adjust_offset(-0.5), lambda: self.app.adjust_offset(0.5))

        r_lines = tk.Frame(pad, bg="#0B1120")
        r_lines.pack(fill="x", pady=6)
        tk.Label(r_lines, text="Số dòng & Giãn khung:", bg="#0B1120", fg="#CBD5E1", font=("Segoe UI", 9), width=16, anchor="w").pack(side="left")
        self._btn_lines = tk.Button(r_lines, text="", command=lambda: self._toggle_and_refresh(self.app.cycle_lines), width=10, **bcfg)
        self._btn_lines.pack(side="left", padx=(0, 6))
        self._btn_auto_h = tk.Button(r_lines, text="", command=lambda: self._toggle_and_refresh(self.app.toggle_auto_height), **bcfg)
        self._btn_auto_h.pack(side="left")

        r_bot = tk.Frame(pad, bg="#0B1120")
        r_bot.pack(fill="x", pady=(10, 0))
        tk.Button(r_bot, text="↔ Kéo chỉnh kích cỡ trực tiếp", command=lambda: self._toggle_and_refresh(self.app.toggle_resize_mode), bg="#15803D", fg="#FFFFFF", relief="flat", padx=11, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="left", padx=(0, 6))
        tk.Button(r_bot, text="↺ Góc nhỏ mặc định", command=lambda: self._toggle_and_refresh(self.app.reset_to_corner), bg="#1E293B", fg="#4ADE80", relief="flat", padx=10, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="left")
        tk.Button(r_bot, text="🔍 Tìm lời / .lrc", command=self.app.open_search_dialog, bg="#1E293B", fg="#E2E8F0", relief="flat", padx=10, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="right")

        self._refresh_style_tab()

    def _set_cfg(self, key, val):
        self.app.config[key] = val
        self.app._save_config()
        self.app._apply_visual_mode()
        self._refresh_style_tab()

    def _toggle_and_refresh(self, fn):
        fn()
        self._refresh_style_tab()

    def _refresh_style_tab(self):
        cfg = self.app.config
        self._btn_cs_classic.config(bg=("#15803D" if cfg["color_source"] == "classic" else "#1E293B"), fg=("#FFFFFF" if cfg["color_source"] == "classic" else "#CBD5E1"))
        self._btn_cs_pack.config(bg=("#15803D" if cfg["color_source"] == "pack" else "#1E293B"), fg=("#FFFFFF" if cfg["color_source"] == "pack" else "#CBD5E1"))
        self._btn_as.config(text=("Khối nền màu" if cfg["active_style"] == "pill" else "Chỉ đổi màu chữ"))
        self._btn_md.config(text=("Trong suốt" if cfg["mode"] == "karaoke" else "Nền mờ"))
        self._btn_th.config(text=("Viền tối" if cfg["theme"] == "dark" else "Viền sáng"))
        self._lbl_alpha.config(text=f"{int(round(cfg['alpha'] * 100))}%")
        self._lbl_font.config(text=f"{cfg['font_size']} pt")
        self._lbl_width.config(text=f"{self.app.root.winfo_width()} px")
        self._lbl_height.config(text=f"{self.app.base_height} px")
        off = self.app._current_offset()
        sign = "+" if off >= 0 else ""
        self._lbl_offset.config(text=f"{sign}{off:.1f}s")
        self._btn_lines.config(text=f"{cfg['lines_count']} dòng")
        auto_on = bool(cfg.get("auto_height", True))
        self._btn_auto_h.config(
            text=("Tự giãn chiều cao: BẬT" if auto_on else "Tự giãn chiều cao: TẮT"),
            bg=("#15803D" if auto_on else "#1E293B"),
            fg=("#FFFFFF" if auto_on else "#CBD5E1")
        )

    # -- Tab 4: Universal Music Apps & Lyric Sources --
    def _build_sources_tab(self):
        pad = tk.Frame(self.tab_sources, bg="#0B1120", padx=16, pady=12)
        pad.pack(fill="both", expand=True)

        bcfg = {"bg": "#1E293B", "fg": "#F8FAFC", "activebackground": "#334155", "activeforeground": "#4ADE80", "relief": "flat", "bd": 0, "padx": 10, "pady": 5, "font": ("Segoe UI", 8, "bold"), "cursor": "hand2"}

        self.lbl_now_playing = tk.Label(
            pad, text="Đang chờ phát nhạc từ bất kỳ ứng dụng nào...",
            bg="#0F172A", fg="#4ADE80", font=("Segoe UI", 9, "bold"),
            padx=12, pady=8, anchor="w", justify="left"
        )
        self.lbl_now_playing.pack(fill="x", pady=(0, 10))

        tk.Label(pad, text="Nguồn tải lời bài hát (hỗ trợ cả Trung Quốc không cần VPN):", bg="#0B1120", fg="#4ADE80", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        r_ls = tk.Frame(pad, bg="#0B1120")
        r_ls.pack(fill="x", pady=(4, 10))
        self._ls_btns = {}
        for key, lbl in (
            ("auto", "Tự động (Thông minh)"),
            ("netease", "Ưu tiên Trung Quốc (网易云)"),
            ("lrclib", "Ưu tiên Quốc tế (LRCLIB)"),
        ):
            b = tk.Button(r_ls, text=lbl, command=lambda k=key: self._set_lyric_source(k), **bcfg)
            b.pack(side="left", padx=(0, 6))
            self._ls_btns[key] = b

        hdr_apps = tk.Frame(pad, bg="#0B1120")
        hdr_apps.pack(fill="x", pady=(4, 4))
        tk.Label(hdr_apps, text="Chọn ứng dụng phát nhạc muốn đồng bộ:", bg="#0B1120", fg="#4ADE80", font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Button(hdr_apps, text="↻ Quét lại", command=self._refresh_sources_tab, **bcfg).pack(side="right")

        self.apps_box = tk.Frame(pad, bg="#0F172A", padx=10, pady=8)
        self.apps_box.pack(fill="both", expand=True)

        bot = tk.Frame(pad, bg="#0B1120")
        bot.pack(fill="x", pady=(10, 0))
        tk.Label(
            bot,
            text="Hỗ trợ: Spotify • 汽水音乐 • 网易云 • QQ音乐 • 酷狗 • YouTube • Zing MP3 • Bilibili • Apple Music • VLC / PotPlayer / WMP",
            bg="#0B1120", fg="#94A3B8", font=("Segoe UI", 8), wraplength=420, justify="left", anchor="w"
        ).pack(side="left")
        tk.Button(
            bot, text="📂 Thư mục local_lyrics", command=self._open_local_lyrics,
            bg="#15803D", fg="#FFFFFF", relief="flat", padx=10, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2"
        ).pack(side="right")

        self._refresh_sources_tab()

    def _set_lyric_source(self, src):
        self.app.config["lyric_source"] = src
        self.app._save_config()
        self.app.refetch_current_track()
        self._refresh_sources_tab()

    def _select_player_filter(self, app_id):
        self.app.config["player_filter"] = app_id
        self.app._save_config()
        self.app._show_toast("Nguồn nhạc: Tự động (Mọi app)" if app_id == "auto" else "Đã khóa nguồn nhạc", 1.5)
        self._refresh_sources_tab()

    def _open_local_lyrics(self):
        os.makedirs(LOCAL_LYRICS_DIR, exist_ok=True)
        try:
            if IS_WINDOWS:
                os.startfile(LOCAL_LYRICS_DIR)
            else:
                subprocess.Popen(["xdg-open", LOCAL_LYRICS_DIR])
        except Exception:
            pass

    def _refresh_sources_tab(self):
        if not hasattr(self, "apps_box") or not self.win.winfo_exists():
            return
        cfg = self.app.config
        cur_ls = cfg.get("lyric_source", "auto")
        for k, b in self._ls_btns.items():
            b.config(bg=("#15803D" if k == cur_ls else "#1E293B"), fg=("#FFFFFF" if k == cur_ls else "#CBD5E1"))

        if self.app.track_title:
            prov = self.app.lyric_provider or "Đang tìm"
            src_app = self.app.active_app_name or "Trình phát"
            self.lbl_now_playing.config(
                text=f"♪ {self.app.track_title}" + (f" — {self.app.track_artist}" if self.app.track_artist else "") +
                     f"   |   App: {src_app}   |   Lời: {prov}"
            )
        else:
            self.lbl_now_playing.config(text="Chưa có bài nhạc đang phát — hãy mở nhạc ở bất kỳ ứng dụng hoặc trình duyệt nào.")

        for w in self.apps_box.winfo_children():
            w.destroy()

        cur_filter = cfg.get("player_filter", "auto")
        is_auto = (cur_filter == "auto")
        tk.Button(
            self.apps_box,
            text=("✓ Tự động bắt mọi ứng dụng đang phát (Khuyên dùng)" if is_auto else "○ Tự động bắt mọi ứng dụng đang phát"),
            command=lambda: self._select_player_filter("auto"),
            bg=("#15803D" if is_auto else "#1E293B"),
            fg=("#FFFFFF" if is_auto else "#E2E8F0"),
            relief="flat", bd=0, padx=10, pady=6, anchor="w", font=("Segoe UI", 8, "bold"), cursor="hand2"
        ).pack(fill="x", pady=(0, 6))

        sessions = list(self.app.detected_sessions)
        if not sessions:
            tk.Label(
                self.apps_box,
                text="Hiện chưa phát hiện trình phát nhạc nào đang mở.\nKhi bạn mở 汽水音乐, Spotify, YouTube, Zing MP3, VLC... chúng sẽ hiện tại đây để chọn.",
                bg="#0F172A", fg="#94A3B8", font=("Segoe UI", 8), justify="left", anchor="w", pady=8
            ).pack(fill="x")
            return

        for s in sessions[:6]:
            aid = s.get("appId") or ""
            aname = s.get("appName") or aid
            st = "▶" if s.get("status") == "Playing" else "⏸"
            ttl = (s.get("title") or "")[:36]
            selected = (cur_filter == aid)
            tk.Button(
                self.apps_box,
                text=f"{'✓' if selected else '○'}  {st}  {aname}   —   {ttl}",
                command=lambda a=aid: self._select_player_filter(a),
                bg=("#16A34A" if selected else "#1E293B"),
                fg=("#FFFFFF" if selected else "#CBD5E1"),
                relief="flat", bd=0, padx=10, pady=5, anchor="w", font=("Segoe UI", 8), cursor="hand2"
            ).pack(fill="x", pady=2)

    # -- Live Gallery Animation Loop --
    def _animate_previews(self):
        if not self.win.winfo_exists():
            return
        self._frame_tick += 1

        # 1. Animate sprites in Pack cards
        if self._frame_tick % 3 == 0:
            for pid, info in list(self._card_imgs.items()):
                frames = info["frames"]
                if frames:
                    fr = frames[(self._frame_tick // 3) % len(frames)]
                    try:
                        info["label"].config(image=fr)
                    except Exception:
                        pass

        # 2. Animate Tab 2 live preview canvas (3D + line transition + word sweep + selected mascot!)
        try:
            pcw = self.preview_canvas.winfo_width()
            pch = self.preview_canvas.winfo_height()
            if pcw > 80 and pch > 40:
                now = time.monotonic()
                elapsed_total = now - self._demo_start
                line_period = 2.6
                idx = int(elapsed_total // line_period) % len(self._demo_lines)
                line_elapsed = elapsed_total % line_period
                cur_line = self._demo_lines[idx]
                prev_line = self._demo_lines[idx - 1].text if idx > 0 else "♪ ..."
                next_line = self._demo_lines[idx + 1].text if idx + 1 < len(self._demo_lines) else "♪ ..."
                rows = [(prev_line, False), (cur_line.text, True), (next_line, False)]

                cfg = self.app.config
                pack_meta = self.app.packs.catalog.get(cfg["mascot_pack"], {})
                pal = get_palette(cfg["theme"], cfg["active_style"], cfg["color_source"], pack_meta.get("palette"))

                y_off, c_ratio, sz_bump, _ = compute_line_anim_state(cfg["line_anim"], line_elapsed)
                # Build synthetic current time inside line for smooth word sweep
                sim_t = cur_line.time_sec + min(line_elapsed, 2.2)
                w_toks, w_idx, w_sep = compute_word_states(self._demo_lines, idx, sim_t)

                sp_img, sp_w, sp_h, sp_anc, sp_yoff, sp_hop = None, 0, 0, "pill_top", 2, 0
                if cfg["mascot_enabled"]:
                    bundle = self.app.packs.get_pack_sprites(self.app.root, cfg["mascot_pack"], cfg["mascot_scale"])
                    if bundle:
                        frames = bundle["dance"]
                        fps = max(1, int(pack_meta.get("fps_dance", 8)))
                        sp_img = frames[int(now * fps) % len(frames)]
                        sp_w, sp_h = bundle["w"], bundle["h"]
                        sp_anc = cfg["mascot_anchor"] or pack_meta.get("anchor", "pill_top")
                        sp_yoff = int(pack_meta.get("y_offset", 2))
                        sp_hop = int(round(max(0.0, math.sin(min(1.0, line_elapsed / 0.28) * math.pi)) * 7))

                self._demo_renderer.render_scene(
                    self.app.root, self.preview_canvas, pcw, pch, rows,
                    pal, cfg, sprite_img=sp_img, sprite_w=sp_w, sprite_h=sp_h,
                    sprite_anchor=sp_anc, sprite_y_off=sp_yoff, sprite_hop=sp_hop,
                    word_tokens=w_toks, active_word_idx=w_idx, word_sep=w_sep,
                    line_y_off=y_off, char_ratio=c_ratio, size_bump=sz_bump
                )
        except Exception:
            pass

        self._preview_timer = self.win.after(45, self._animate_previews)

    def close(self):
        if self._preview_timer:
            try:
                self.win.after_cancel(self._preview_timer)
            except Exception:
                pass
            self._preview_timer = None
        try:
            self.win.unbind_all("<MouseWheel>")
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        self.app.gallery_win = None


# ---------------------------------------------------------------------------
# Main GUI Application
# ---------------------------------------------------------------------------

class LyricFloatApp:
    def __init__(self):
        enable_dpi_awareness()
        self.config = self._load_config()
        self.event_q = queue.Queue()

        # Playback state
        self.track_key = None
        self.track_title = ""
        self.track_artist = ""
        self.track_duration = 0.0
        self.track_status = "Stopped"
        self.has_session = False
        self.play_pos = 0.0
        self.last_mono = time.monotonic()
        self.last_raw_pos = -1.0
        self.detected_sessions = []
        self.active_app_id = ""
        self.active_app_name = ""
        self.active_source_kind = "gsmtc"
        self.lyric_provider = ""

        # Lyrics & animation state
        self.synced_lines = []
        self.plain_text = ""
        self.lyrics_status = "idle"
        self.fetch_gen = 0
        self.demo_active = False
        self.last_active_idx = -99
        self.line_enter_mono = time.monotonic()

        # UI state
        self.locked = False
        self.hidden = False
        self.resize_mode = False
        self._was_locked_before_resize = False
        self.base_height = int(self.config.get("height", DEFAULT_CONFIG["height"]))
        self.bottom_anchor_y = None
        self.toast_text = ""
        self.toast_until = 0.0
        self.last_render_sig = None
        self.gallery_win = None
        self._drag_origin = None
        self._resize_edge = None

        # Borderless lyric window
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self._apply_initial_geometry()

        self.renderer = LyricSceneRenderer()
        self.packs = PackManager(PACKS_DIR)
        self.packs.scan()
        self._shuffle_bag = []
        if self.config["mascot_pack"] not in self.packs.catalog and self.packs.order:
            self.config["mascot_pack"] = self.packs.order[0]

        self._build_lyric_ui()
        self._build_context_menu()
        self._apply_visual_mode()
        self._apply_alpha()
        self.root.update_idletasks()
        apply_overlay_exstyle(self.root, click_through=False, toolwindow=True)

        # Start workers
        self.watcher = MediaWatcherThread(self.event_q)
        self.watcher.start()
        self.tray = TrayHelperThread(self.event_q)
        self.tray.start()
        self.hotkeys = GlobalHotkeyThread(self.event_q)
        self.hotkeys.start()

        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)
        atexit.register(self._cleanup)
        self._tick()

    def _load_config(self):
        cfg = dict(DEFAULT_CONFIG)
        cfg["track_offsets"] = {}
        if os.path.isfile(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("track_offsets"), dict):
                        cfg["track_offsets"] = loaded["track_offsets"]
                    if int(loaded.get("schema", 1)) >= 5:
                        cfg.update(loaded)
                    else:
                        # Upgrade older configs cleanly to v5 defaults while keeping user prefs
                        for k in ("mode", "theme", "active_style", "font_size", "lines_count"):
                            if k in loaded:
                                cfg[k] = loaded[k]
                        cfg["schema"] = CONFIG_SCHEMA
            except Exception:
                pass
        return cfg

    def _save_config(self):
        try:
            self.config["schema"] = CONFIG_SCHEMA
            cur_w = int(self.root.winfo_width())
            cur_x = int(self.root.winfo_x())
            base_h = max(84, int(self.base_height))
            if self.bottom_anchor_y is not None:
                base_y = max(8, int(self.bottom_anchor_y - base_h))
            else:
                base_y = int(self.root.winfo_y())
            self.config["x"] = cur_x
            self.config["y"] = base_y
            self.config["width"] = cur_w
            self.config["height"] = base_h
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _apply_initial_geometry(self):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        if self.config.get("x") is None or self.config.get("y") is None:
            x, y, w, h = compute_corner_geometry(sw, sh, self.config["width"], self.config["height"])
        else:
            w = max(230, min(int(self.config["width"]), sw - 20))
            h = max(84, min(int(self.config["height"]), sh - 40))
            x = max(4, min(int(self.config["x"]), sw - w - 4))
            y = max(10, min(int(self.config["y"]), sh - h - 4))
        self.base_height = h
        self.bottom_anchor_y = y + h
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def reset_to_corner(self):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x, y, w, h = compute_corner_geometry(sw, sh, DEFAULT_CONFIG["width"], DEFAULT_CONFIG["height"])
        self.config["font_size"] = DEFAULT_CONFIG["font_size"]
        self.base_height = h
        self.bottom_anchor_y = y + h
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.update_idletasks()
        self._save_config()
        self.force_redraw()

    def force_redraw(self):
        self.last_render_sig = None
        self._render_lyrics()

    def trigger_line_anim_preview(self):
        self.line_enter_mono = time.monotonic()
        self.force_redraw()

    def reload_packs(self):
        self.packs.scan()
        self._shuffle_bag = []
        if self.config["mascot_pack"] not in self.packs.catalog and self.packs.order:
            self.config["mascot_pack"] = self.packs.order[0]
        self.force_redraw()

    # ------------------------------------------------------------------
    # Borderless Canvas & Context Menu
    # ------------------------------------------------------------------

    def _build_lyric_ui(self):
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bd=0, cursor="fleur")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", self._on_hover_motion)
        self.canvas.bind("<Button-1>", self._start_drag_or_resize)
        self.canvas.bind("<B1-Motion>", self._on_drag_or_resize)
        self.canvas.bind("<ButtonRelease-1>", self._end_drag_or_resize)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Button-3>", self._show_context_menu)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Configure>", lambda _e: self.force_redraw())
        self.root.bind("<Escape>", lambda _e: self.exit_resize_mode() if self.resize_mode else None)
        self.root.bind("<Return>", lambda _e: self.exit_resize_mode() if self.resize_mode else None)

    def _build_context_menu(self):
        self.ctx_menu = tk.Menu(
            self.root, tearoff=0,
            bg="#0F172A", fg="#F8FAFC",
            activebackground="#15803D", activeforeground="#FFFFFF",
            font=("Segoe UI", 9), bd=0
        )
        self.ctx_menu.add_command(label="Ẩn lời nhạc (bấm ♪ Taskbar để bật lại)", command=self.toggle_hide)
        self.ctx_menu.add_command(label="Chỉnh kích cỡ khung (kéo viền)", command=self.toggle_resize_mode)
        self.ctx_menu.add_command(label="Kho nhân vật & hoạt ảnh...", command=self.open_gallery_window)
        self.ctx_menu.add_command(label="Nguồn nhạc & Lời (Mọi app)...", command=self.open_sources_tab)
        self.ctx_menu.add_command(label="Khóa xuyên chuột hoàn toàn", command=self.toggle_lock)
        self.ctx_menu.add_command(label="Tìm lời / Nạp file .lrc...", command=self.open_search_dialog)
        self.ctx_menu.add_separator()
        self.ctx_menu.add_command(label="Bật / Tắt tự giãn chiều cao", command=self.toggle_auto_height)
        self.ctx_menu.add_command(label="🎲 Đổi ngẫu nhiên nhân vật ngay", command=self.roll_random_pack)
        self.ctx_menu.add_command(label="🎲 Tự đổi khi sang bài mới: BẬT", command=self.toggle_random_mascot)
        self._ctx_rnd_idx = self.ctx_menu.index("end")
        self.ctx_menu.add_command(label="Đổi nhân vật tiếp theo", command=self.next_pack)
        self.ctx_menu.add_command(label="Bật / Tắt nhân vật pixel", command=self.toggle_mascot)
        self.ctx_menu.add_command(label="Đổi kiểu chữ 3D", command=self.cycle_3d)
        self.ctx_menu.add_command(label="Đưa về góc nhỏ mặc định", command=self.reset_to_corner)
        self.ctx_menu.add_separator()
        self.ctx_menu.add_command(label="Thoát LyricFloat", command=self.quit_app)

    def _show_context_menu(self, event):
        if self.locked and not self.resize_mode:
            return
        try:
            rnd_on = bool(self.config.get("random_mascot_on_track", True))
            self.ctx_menu.entryconfigure(
                self._ctx_rnd_idx,
                label=f"🎲 Tự đổi khi sang bài mới: {'BẬT' if rnd_on else 'TẮT'}"
            )
        except Exception:
            pass
        try:
            self.ctx_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.ctx_menu.grab_release()

    def _detect_resize_edge(self, x, y):
        if not (self.resize_mode or self.config["mode"] == "card"):
            return None
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        m = 11
        on_l = x <= m
        on_r = x >= cw - m
        on_t = y <= m
        on_b = y >= ch - m
        if on_t and on_l:
            return "nw"
        if on_t and on_r:
            return "ne"
        if on_b and on_l:
            return "sw"
        if on_b and on_r:
            return "se"
        if on_l:
            return "w"
        if on_r:
            return "e"
        if on_t:
            return "n"
        if on_b:
            return "s"
        return None

    def _cursor_for_edge(self, edge):
        if IS_WINDOWS:
            mapping = {
                "nw": "size_nw_se", "se": "size_nw_se",
                "ne": "size_ne_sw", "sw": "size_ne_sw",
                "w": "size_we", "e": "size_we",
                "n": "size_ns", "s": "size_ns",
            }
        else:
            mapping = {
                "nw": "top_left_corner", "se": "bottom_right_corner",
                "ne": "top_right_corner", "sw": "bottom_left_corner",
                "w": "sb_h_double_arrow", "e": "sb_h_double_arrow",
                "n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
            }
        return mapping.get(edge, "fleur")

    def _on_hover_motion(self, event):
        if self.locked and not self.resize_mode:
            return
        if self.resize_mode:
            tags = self.canvas.gettags("current")
            if "resize_done" in tags:
                self.canvas.configure(cursor="hand2")
                return
        edge = self._detect_resize_edge(event.x, event.y)
        self.canvas.configure(cursor=self._cursor_for_edge(edge))

    def _on_double_click(self, event):
        if self.locked and not self.resize_mode:
            return
        self.toggle_resize_mode()

    def _on_mouse_wheel(self, event):
        if self.locked and not self.resize_mode:
            return
        delta = 1 if event.delta > 0 else -1
        if event.state & 0x0004:  # Ctrl + Scroll => font size
            self.adjust_font(delta)
        elif event.state & 0x0001:  # Shift + Scroll => box width
            self.adjust_box_width(delta * 24)

    def _start_drag_or_resize(self, event):
        if self.locked and not self.resize_mode:
            return
        if self.resize_mode:
            # Check "✓ Xong" button hit
            cw = self.canvas.winfo_width()
            if (cw - 60) <= event.x <= (cw - 5) and 3 <= event.y <= 26:
                self.exit_resize_mode()
                return
        edge = self._detect_resize_edge(event.x, event.y)
        self._resize_edge = edge
        self._drag_origin = (
            event.x_root, event.y_root,
            self.root.winfo_x(), self.root.winfo_y(),
            self.root.winfo_width(), self.root.winfo_height()
        )

    def _on_drag_or_resize(self, event):
        if (self.locked and not self.resize_mode) or not self._drag_origin:
            return
        sx, sy, wx, wy, ww, wh = self._drag_origin
        dx = event.x_root - sx
        dy = event.y_root - sy
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()

        if not self._resize_edge:
            nx = max(0, min(wx + dx, sw - ww))
            ny = max(0, min(wy + dy, sh - wh))
            self.root.geometry(f"+{nx}+{ny}")
            self.bottom_anchor_y = ny + wh
            return

        min_w, min_h = 220, 76
        max_w, max_h = sw - 16, sh - 60
        nx, ny, nw, nh = wx, wy, ww, wh
        edge = self._resize_edge

        if "e" in edge:
            nw = max(min_w, min(max_w, ww + dx))
        if "s" in edge:
            nh = max(min_h, min(max_h, wh + dy))
        if "w" in edge:
            nw = max(min_w, min(max_w, ww - dx))
            nx = wx + (ww - nw)
        if "n" in edge:
            nh = max(min_h, min(max_h, wh - dy))
            ny = wy + (wh - nh)

        self.base_height = nh
        self.bottom_anchor_y = ny + nh
        self.root.geometry(f"{int(nw)}x{int(nh)}+{int(nx)}+{int(ny)}")
        self.last_render_sig = None

    def _end_drag_or_resize(self, _event):
        if self._drag_origin:
            self._drag_origin = None
            self._resize_edge = None
            self.bottom_anchor_y = self.root.winfo_y() + self.root.winfo_height()
            if self.resize_mode or self.config["mode"] == "card":
                self.base_height = self.root.winfo_height()
            self._save_config()
            self.force_redraw()

    def toggle_resize_mode(self):
        if self.resize_mode:
            self.exit_resize_mode()
        else:
            self.enter_resize_mode()

    def enter_resize_mode(self):
        if self.hidden:
            self.toggle_hide()
        self.resize_mode = True
        self._was_locked_before_resize = self.locked
        if self.locked:
            self.locked = False
            apply_overlay_exstyle(self.root, click_through=False, toolwindow=True)
        if IS_WINDOWS:
            try:
                self.root.wm_attributes("-transparentcolor", "")
            except Exception:
                pass
        self.root.configure(bg="#0F172A")
        self.canvas.configure(bg="#0F172A")
        try:
            self.root.attributes("-alpha", 0.80)
        except Exception:
            pass
        self.root.attributes("-topmost", True)
        self.root.focus_force()
        self.force_redraw()

    def exit_resize_mode(self):
        if not self.resize_mode:
            return
        self.resize_mode = False
        self.base_height = max(76, self.root.winfo_height())
        self.bottom_anchor_y = self.root.winfo_y() + self.root.winfo_height()
        self._save_config()
        if self._was_locked_before_resize:
            self.locked = True
            self._was_locked_before_resize = False
        self._apply_visual_mode()
        apply_overlay_exstyle(self.root, click_through=self.locked, toolwindow=True)
        self._show_toast(f"Đã lưu khung {self.root.winfo_width()}×{self.base_height} px", 1.5)

    def toggle_auto_height(self):
        self.config["auto_height"] = not bool(self.config.get("auto_height", True))
        self._save_config()
        if not self.config["auto_height"] and self.bottom_anchor_y is not None:
            cur_w = self.root.winfo_width()
            cur_x = self.root.winfo_x()
            bh = max(76, int(self.base_height))
            ny = max(8, int(self.bottom_anchor_y - bh))
            self.root.geometry(f"{cur_w}x{bh}+{cur_x}+{ny}")
        self.force_redraw()
        self._show_toast("Tự giãn chiều cao: BẬT" if self.config["auto_height"] else "Tự giãn chiều cao: TẮT", 1.4)

    def adjust_box_height(self, delta):
        sh = self.root.winfo_screenheight()
        cur_w = self.root.winfo_width()
        cur_x = self.root.winfo_x()
        cur_h = self.root.winfo_height()
        if self.bottom_anchor_y is None:
            self.bottom_anchor_y = self.root.winfo_y() + cur_h
        nh = max(76, min(self.base_height + delta, sh - 80))
        self.base_height = nh
        ny = max(8, int(self.bottom_anchor_y - nh))
        self.root.geometry(f"{cur_w}x{nh}+{cur_x}+{ny}")
        self.root.update_idletasks()
        self._save_config()
        self.force_redraw()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _apply_alpha(self):
        a = max(0.20, min(1.0, float(self.config["alpha"])))
        self.config["alpha"] = round(a, 2)
        try:
            self.root.attributes("-alpha", a)
        except Exception:
            pass

    def _get_current_palette(self):
        pm = self.packs.catalog.get(self.config["mascot_pack"], {})
        return get_palette(self.config["theme"], self.config["active_style"], self.config["color_source"], pm.get("palette"))

    def _apply_visual_mode(self):
        if self.resize_mode:
            self.force_redraw()
            return
        mode = self.config["mode"]
        pal = self._get_current_palette()
        if mode == "karaoke":
            if IS_WINDOWS:
                try:
                    self.root.wm_attributes("-transparentcolor", KEY_COLOR)
                except Exception:
                    pass
            self.root.configure(bg=KEY_COLOR)
            self.canvas.configure(bg=KEY_COLOR)
        else:
            bg = pal["card_bg"]
            if IS_WINDOWS:
                try:
                    self.root.wm_attributes("-transparentcolor", "")
                except Exception:
                    pass
            self.root.configure(bg=bg)
            self.canvas.configure(bg=bg)
        self._apply_alpha()
        self.force_redraw()

    def _show_toast(self, text, duration=1.5):
        self.toast_text = text
        self.toast_until = time.monotonic() + duration
        self.force_redraw()

    def toggle_lock(self):
        self.locked = not self.locked
        apply_overlay_exstyle(self.root, click_through=self.locked, toolwindow=True)
        self.root.attributes("-topmost", True)
        self._show_toast("Đã khóa xuyên chuột" if self.locked else "Đã mở khóa (kéo chữ để di chuyển)", 1.5)
        if not self.locked:
            self._save_config()

    def toggle_hide(self):
        self.hidden = not self.hidden
        if self.hidden:
            self.root.withdraw()
        else:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self._apply_alpha()
            apply_overlay_exstyle(self.root, click_through=self.locked, toolwindow=True)

    def select_pack(self, pack_id):
        if pack_id in self.packs.catalog:
            self.config["mascot_pack"] = pack_id
            self.config["mascot_enabled"] = True
            self._save_config()
            self._apply_visual_mode()
            self._show_toast(f"Nhân vật: {self.packs.catalog[pack_id]['name']}", 1.4)

    def next_pack(self):
        if not self.packs.order:
            return
        cur = self.config["mascot_pack"]
        idx = (self.packs.order.index(cur) + 1) % len(self.packs.order) if cur in self.packs.order else 0
        self.select_pack(self.packs.order[idx])

    def _pick_random_pack_id(self):
        """Shuffle-bag randomizer: visits every pack once in random order before repeating."""
        valid = list(self.packs.order)
        if not valid:
            return None
        if len(valid) == 1:
            return valid[0]
        cur = self.config.get("mascot_pack")
        self._shuffle_bag = [p for p in self._shuffle_bag if p in self.packs.catalog]
        if not self._shuffle_bag:
            pool = [p for p in valid if p != cur]
            random.shuffle(pool)
            self._shuffle_bag = pool
        # Guard against picking the exact same pack back-to-back across bag boundaries
        if self._shuffle_bag[-1] == cur and len(self._shuffle_bag) > 1:
            self._shuffle_bag[0], self._shuffle_bag[-1] = self._shuffle_bag[-1], self._shuffle_bag[0]
        return self._shuffle_bag.pop()

    def roll_random_pack(self, from_track_change=False):
        pid = self._pick_random_pack_id()
        if not pid:
            return None
        self.config["mascot_pack"] = pid
        if not from_track_change:
            self.config["mascot_enabled"] = True
        self._save_config()
        self._apply_visual_mode()
        name = self.packs.catalog[pid]["name"]
        self._show_toast(f"🎲 {name}", 1.6)
        if self.gallery_win and self.gallery_win.win.winfo_exists():
            try:
                self.gallery_win._populate_pack_cards()
                self.gallery_win._refresh_style_tab()
            except Exception:
                pass
        return pid

    def toggle_random_mascot(self):
        cur = bool(self.config.get("random_mascot_on_track", True))
        self.config["random_mascot_on_track"] = not cur
        self._save_config()
        state_lbl = "BẬT (tự đổi mỗi bài mới)" if self.config["random_mascot_on_track"] else "TẮT (giữ cố định)"
        self._show_toast(f"🎲 Đổi ngẫu nhiên: {state_lbl}", 1.8)

    def toggle_mascot(self):
        self.config["mascot_enabled"] = not self.config["mascot_enabled"]
        self._save_config()
        self.force_redraw()
        self._show_toast("Bật nhân vật pixel" if self.config["mascot_enabled"] else "Tắt nhân vật pixel", 1.3)

    def cycle_3d(self):
        keys = [k for k, _l, _t in STYLE_3D_LABELS]
        cur = self.config["text_3d"]
        nxt = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else keys[0]
        self.config["text_3d"] = nxt
        self._save_config()
        self.force_redraw()
        label = dict((k, l) for k, l, _t in STYLE_3D_LABELS)[nxt]
        self._show_toast(f"Kiểu chữ: {label}", 1.4)

    def toggle_mode(self):
        self.config["mode"] = "card" if self.config["mode"] == "karaoke" else "karaoke"
        self._apply_visual_mode()
        self._save_config()
        self._show_toast("Không nền" if self.config["mode"] == "karaoke" else "Nền mờ", 1.3)

    def toggle_theme(self):
        self.config["theme"] = "light" if self.config["theme"] == "dark" else "dark"
        self._apply_visual_mode()
        self._save_config()
        self._show_toast("Viền sáng" if self.config["theme"] == "light" else "Viền tối", 1.3)

    def toggle_highlight_style(self):
        self.config["active_style"] = "text" if self.config["active_style"] == "pill" else "pill"
        self._save_config()
        self.force_redraw()
        self._show_toast("Khối nền màu" if self.config["active_style"] == "pill" else "Chỉ đổi màu chữ", 1.3)

    def adjust_alpha(self, delta):
        self.config["alpha"] = max(0.20, min(1.0, self.config["alpha"] + delta))
        self._apply_alpha()
        self._save_config()
        self._show_toast(f"Độ rõ: {int(round(self.config['alpha'] * 100))}%", 1.1)

    def adjust_font(self, delta):
        self.config["font_size"] = max(8, min(28, int(self.config["font_size"]) + delta))
        self._save_config()
        self.force_redraw()
        self._show_toast(f"Cỡ chữ: {self.config['font_size']}", 1.1)

    def adjust_box_width(self, delta):
        sw = self.root.winfo_screenwidth()
        cur_w = self.root.winfo_width()
        cur_h = self.root.winfo_height()
        nw = max(220, min(cur_w + delta, sw - 20))
        nx = max(4, min(self.root.winfo_x() + (cur_w - nw), sw - nw - 4))
        self.root.geometry(f"{nw}x{cur_h}+{nx}+{self.root.winfo_y()}")
        self.root.update_idletasks()
        self._save_config()
        self.force_redraw()

    def cycle_lines(self):
        order = [1, 3, 5]
        cur = int(self.config["lines_count"])
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else 3
        self.config["lines_count"] = nxt
        self._save_config()
        self.force_redraw()
        self._show_toast(f"Hiển thị: {nxt} dòng", 1.1)

    def _current_offset(self):
        if not self.track_key:
            return 0.0
        return float(self.config["track_offsets"].get(self.track_key, 0.0))

    def adjust_offset(self, delta):
        if not self.track_key:
            return
        nxt = round(self._current_offset() + delta, 2)
        self.config["track_offsets"][self.track_key] = nxt
        self._save_config()
        sign = "+" if nxt >= 0 else ""
        self._show_toast(f"Bù nhịp: {sign}{nxt:.1f}s", 1.2)

    def open_gallery_window(self, tab_index=None):
        if self.gallery_win and self.gallery_win.win.winfo_exists():
            try:
                if tab_index is not None:
                    self.gallery_win.nb.select(tab_index)
                    if tab_index == 3:
                        self.gallery_win._refresh_sources_tab()
                self.gallery_win.win.lift()
                self.gallery_win.win.focus_force()
            except Exception:
                pass
            return
        self.gallery_win = GalleryWindow(self)
        if tab_index is not None:
            try:
                self.gallery_win.nb.select(tab_index)
            except Exception:
                pass

    def open_sources_tab(self):
        self.open_gallery_window(tab_index=3)

    def refetch_current_track(self):
        if not self.track_title:
            return
        self._start_lyrics_fetch(
            self.track_key, self.track_title, self.track_artist,
            self.track_duration, use_cache=False
        )

    def _handle_action(self, action):
        dispatch = {
            "toggle_lock": self.toggle_lock,
            "toggle_hide": self.toggle_hide,
            "alpha_up": lambda: self.adjust_alpha(0.08),
            "alpha_down": lambda: self.adjust_alpha(-0.08),
            "toggle_mode": self.toggle_mode,
            "toggle_mascot": self.toggle_mascot,
            "next_pack": self.next_pack,
            "random_pack": self.roll_random_pack,
            "toggle_random_mascot": self.toggle_random_mascot,
            "cycle_3d": self.cycle_3d,
            "offset_minus": lambda: self.adjust_offset(-0.5),
            "offset_plus": lambda: self.adjust_offset(0.5),
            "open_gallery": self.open_gallery_window,
            "open_sources": self.open_sources_tab,
            "toggle_resize": self.toggle_resize_mode,
            "open_search": self.open_search_dialog,
            "reset_corner": self.reset_to_corner,
            "quit_app": self.quit_app,
        }
        fn = dispatch.get(action)
        if fn:
            fn()

    # ------------------------------------------------------------------
    # Media & Lyrics sync
    # ------------------------------------------------------------------

    def _pick_session_from_list(self, sessions):
        if not sessions:
            return None
        filt = self.config.get("player_filter", "auto")
        if filt and filt != "auto":
            for s in sessions:
                if s.get("appId") == filt:
                    return s
        ranked = sorted(
            sessions,
            key=lambda s: (
                1 if s.get("status") == "Playing" else 0,
                int(s.get("priority") or 5),
                1 if s.get("sourceKind") == "gsmtc" else 0,
            ),
            reverse=True,
        )
        return ranked[0]

    def _handle_media(self, msg):
        if not msg.get("ok"):
            return

        if isinstance(msg.get("sessions"), list):
            sessions = msg["sessions"]
            self.detected_sessions = sessions
            chosen = self._pick_session_from_list(sessions)
        elif msg.get("hasSession"):
            chosen = msg
            self.detected_sessions = [msg]
        else:
            chosen = None
            self.detected_sessions = []

        if not chosen:
            if not self.demo_active:
                self.has_session = False
                self.track_status = "Stopped"
            return

        app_id = chosen.get("appId") or ""
        app_name = chosen.get("appName") or "Trình phát nhạc"
        src_kind = chosen.get("sourceKind") or "gsmtc"
        raw_title, raw_artist = parse_track_metadata(
            chosen.get("title") or "",
            chosen.get("artist") or "",
            chosen.get("album") or "",
            app_id=app_id,
            app_name=app_name,
        )
        if not raw_title:
            return
        if self.demo_active and chosen.get("status") == "Playing":
            self.demo_active = False
        if self.demo_active:
            return

        self.has_session = True
        self.active_app_id = app_id
        self.active_app_name = app_name
        self.active_source_kind = src_kind
        status = chosen.get("status") or "Unknown"
        dur = float(chosen.get("duration") or 0.0)
        raw_pos = float(chosen.get("position") or 0.0)
        eff_pos = compute_effective_position(chosen)
        new_key = make_track_key(raw_artist, raw_title)

        if new_key != self.track_key:
            self.track_key = new_key
            self.track_title = raw_title
            self.track_artist = raw_artist
            self.track_duration = dur
            self.track_status = status
            self.play_pos = 0.0 if src_kind == "window_title" else eff_pos
            self.last_raw_pos = raw_pos
            self.last_mono = time.monotonic()
            self.last_active_idx = -99
            if self.config.get("mascot_enabled", True) and self.config.get("random_mascot_on_track", True) and len(self.packs.order) > 1:
                self.roll_random_pack(from_track_change=True)
            self._start_lyrics_fetch(new_key, raw_title, raw_artist, dur)
            if self.gallery_win and self.gallery_win.win.winfo_exists():
                self.gallery_win._refresh_sources_tab()
        else:
            prev_status = self.track_status
            self.track_status = status
            self.track_duration = dur if dur > 0 else self.track_duration
            if src_kind == "gsmtc":
                if status != "Playing":
                    self.play_pos = eff_pos
                else:
                    if prev_status != "Playing" or abs(eff_pos - self.play_pos) > 1.3 or abs(raw_pos - self.last_raw_pos) > 1.8:
                        self.play_pos = eff_pos
                self.last_raw_pos = raw_pos
            self.last_mono = time.monotonic()

    def _start_lyrics_fetch(self, track_key, title, artist, duration, use_cache=True):
        self.fetch_gen += 1
        gen = self.fetch_gen
        self.synced_lines = []
        self.plain_text = ""
        self.lyric_provider = ""
        self.lyrics_status = "loading"
        self.force_redraw()

        local_hit = find_local_lrc(title, artist)
        if local_hit:
            self._apply_lyric_data(local_hit)
            return

        if use_cache:
            cached = load_cache(track_key)
            if cached:
                self._apply_lyric_data(cached)
                return

        lsrc = self.config.get("lyric_source", "auto")
        aid = self.active_app_id
        aname = self.active_app_name

        def worker():
            res = fetch_lyrics_for_track(title, artist, duration, lyric_source=lsrc, app_id=aid, app_name=aname)
            if res and res.get("provider") != "Local .lrc":
                save_cache(track_key, res)
            self.event_q.put(("lyrics", (gen, track_key, res)))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_lyric_data(self, data):
        if not data:
            self.synced_lines = []
            self.plain_text = ""
            self.lyric_provider = ""
            self.lyrics_status = "not_found"
        elif data.get("syncedLyrics"):
            self.synced_lines = parse_lrc(data["syncedLyrics"])
            self.plain_text = data.get("plainLyrics") or ""
            self.lyric_provider = data.get("provider") or "LRC"
            self.lyrics_status = "synced" if self.synced_lines else ("plain" if self.plain_text else "not_found")
        elif data.get("plainLyrics"):
            self.synced_lines = []
            self.plain_text = data["plainLyrics"]
            self.lyric_provider = data.get("provider") or "TXT"
            self.lyrics_status = "plain"
        else:
            self.synced_lines = []
            self.plain_text = ""
            self.lyric_provider = ""
            self.lyrics_status = "not_found"
        self.last_active_idx = -99
        self.line_enter_mono = time.monotonic()
        self.force_redraw()
        if self.gallery_win and self.gallery_win.win.winfo_exists():
            self.gallery_win._refresh_sources_tab()

    # ------------------------------------------------------------------
    # Render Frame
    # ------------------------------------------------------------------

    def _render_lyrics(self):
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 40 or ch < 24:
            return

        now = time.monotonic()
        show_toast = bool(self.toast_text and now < self.toast_until)

        eff_t = self.play_pos + self._current_offset()
        active_idx = find_active_index(self.synced_lines, eff_t) if self.lyrics_status == "synced" else -1

        if active_idx != self.last_active_idx:
            self.last_active_idx = active_idx
            self.line_enter_mono = now

        line_elapsed = max(0.0, now - self.line_enter_mono)
        y_off, c_ratio, sz_bump, line_animating = compute_line_anim_state(self.config["line_anim"], line_elapsed)

        word_tokens, active_word_idx, word_sep = ([], -1, " ")
        if self.lyrics_status == "synced" and active_idx >= 0 and self.config["word_anim"] != "off":
            word_tokens, active_word_idx, word_sep = compute_word_states(self.synced_lines, active_idx, eff_t)

        # Sprite frame selection
        sp_img, sp_w, sp_h, sp_anc, sp_yoff, sp_hop, sp_frame_idx = None, 0, 0, "pill_top", 2, 0, -1
        is_playing = (self.track_status == "Playing")
        if self.config["mascot_enabled"] and self.config["mascot_pack"] in self.packs.catalog:
            pm = self.packs.catalog[self.config["mascot_pack"]]
            bundle = self.packs.get_pack_sprites(self.root, self.config["mascot_pack"], self.config["mascot_scale"])
            if bundle:
                state_frames = bundle["dance"] if is_playing else bundle["idle"]
                fps = max(1, int(pm.get("fps_dance" if is_playing else "fps_idle", 8 if is_playing else 4)))
                sp_frame_idx = int(now * fps) % len(state_frames)
                sp_img = state_frames[sp_frame_idx]
                sp_w, sp_h = bundle["w"], bundle["h"]
                sp_anc = self.config["mascot_anchor"] or pm.get("anchor", "pill_top")
                sp_yoff = int(pm.get("y_offset", 2))
                if is_playing and line_elapsed < 0.28:
                    sp_hop = int(round(math.sin((line_elapsed / 0.28) * math.pi) * 7))

        sig = (
            cw, ch, self.locked, self.resize_mode, self.config.get("auto_height", True), self.config["mode"], self.config["theme"],
            self.config["color_source"], self.config["active_style"], self.config["text_3d"],
            self.config["line_anim"], self.config["word_anim"],
            self.config["mascot_enabled"], self.config["mascot_pack"], sp_anc, self.config["mascot_scale"],
            sp_frame_idx, sp_hop,
            self.config["font_size"], self.config["lines_count"],
            self.lyrics_status, self.track_key, active_idx, active_word_idx,
            y_off, round(c_ratio, 2), sz_bump,
            self.toast_text if show_toast else "", self.track_status
        )
        if sig == self.last_render_sig:
            return line_animating or is_playing
        self.last_render_sig = sig

        display_rows = []
        if self.lyrics_status == "synced" and self.synced_lines:
            n_lines = int(self.config["lines_count"])
            if n_lines == 1:
                display_rows.append((self.synced_lines[max(0, active_idx)].text, True))
            elif n_lines == 3:
                cur = active_idx
                if cur < 0:
                    display_rows.append(("♪ ...", False))
                    display_rows.append((self.synced_lines[0].text, True))
                    if len(self.synced_lines) > 1:
                        display_rows.append((self.synced_lines[1].text, False))
                else:
                    if cur > 0:
                        display_rows.append((self.synced_lines[cur - 1].text, False))
                    display_rows.append((self.synced_lines[cur].text, True))
                    if cur + 1 < len(self.synced_lines):
                        display_rows.append((self.synced_lines[cur + 1].text, False))
            else:
                cur = max(0, active_idx)
                for off in (-2, -1, 0, 1, 2):
                    idx = cur + off
                    if 0 <= idx < len(self.synced_lines):
                        display_rows.append((self.synced_lines[idx].text, off == 0))
        elif self.lyrics_status == "loading":
            display_rows.append(("Đang tìm lời bài hát...", True))
        elif self.lyrics_status == "plain" and self.plain_text:
            snippet = [ln.strip() for ln in self.plain_text.splitlines() if ln.strip()][:3]
            display_rows.append(("(Lời chưa đồng bộ)", False))
            for i_s, s in enumerate(snippet):
                display_rows.append((s, i_s == 0))
        elif self.lyrics_status == "not_found":
            display_rows.append(("Chưa thấy lời (chuột phải để tìm)", True))
        else:
            display_rows.append(("Phát nhạc ở bất kỳ app nào...", True))
            display_rows.append(("Chuột phải mở Kho nhân vật & 3D", False))

        pal = self._get_current_palette()
        needed_h = self.renderer.render_scene(
            self.root, self.canvas, cw, ch, display_rows,
            pal, self.config,
            sprite_img=sp_img, sprite_w=sp_w, sprite_h=sp_h,
            sprite_anchor=sp_anc, sprite_y_off=sp_yoff, sprite_hop=sp_hop,
            word_tokens=word_tokens, active_word_idx=active_word_idx, word_sep=word_sep,
            line_y_off=y_off, char_ratio=c_ratio, size_bump=sz_bump,
            toast_text=(self.toast_text if show_toast else ""),
            resize_mode=self.resize_mode
        )

        # Auto-expand height upward when a song has long wrapped lyrics (never drops behind taskbar!)
        if self.config.get("auto_height", True) and (not self.resize_mode) and (not self._drag_origin):
            sh = self.root.winfo_screenheight()
            max_h = min(440, sh - 80)
            target_h = max(self.base_height, min(int(needed_h), max_h))
            if abs(target_h - ch) >= 5:
                cur_x = self.root.winfo_x()
                if self.bottom_anchor_y is None:
                    self.bottom_anchor_y = self.root.winfo_y() + ch
                new_y = max(8, int(self.bottom_anchor_y - target_h))
                self.root.geometry(f"{cw}x{target_h}+{cur_x}+{new_y}")
                self.root.update_idletasks()
                # Re-render immediately at new height so no clipped frame is visible
                self.last_render_sig = None
                self.renderer.render_scene(
                    self.root, self.canvas, cw, target_h, display_rows,
                    pal, self.config,
                    sprite_img=sp_img, sprite_w=sp_w, sprite_h=sp_h,
                    sprite_anchor=sp_anc, sprite_y_off=sp_yoff, sprite_hop=sp_hop,
                    word_tokens=word_tokens, active_word_idx=active_word_idx, word_sep=word_sep,
                    line_y_off=y_off, char_ratio=c_ratio, size_bump=sz_bump,
                    toast_text=(self.toast_text if show_toast else ""),
                    resize_mode=False
                )

        return line_animating or is_playing

    # ------------------------------------------------------------------
    # Manual search / .lrc import / Demo dialog
    # ------------------------------------------------------------------

    def open_search_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Tìm lời nhạc (LRCLIB + 网易云) / Nạp .lrc — LyricFloat v5.3")
        dlg.geometry("480x370")
        dlg.configure(bg="#0F172A")
        dlg.attributes("-topmost", True)
        try:
            dlg.attributes("-alpha", 1.0)
        except Exception:
            pass
        dlg.grab_set()
        dlg.focus_force()

        top = tk.Frame(dlg, bg="#0F172A", padx=12, pady=10)
        top.pack(fill="x")
        tk.Label(top, text="Tên bài hát / Ca sĩ:", bg="#0F172A", fg="#E2E8F0", font=("Segoe UI", 9)).pack(anchor="w")
        row = tk.Frame(top, bg="#0F172A")
        row.pack(fill="x", pady=(4, 0))
        q_var = tk.StringVar(value=f"{self.track_title} {self.track_artist}".strip())
        entry = tk.Entry(row, textvariable=q_var, font=("Segoe UI", 10), bg="#1E293B", fg="#F8FAFC", insertbackground="#4ADE80", relief="flat")
        entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        entry.focus_set()

        status_lbl = tk.Label(dlg, text="Hỗ trợ cả file .lrc thường & Enhanced LRC (<mm:ss.xx>từng từ).", bg="#0F172A", fg="#94A3B8", font=("Segoe UI", 8))
        status_lbl.pack(anchor="w", padx=12)

        lb_frame = tk.Frame(dlg, bg="#0F172A", padx=12, pady=6)
        lb_frame.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(lb_frame)
        scrollbar.pack(side="right", fill="y")
        lb = tk.Listbox(lb_frame, yscrollcommand=scrollbar.set, bg="#1E293B", fg="#F8FAFC", selectbackground="#15803D", selectforeground="#FFFFFF", font=("Segoe UI", 9), relief="flat", bd=0)
        lb.pack(fill="both", expand=True)
        scrollbar.config(command=lb.yview)
        results = []

        def do_search(_event=None):
            q = q_var.get().strip()
            if not q:
                return
            status_lbl.config(text="Đang tìm kiếm...")
            lb.delete(0, "end")
            results.clear()
            def worker():
                try:
                    found, _errs = search_all_sources(q, self.config.get("lyric_source", "auto"))
                    self.root.after(0, lambda: populate(found))
                except Exception as exc:
                    self.root.after(0, lambda: status_lbl.config(text=f"Lỗi kết nối: {exc}"))
            threading.Thread(target=worker, daemon=True).start()

        def populate(found):
            if not dlg.winfo_exists():
                return
            results.extend(found[:30])
            if not results:
                status_lbl.config(text="Không tìm thấy kết quả phù hợp.")
                return
            for item in results:
                prov = item.get("provider") or "LRCLIB"
                if prov == "NetEase":
                    tag = "[网易云]"
                else:
                    tag = "[LRC]" if item.get("syncedLyrics") else ("[TXT]" if item.get("plainLyrics") else "[---]")
                dur = int(float(item.get("duration") or 0))
                dur_s = f"{dur // 60}:{dur % 60:02d}" if dur > 0 else "--:--"
                lb.insert("end", f"{tag} {item.get('trackName', '')} — {item.get('artistName', '')} ({dur_s})")
            status_lbl.config(text=f"Tìm thấy {len(results)} kết quả. Chọn dòng rồi bấm 'Dùng lời này'.")

        def apply_selected(_event=None):
            sel = lb.curselection()
            if not sel:
                return
            chosen = dict(results[sel[0]])
            if chosen.get("provider") == "NetEase" and chosen.get("neteaseId") and not chosen.get("syncedLyrics"):
                status_lbl.config(text="Đang tải lời từ 网易云音乐 (NetEase)...")
                dlg.update_idletasks()
                def fetch_ne():
                    synced, plain = fetch_netease_lyric_by_id(chosen["neteaseId"])
                    chosen["syncedLyrics"] = synced
                    chosen["plainLyrics"] = plain
                    def finish():
                        self.demo_active = False
                        if self.track_key and (synced or plain):
                            save_cache(self.track_key, chosen)
                        self._apply_lyric_data(chosen)
                        self._show_toast("Đã tải lời từ NetEase!", 1.4)
                        if dlg.winfo_exists():
                            dlg.destroy()
                    self.root.after(0, finish)
                threading.Thread(target=fetch_ne, daemon=True).start()
                return
            self.demo_active = False
            if self.track_key:
                save_cache(self.track_key, chosen)
            self._apply_lyric_data(chosen)
            self._show_toast("Đã cập nhật lời bài hát!", 1.4)
            dlg.destroy()

        def load_local_lrc():
            path = filedialog.askopenfilename(parent=dlg, title="Chọn file .lrc", filetypes=[("LRC Lyrics", "*.lrc"), ("Text Files", "*.txt"), ("All Files", "*.*")])
            if not path:
                return
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    content = f.read()
                data = {"trackName": self.track_title or os.path.basename(path), "artistName": self.track_artist, "syncedLyrics": content, "plainLyrics": ""}
                self.demo_active = False
                if self.track_key:
                    save_cache(self.track_key, data)
                self._apply_lyric_data(data)
                self._show_toast("Đã nạp file .lrc!", 1.4)
                dlg.destroy()
            except Exception as exc:
                status_lbl.config(text=f"Không đọc được file: {exc}")

        def start_demo():
            self.demo_active = True
            self.track_key = "__demo__"
            self.track_title = "Demo v5"
            self.track_artist = "LyricFloat"
            self.track_status = "Playing"
            self.play_pos = 0.0
            self.last_mono = time.monotonic()
            if self.hidden:
                self.toggle_hide()
            self._apply_lyric_data(get_demo_lyrics())
            dlg.destroy()

        tk.Button(row, text="Tìm", command=do_search, bg="#15803D", fg="#FFFFFF", relief="flat", padx=12, pady=3, font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="left")
        entry.bind("<Return>", do_search)
        lb.bind("<Double-Button-1>", apply_selected)

        bottom = tk.Frame(dlg, bg="#0F172A", padx=12, pady=10)
        bottom.pack(fill="x")
        tk.Button(bottom, text="📂 Nạp .lrc", command=load_local_lrc, bg="#1E293B", fg="#E2E8F0", relief="flat", padx=10, pady=5, font=("Segoe UI", 9), cursor="hand2").pack(side="left")
        tk.Button(bottom, text="▶ Chạy Demo", command=start_demo, bg="#1E293B", fg="#4ADE80", relief="flat", padx=10, pady=5, font=("Segoe UI", 9), cursor="hand2").pack(side="left", padx=6)
        tk.Button(bottom, text="Dùng lời này", command=apply_selected, bg="#15803D", fg="#FFFFFF", relief="flat", padx=14, pady=5, font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="right")

        if q_var.get().strip():
            do_search()

    # ------------------------------------------------------------------
    # Adaptive Event Loop (~30 FPS active, ~10 FPS idle -> low CPU)
    # ------------------------------------------------------------------

    def _tick(self):
        now = time.monotonic()
        dt = now - self.last_mono
        self.last_mono = now
        if self.track_status == "Playing":
            self.play_pos += dt
            if self.demo_active and self.play_pos > 17.0:
                self.play_pos = 0.0

        try:
            while True:
                kind, payload = self.event_q.get_nowait()
                if kind == "media":
                    self._handle_media(payload)
                elif kind == "lyrics":
                    gen, tkey, res = payload
                    if gen == self.fetch_gen and tkey == self.track_key:
                        self._apply_lyric_data(res)
                elif kind == "action":
                    self._handle_action(payload)
        except queue.Empty:
            pass

        busy = False
        if not self.hidden:
            busy = bool(self._render_lyrics())

        self.root.after(33 if busy else 95, self._tick)

    def _cleanup(self):
        for worker in (getattr(self, "watcher", None), getattr(self, "tray", None), getattr(self, "hotkeys", None)):
            if worker:
                try:
                    worker.stop()
                except Exception:
                    pass

    def quit_app(self):
        self._save_config()
        self._cleanup()
        if self.gallery_win:
            try:
                self.gallery_win.close()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = LyricFloatApp()
    app.run()
