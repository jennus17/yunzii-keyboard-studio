"""Preview keycap editor.

Click a key in the illustration to change its legend and keycap colour. These
are presentation settings only: they never change the keyboard's status LCD,
LEDs, or the lighting values sent over USB.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Callable

from .art import draw_keyboard, key_index_at, rounded
from .constants import LightState
from .display import DISPLAY_COLORS, MAX_LEGEND_LENGTH
from .layout import KEYS

WIDTH, HEIGHT = 1040, 752
BG = "#070B12"
PANEL = "#0B1421"
DETAIL = "#0D1725"
EDGE = "#1D2D43"
TEXT = "#F2F6FC"
MUTED = "#9EAFc5"
DIM = "#5F7189"
ACCENT = "#FF9A57"
PREVIEW_TAG = "de_preview"
PROPS_TAG = "de_props"

KEY_LEFT = (WIDTH - (16.5 * 42 + 30)) / 2.0
KEY_TOP = 122.0
KEY_UNIT = 42.0
PREVIEW_TOP = 99.0
PREVIEW_BOTTOM = 442.0
DETAIL_TOP = 452.0
DETAIL_BOTTOM = 675.0


class DisplayEditor:
    """Non-blocking preview keycap editor; internals retain the legacy name."""

    def __init__(self, parent: tk.Misc, app: Any, *, on_close: Callable[[Any], None] | None = None) -> None:
        self.parent = parent
        self.app = app
        self._on_close = on_close
        self._closed = False
        self._syncing = False
        self._actions: list[tuple[tuple[float, float, float, float], str, Any, bool]] = []
        self.selected_index = self._initial_selection()

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Customize keycaps — Yunzii Light Studio")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())

        self.font_title = tkfont.Font(self.window, family="Segoe UI", size=21, weight="bold")
        self.font_heading = tkfont.Font(self.window, family="Segoe UI", size=17, weight="bold")
        self.font_label = tkfont.Font(self.window, family="Segoe UI", size=11, weight="bold")
        self.font_body = tkfont.Font(self.window, family="Segoe UI", size=9)
        self.font_small = tkfont.Font(self.window, family="Segoe UI", size=8)
        self.font_tiny = tkfont.Font(self.window, family="Segoe UI", size=7)
        self.font_overline = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")
        self.font_button = tkfont.Font(self.window, family="Segoe UI", size=9, weight="bold")
        self.font_entry = tkfont.Font(self.window, family="Segoe UI", size=12)

        self.canvas = tk.Canvas(
            self.window, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)

        # Entry widgets are real Tk controls placed over the Canvas; this keeps
        # typing/IME/editing natural while the rest of the window stays custom.
        self.legend_var = tk.StringVar(master=self.window)
        self.legend_entry = tk.Entry(
            self.canvas,
            textvariable=self.legend_var,
            bg="#09111B",
            fg=TEXT,
            insertbackground=ACCENT,
            selectbackground="#385476",
            selectforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            highlightbackground="#293C54",
            highlightcolor=ACCENT,
            font=self.font_entry,
            justify="left",
        )
        self.canvas.create_window(54, 565, width=310, height=25, anchor="nw", window=self.legend_entry)
        self._trace_id = self.legend_var.trace_add("write", self._on_legend_changed)
        self._sync_legend_var()

        self._center()
        self._draw_static()
        self._redraw_preview()
        self._redraw_properties()
        self.window.deiconify()
        self.window.lift()
        self.canvas.focus_set()

    # ----- setup -----------------------------------------------------------

    def _initial_selection(self) -> int:
        keys = self.app.settings.display.keys
        if keys:
            return sorted(keys)[0]
        return 0

    def _center(self) -> None:
        self.window.update_idletasks()
        try:
            px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
            pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
            x = px + max(0, (pw - WIDTH) // 2)
            y = py + max(0, (ph - HEIGHT) // 2)
        except tk.TclError:
            x, y = 80, 100
        self.window.geometry(f"{WIDTH}x{HEIGHT}+{max(0, x)}+{max(0, y)}")

    def _draw_static(self) -> None:
        c = self.canvas
        rounded(c, 29, 20, 34, 46, 2.5, fill=ACCENT)
        c.create_text(47, 15, text="Customize keycaps", anchor="nw", fill=TEXT, font=self.font_title)
        c.create_text(48, 53, text="Edit the keycaps in the illustration. Your keyboard's LCD, LEDs and saved lighting stay untouched.",
                      anchor="nw", fill=MUTED, font=self.font_body)
        c.create_text(WIDTH - 28, 34, text="PREVIEW ONLY  ·  NOT THE KEYBOARD LCD", anchor="e", fill=DIM, font=self.font_overline)

        rounded(c, 24, PREVIEW_TOP, WIDTH - 24, PREVIEW_BOTTOM, 14, fill=PANEL, outline=EDGE, width=1)
        rounded(c, 24, DETAIL_TOP, WIDTH - 24, DETAIL_BOTTOM, 14, fill=DETAIL, outline=EDGE, width=1)
        c.create_line(486, 468, 486, 658, fill="#1D2D43", width=1)

        c.create_text(44, 468, text="SELECTED KEY", anchor="w", fill=ACCENT, font=self.font_overline)
        c.create_text(44, 543, text="LEGEND", anchor="w", fill=MUTED, font=self.font_overline)
        rounded(c, 44, 557, 382, 597, 9, fill="#09111B", outline="#263950", width=1)
        c.create_text(44, 607, text=f"Up to {MAX_LEGEND_LENGTH} characters  ·  leave empty to hide the legend.",
                      anchor="nw", fill=DIM, font=self.font_small)
        c.create_text(504, 468, text="KEYCAP COLOR", anchor="w", fill=ACCENT, font=self.font_overline)

    # ----- dynamic drawing -------------------------------------------------

    def _redraw_preview(self) -> None:
        c = self.canvas
        c.delete(PREVIEW_TAG)
        draw_keyboard(
            c, KEY_LEFT, KEY_TOP, KEY_UNIT, LightState(effect=0, brightness=0), 0.0,
            lit=False, tag=PREVIEW_TAG, background=PANEL,
            display=self.app.settings.display,
            knob_percent=self.app._knob_percent(), knob_muted=self.app._knob_muted(),
        )
        # Accent ring around the selected keycap.
        if 0 <= self.selected_index < len(KEYS):
            _matrix, gx, gy, gw, gh, _label = KEYS[self.selected_index]
            x1 = KEY_LEFT + 15 + gx * KEY_UNIT + 1.0
            y1 = KEY_TOP + 11 + gy * KEY_UNIT + 1.0
            x2 = x1 + gw * KEY_UNIT - 2.0
            y2 = y1 + gh * KEY_UNIT - 2.0
            rounded(c, x1, y1, x2, y2, 9, fill="", outline=ACCENT, width=2.0, tag=(PREVIEW_TAG,))

    def _add_action(self, box: tuple[float, float, float, float], kind: str, value: Any, enabled: bool = True) -> None:
        self._actions.append((box, kind, value, enabled))

    def _button(self, x1: float, y1: float, x2: float, y2: float, text: str, kind: str,
                value: Any, enabled: bool, *, primary: bool = False) -> None:
        c = self.canvas
        if primary:
            fill = ACCENT if enabled else "#514438"
            fg = "#1A120B" if enabled else "#B7A48E"
            outline = ""
        else:
            fill = "#17273B" if enabled else "#101A29"
            fg = "#DCE8F6" if enabled else DIM
            outline = "#314864" if enabled else "#182638"
        rounded(c, x1, y1, x2, y2, 9, fill=fill, outline=outline, width=1, tag=(PROPS_TAG,))
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=text, fill=fg, font=self.font_button, tags=(PROPS_TAG,))
        self._add_action((x1, y1, x2, y2), kind, value, enabled)

    def _redraw_properties(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete(PROPS_TAG)
        self._actions.clear()
        display = self.app.settings.display
        index = self.selected_index
        default = KEYS[index][5]
        title = default or "Blank key"
        custom = display.keys.get(index)
        custom_color = custom.color if custom is not None else None
        custom_legend = custom.legend if custom is not None else None
        customized = custom_color is not None or custom_legend is not None

        c.create_text(44, 491, text=title, anchor="nw", fill=TEXT, font=self.font_heading, tags=(PROPS_TAG,))
        c.create_text(44, 516, text="The keycap's default legend. Edit it on the left, or repaint it here.",
                      anchor="nw", fill=MUTED, font=self.font_body, tags=(PROPS_TAG,))

        color_summary = "Original keycap"
        if custom_color is not None:
            name = next((label for label, value in DISPLAY_COLORS if value == custom_color), "Custom")
            color_summary = f"{name}  ·  {custom_color}"
        c.create_text(504, 490, text=color_summary, anchor="w", fill=TEXT, font=self.font_label, tags=(PROPS_TAG,))

        swatches: list[tuple[str | None, str]] = [(None, "Original")]
        swatches.extend((value, label) for label, value in DISPLAY_COLORS)
        for position, (value, label) in enumerate(swatches):
            cx, cy = 517.0 + position * 46.0, 530.0
            selected = custom_color == value
            if selected:
                c.create_oval(cx - 19, cy - 19, cx + 19, cy + 19, fill="", outline=ACCENT, width=2,
                              tags=(PROPS_TAG,))
            if value is None:
                c.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill="#1B2B3F", outline="#6D829D", width=1,
                              tags=(PROPS_TAG,))
                c.create_line(cx - 8, cy + 8, cx + 8, cy - 8, fill="#DCE8F6", width=2, capstyle="round",
                              tags=(PROPS_TAG,))
            else:
                c.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill=value, outline="#2A4059", width=1,
                              tags=(PROPS_TAG,))
            c.create_text(cx, cy + 22, text=label, fill=ACCENT if selected else MUTED, font=self.font_tiny,
                          tags=(PROPS_TAG,))
            self._add_action((cx - 21, cy - 21, cx + 21, cy + 33), "color", value, True)

        c.create_text(504, 588, text="Choose a keycap colour. The preview updates as you edit.",
                      anchor="nw", fill=MUTED, font=self.font_small, tags=(PROPS_TAG,))
        self._button(504, 622, 628, 656, "Clear this key", "clear_key", None, customized)
        self._button(638, 622, 760, 656, "Reset all", "reset_all", None, bool(display.keys))

        count = len(display.keys)
        error = getattr(self.app, "_settings_error", "")
        if error:
            summary, summary_color = error, "#FF8F8F"
        elif count:
            summary = f"{count} key{'s' if count != 1 else ''} customized  ·  Changes are saved automatically."
            summary_color = MUTED
        else:
            summary = "Using the original keycaps  ·  Changes are saved automatically."
            summary_color = MUTED
        c.create_text(30, 700, text=summary, anchor="w", fill=summary_color, font=self.font_body, tags=(PROPS_TAG,))
        self._button(WIDTH - 123, 683, WIDTH - 24, 719, "Done", "done", None, True, primary=True)

    # ----- interaction -----------------------------------------------------

    @staticmethod
    def _inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _hit_action(self, x: float, y: float) -> tuple[str, Any, bool] | None:
        for box, kind, value, enabled in self._actions:
            if self._inside(x, y, box):
                return kind, value, enabled
        return None

    def _key_at(self, x: float, y: float) -> int | None:
        return key_index_at(x, y, KEY_LEFT, KEY_TOP, KEY_UNIT)

    def _on_motion(self, event: tk.Event) -> None:
        action = self._hit_action(event.x, event.y)
        clickable = (action is not None and action[2]) or self._key_at(event.x, event.y) is not None
        self.canvas.configure(cursor="hand2" if clickable else "")

    def _on_click(self, event: tk.Event) -> None:
        self.canvas.focus_set()
        action = self._hit_action(event.x, event.y)
        if action is not None:
            kind, value, enabled = action
            if enabled:
                self._activate(kind, value)
            return
        index = self._key_at(event.x, event.y)
        if index is not None and index != self.selected_index:
            self._select_key(index)

    def _select_key(self, index: int) -> None:
        self.selected_index = index
        self._sync_legend_var()
        self._redraw_preview()
        self._redraw_properties()

    def _sync_legend_var(self) -> None:
        default = KEYS[self.selected_index][5]
        value = self.app.settings.display.label_for(self.selected_index, default)
        self._syncing = True
        try:
            self.legend_var.set(value)
        finally:
            self._syncing = False

    def _on_legend_changed(self, *_args: Any) -> None:
        if self._syncing or self._closed:
            return
        index = self.selected_index
        raw = self.legend_var.get()
        clean = self.app.set_display_legend(index, raw)
        if clean != raw:
            self._syncing = True
            try:
                self.legend_var.set(clean)
            finally:
                self._syncing = False
        self._redraw_preview()
        self._redraw_properties()

    def _activate(self, kind: str, value: Any) -> None:
        display = self.app.settings.display
        index = self.selected_index
        if kind == "done":
            self.close()
            return
        if kind == "color":
            self.app.set_display_color(index, value)
            self._redraw_preview()
        elif kind == "clear_key":
            self.app.clear_display_key(index)
            self._sync_legend_var()
            self._redraw_preview()
        elif kind == "reset_all":
            self.app.reset_display()
            self._sync_legend_var()
            self._redraw_preview()
        else:
            return
        self._redraw_properties()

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
            self.legend_var.trace_remove("write", self._trace_id)
        except (tk.TclError, ValueError):
            pass
        try:
            self.window.destroy()
        finally:
            if self._on_close is not None:
                self._on_close(self)
