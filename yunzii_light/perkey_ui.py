"""The per-key color studio for keyboards running the optional hybrid firmware."""

from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
from typing import Any, Callable

from . import perkey
from .art import draw_keyboard, rgb_hex, rounded
from .colorutil import hex_to_hsv, hsv_to_rgb, mix_rgb, palette_hsv, parse_hex, state_hex, state_rgb
from .constants import PALETTE, LightState
from .indicator_status import IndicatorState

WIDTH, HEIGHT = 1040, 872

BG = "#070B12"
CARD = "#0D1725"
CARD_EDGE = "#1D2D43"
DEEP = "#0A111B"
TEXT = "#F2F6FC"
MUTED = "#9EAFCF"
DIM = "#6B7E96"
ACCENT = "#FF9A57"
ACCENT_TEXT = "#FFC08F"
SUCCESS = "#67DDB0"
DANGER = "#FF9299"

PREVIEW_CARD = (20, 86, 642, 580)
SIDE_CARD = (654, 86, 1020, 580)
PALETTE_CARD = (20, 592, 1020, 800)
KEY_LEFT, KEY_TOP, KEY_UNIT = 50, 139, 33.0
PRESET_COLUMNS, PRESET_WIDTH, PRESET_GAP = 6, 150, 10
PRESET_TOP, PRESET_HEIGHT, PRESET_ROW_GAP = 624, 44, 8

ROW_X = (703, 762, 821, 880, 939)
ROW_Y = (372, 424)
HEX_BOX = (678, 204, 838, 240)
HS_X0, HS_X1 = 690, 982
HUE_Y, SATURATION_Y = 276, 317
HSLIDER_GRADIENT = tuple(
    rgb_hex(state_rgb(int(round(i / 35 * 255)), 205, 225)) for i in range(36)
)


