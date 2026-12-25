"""Visual editor for the keyboard's Windows and macOS Fn shortcut layers."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Callable

from . import shortcuts as shortcut_model
from .art import rounded

WIDTH, HEIGHT = 1040, 772

BG = "#070B12"
CARD = "#0D1725"
CARD_EDGE = "#1D2D43"
TEXT = "#F2F6FC"
MUTED = "#9EAFCF"
DIM = "#5F7189"
ACCENT = "#FF9A57"
ACCENT_TEXT = "#FFC08F"
SUCCESS = "#67DDB0"
DANGER = "#FF9299"
SELECT_FILL = "#2A211B"
SELECT_EDGE = "#A66738"
ROW_FILL = "#0E1B2B"
ROW_EDGE = "#20344C"


class ShortcutsDialog:
    """Non-blocking Tk editor backed by ``LightStudioApp.shortcuts_*`` calls."""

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
        self.hit_boxes: dict[str, tuple[float, float, float, float]] = {}
        self._layer = shortcut_model.WINDOWS_LAYER
        self._selected_coord = (1, 13)
        self._message = ""
        self._message_error = False
        self._confirm_restore = False
        snapshot = self.app.shortcuts_snapshot()
        if snapshot is not None:
            self._select_first(snapshot)

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Fn shortcuts — Yunzii Keyboard Studio")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())

        self.font_title = tkfont.Font(self.window, family="Segoe UI", size=21, weight="bold")
        self.font_section = tkfont.Font(self.window, family="Segoe UI", size=12, weight="bold")
        self.font_label = tkfont.Font(self.window, family="Segoe UI", size=9, weight="bold")
        self.font_body = tkfont.Font(self.window, family="Segoe UI", size=9)
        self.font_small = tkfont.Font(self.window, family="Segoe UI", size=8)
        self.font_overline = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")
        self.font_button = tkfont.Font(self.window, family="Segoe UI", size=10, weight="bold")
        self.font_choice = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")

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

    # ----- public state helpers -------------------------------------------

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def layer(self) -> int:
        return self._layer

    @property
    def selected_coord(self) -> tuple[int, int]:
        return self._selected_coord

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

    def _select_first(self, snapshot: Any) -> None:
        items = shortcut_model.bindings(snapshot, self._layer)
        if items and self._selected_coord not in {coord for coord, _code in items}:
            self._selected_coord = items[0][0]

    # ----- actions ---------------------------------------------------------

    def _on_motion(self, event: tk.Event) -> None:
        hit = any(self._box_contains(event.x, event.y, box) for box in self.hit_boxes.values())
        self.canvas.configure(cursor="hand2" if hit else "")

    @staticmethod
    def _box_contains(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _on_click(self, event: tk.Event) -> None:
        for action, box in reversed(list(self.hit_boxes.items())):
            if self._box_contains(event.x, event.y, box):
                self._activate(action)
                return
        self._confirm_restore = False

    def _activate(self, action: str) -> None:
        self.canvas.focus_set()
        if action == "done":
            self.close()
            return
        if action.startswith("layer:"):
            try:
                layer = int(action.split(":", 1)[1])
            except ValueError:
                return
            if layer not in shortcut_model.EDITABLE_LAYERS:
                return
            self._layer = layer
            snapshot = self.app.shortcuts_snapshot()
            if snapshot is not None:
                self._select_first(snapshot)
            else:
                self._selected_coord = (3, 1) if layer == shortcut_model.MAC_LAYER else (1, 13)
            self._confirm_restore = False
            self._set_local_message("")
            self._redraw()
            return
        if action == "refresh":
            self._confirm_restore = False
            self._set_local_message("")
            error = self.app.shortcuts_refresh()
            if error:
                self._set_local_message(str(error), error=True)
            self._redraw()
            return
        if action == "restore":
            self._restore_stock()
            return
        if action.startswith("slot:"):
            try:
                _prefix, row, col = action.split(":")
                coord = (int(row), int(col))
            except ValueError:
                return
            if coord in shortcut_model.EDITABLE_COORDS:
                self._selected_coord = coord
                self._confirm_restore = False
                self._set_local_message("")
                self._redraw()
            return
        if action.startswith("action:"):
            try:
                code = int(action.split(":", 1)[1], 16)
            except ValueError:
                return
            if not self._restore_controls_available():
                return
            row, col = self._selected_coord
            changes = [(self._layer, row, col, code)]
            error = self.app.shortcuts_assign(changes)
            self._confirm_restore = False
            if error:
                self._set_local_message(str(error), error=True)
            else:
                self._set_local_message("")
            self._redraw()

    def _restore_controls_available(self) -> bool:
        return bool(
            self.app._is_connected()
            and not self.app.shortcuts_busy
            and self.app.shortcuts_snapshot() is not None
        )

    def _restore_stock(self) -> None:
        snapshot = self.app.shortcuts_snapshot()
        if snapshot is None or not self._restore_controls_available():
            self._set_local_message("Connect the keyboard over USB-C and refresh the shortcuts first.", error=True)
            self._redraw()
            return
        changes: list[tuple[int, int, int, int]] = []
        for layer in shortcut_model.EDITABLE_LAYERS:
            for row, col in sorted(shortcut_model.EDITABLE_COORDS):
                current = snapshot.get(layer, {}).get((row, col), shortcut_model.TRANSPARENT)
                target = shortcut_model.STOCK_LAYERS[layer].get((row, col), shortcut_model.TRANSPARENT)
                if current != target:
                    changes.append((layer, row, col, target))
        if not changes:
            self._confirm_restore = False
            self._set_local_message("The shortcuts already match the stock configuration.")
            self._redraw()
            return
        if not self._confirm_restore:
            self._confirm_restore = True
            self._set_local_message("")
            self._redraw()
            return
        self._confirm_restore = False
        error = self.app.shortcuts_assign(changes)
        if error:
            self._set_local_message(str(error), error=True)
        else:
            self._set_local_message("")
        self._redraw()

    def _set_local_message(self, text: str, *, error: bool = False) -> None:
        self._message = text
        self._message_error = error

    def on_shortcuts_event(self, event: dict[str, Any]) -> None:
        if self._closed:
            return
        kind = str(event.get("type", ""))
        if kind == "shortcuts_started":
            self._confirm_restore = False
            self._set_local_message("")
        elif kind == "shortcuts_done":
            self._confirm_restore = False
            self._set_local_message("")
            snapshot = self.app.shortcuts_snapshot()
            if snapshot is not None:
                self._select_first(snapshot)
        elif kind == "shortcuts_error":
            self._confirm_restore = False
            self._set_local_message("")
        self._redraw()

    # ----- drawing ---------------------------------------------------------

    def _button(
        self,
        box: tuple[float, float, float, float],
        label: str,
        action: str,
        *,
        enabled: bool = True,
        active: bool = False,
        font: tkfont.Font | None = None,
        danger: bool = False,
    ) -> None:
        if active:
            fill, edge, fg = SELECT_FILL, SELECT_EDGE, ACCENT_TEXT
        elif not enabled:
            fill, edge, fg = "#101A28", "#1D2E42", DIM
        elif danger:
            fill, edge, fg = "#24151D", "#5A2F3C", "#FFB1B8"
        else:
            fill, edge, fg = "#142235", "#2A405C", TEXT
        rounded(self.canvas, *box, 8, fill=fill, outline=edge, width=1.1)
        self.canvas.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2,
                                text=label, fill=fg, font=font or self.font_small)
        if enabled:
            self.hit_boxes[action] = box

    def _fit(self, text: str, font: tkfont.Font, width: int) -> str:
        if font.measure(text) <= width:
            return text
        shortened = text
        while shortened and font.measure(shortened + "…") > width:
            shortened = shortened[:-1]
        return shortened.rstrip() + "…"

    def _status_line(self) -> tuple[str, str]:
        snapshot = self.app.shortcuts_job_snapshot()
        state = str(snapshot.get("state", "idle"))
        if self._message:
            return self._message, DANGER if self._message_error else ACCENT
        if state == "busy":
            return "Applying shortcut changes on the keyboard…" if snapshot.get("action") == "write" else "Reading shortcuts from the keyboard…", ACCENT
        if state == "error":
            return str(snapshot.get("message", "The shortcuts couldn't be read.")), DANGER
        if not self.app._is_connected():
            return "Connect the keyboard over USB-C to read or change its Fn shortcuts.", ACCENT
        if state == "done":
            if snapshot.get("action") == "write":
                return "Shortcut saved on the keyboard. Changes take effect immediately.", SUCCESS
            return "Shortcuts loaded from the keyboard. Pick one on the left, then choose its action.", SUCCESS
        return "Pick a shortcut on the left, then choose an action on the right.", MUTED

    def _redraw(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete("all")
        self.hit_boxes.clear()
        snapshot = self.app.shortcuts_snapshot()
        busy = bool(self.app.shortcuts_busy)
        connected = bool(self.app._is_connected())
        can_edit = bool(connected and not busy and snapshot is not None)
        layer_name = shortcut_model.LAYER_NAMES[self._layer]
        items = shortcut_model.bindings(snapshot, self._layer) if snapshot is not None else []
        selected_code = None
        if snapshot is not None:
            selected_code = snapshot.get(self._layer, {}).get(
                self._selected_coord, shortcut_model.TRANSPARENT
            )

        # Header.
        rounded(c, 29, 25, 34, 52, 2.5, fill=ACCENT)
        c.create_text(47, 19, anchor="nw", text="Fn shortcuts", fill=TEXT, font=self.font_title)
        c.create_text(48, 52, anchor="nw", fill=MUTED, font=self.font_body,
                      text="Change what each Fn shortcut does. Base typing keys and your lighting stay untouched.")
        rounded(c, 747, 27, 1016, 56, 14, fill="#101C2B", outline="#263A52", width=1)
        c.create_text(881, 42, text="VIA DYNAMIC KEYMAP  ·  2 FN LAYERS", fill=ACCENT,
                      font=self.font_overline)

        # Layer tabs and device actions.
        self._button((42, 94, 178, 130), "Windows", "layer:1", active=self._layer == 1,
                     font=self.font_label)
        self._button((188, 94, 308, 130), "macOS", "layer:3", active=self._layer == 3,
                     font=self.font_label)
        c.create_text(329, 113, anchor="w", fill=DIM, font=self.font_small,
                      text="Choose an Fn layer to view")
        self._button((728, 94, 857, 130), "Refresh", "refresh", enabled=not busy,
                     font=self.font_label)
        restore_label = "Click again to restore" if self._confirm_restore else "Restore stock"
        self._button((867, 94, 998, 130), restore_label, "restore", enabled=can_edit,
                     font=self.font_label, danger=self._confirm_restore)

        # Shortcut list card: two columns keep all 30+ bindings on one screen.
        rounded(c, 24, 150, 642, 698, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(42, 171, anchor="w", text="FN SHORTCUTS", fill=MUTED, font=self.font_overline)
        c.create_text(624, 171, anchor="e", fill=ACCENT, font=self.font_overline,
                      text=f"{layer_name.upper()}  ·  {len(items)} ASSIGNED")
        if snapshot is None:
            if busy:
                c.create_text(333, 416, text="Reading shortcuts from the keyboard…", fill=ACCENT,
                              font=self.font_section)
                c.create_text(333, 446, text="Windows and macOS Fn layers · 33 keys per layer",
                              fill=DIM, font=self.font_body)
            else:
                c.create_text(333, 404, text="Shortcuts haven't been loaded yet.", fill=TEXT,
                              font=self.font_section)
                c.create_text(333, 433, text="Connect over USB-C, then choose Refresh above.",
                              fill=MUTED, font=self.font_body)
        elif not items:
            c.create_text(333, 420, text=f"No {layer_name} Fn shortcuts are assigned.",
                          fill=MUTED, font=self.font_section)
        else:
            row_pitch = 27.8
            for index, (coord, code) in enumerate(items[:34]):
                row, col = coord
                column = 0 if index < 17 else 1
                line = index if column == 0 else index - 17
                x1 = 42 + column * 298
                x2 = x1 + 284
                y1 = 190 + line * row_pitch
                y2 = y1 + 23
                selected = coord == self._selected_coord
                rounded(c, x1, y1, x2, y2, 6,
                        fill=SELECT_FILL if selected else ROW_FILL,
                        outline=SELECT_EDGE if selected else ROW_EDGE, width=1.0)
                c.create_text(x1 + 8, (y1 + y2) / 2, anchor="w",
                              text=shortcut_model.shortcut_label(row, col),
                              fill=ACCENT_TEXT if selected else "#D8E5F6",
                              font=self.font_label)
                c.create_text(x1 + 116, (y1 + y2) / 2, anchor="w",
                              text=self._fit(shortcut_model.action_name(code), self.font_body, 160),
                              fill=TEXT if selected else "#CBD8EA", font=self.font_body)
                self.hit_boxes[f"slot:{row}:{col}"] = (x1, y1, x2, y2)

        # Action picker card.
        rounded(c, 654, 150, 1016, 698, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(672, 171, anchor="w", text="ASSIGN AN ACTION", fill=MUTED,
                      font=self.font_overline)
        if snapshot is None:
            c.create_text(835, 410, text="The action picker appears once shortcuts are loaded.",
                          width=290, justify="center", fill=MUTED, font=self.font_body)
        else:
            row, col = self._selected_coord
            c.create_text(672, 200, anchor="w", text=shortcut_model.shortcut_label(row, col),
                          fill=TEXT, font=self.font_section)
            c.create_text(672, 224, anchor="w", fill=MUTED, font=self.font_body,
                          text="Now: " + self._fit(shortcut_model.action_name(selected_code or 0),
                                                    self.font_body, 276))
            c.create_line(672, 242, 998, 242, fill="#1B2C42")
            change_ready = bool(can_edit)
            c.create_text(672, 250, anchor="w", fill=DIM, font=self.font_overline,
                          text="ONE CLICK SAVES THE NEW SHORTCUT")
            for index, action in enumerate(shortcut_model.ACTIONS):
                column = index % 2
                line = index // 2
                x1 = 671 + column * 166
                x2 = x1 + 158
                y1 = 267 + line * 24.7
                y2 = y1 + 21
                is_current = action.code == selected_code
                if not change_ready:
                    fill, edge, fg = "#101A28", "#182A3D", DIM
                elif is_current:
                    fill, edge, fg = SELECT_FILL, SELECT_EDGE, ACCENT_TEXT
                else:
                    fill, edge, fg = "#142235", "#2A405C", "#DCE8F8"
                rounded(c, x1, y1, x2, y2, 6, fill=fill, outline=edge, width=1.0)
                c.create_text((x1 + x2) / 2, (y1 + y2) / 2,
                              text=self._fit(action.name, self.font_choice, 150),
                              fill=fg, font=self.font_choice)
                if change_ready:
                    self.hit_boxes[f"action:{action.code:04X}"] = (x1, y1, x2, y2)
            if self._confirm_restore:
                c.create_text(672, 690, anchor="w", fill=DANGER, font=self.font_small,
                              text="Click Restore stock again to reset both Fn layers.")

        # Footer.
        status, colour = self._status_line()
        c.create_text(30, 724, anchor="w", fill=colour, font=self.font_body,
                      text=self._fit(status, self.font_body, 836))
        self._button((896, 706, 1016, 744), "Done", "done", enabled=not busy, font=self.font_button)
        # Done is filled with the accent colour for consistency with the other windows.
        if not busy:
            rounded(c, 896, 706, 1016, 744, 10, fill=ACCENT, outline="")
            c.create_text(956, 725, text="Done", fill="#1A120B", font=self.font_button)
            self.hit_boxes["done"] = (896, 706, 1016, 744)

    # ----- lifecycle --------------------------------------------------------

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
        if getattr(self.app, "shortcuts_busy", False):
            self._set_local_message("A shortcut change is still being applied. Please wait for it to finish.",
                                    error=True)
            self._redraw()
            return
        self._closed = True
        try:
            self.window.destroy()
        finally:
            if self._on_close is not None:
                self._on_close(self)
