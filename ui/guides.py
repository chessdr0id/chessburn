from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core import recovery
from . import styles


class GuidesWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, dark: bool = False) -> None:
        super().__init__(parent)
        self._colors = styles.palette(dark)
        self.title("chessburn guides")
        self.geometry("700x580")
        self.minsize(560, 420)
        self.transient(parent)

        outer = ttk.Frame(self, padding=(22, 16))
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Device guides", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="ADB, fastboot, recovery and sideload notes for Android devices.",
            style="Subtitle.TLabel",
            wraplength=620,
        ).pack(anchor="w", pady=(4, 12))

        footer = ttk.Frame(outer)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(footer, text="Close", command=self.destroy).pack(side="right")

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(
            body,
            wrap="word",
            relief="flat",
            borderwidth=0,
            padx=16,
            pady=12,
            font=("TkDefaultFont", 10),
            cursor="arrow",
        )
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.text.tag_configure(
            "heading",
            font=("TkDefaultFont", 11, "bold"),
            spacing1=12,
            spacing3=4,
        )
        self.text.tag_configure("bullet", lmargin1=8, lmargin2=22, spacing1=2)
        for section in recovery.guide_sections():
            self.text.insert("end", f"{section.title}\n", "heading")
            for line in section.lines:
                self.text.insert("end", f"• {line}\n", "bullet")
        self.text.configure(state="disabled")
        self._apply_colors()

        self.bind("<Escape>", lambda _event: self.destroy())
        self.focus_set()

    def _apply_colors(self) -> None:
        colors = self._colors
        self.configure(background=colors["background"])
        self.text.configure(
            background=colors["card"],
            foreground=colors["text"],
            selectbackground=colors["select_bg"],
            selectforeground=colors["select_fg"],
        )

    def set_dark(self, dark: bool) -> None:
        self._colors = styles.palette(dark)
        self._apply_colors()
