"""Settings window for Yunzii Light Studio.

The controls are drawn on a Canvas to match the main studio, while keeping a
small, explicit hit map that the GUI tests can also exercise.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Callable

from . import __version__
from .art import rounded

WIDTH, HEIGHT = 660, 656

BG = "#070B12"
CARD = "#0D1725"
CARD_EDGE = "#1D2D43"
TEXT = "#F2F6FC"
MUTED = "#9EAFc5"
DIM = "#5F7189"
ACCENT = "#FF9A57"

SETTING_ROWS: tuple[tuple[str, str, str], ...] = (
    ("close_to_tray", "Close to the tray", "Keep the studio running in the notification area when you close it."),
    ("minimize_to_tray", "Minimize to the tray", "Hide the taskbar button when the window is minimized."),
    ("start_with_windows", "Start with Windows", "Open Yunzii Light Studio automatically when you sign in."),
    ("start_minimized", "Start minimized", "When starting with Windows, go straight to the notification area."),
    ("show_volume", "Rotate the knob with Windows volume", "Follow the Windows master volume on the preview's rotary knob."),
)

_UNAVAILABLE_TEXT = {
    "close_to_tray": "System tray integration is not available in this session.",
    "minimize_to_tray": "System tray integration is not available in this session.",
    "start_with_windows": "Windows startup is not available in this session.",
    "start_minimized": "Windows startup is not available in this session.",
    "show_volume": "The Windows master volume is not available in this session.",
}


class SettingsDialog:
    """A modal-style settings window (non-blocking, one instance at a time)."""

    def __init__(self, parent: tk.Misc, app: Any, *, on_close: Callable[[Any], None] | None = None) -> None:
        self.parent = parent
        self.app = app
        self._on_close = on_close
        self._closed = False
        self._message = ""
        self._message_error = False
        self.toggle_boxes: dict[str, tuple[float, float, float, float]] = {}
        self.close_box: tuple[float, float, float, float] = (0, 0, 0, 0)
        self.editor_box: tuple[float, float, float, float] = (0, 0, 0, 0)

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Settings — Yunzii Light Studio")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())

        self.font_title = tkfont.Font(self.window, family="Segoe UI", size=21, weight="bold")
        self.font_label = tkfont.Font(self.window, family="Segoe UI", size=11, weight="bold")
        self.font_body = tkfont.Font(self.window, family="Segoe UI", size=9)
        self.font_small = tkfont.Font(self.window, family="Segoe UI", size=8)
        self.font_overline = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")
        self.font_button = tkfont.Font(self.window, family="Segoe UI", size=10, weight="bold")

        self.canvas = tk.Canvas(
            self.window, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)

        self._center()
        self._redraw()
        self.window.deiconify()
        self.window.lift()
        self.canvas.focus_set()

    # ----- drawing ---------------------------------------------------------

    def _center(self) -> None:
        self.window.update_idletasks()
        try:
            px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
            pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
            x = px + max(0, (pw - WIDTH) // 2)
            y = py + max(0, (ph - HEIGHT) // 2)
        except tk.TclError:
            x, y = 100, 100
        self.window.geometry(f"{WIDTH}x{HEIGHT}+{max(0, x)}+{max(0, y)}")

    def _redraw(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete("all")
        self.toggle_boxes.clear()

        # Header.
        rounded(c, 29, 25, 34, 51, 2.5, fill=ACCENT)
        c.create_text(47, 20, text="Settings", anchor="nw", fill=TEXT, font=self.font_title)
        c.create_text(48, 56, text="Make the studio fit the way you use your keyboard.",
                      anchor="nw", fill=MUTED, font=self.font_body)

        y = 92.0
        for key, label, description in SETTING_ROWS:
            enabled = bool(self.app.setting_row_enabled(key))
            value = bool(getattr(self.app.settings, key))
            row_bottom = y + 58
            rounded(c, 24, y, WIDTH - 24, row_bottom, 12, fill=CARD, outline=CARD_EDGE, width=1)
            label_color = TEXT if enabled else DIM
            body_color = MUTED if enabled else DIM
            c.create_text(42, y + 16, text=label, anchor="w", fill=label_color, font=self.font_label)
            shown_description = description if enabled else _UNAVAILABLE_TEXT[key]
            c.create_text(42, y + 38, text=shown_description, anchor="w", fill=body_color, font=self.font_body)

            switch_x1, switch_x2 = WIDTH - 91, WIDTH - 38
            switch_cy = y + 29
            state_text = "On" if value else "Off"
            if enabled:
                state_color = ACCENT if value else MUTED
            else:
                state_color = DIM
            c.create_text(switch_x1 - 12, switch_cy + 1, text=state_text, anchor="e",
                          fill=state_color, font=self.font_small)
            track_fill = ACCENT if (value and enabled) else ("#24354A" if enabled else "#172231")
            rounded(c, switch_x1, switch_cy - 14, switch_x2, switch_cy + 14, 14,
                    fill=track_fill, outline="" if enabled else "#202E40", width=1)
            knob_x = switch_x2 - 14 if value else switch_x1 + 14
            knob_fill = "#FFF4EA" if enabled else "#64748B"
            c.create_oval(knob_x - 10, switch_cy - 10, knob_x + 10, switch_cy + 10,
                          fill=knob_fill, outline="")
            if enabled:
                self.toggle_boxes[key] = (24, y, WIDTH - 24, row_bottom)
            y += 66

        # Preview keycap-editor call-to-action.
        card_top = y + 2
        card_bottom = card_top + 100
        rounded(c, 24, card_top, WIDTH - 24, card_bottom, 12,
                fill="#101C2B", outline="#2B4059", width=1)
        c.create_text(42, card_top + 17, text="PREVIEW KEYCAPS", anchor="w", fill=ACCENT,
                      font=self.font_overline)
        c.create_text(42, card_top + 38, text="Make the illustration your own", anchor="w",
                      fill=TEXT, font=self.font_label)
        display = self.app.settings.display
        custom_count = len(display.keys)
        if custom_count:
            summary = f"{custom_count} key{'s' if custom_count != 1 else ''} customized with a legend or keycap color."
        else:
            summary = "Customize preview legends and colors — not your keyboard's LCD."
        c.create_text(42, card_top + 63, text=summary, anchor="w", fill=MUTED, font=self.font_small)
        self.editor_box = (WIDTH - 241, card_top + 27, WIDTH - 42, card_top + 73)
        ex1, ey1, ex2, ey2 = self.editor_box
        rounded(c, ex1, ey1, ex2, ey2, 10, fill="#2A211B", outline="#80522F", width=1.2)
        c.create_text((ex1 + ex2) / 2, (ey1 + ey2) / 2, text="Open keycap editor  →",
                      fill="#FFC08F", font=self.font_button)

        # Footer.
        error_text = self.app._settings_error if getattr(self.app, "_settings_error", "") else ""
        message = self._message or error_text
        message_color = "#FF8F8F" if (self._message_error or (not self._message and error_text)) else MUTED
        if not message:
            message = "Changes are saved automatically."
        c.create_text(30, 552, text=message, anchor="w", fill=message_color, font=self.font_small)
        c.create_text(30, 616, text=f"YUNZII LIGHT STUDIO  ·  v{__version__}", anchor="w",
                      fill=DIM, font=self.font_overline)
        self.close_box = (WIDTH - 143, 580, WIDTH - 24, 618)
        rounded(c, *self.close_box, 10, fill=ACCENT, outline="", width=1)
        c.create_text((self.close_box[0] + self.close_box[2]) / 2,
                      (self.close_box[1] + self.close_box[3]) / 2, text="Done",
                      fill="#1A120B", font=self.font_button)

    # ----- interaction -----------------------------------------------------

    @staticmethod
    def _inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _on_motion(self, event: tk.Event) -> None:
        hit = self._inside(event.x, event.y, self.close_box) or self._inside(event.x, event.y, self.editor_box)
        if not hit:
            hit = any(self._inside(event.x, event.y, box) for box in self.toggle_boxes.values())
        self.canvas.configure(cursor="hand2" if hit else "")

    def _on_click(self, event: tk.Event) -> None:
        if self._inside(event.x, event.y, self.close_box):
            self.close()
            return
        if self._inside(event.x, event.y, self.editor_box):
            self.app.open_display_editor()
            return
        for key, box in self.toggle_boxes.items():
            if self._inside(event.x, event.y, box):
                self._toggle(key)
                return

    def _toggle(self, key: str) -> None:
        self.canvas.focus_set()
        error = self.app.toggle_setting(key)
        if error:
            self._message, self._message_error = error, True
        elif getattr(self.app, "_settings_error", ""):
            self._message, self._message_error = self.app._settings_error, True
        else:
            self._message, self._message_error = "", False
        self._redraw()

    # ----- lifecycle -------------------------------------------------------

    def bring_to_front(self) -> None:
        if self._closed:
            return
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        self.canvas.focus_set()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.window.destroy()
        finally:
            if self._on_close is not None:
                self._on_close(self)
