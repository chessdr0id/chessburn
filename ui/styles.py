from __future__ import annotations

import tkinter as tk
from tkinter import ttk


BACKGROUND = "#f4f6f8"
CARD = "#ffffff"
TEXT = "#1f2933"
MUTED = "#52606d"
ACCENT = "#1f6feb"
ERROR = "#b42318"
OK = "#067647"


def apply_theme(root: tk.Tk) -> None:
    root.configure(background=BACKGROUND)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background=BACKGROUND)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabelframe", background=BACKGROUND, foreground=TEXT)
    style.configure("TLabelframe.Label", background=BACKGROUND, foreground=TEXT, font=("TkDefaultFont", 10, "bold"))
    style.configure("TLabel", background=BACKGROUND, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Title.TLabel", background=BACKGROUND, foreground=TEXT, font=("TkDefaultFont", 22, "bold"))
    style.configure("Subtitle.TLabel", background=BACKGROUND, foreground=MUTED, font=("TkDefaultFont", 11))
    style.configure("Body.TLabel", background=CARD, foreground=TEXT)
    style.configure("Muted.TLabel", background=BACKGROUND, foreground=MUTED)
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    style.configure("Status.TLabel", background=BACKGROUND, foreground=ACCENT, wraplength=640)
    style.configure("Error.TLabel", background=BACKGROUND, foreground=ERROR, wraplength=640)
    style.configure("Ok.TLabel", background=BACKGROUND, foreground=OK, wraplength=640)
    style.configure("Warning.TLabel", background="#fff7e6", foreground="#8a4b00", padding=10, wraplength=600)
    style.configure("Step.TLabel", background=BACKGROUND, foreground=MUTED, font=("TkDefaultFont", 9))
    style.configure("TButton", padding=(10, 6))
    style.configure("Primary.TButton", padding=(12, 8), font=("TkDefaultFont", 10, "bold"))
    style.configure("TCombobox", padding=4)
