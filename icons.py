"""
icons.py — Font Awesome 6 Free Solid иконки через Pillow + CTkImage
Шрифт скачивается автоматически при первом запуске (~300 КБ)
"""
import urllib.request
from pathlib import Path
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont
    import customtkinter as ctk
    PILLOW_OK = True
except ImportError:
    PILLOW_OK = False

ASSETS = Path(__file__).parent / "assets"
FA_TTF  = ASSETS / "fa-solid-900.ttf"
FA_URL  = ("https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free"
           "@6.5.1/webfonts/fa-solid-900.ttf")

# ── Font Awesome 6 Solid — Unicode codepoints ─────────────────────────
FA: dict[str, str] = {
    # навигация
    "home":        "\uf015",
    "user":        "\uf007",
    "users":       "\uf0c0",
    "building":    "\uf1ad",
    "box":         "\uf466",
    "exchange":    "\uf362",
    "shield":      "\uf3ed",
    "clipboard":   "\uf328",
    "sign-out":    "\uf2f5",
    "gamepad":     "\uf11b",
    "brain":       "\uf5dc",
    # действия
    "plus":        "\uf067",
    "pen":         "\uf303",
    "trash":       "\uf1f8",
    "search":      "\uf002",
    "sync":        "\uf021",
    "filter":      "\uf0b0",
    "sort":        "\uf0dc",
    "eye":         "\uf06e",
    "times":       "\uf00d",
    "check":       "\uf00c",
    # рейтинг/награды
    "trophy":      "\uf091",
    "star":        "\uf005",
    "star-half":   "\uf089",
    "award":       "\uf559",
    "thumbs-up":   "\uf164",
    "thumbs-down": "\uf165",
    "fire":        "\uf06d",
    "bolt":        "\uf0e7",
    "dove":        "\uf4ba",
    "smile":       "\uf118",
    "angry":       "\uf556",
    "running":     "\uf70c",
    "skull":       "\uf54c",
    # прочее
    "question":    "\uf059",
    "lightbulb":   "\uf0eb",
    "gavel":       "\uf0e3",
    "key":         "\uf084",
    "lock":        "\uf023",
    "chart-bar":   "\uf080",
    "exclamation": "\uf071",
    "calendar":    "\uf073",
    "bars":        "\uf0c9",
    "id-card":     "\uf2c2",
    "circle":      "\uf111",
}

_pil_fonts:  dict[int, object] = {}
_icon_cache: dict[tuple, object] = {}
_fa_ready = False


def _ensure_font() -> bool:
    global _fa_ready
    if _fa_ready:
        return True
    ASSETS.mkdir(exist_ok=True)
    if not FA_TTF.exists():
        try:
            urllib.request.urlretrieve(FA_URL, FA_TTF)
        except Exception:
            return False
    _fa_ready = True
    return True


def _pil_font(size: int):
    if size not in _pil_fonts:
        if not _ensure_font():
            return None
        try:
            _pil_fonts[size] = ImageFont.truetype(str(FA_TTF), size)
        except Exception:
            return None
    return _pil_fonts[size]


def _hex_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = c[0]*2 + c[1]*2 + c[2]*2
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def get_icon(name: str, size: int = 16, color: str = "#e2e8f0") -> Optional[object]:
    """Вернуть CTkImage с иконкой FA, либо None если Pillow недоступен."""
    if not PILLOW_OK:
        return None
    key = (name, size, color)
    if key in _icon_cache:
        return _icon_cache[key]

    char  = FA.get(name, FA["question"])
    font  = _pil_font(size + 2)
    if font is None:
        return None

    r, g, b = _hex_rgb(color)
    pad = max(4, size // 4)
    canvas = size + pad * 2
    img    = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw   = ImageDraw.Draw(img)
    draw.text((pad, pad // 2), char, font=font, fill=(r, g, b, 255))

    ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    _icon_cache[key] = ctk_img
    return ctk_img


def preload(names: list[str], size: int, colors: list[str]):
    for n in names:
        for c in colors:
            get_icon(n, size, c)
