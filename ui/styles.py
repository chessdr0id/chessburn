from __future__ import annotations

import tkinter as tk
from tkinter import ttk


LIGHT = {
    "background": "#f4f6f8",
    "card": "#ffffff",
    "text": "#1f2933",
    "muted": "#52606d",
    "border": "#cfd6de",
    "accent": "#1f6feb",
    "error": "#b42318",
    "ok": "#067647",
    "warning_bg": "#fff7e6",
    "warning_fg": "#8a4b00",
    "button_bg": "#e4e8ed",
    "button_active": "#d5dbe3",
    "button_disabled": "#eef1f4",
    "disabled_text": "#8a96a3",
    "primary_bg": "#1f6feb",
    "primary_active": "#1558c0",
    "primary_text": "#ffffff",
    "entry_bg": "#ffffff",
    "select_bg": "#cfe0ff",
    "select_fg": "#1f2933",
}

DARK = {
    "background": "#0d1117",
    "card": "#161b22",
    "text": "#e6edf3",
    "muted": "#9aa7b4",
    "border": "#30363d",
    "accent": "#58a6ff",
    "error": "#ff7b72",
    "ok": "#3fb950",
    "warning_bg": "#3a2a0a",
    "warning_fg": "#f0c674",
    "button_bg": "#21262d",
    "button_active": "#30363d",
    "button_disabled": "#161b22",
    "disabled_text": "#6e7681",
    "primary_bg": "#1f6feb",
    "primary_active": "#388bfd",
    "primary_text": "#ffffff",
    "entry_bg": "#0d1117",
    "select_bg": "#1f6feb",
    "select_fg": "#ffffff",
}

BACKGROUND = LIGHT["background"]
CARD = LIGHT["card"]
TEXT = LIGHT["text"]
MUTED = LIGHT["muted"]
ACCENT = LIGHT["accent"]
ERROR = LIGHT["error"]
OK = LIGHT["ok"]


def palette(dark: bool = False) -> dict[str, str]:
    return DARK if dark else LIGHT


def apply_theme(root: tk.Tk, dark: bool = False) -> dict[str, str]:
    colors = palette(dark)
    bg = colors["background"]
    card = colors["card"]
    text = colors["text"]
    muted = colors["muted"]
    border = colors["border"]
    accent = colors["accent"]
    root.configure(background=bg)

    root.option_add("*TCombobox*Listbox.background", colors["entry_bg"])
    root.option_add("*TCombobox*Listbox.foreground", text)
    root.option_add("*TCombobox*Listbox.selectBackground", colors["select_bg"])
    root.option_add("*TCombobox*Listbox.selectForeground", colors["select_fg"])

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("TFrame", background=bg)
    style.configure("Card.TFrame", background=card)
    style.configure(
        "TLabelframe",
        background=bg,
        foreground=text,
        bordercolor=border,
        lightcolor=border,
        darkcolor=border,
    )
    style.configure(
        "TLabelframe.Label",
        background=bg,
        foreground=text,
        font=("TkDefaultFont", 10, "bold"),
    )
    style.configure("TLabel", background=bg, foreground=text)
    style.configure("Card.TLabel", background=card, foreground=text)
    style.configure(
        "Title.TLabel",
        background=bg,
        foreground=text,
        font=("TkDefaultFont", 22, "bold"),
    )
    style.configure(
        "Subtitle.TLabel",
        background=bg,
        foreground=muted,
        font=("TkDefaultFont", 11),
    )
    style.configure("Body.TLabel", background=card, foreground=text)
    style.configure("Muted.TLabel", background=bg, foreground=muted)
    style.configure("CardMuted.TLabel", background=card, foreground=muted)
    style.configure("Status.TLabel", background=bg, foreground=accent, wraplength=640)
    style.configure("Error.TLabel", background=bg, foreground=colors["error"], wraplength=640)
    style.configure("Ok.TLabel", background=bg, foreground=colors["ok"], wraplength=640)
    style.configure(
        "Warning.TLabel",
        background=colors["warning_bg"],
        foreground=colors["warning_fg"],
        padding=10,
        wraplength=600,
    )
    style.configure(
        "Step.TLabel",
        background=bg,
        foreground=muted,
        font=("TkDefaultFont", 9),
    )
    style.configure(
        "TButton",
        padding=(10, 6),
        background=colors["button_bg"],
        foreground=text,
        bordercolor=border,
        lightcolor=colors["button_bg"],
        darkcolor=colors["button_bg"],
        focuscolor=accent,
    )
    style.map(
        "TButton",
        background=[
            ("disabled", colors["button_disabled"]),
            ("pressed", colors["button_active"]),
            ("active", colors["button_active"]),
        ],
        foreground=[("disabled", colors["disabled_text"])],
    )
    style.configure(
        "Primary.TButton",
        padding=(12, 8),
        font=("TkDefaultFont", 10, "bold"),
        background=colors["primary_bg"],
        foreground=colors["primary_text"],
        bordercolor=colors["primary_bg"],
        lightcolor=colors["primary_bg"],
        darkcolor=colors["primary_bg"],
    )
    style.map(
        "Primary.TButton",
        background=[
            ("disabled", colors["button_disabled"]),
            ("pressed", colors["primary_active"]),
            ("active", colors["primary_active"]),
        ],
        foreground=[("disabled", colors["disabled_text"])],
        bordercolor=[("disabled", border)],
    )
    style.configure(
        "TCombobox",
        padding=4,
        fieldbackground=colors["entry_bg"],
        background=colors["button_bg"],
        foreground=text,
        arrowcolor=muted,
        bordercolor=border,
        lightcolor=border,
        darkcolor=border,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", colors["entry_bg"])],
        foreground=[("readonly", text)],
        selectbackground=[("readonly", colors["entry_bg"])],
        selectforeground=[("readonly", text)],
        background=[
            ("active", colors["button_active"]),
            ("readonly", colors["button_bg"]),
        ],
    )
    style.configure(
        "TScrollbar",
        background=colors["button_bg"],
        troughcolor=card,
        bordercolor=border,
        arrowcolor=muted,
        lightcolor=colors["button_bg"],
        darkcolor=colors["button_bg"],
    )
    style.map("TScrollbar", background=[("active", colors["button_active"])])
    return colors