class PerkeyDialog:
    """Non-blocking editor. Draft colors only reach the keyboard on Save."""

    def __init__(
        self,
        parent: tk.Misc,
        app: Any,
        *,
        on_close: Callable[[Any], None] | None = None,
    ) -> None:
        self.parent = parent
        self.app = app
        self._on_close = on_close
        self._closed = False
        self._selected_key = 0
        self._tool = "select"
        self._dragging = False
        self._drag_last_key: int | None = None
        self._drag_last_point: tuple[float, float] | None = None
        self._slider_drag: str | None = None
        self._busy = bool(getattr(app, "perkey_busy", False))
        self._message = ""
        self._message_error = False
        self._hex_error = ""
        self._syncing_hex = False
        self._hover = ""
        self.hit_boxes: dict[str, tuple[float, float, float, float]] = {}

        snapshot = app.perkey_snapshot()
        self._saved: perkey.ColorList = (
            perkey.validate_colors(snapshot) if snapshot is not None else perkey.validate_colors(perkey.blank_colors())
        )
        self._draft: list[perkey.HSVColor] = list(self._saved)
        self._loaded = snapshot is not None
        self._available = bool(getattr(app, "perkey_available", False))
        initial = perkey.key_color(self._draft, self._selected_key)
        self._brush: perkey.HSVColor = initial if initial != (0, 0, 0) else (
            *palette_hsv(PALETTE[0]),
            245,
        )

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Per-key colors — Yunzii Keyboard Studio")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self._close_requested)
        self.window.bind("<Escape>", lambda _event: self._close_requested())

        self.font_title = tkfont.Font(self.window, family="Segoe UI", size=21, weight="bold")
        self.font_section = tkfont.Font(self.window, family="Segoe UI", size=12, weight="bold")
        self.font_label = tkfont.Font(self.window, family="Segoe UI", size=9, weight="bold")
        self.font_body = tkfont.Font(self.window, family="Segoe UI", size=9)
        self.font_small = tkfont.Font(self.window, family="Segoe UI", size=8)
        self.font_overline = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")
        self.font_button = tkfont.Font(self.window, family="Segoe UI", size=9, weight="bold")

        self.canvas = tk.Canvas(
            self.window, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self._hex_var = tk.StringVar(self.window, value="")
        self.hex_entry = tk.Entry(
            self.canvas,
            textvariable=self._hex_var,
            font=("Consolas", 11, "bold"),
            bg=DEEP,
            fg=TEXT,
            insertbackground=ACCENT,
            disabledbackground=DEEP,
            disabledforeground=DIM,
            relief="flat",
            bd=0,
            highlightthickness=0,
            justify="center",
        )
        self.hex_entry.bind("<Return>", self._apply_hex_event)
        self.hex_entry.bind("<Escape>", self._hex_escape_event)
        self.hex_entry.bind("<FocusIn>", self._hex_focus_in)
        self.hex_entry.bind("<FocusOut>", self._hex_focus_out)
        self._center()
        self._redraw()
        self._place_entry()
        self.window.deiconify()
        self.window.lift()
        self.canvas.focus_set()

    # ----- public state helpers -------------------------------------------

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def draft(self) -> tuple[perkey.HSVColor, ...]:
        return tuple(self._draft)

    @property
    def saved(self) -> perkey.ColorList:
        return self._saved

    @property
    def selected_key(self) -> int:
        return self._selected_key

    @property
    def tool(self) -> str:
        return self._tool

    @property
    def dirty(self) -> bool:
        return tuple(self._draft) != tuple(self._saved)

    def _center(self) -> None:
        self.window.update_idletasks()
        try:
            px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
            pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
            x = px + max(0, (pw - WIDTH) // 2)
            y = py + max(0, (ph - HEIGHT) // 2)
        except tk.TclError:
            x, y = 100, 60
        self.window.geometry(f"{WIDTH}x{HEIGHT}+{max(0, x)}+{max(0, y)}")

    # ----- geometry / hit testing ----------------------------------------

    @staticmethod
    def _contains(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def key_box(self, index: int) -> tuple[float, float, float, float]:
        return perkey.key_box(index, left=KEY_LEFT, top=KEY_TOP, unit=KEY_UNIT)

    def key_at_canvas(self, x: float, y: float) -> int | None:
        return perkey.key_at_canvas_position(
            x, y, left=KEY_LEFT, top=KEY_TOP, unit=KEY_UNIT
        )

    def _box(self, action: str) -> tuple[float, float, float, float] | None:
        return self.hit_boxes.get(action)

    def _can_edit(self) -> bool:
        return bool(self._available and not self._busy and not self.closed)

    # ----- entry point / events ------------------------------------------

    def on_perkey_event(self, event: dict[str, Any]) -> None:
        if self._closed:
            return
        kind = str(event.get("type", ""))
        if kind == "status":
            self._available = bool(getattr(self.app, "perkey_available", False))
            snapshot = self.app.perkey_snapshot()
            if snapshot is not None and not self.dirty and not self._busy:
                checked = perkey.validate_colors(snapshot)
                self._saved = checked
                if not self._loaded or self._draft == list(self._saved):
                    # A poll after a completed save must not reseed a different
                    # draft while it is being edited.
                    self._draft = list(checked)
                self._loaded = True
            if not self._available and not self._busy:
                pass
            self._refresh_hex()
            self._redraw()
            return
        if kind == "perkey_started":
            self._busy = True
            self._hex_error = ""
            action = event.get("action")
            self._message = (
                "Reading the saved colors from the keyboard…"
                if action == "read"
                else "Sending 85 LED colors and checking the read-back…"
            )
            self._message_error = False
            self._redraw()
            return
        if kind == "perkey_done":
            self._busy = False
            try:
                colors = perkey.validate_colors(event["colors"])
            except (KeyError, TypeError, ValueError):
                self._message = "The keyboard returned colors that couldn't be read."
                self._message_error = True
                self._redraw()
                return
            self._saved = colors
            self._draft = list(colors)
            self._loaded = True
            if event.get("action") == "write":
                self._message = "Saved to the keyboard. Your mix will return after a power cycle."
            else:
                self._message = "Loaded the saved mix from your keyboard."
            self._message_error = False
            self._hex_error = ""
            self._adopt_brush()
            self._refresh_hex()
            self._redraw()
            return
        if kind == "perkey_error":
            self._busy = False
            self._message = str(event.get("message", "The keyboard didn't answer."))
            self._message_error = True
            self._redraw()

    def _adopt_brush(self) -> None:
        color = perkey.key_color(self._draft, self._selected_key)
        if color != (0, 0, 0):
            self._brush = color

    def _brush_label(self) -> str:
        if self._brush == (0, 0, 0):
            return "Lights off"
        for named in PALETTE:
            hue, saturation = palette_hsv(named)
            if self._brush == (hue, saturation, 245):
                return "Orange" if named.name == "Tangerine" else named.name
        return "Custom color"

    # ----- editing actions ------------------------------------------------

    def set_tool(self, tool: str) -> bool:
        """Switch between selecting a key and painting directly on the canvas."""
        if tool not in ("select", "paint") or not self._can_edit():
            return False
        if tool != self._tool:
            self._tool = tool
            self._dragging = False
            self._drag_last_key = None
            self._drag_last_point = None
            self._slider_drag = None
            self._hex_error = ""
            self._message = ""
            self._message_error = False
            if tool == "select":
                self._adopt_brush()
            self._refresh_hex(force=True)
            self._redraw()
        return True

    def select_key(self, index: int) -> bool:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(perkey.KEYS):
            return False
        self._selected_key = index
        self._slider_drag = None
        self._hex_error = ""
        self._adopt_brush()
        self._refresh_hex(force=True)
        self._redraw()
        return True

    def set_hue(self, value: int) -> bool:
        """Set hue (0–255) on the selected key or the active paint brush."""
        return self._set_hs("hue", value)

    def set_saturation(self, value: int) -> bool:
        """Set saturation (0–255) on the selected key or the active brush."""
        return self._set_hs("saturation", value)

    def _set_hs(self, field: str, value: int) -> bool:
        if (
            field not in ("hue", "saturation")
            or isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 255
            or not self._can_edit()
        ):
            return False
        hue, saturation, brightness = self._active_color()
        if brightness == 0:
            # An off key/brush has no visible hue to adjust. Give the first
            # move a visible result; the full range of both sliders still
            # remains available for every subsequent adjustment.
            brightness = 245
            if field == "hue" and saturation == 0:
                saturation = 255
        color = (
            value if field == "hue" else hue,
            value if field == "saturation" else saturation,
            brightness,
        )
        self._hex_error = ""
        if self._tool == "paint":
            self._brush = color  # type: ignore[assignment]
            self._message = "Brush updated. Click or drag across keys to paint."
            self._message_error = False
            self._refresh_hex(force=True)
            self._redraw()
        else:
            self._paint(color)
        return True

    def _active_color(self) -> perkey.HSVColor:
        if self._tool == "paint":
            return self._brush
        return perkey.key_color(self._draft, self._selected_key)

    def _set_hs_from_x(self, field: str, x: float) -> None:
        fraction = max(0.0, min(1.0, (x - HS_X0) / float(HS_X1 - HS_X0)))
        value = int(round(fraction * 255))
        if field == "hue":
            self.set_hue(value)
        elif field == "saturation":
            self.set_saturation(value)

    def _paint_at(self, index: int, color: perkey.HSVColor) -> bool:
        if not self._can_edit() or not 0 <= index < len(perkey.KEYS):
            return False
        triple = tuple(color)
        self._draft = perkey.paint_key(self._draft, index, triple)
        self._selected_key = index
        self._brush = triple  # type: ignore[assignment]
        self._message = ""
        self._message_error = False
        self._hex_error = ""
        self._refresh_hex(force=True)
        self._redraw()
        return True

    def _paint(self, color: perkey.HSVColor) -> bool:
        return self._paint_at(self._selected_key, color)

    def _choose_palette(self, index: int) -> None:
        if not 0 <= index < len(PALETTE):
            return
        hue, saturation = palette_hsv(PALETTE[index])
        color = (hue, saturation, 245)
        if self._tool == "paint":
            if not self._can_edit():
                return
            self._brush = color
            self._message = f"{self._brush_label()} is now your brush. Click or drag across keys to paint."
            self._message_error = False
            self._hex_error = ""
            self._refresh_hex(force=True)
            self._redraw()
        else:
            self._paint(color)

    def _fill_all(self) -> None:
        if not self._can_edit():
            return
        self._draft = perkey.fill_colors(self._draft, self._brush)
        color = state_hex(*self._brush)
        if hsv_to_rgb(*self._brush) == (0, 0, 0):
            self._message = "Filled all 81 keys with off in the draft. Save to keep it."
        else:
            self._message = f"Filled all 81 keys with {color} in the draft. Save to keep it."
        self._message_error = False
        self._hex_error = ""
        self._refresh_hex(force=True)
        self._redraw()

    def _choose_preset(self, index: int) -> None:
        if not self._can_edit() or not 0 <= index < len(perkey.PRESET_NAMES):
            return
        self._draft = perkey.preset_colors(perkey.PRESET_NAMES[index])
        self._message = f"Previewing the {perkey.PRESET_NAMES[index]} mix. Save to keep it."
        self._message_error = False
        self._hex_error = ""
        self._adopt_brush()
        self._refresh_hex(force=True)
        self._redraw()

    def _clear_key(self) -> None:
        if not self._can_edit():
            return
        self._draft = perkey.clear_key(self._draft, self._selected_key)
        self._brush = (0, 0, 0)
        self._message = "Cleared this key in the draft. Save to keep it."
        self._message_error = False
        self._hex_error = ""
        self._refresh_hex(force=True)
        self._redraw()

    def _clear_all(self) -> None:
        if not self._can_edit():
            return
        self._draft = perkey.blank_colors()
        self._brush = (0, 0, 0)
        self._message = "The draft is blank. Save to turn the LEDs off."
        self._message_error = False
        self._hex_error = ""
        self._refresh_hex(force=True)
        self._redraw()

    def _discard(self) -> None:
        if self._busy:
            return
        self._draft = list(self._saved)
        self._hex_error = ""
        self._message = "Edits discarded — showing the last saved mix."
        self._message_error = False
        self._adopt_brush()
        self._refresh_hex(force=True)
        self._redraw()

    def _save(self) -> None:
        if self._busy:
            return
        if not self._available:
            self._message = "Install the hybrid firmware to save per-key colors."
            self._message_error = True
            self._redraw()
            return
        error = self.app.perkey_apply(self._draft)
        if error:
            self._message = str(error)
            self._message_error = True
            self._redraw()
            return
        self._busy = True
        self._message = "Sending 85 LED colors and checking the read-back…"
        self._message_error = False
        self._redraw()

    def _activate(self, action: str) -> None:
        if action == "done":
            self._close_requested()
        elif action == "save":
            self._save()
        elif action == "discard":
            self._discard()
        elif action == "clear_key":
            self._clear_key()
        elif action == "clear_all":
            self._clear_all()
        elif action == "fill_all":
            self._fill_all()
        elif action == "tool:select":
            self.set_tool("select")
        elif action == "tool:paint":
            self.set_tool("paint")
        elif action.startswith("palette:"):
            self._choose_palette(int(action.split(":", 1)[1]))
        elif action.startswith("preset:"):
            self._choose_preset(int(action.split(":", 1)[1]))
        elif action == "reload" and self._available:
            error = self.app.perkey_refresh()
            if error:
                self._message = str(error)
                self._message_error = True
                self._redraw()

    # ----- mouse / hex entry ---------------------------------------------

    def _on_press(self, event: tk.Event) -> None:
        for field in ("hue", "saturation"):
            box = self.hit_boxes.get(field)
            if box is not None and self._contains(event.x, event.y, box):
                self.canvas.focus_set()
                self._slider_drag = field
                self._set_hs_from_x(field, event.x)
                return
        key = self.key_at_canvas(event.x, event.y)
        if key is not None:
            self.canvas.focus_set()
            if self._tool == "paint" and self._can_edit():
                self._dragging = True
                self._drag_last_key = None
                self._drag_last_point = (event.x, event.y)
                self._drag_paint(key)
            else:
                self.select_key(key)
            return
        for action, box in reversed(list(self.hit_boxes.items())):
            if self._contains(event.x, event.y, box):
                self._activate(action)
                return

    def _drag_paint(self, key: int) -> None:
        if key == self._drag_last_key or not self._can_edit():
            return
        self._drag_last_key = key
        self._paint_at(key, self._brush)

    def _on_drag(self, event: tk.Event) -> None:
        if self._slider_drag is not None:
            self._set_hs_from_x(self._slider_drag, event.x)
            return
        if not self._dragging:
            return
        end = (float(event.x), float(event.y))
        start = self._drag_last_point or end
        distance = math.hypot(end[0] - start[0], end[1] - start[1])
        # Tk only sends the pointer positions sampled by the OS.  Walk the
        # segment at two-pixel intervals so a quick drag cannot jump over a
        # narrow keycap without painting it.
        steps = max(1, int(math.ceil(distance / 2.0)))
        for step in range(1, steps + 1):
            amount = step / steps
            x = start[0] + (end[0] - start[0]) * amount
            y = start[1] + (end[1] - start[1]) * amount
            key = self.key_at_canvas(x, y)
            if key is not None:
                self._drag_paint(key)
        self._drag_last_point = end

    def _on_release(self, _event: tk.Event) -> None:
        self._dragging = False
        self._drag_last_key = None
        self._drag_last_point = None
        self._slider_drag = None

    def _on_motion(self, event: tk.Event) -> None:
        if self._dragging:
            return
        hover = ""
        if self.key_at_canvas(event.x, event.y) is not None:
            hover = "key"
        else:
            for action, box in self.hit_boxes.items():
                if self._contains(event.x, event.y, box):
                    hover = action
                    break
        if hover != self._hover:
            self._hover = hover
            self.canvas.configure(cursor="hand2" if hover else "")
            self._redraw()

    def _on_leave(self, _event: tk.Event) -> None:
        if self._hover:
            self._hover = ""
            self.canvas.configure(cursor="")
            self._redraw()

    def _refresh_hex(self, *, force: bool = False) -> None:
        self._syncing_hex = True
        try:
            focused = self.window.focus_get() is self.hex_entry
            if force or not focused:
                if self._tool == "paint":
                    hue, saturation, value = self._brush
                else:
                    hue, saturation, value = perkey.key_color(self._draft, self._selected_key)
                self._hex_var.set(state_hex(hue, saturation, value))
            editable = self._can_edit()
            self.hex_entry.configure(state="normal" if editable else "disabled")
        except tk.TclError:
            pass
        finally:
            self._syncing_hex = False

    def _place_entry(self) -> None:
        x1, y1, x2, y2 = HEX_BOX
        self.hex_entry.place(in_=self.canvas, x=x1 + 10, y=y1 + 6, width=x2 - x1 - 20, height=y2 - y1 - 12)

    def _apply_hex_event(self, _event: Any = None) -> str:
        if not self._can_edit():
            return "break"
        text = self._hex_var.get().strip()
        try:
            rgb = parse_hex(text)
            color = hex_to_hsv(text)
        except ValueError:
            self._hex_error = "Use a hex color like #FF8A3D."
            self._redraw()
            return "break"
        self._hex_error = ""
        if self._tool == "paint":
            self._brush = tuple(color)  # type: ignore[assignment]
            self._message = "Brush updated. Click or drag across keys to paint."
            self._message_error = False
            self._refresh_hex(force=True)
            self._redraw()
            return "break"
        self._paint(color)
        self._refresh_hex(force=True)
        self._redraw()
        return "break"

    def _hex_escape_event(self, _event: Any = None) -> str:
        self._hex_error = ""
        self.canvas.focus_set()
        self._refresh_hex(force=True)
        self._redraw()
        return "break"

    def _hex_focus_in(self, _event: Any = None) -> None:
        if self._can_edit():
            try:
                self.hex_entry.selection_range(0, "end")
                self.hex_entry.icursor("end")
            except tk.TclError:
                pass

    def _hex_focus_out(self, _event: Any = None) -> None:
        if self._syncing_hex or self._closed:
            return
        self._refresh_hex(force=True)

    # ----- drawing --------------------------------------------------------

    def _col(self, color: str, disabled: bool = False) -> str:
        if not disabled:
            return color
        return {
            ACCENT: "#68503F",
            TEXT: MUTED,
            MUTED: DIM,
            ACCENT_TEXT: "#8C7764",
            SUCCESS: "#557568",
            DANGER: "#8D656C",
        }.get(color, DIM)

    def _button(
        self,
        action: str,
        label: str,
        box: tuple[float, float, float, float],
        *,
        primary: bool = False,
        enabled: bool = True,
        small: bool = False,
    ) -> None:
        c = self.canvas
        x1, y1, x2, y2 = box
        hovered = enabled and self._hover == action
        if primary:
            fill = "#FFB078" if hovered else ACCENT
            outline = "#FFD0AB" if enabled else "#5A4435"
            fg = "#1B130C" if enabled else "#927E6F"
        else:
            fill = "#1B2C42" if hovered else "#111E2F"
            outline = "#476486" if hovered else ("#293D55" if enabled else "#1C2A3B")
            fg = "#F2F6FC" if enabled else "#596B82"
        rounded(c, x1, y1, x2, y2, 9, fill=fill, outline=outline, width=1.2, tag=("ui",))
        c.create_text(
            (x1 + x2) / 2, (y1 + y2) / 2 + 0.3, text=label, fill=fg,
            font=self.font_button if small else self.font_label, tags=("ui",),
        )
        if enabled:
            self.hit_boxes[action] = box

    def _draw_hs_slider(
        self,
        field: str,
        label: str,
        label_y: float,
        cy: float,
        color: perkey.HSVColor,
        editable: bool,
    ) -> None:
        c = self.canvas
        hue, saturation, _value = color
        value = hue if field == "hue" else saturation
        text_color = MUTED if editable else DIM
        c.create_text(678, label_y, text=label, anchor="w", fill=text_color,
                      font=self.font_overline, tags=("ui",))
        amount = f"{int(round(hue * 360 / 256))}°" if field == "hue" else f"{int(round(saturation * 100 / 255))}%"
        c.create_text(996, label_y, text=amount, anchor="e", fill=TEXT if editable else DIM,
                      font=self.font_label, tags=("ui",))
        rounded(c, HS_X0 - 0.5, cy - 4.5, HS_X1 + 0.5, cy + 4.5, 4.5,
                fill="#090F19", outline="#2B3F57", width=1, tag=("ui",))
        if field == "hue":
            gradient = HSLIDER_GRADIENT
        else:
            gradient = tuple(
                rgb_hex(hsv_to_rgb(hue, int(round(i / 35 * 255)), 245)) for i in range(36)
            )
        inner0, inner1 = HS_X0 + 3, HS_X1 - 3
        segment = (inner1 - inner0) / len(gradient)
        for index, color_hex in enumerate(gradient):
            fill = color_hex
            if not editable:
                mixed = mix_rgb(parse_hex(color_hex), parse_hex(CARD), 0.5)
                fill = rgb_hex(mixed)
            left = inner0 + index * segment
            c.create_rectangle(left, cy - 2.2, left + segment + 0.8, cy + 2.2,
                               fill=fill, outline="", tags=("ui",))
        cx = HS_X0 + max(0, min(255, value)) / 255.0 * (HS_X1 - HS_X0)
        hovered = self._hover == field or self._slider_drag == field
        thumb = ACCENT if hovered and editable else ("#F4F8FD" if editable else "#6B7D95")
        c.create_oval(cx - 7.2, cy - 7.2, cx + 7.2, cy + 7.2, fill="#050910", outline="", tags=("ui",))
        c.create_oval(cx - 6.5, cy - 6.5, cx + 6.5, cy + 6.5, fill=thumb,
                      outline="#1A2637" if editable else "#273448", width=1.5, tags=("ui",))
        c.create_oval(cx - 2.1, cy - 2.1, cx + 2.1, cy + 2.1,
                      fill="#172235" if editable else "#33445B", outline="", tags=("ui",))
        if editable:
            self.hit_boxes[field] = (678, cy - 17, 998, cy + 17)

    def _redraw(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete("ui")
        self.hit_boxes = {}
        editable = self._can_edit()
        self._render_header(editable)
        self._render_preview(editable)
        self._render_sidebar(editable)
        self._render_palettes(editable)
        self._render_footer(editable)
        self._refresh_hex()
        self._place_entry()

    def _render_header(self, editable: bool) -> None:
        c = self.canvas
        c.create_rectangle(24, 30, 27, 64, fill=ACCENT, outline="", tags=("ui",))
        c.create_text(38, 29, text="Per-key colors", anchor="nw", fill=TEXT, font=self.font_title, tags=("ui",))
        c.create_text(
            40, 65, text="Give every key its own color. Your keycaps and shortcuts stay untouched.",
            anchor="nw", fill=MUTED, font=self.font_body, tags=("ui",),
        )
        label = "HYBRID FIRMWARE  ·  85 LEDS" if self._available else "STOCK FIRMWARE  ·  READ ONLY"
        fg = SUCCESS if self._available else "#E9B580"
        edge = "#255442" if self._available else "#58442D"
        fill = "#10271F" if self._available else "#211C16"
        rounded(c, 772, 29, 1018, 56, 11, fill=fill, outline=edge, width=1, tag=("ui",))
        c.create_text(895, 42.5, text=label, fill=fg, font=self.font_overline, tags=("ui",))

    def _render_preview(self, editable: bool) -> None:
        c = self.canvas
        x1, y1, x2, y2 = PREVIEW_CARD
        rounded(c, x1, y1, x2, y2, 18, fill=CARD, outline=CARD_EDGE, width=1.2, tag=("ui",))
        c.create_text(44, 107, text="LIGHTING CANVAS", anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
        c.create_text(184, 107, text="TOOL", anchor="w", fill=DIM, font=self.font_overline, tags=("ui",))
        self._button(
            "tool:select", "Select", (218, 94, 288, 121),
            primary=self._tool == "select", enabled=editable, small=True,
        )
        self._button(
            "tool:paint", "Paint", (294, 94, 358, 121),
            primary=self._tool == "paint", enabled=editable, small=True,
        )
        if self._tool == "paint":
            rgb = hsv_to_rgb(*self._brush)
            if max(rgb) > 0:
                c.create_oval(379, 102, 389, 112, fill=rgb_hex(rgb), outline="#9CC1DC", width=1, tags=("ui",))
            else:
                c.create_oval(379, 102, 389, 112, fill="#151F2E", outline="#3A4B62", width=1, tags=("ui",))
            c.create_text(396, 107, text="BRUSH", anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
            value_x = 396 + self.font_overline.measure("BRUSH ")
            c.create_text(value_x, 107, text=state_hex(*self._brush), anchor="w",
                          fill=DIM if max(rgb) == 0 else ACCENT_TEXT, font=self.font_overline, tags=("ui",))
        c.create_text(618, 107, text="81 KEYS  ·  85 LEDS", anchor="e", fill=DIM, font=self.font_overline, tags=("ui",))
        state = LightState(effect=perkey.PERKEY_EFFECT)
        draw_keyboard(
            c, KEY_LEFT, KEY_TOP, KEY_UNIT, state, 0.0, lit=True, tag="ui", background=CARD,
            knob_percent=None, indicators=IndicatorState(), key_colors=self._draft,
            selected_key=self._selected_key if editable or self._loaded else None,
        )
        if self._tool == "paint":
            hint = "Painting: click a key or drag across keys. Pick a palette color to change the brush."
        else:
            hint = "Click a key to select it, or choose Paint and drag across keys."
        c.create_text(44, 468, text=hint, anchor="w", fill=ACCENT_TEXT if self._tool == "paint" else MUTED,
                      font=self.font_small, tags=("ui",))
        count = sum(1 for i in range(len(perkey.KEYS)) if perkey.key_color(self._draft, i) != (0, 0, 0))
        c.create_text(44, 495, text=f"{count:02d} of 81 keys painted", anchor="w", fill=DIM,
                      font=self.font_small, tags=("ui",))
        c.create_text(618, 558, text="Preview only · actual LEDs may look different", anchor="e",
                      fill=DIM, font=self.font_small, tags=("ui",))
        if not self._available or not self._loaded:
            self._render_blocker()

    def _render_blocker(self) -> None:
        c = self.canvas
        bx1, by1, bx2, by2 = 96, 166, 584, 372
        rounded(c, bx1, by1, bx2, by2, 16, fill="#0A1421", outline="#324761", width=1.3, tag=("ui",))
        cx = (bx1 + bx2) / 2
        if not getattr(self.app, "_is_connected", lambda: False)():
            eyebrow, title, lines = "USB-C NEEDED", "Connect to start painting", [
                "Plug the keyboard in with a USB-C data cable.",
                "Per-key colors are sent over the wired connection.",
            ]
        elif not self._available:
            eyebrow, title, lines = "HYBRID FIRMWARE REQUIRED", "One color per key needs a small upgrade", [
                "Stock firmware only has one color for the whole board.",
                "Install the included hybrid firmware, then reopen this window.",
                "This tool does not edit keycaps or shortcuts.",
            ]
        elif self._busy:
            eyebrow, title, lines = "READING KEYBOARD", "Fetching your saved mix…", []
        else:
            eyebrow, title, lines = "WAITING FOR COLORS", "Press Reload to read the keyboard", []
        c.create_text(cx, by1 + 29, text=eyebrow, fill=ACCENT_TEXT, font=self.font_overline, tags=("ui",))
        c.create_text(cx, by1 + 56, text=title, fill=TEXT, font=self.font_section, tags=("ui",))
        for index, line in enumerate(lines):
            c.create_text(cx, by1 + 89 + index * 19, text=line, fill=MUTED, font=self.font_body, tags=("ui",))
        if self._available and not self._loaded and not self._busy:
            self._button("reload", "Reload", (cx - 50, by2 - 47, cx + 50, by2 - 15), enabled=True, small=True)

    def _render_sidebar(self, editable: bool) -> None:
        c = self.canvas
        rounded(c, *SIDE_CARD, 18, fill=CARD, outline=CARD_EDGE, width=1.2, tag=("ui",))
        painting = self._tool == "paint"
        heading = "PAINT BRUSH" if painting else "SELECTED KEY"
        title = self._brush_label() if painting else perkey.KEY_NAMES[self._selected_key]
        c.create_text(678, 108, text=heading, anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
        c.create_text(678, 119, text=title, anchor="nw", fill=TEXT,
                      font=("Segoe UI", 20, "bold"), tags=("ui",))
        color = self._brush if painting else perkey.key_color(self._draft, self._selected_key)
        rgb = hsv_to_rgb(*color)
        hex_value = state_hex(*color)
        chip_x, chip_y = 964, 139
        if max(rgb) > 0:
            c.create_oval(chip_x - 23, chip_y - 23, chip_x + 23, chip_y + 23, fill=rgb_hex(rgb),
                          outline=rgb_hex(tuple(min(255, v + 45) for v in rgb)), width=1.5, tags=("ui",))
        else:
            c.create_oval(chip_x - 23, chip_y - 23, chip_x + 23, chip_y + 23, fill="#151F2E",
                          outline="#3A4B62", width=1.3, tags=("ui",))
        c.create_text(964, 172, text="OFF" if hex_value == "#000000" else hex_value, anchor="center",
                      fill=MUTED if hex_value != "#000000" else DIM, font=self.font_label, tags=("ui",))

        c.create_text(678, 190, text="HEX COLOR", anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
        c.create_text(838, 190, text="Enter to set brush" if painting else "Enter to paint",
                      anchor="e", fill=DIM, font=self.font_small, tags=("ui",))
        edge = DANGER if self._hex_error else ("#4D6B8E" if editable else "#243449")
        rounded(c, *HEX_BOX, 8, fill=DEEP, outline=edge, width=1.2, tag=("ui",))

        self._draw_hs_slider("hue", "HUE", 255, HUE_Y, color, editable)
        self._draw_hs_slider("saturation", "SATURATION", 298, SATURATION_Y, color, editable)

        c.create_text(678, 344, text="COLOR PALETTE", anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
        for index, named in enumerate(PALETTE):
            col, row = index % 5, index // 5
            px, py = ROW_X[col], ROW_Y[row]
            hue, saturation = palette_hsv(named)
            brush = (hue, saturation, 245)
            selected = self._brush == brush
            hovered = self._hover == f"palette:{index}"
            ring = ACCENT if selected and editable else ("#D7E4F5" if hovered and editable else "")
            if ring:
                c.create_oval(px - 17, py - 17, px + 17, py + 17, fill="", outline=ring, width=1.8, tags=("ui",))
            fill = rgb_hex(named.rgb)
            if not editable:
                fill = "#354252" if index % 2 else "#303C4A"
            c.create_oval(px - 12, py - 12, px + 12, py + 12, fill=fill,
                          outline=rgb_hex(tuple(min(255, v + 45) for v in named.rgb)) if editable else "#46536A",
                          width=1, tags=("ui",))
            if editable:
                self.hit_boxes[f"palette:{index}"] = (px - 17, py - 17, px + 17, py + 19)
            c.create_text(px, py + 23, text=("Orange" if named.name == "Tangerine" else named.name), anchor="center",
                          fill=MUTED if editable else DIM, font=("Segoe UI", 7), tags=("ui",))

        self._button("clear_key", "Clear this key", (678, 474, 832, 514), enabled=editable, small=True)
        self._button("fill_all", "Fill all keys", (842, 474, 996, 514), enabled=editable, small=True)
        if painting:
            side_hint = "Click or drag across keys to paint. Release the mouse to finish a stroke."
        else:
            side_hint = "Select a key, then a palette color to paint it. Use Paint for freehand."
        c.create_text(678, 535, text=side_hint,
                      anchor="nw", width=318, fill=DIM, font=self.font_small, tags=("ui",))

    def _render_palettes(self, editable: bool) -> None:
        c = self.canvas
        rounded(c, *PALETTE_CARD, 18, fill=CARD, outline=CARD_EDGE, width=1.2, tag=("ui",))
        c.create_text(44, 610, text="QUICK PALETTES", anchor="w", fill=MUTED, font=self.font_overline, tags=("ui",))
        c.create_text(996, 610, text="Apply a gradient across all 81 keys", anchor="e", fill=DIM,
                      font=self.font_small, tags=("ui",))
        for index, name in enumerate(perkey.PRESET_NAMES):
            row, col = divmod(index, PRESET_COLUMNS)
            x1 = 44 + col * (PRESET_WIDTH + PRESET_GAP)
            y1 = PRESET_TOP + row * (PRESET_HEIGHT + PRESET_ROW_GAP)
            box = (x1, y1, x1 + PRESET_WIDTH, y1 + PRESET_HEIGHT)
            colors = perkey.preset_colors(name)
            selected = tuple(self._draft) == tuple(colors)
            hovered = editable and self._hover == f"preset:{index}"
            rounded(c, *box, 10, fill="#1B2C3D" if hovered else ("#1D211E" if selected else "#0E1B2B"),
                    outline=ACCENT if selected else ("#3D5673" if hovered else "#24374E"), width=1.3, tag=("ui",))
            samples = (0, 27, 55, 79)
            for dot_i, key_i in enumerate(samples):
                dot_color = hsv_to_rgb(*colors[perkey.KEY_LED_INDICES[key_i][0]])
                if not editable and not selected:
                    dot_color = (66, 80, 100)
                dx = x1 + 20 + dot_i * 11
                cy = y1 + PRESET_HEIGHT / 2
                c.create_oval(dx - 5, cy - 5, dx + 5, cy + 5, fill=rgb_hex(dot_color), outline="", tags=("ui",))
            c.create_text(x1 + 69, y1 + PRESET_HEIGHT / 2 + 0.5, text=name, anchor="w",
                          fill=TEXT if (editable or selected) else MUTED,
                          font=self.font_label, tags=("ui",))
            if editable:
                self.hit_boxes[f"preset:{index}"] = box

        c.create_line(44, 738, 996, 738, fill="#1F3045", width=1, tags=("ui",))
        status, status_color = self._status_line(editable)
        c.create_text(44, 755, text=status, anchor="w", fill=status_color if editable or self._message_error else MUTED,
                      font=self.font_body, tags=("ui",))
        if self._hex_error:
            c.create_text(44, 778, text=self._hex_error, anchor="w", fill=DANGER, font=self.font_small, tags=("ui",))
        else:
            c.create_text(44, 778, text="Edits stay on this PC until you press Save to keyboard.",
                          anchor="w", fill=DIM, font=self.font_small, tags=("ui",))

    def _status_line(self, editable: bool) -> tuple[str, str]:
        if self._message:
            color = DANGER if self._message_error else MUTED
            return (self._message[:122], color)
        if not self._available:
            return ("Install the hybrid firmware to unlock per-key editing.", "#E9B580")
        if self._busy:
            return ("Talking to the keyboard…", MUTED)
        if not self._loaded:
            return ("Waiting for the saved mix…", MUTED)
        if self.dirty:
            return ("Unsaved edits — press Save to keyboard to keep this mix.", ACCENT_TEXT)
        return ("In sync with the mix saved on your keyboard.", SUCCESS)

    def _render_footer(self, editable: bool) -> None:
        c = self.canvas
        c.create_text(24, 835, text="Your mix is stored on the keyboard, not on this PC.", anchor="w",
                      fill=DIM, font=self.font_small, tags=("ui",))
        self._button("clear_all", "Clear all", (488, 814, 588, 854), enabled=editable, small=True)
        self._button("discard", "Discard edits", (600, 814, 728, 854), enabled=not self._busy and (self.dirty or bool(self._message)), small=True)
        self._button("save", "Save to keyboard", (740, 814, 900, 854), primary=True, enabled=editable)
        self._button("done", "Done", (912, 814, 1018, 854), enabled=not self._busy)

    # ----- lifecycle ------------------------------------------------------

    def bring_to_front(self) -> None:
        if self._closed:
            return
        try:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
        except tk.TclError:
            pass

    def _close_requested(self) -> None:
        if self._busy:
            self._message = "Wait for the keyboard request to finish before closing."
            self._message_error = False
            self._redraw()
            return
        if self.dirty and self._available and not self._closed:
            if not messagebox.askokcancel(
                "Unsaved per-key colors",
                "Your edited mix hasn't been saved to the keyboard.\n\nClose and discard these edits?",
                icon="warning",
                parent=self.window,
            ):
                return
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._dragging = False
        try:
            self.hex_entry.destroy()
        except Exception:
            pass
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if self._on_close is not None:
            try:
                self._on_close(self)
            except Exception:
                pass


__all__ = ["PerkeyDialog"]
