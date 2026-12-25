"""The LCD customization window for the B75 Pro Max.

This window edits the actual keyboard display: it can switch LCD pages, sync
the clock, upload a 160 x 96 picture and upload a GIF.  The preview here is
local; a change only reaches the display when the user picks a Send action.
"""

from __future__ import annotations

from datetime import datetime
import math
import os
from pathlib import Path
import time
import tkinter as tk
import tkinter.filedialog as filedialog
import tkinter.font as tkfont
from typing import Any, Callable

from PIL import Image, ImageTk

from . import __version__, lcd_image, lcd_protocol
from .art import blend, rounded
from .settings import RECENT_FILE_LIMIT, RECENT_RECIPE_LIMIT

WIDTH, HEIGHT = 1180, 832

BG = "#070B12"
CARD = "#0D1725"
CARD_EDGE = "#1D2D43"
INPUT = "#091320"
TEXT = "#F2F6FC"
MUTED = "#9EAFCF"
DIM = "#5F7189"
ACCENT = "#FF9A57"
ACCENT_TEXT = "#FFC08F"
SUCCESS = "#67DDB0"
DANGER = "#FF9299"
SELECT_FILL = "#2A211B"
SELECT_EDGE = "#A66738"

# The 160 x 96 LCD sits in an ivory keyboard deck, beside its rotary knob.
# Keep the preview screen at the same aspect ratio as the physical display.
SCREEN_X, SCREEN_Y, SCREEN_W, SCREEN_H = 88, 146, 384, 230
KNOB_CX, KNOB_CY, KNOB_RADIUS = 515, 261, 43
COMPARE_X, COMPARE_Y, COMPARE_W, COMPARE_H = 610, 164, 192, 115

LCD_BG_TOP = "#091516"
LCD_BG_BOTTOM = "#05090A"
LCD_TEXT = "#E4EBCB"
LCD_LOCK = "#A8AE83"
LCD_A = "#A4A68A"
LCD_MINT = "#70F3B2"
LCD_CYAN = "#75E3FF"

# More frames mean a smoother GIF and a proportionally longer upload (the
# keyboard needs time to settle each frame bank). 48 frames is the quick
# preset; 160 is the most the keyboard's animation bank accepts.
GIF_UPLOAD_CAPS = (48, 160)
DEFAULT_GIF_UPLOAD_CAP = 48
LCD_TABS = ("source", "gif", "adjust")
BRIGHTNESS_STEP = 5
GAMMA_STEP = 0.05
ZOOM_STEP = 0.10
PAN_STEP = 0.08
FOCUS_STEP = 0.01


def format_transfer_estimate(seconds: float) -> str:
    """Round a nominal estimate up so the footer never reads faster than planned."""
    total = max(1, math.ceil(float(seconds)))
    if total < 60:
        return f"{total} second" + ("" if total == 1 else "s")
    minutes, remainder = divmod(total, 60)
    return f"{minutes} min" + (f" {remainder} s" if remainder else "")


class LcdDialog:
    """A non-blocking LCD editor. All device work is delegated to the app."""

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
        self._prepared: Any = None
        self._transfer_estimate_cache: tuple[Any, int | None, float] | None = None
        self._picture: Any = None
        self._animation: Any = None
        self._source_path: Path | None = None
        self._source_kind: str | None = None
        # The preview follows whichever LCD screen is selected. Pictures and
        # animations stay cached locally, so switching tabs is instantaneous.
        self._preview_page = self.app.lcd_current_page() or "home"
        self._fit = "fit"
        self._rotation = 0
        self._fps: int | None = None
        self._timing = "uniform"
        self._trim_start = 0
        self._trim_end: int | None = None
        self._zoom = lcd_image.DEFAULT_ZOOM
        self._focus_x = lcd_image.DEFAULT_FOCUS
        self._focus_y = lcd_image.DEFAULT_FOCUS
        self._brightness = lcd_image.DEFAULT_BRIGHTNESS
        self._gamma = lcd_image.DEFAULT_GAMMA
        self._tab = "source"
        self._preview_paused = False
        self._gif_upload_cap = DEFAULT_GIF_UPLOAD_CAP
        self._message = ""
        self._message_error = False
        self._success_message = ""
        self._job_error = ""
        self._confirm_clear = False
        self._frame_index = 0
        self._anim_after_id: str | None = None
        self._anim_origin: float | None = None
        self._anim_origin_index = 0
        self._anim_photos: list[ImageTk.PhotoImage] = []
        self._anim_compare_photos: list[ImageTk.PhotoImage] = []
        self._compare_photo: ImageTk.PhotoImage | None = None
        self._drag_kind: str | None = None
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._drag_start_focus = (self._focus_x, self._focus_y)
        self._drag_targets: dict[str, tuple[float, float, float, float]] = {}
        self._slider_specs: dict[str, tuple[float, float, float, float, float]] = {}
        self._tab_boxes: dict[str, tuple[float, float, float, float]] = {}
        self._edit_after_id: str | None = None
        self._persist_after_id: str | None = None
        self._settings_dirty = False
        self._home_after_id: str | None = None
        self._photo: ImageTk.PhotoImage | None = None
        snapshot = self.app.lcd_job_snapshot()
        if snapshot.get("state") == "done":
            self._success_message = str(snapshot.get("message", ""))
        elif snapshot.get("state") == "error":
            self._job_error = str(snapshot.get("message", ""))
        elif snapshot.get("state") == "cancelled":
            self._message = str(snapshot.get("message", "LCD transfer cancelled."))

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.title("Customize LCD — Yunzii Keyboard Studio")
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())

        self.font_title = tkfont.Font(self.window, family="Segoe UI", size=21, weight="bold")
        self.font_h2 = tkfont.Font(self.window, family="Segoe UI", size=12, weight="bold")
        self.font_label = tkfont.Font(self.window, family="Segoe UI", size=10, weight="bold")
        self.font_body = tkfont.Font(self.window, family="Segoe UI", size=9)
        self.font_small = tkfont.Font(self.window, family="Segoe UI", size=8)
        self.font_overline = tkfont.Font(self.window, family="Segoe UI", size=8, weight="bold")
        self.font_button = tkfont.Font(self.window, family="Segoe UI", size=10, weight="bold")
        # The stock home screen uses a slim, softly glowing clock and date.
        self.font_date = tkfont.Font(self.window, family="Consolas", size=20)
        self.font_clock = tkfont.Font(self.window, family="Georgia", size=39)
        self.font_lcd = tkfont.Font(self.window, family="Bahnschrift", size=17, weight="bold")
        self.font_lock = tkfont.Font(self.window, family="Bahnschrift", size=18)

        self.canvas = tk.Canvas(
            self.window, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.window.bind("<space>", self._on_space)
        self.window.bind("<Left>", lambda event: self._step_frame(-1))
        self.window.bind("<Right>", lambda event: self._step_frame(1))

        self._center()
        self._redraw()
        self.window.deiconify()
        self.window.lift()
        self.canvas.focus_set()

    # ----- public state helpers -------------------------------------------

    @property
    def prepared(self) -> Any:
        return self._prepared

    @property
    def fit(self) -> str:
        return self._fit

    @property
    def rotation(self) -> int:
        return self._rotation

    @property
    def fps(self) -> int | None:
        return self._fps

    @property
    def gif_upload_cap(self) -> int:
        return self._gif_upload_cap

    @property
    def timing(self) -> str:
        return self._timing

    @property
    def trim_range(self) -> tuple[int, int]:
        return self._trim_start, self._trim_end

    @property
    def zoom(self) -> float:
        return self._zoom

    @property
    def focus(self) -> tuple[float, float]:
        return self._focus_x, self._focus_y

    @property
    def brightness(self) -> int:
        return self._brightness

    @property
    def gamma(self) -> float:
        return self._gamma

    @property
    def preview_paused(self) -> bool:
        return self._preview_paused

    @property
    def preview_page(self) -> str:
        return self._preview_page

    @property
    def closed(self) -> bool:
        return self._closed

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

    # ----- source loading --------------------------------------------------

    @staticmethod
    def _shorten(text: str, limit: int) -> str:
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _clear_notices(self) -> None:
        self._message = ""
        self._message_error = False
        self._success_message = ""
        self._job_error = ""

    def _set_message(self, text: str, *, error: bool) -> None:
        self._message = text
        self._message_error = error
        self._success_message = ""
        self._job_error = ""

    def _source_error(self, verb: str, exc: Exception) -> None:
        text = str(exc).strip() or exc.__class__.__name__
        self._set_message(f"Couldn't load that {verb}: {text}", error=True)

    # ----- source history / edit memory -----------------------------------

    @staticmethod
    def _recipe_key(path: str | Path) -> str:
        return os.path.normcase(os.path.abspath(os.fspath(path)))

    def _reset_recipe(self) -> None:
        """Defaults for a newly opened file (not for a remembered file)."""
        self._fit = "fit"
        self._rotation = 0
        self._fps = None
        self._gif_upload_cap = DEFAULT_GIF_UPLOAD_CAP
        self._timing = "uniform"
        self._trim_start = 0
        self._trim_end = None
        self._zoom = lcd_image.DEFAULT_ZOOM
        self._focus_x = lcd_image.DEFAULT_FOCUS
        self._focus_y = lcd_image.DEFAULT_FOCUS
        self._brightness = lcd_image.DEFAULT_BRIGHTNESS
        self._gamma = lcd_image.DEFAULT_GAMMA
        self._preview_paused = False

    def _recipe(self) -> dict[str, Any]:
        return {
            "kind": self._source_kind,
            "fit": self._fit,
            "rotation": self._rotation,
            "gif_upload_cap": self._gif_upload_cap,
            "timing": self._timing,
            "trim_start": self._trim_start,
            "trim_end": self._trim_end,
            "zoom": round(self._zoom, 3),
            "focus_x": round(self._focus_x, 4),
            "focus_y": round(self._focus_y, 4),
            "brightness": self._brightness,
            "gamma": round(self._gamma, 3),
        }

    def _apply_recipe(self, recipe: dict[str, Any]) -> None:
        """Apply a previously saved recipe defensively (settings may be older)."""
        self._reset_recipe()

        def number(key: str, default: float, low: float, high: float) -> float:
            try:
                value = float(recipe.get(key, default))
                return max(low, min(high, value))
            except (TypeError, ValueError):
                return default

        fit = recipe.get("fit")
        if fit in lcd_image.FIT_MODES:
            self._fit = fit
        rotation = recipe.get("rotation")
        if rotation in lcd_image.ROTATIONS:
            self._rotation = int(rotation)
        cap = recipe.get("gif_upload_cap")
        if cap in GIF_UPLOAD_CAPS:
            self._gif_upload_cap = int(cap)
        timing = recipe.get("timing")
        if timing in lcd_image.GIF_TIMING_MODES:
            self._timing = timing
        start = recipe.get("trim_start")
        end = recipe.get("trim_end")
        if isinstance(start, int) and not isinstance(start, bool) and start >= 0:
            self._trim_start = start
        if isinstance(end, int) and not isinstance(end, bool) and end >= self._trim_start:
            self._trim_end = end
        self._zoom = number("zoom", lcd_image.DEFAULT_ZOOM, *lcd_image.ZOOM_RANGE)
        self._focus_x = number("focus_x", lcd_image.DEFAULT_FOCUS, 0.0, 1.0)
        self._focus_y = number("focus_y", lcd_image.DEFAULT_FOCUS, 0.0, 1.0)
        self._brightness = int(round(number(
            "brightness", lcd_image.DEFAULT_BRIGHTNESS, *lcd_image.BRIGHTNESS_RANGE
        )))
        self._gamma = number("gamma", lcd_image.DEFAULT_GAMMA, *lcd_image.GAMMA_RANGE)

    def _stored_recipe(self, path: str | Path) -> dict[str, Any] | None:
        settings = getattr(self.app, "settings", None)
        recipes = getattr(settings, "lcd_recipes", None)
        if not isinstance(recipes, dict):
            return None
        recipe = recipes.get(self._recipe_key(path))
        return recipe if isinstance(recipe, dict) else None

    def _remember_source(self, path: str | Path) -> None:
        """Make this file recent and persist its current edit recipe."""
        settings = getattr(self.app, "settings", None)
        if settings is None or not hasattr(settings, "lcd_recipes"):
            return
        try:
            key = self._recipe_key(path)
            display_path = os.path.abspath(os.fspath(path))
            old_recent = list(getattr(settings, "lcd_recent_files", []))
            recent = [display_path] + [
                item for item in old_recent
                if isinstance(item, str) and self._recipe_key(item) != key
            ]
            recent = recent[:RECENT_FILE_LIMIT]
            recipes = dict(getattr(settings, "lcd_recipes", {}))
            recipes[key] = self._recipe()
            allowed = {self._recipe_key(item) for item in recent}
            # Normal recipes are keyed by path; retain at most one recipe per
            # recent file and keep the persisted metadata small.
            kept: dict[str, dict[str, Any]] = {}
            for item in recent:
                item_key = self._recipe_key(item)
                if item_key in recipes and item_key in allowed and len(kept) < RECENT_RECIPE_LIMIT:
                    kept[item_key] = recipes[item_key]
            settings.lcd_recent_files = recent
            settings.lcd_recipes = kept
            self._settings_dirty = True
            self._schedule_settings_persist()
        except Exception:
            # History is a convenience. It must never prevent opening or
            # sending a picture when the settings location is read-only.
            pass

    def _schedule_settings_persist(self) -> None:
        """Coalesce the many writes produced while dragging an edit slider."""
        if self._persist_after_id is None and not self._closed:
            self._persist_after_id = self.window.after(250, self._flush_settings)

    def _flush_settings(self) -> None:
        """Persist LCD history now; also used when the dialog closes."""
        if self._persist_after_id is not None:
            try:
                self.window.after_cancel(self._persist_after_id)
            except tk.TclError:
                pass
            self._persist_after_id = None
        if not self._settings_dirty:
            return
        self._settings_dirty = False
        persist = getattr(self.app, "_persist_settings", None)
        if callable(persist):
            try:
                persist()
            except Exception:
                # Losing convenience history must never block the preview
                # or an LCD upload.
                pass

    def _cancel_edit_reload(self) -> None:
        if self._edit_after_id is not None:
            try:
                self.window.after_cancel(self._edit_after_id)
            except tk.TclError:
                pass
            self._edit_after_id = None

    def _schedule_edit_reload(self) -> None:
        """Coalesce expensive image work while a slider is being dragged."""
        self._cancel_edit_reload()
        if not self._closed:
            self._edit_after_id = self.window.after(55, self._apply_scheduled_edit)

    def _apply_scheduled_edit(self) -> None:
        self._edit_after_id = None
        if not self._closed:
            self._reload_source()

    def _recent_files(self) -> list[str]:
        settings = getattr(self.app, "settings", None)
        recent = getattr(settings, "lcd_recent_files", None)
        if not isinstance(recent, list):
            return []
        return [item for item in recent if isinstance(item, str)][:RECENT_FILE_LIMIT]

    def _open_recent(self, index: int) -> bool:
        recent = self._recent_files()
        if not (0 <= index < len(recent)):
            return False
        path = recent[index]
        if not os.path.isfile(path):
            settings = self.app.settings
            settings.lcd_recent_files = [item for item in recent if self._recipe_key(item) != self._recipe_key(path)]
            allowed = {self._recipe_key(item) for item in settings.lcd_recent_files}
            settings.lcd_recipes = {
                key: value for key, value in settings.lcd_recipes.items() if key in allowed
            }
            persist = getattr(self.app, "_persist_settings", None)
            if callable(persist):
                persist()
            self._set_message("That recent file is no longer available. Choose it again from disk.", error=True)
            self._redraw()
            return False
        recipe = self._stored_recipe(path) or {}
        kind = recipe.get("kind") or ("gif" if Path(path).suffix.lower() == ".gif" else "picture")
        return self.load_animation(path) if kind == "gif" else self.load_picture(path)

    def load_picture(self, path: str | Path) -> bool:
        """Decode a local image and make it the next picture to send."""
        self._cancel_edit_reload()
        source = Path(path)
        if self._source_kind != "picture" or self._recipe_key(self._source_path or "") != self._recipe_key(source):
            stored = self._stored_recipe(source)
            if stored is not None:
                self._apply_recipe(stored)
            else:
                self._reset_recipe()
            self._preview_paused = False
        try:
            prepared = lcd_image.load_picture(
                source, fit=self._fit, rotation=self._rotation, zoom=self._zoom,
                focus_x=self._focus_x, focus_y=self._focus_y,
                brightness=self._brightness, gamma=self._gamma,
            )
        except Exception as exc:
            self._source_error("picture", exc)
            self._redraw()
            return False
        self._prepared = prepared
        self._picture = prepared
        self._source_path = source
        self._source_kind = "picture"
        self._preview_page = "picture"
        self._fps = None
        self._frame_index = 0
        self._preview_paused = False
        self._confirm_clear = False
        self._reset_animation_cache(keep_timer=True)
        self._clear_notices()
        self._remember_source(source)
        self._redraw()
        return True

    def load_animation(self, path: str | Path) -> bool:
        """Decode a local GIF and make it the next animation to send."""
        self._cancel_edit_reload()
        source = Path(path)
        if self._source_kind != "gif" or self._recipe_key(self._source_path or "") != self._recipe_key(source):
            stored = self._stored_recipe(source)
            if stored is not None:
                self._apply_recipe(stored)
            else:
                self._reset_recipe()
        try:
            prepared = lcd_image.load_animation(
                source,
                fit=self._fit,
                rotation=self._rotation,
                fps=None if self._timing == "source" else self._fps,
                max_frames=self._gif_upload_cap,
                start_frame=self._trim_start,
                end_frame=self._trim_end,
                timing=self._timing,
                zoom=self._zoom,
                focus_x=self._focus_x,
                focus_y=self._focus_y,
                brightness=self._brightness,
                gamma=self._gamma,
            )
        except Exception as exc:
            self._source_error("GIF", exc)
            self._redraw()
            return False
        self._prepared = prepared
        self._animation = prepared
        self._source_path = source
        self._source_kind = "gif"
        self._preview_page = "gif"
        self._fps = prepared.fps
        self._trim_start = prepared.trim_start
        self._trim_end = prepared.trim_end
        self._preview_paused = False
        self._frame_index = 0
        self._reset_animation_cache()
        self._confirm_clear = False
        self._clear_notices()
        self._remember_source(source)
        self._redraw()
        return True

    def _reload_source(self) -> bool:
        self._cancel_edit_reload()
        if self._source_path is None or self._source_kind is None:
            return False
        old_prepared, old_fps = self._prepared, self._fps
        snapshot = self._recipe()
        try:
            if self._source_kind == "picture":
                prepared = lcd_image.load_picture(
                    self._source_path, fit=self._fit, rotation=self._rotation, zoom=self._zoom,
                    focus_x=self._focus_x, focus_y=self._focus_y,
                    brightness=self._brightness, gamma=self._gamma,
                )
            else:
                prepared = lcd_image.load_animation(
                    self._source_path,
                    fit=self._fit,
                    rotation=self._rotation,
                    fps=None if self._timing == "source" else self._fps,
                    max_frames=self._gif_upload_cap,
                    start_frame=self._trim_start,
                    end_frame=self._trim_end,
                    timing=self._timing,
                    zoom=self._zoom,
                    focus_x=self._focus_x,
                    focus_y=self._focus_y,
                    brightness=self._brightness,
                    gamma=self._gamma,
                )
        except Exception as exc:
            self._prepared, self._fps = old_prepared, old_fps
            self._apply_recipe(snapshot)
            self._fps = old_fps
            if self._source_kind == "picture":
                self._picture = None
            else:
                self._animation = None
            self._source_error("animation" if self._source_kind == "gif" else "picture", exc)
            self._redraw()
            return False
        self._prepared = prepared
        if self._source_kind == "picture":
            self._picture = prepared
        else:
            self._animation = prepared
        # Editing fit or rotation is a preview action, so bring that source in
        # view even when the user was looking at another LCD tab.
        self._preview_page = self._source_kind
        if self._source_kind == "gif":
            self._fps = prepared.fps
            self._trim_start = prepared.trim_start
            self._trim_end = prepared.trim_end
            if self._frame_index >= len(prepared.frames):
                self._frame_index = 0
            self._reset_animation_cache()
        elif self._animation is not None:
            # A picture load can fail before it replaces the cached animation.
            # Keep the timing state consistent with whichever object is live.
            self._reset_animation_cache(keep_timer=True)
        self._clear_notices()
        self._remember_source(self._source_path)
        self._redraw()
        return True

    def _choose_picture(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.window,
            title="Choose a picture for the LCD",
            filetypes=(
                ("Pictures", "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff"),
                ("All files", "*.*"),
            ),
        )
        if path:
            self.load_picture(path)

    def _choose_gif(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.window,
            title="Choose a GIF for the LCD",
            filetypes=(("Animated GIF", "*.gif"), ("All files", "*.*")),
        )
        if path:
            self.load_animation(path)

    # ----- actions ---------------------------------------------------------

    def _send_selected(self) -> None:
        self._confirm_clear = False
        if self._prepared is None:
            self._set_message("Choose a picture or GIF first.", error=True)
        else:
            try:
                if self._source_kind == "picture":
                    error = self.app.lcd_send_picture(self._prepared)
                else:
                    error = self.app.lcd_send_animation(self._prepared)
            except Exception as exc:
                error = str(exc).strip() or "The LCD job couldn't start."
            if error:
                self._set_message(str(error), error=True)
            else:
                self._message = ""
                self._message_error = False
                self._success_message = ""
                self._job_error = ""
                self._frame_index = 0
        self._redraw()

    def _change_page(self, page: str) -> None:
        self._confirm_clear = False
        error = self.app.lcd_show_page(page)
        if error:
            self._set_message(str(error), error=True)
        else:
            self._preview_page = page
            self._message = ""
            self._message_error = False
            self._success_message = ""
            self._job_error = ""
        self._redraw()

    def _sync_clock(self) -> None:
        self._confirm_clear = False
        error = self.app.lcd_sync_clock()
        if error:
            self._set_message(str(error), error=True)
        else:
            self._message = ""
            self._message_error = False
            self._success_message = ""
            self._job_error = ""
        self._redraw()

    def _clear_stored_media(self) -> None:
        target_gif = self._preview_page == "gif"
        button_label = "Clear stored GIF" if target_gif else "Clear stored picture"
        if not self._confirm_clear:
            self._confirm_clear = True
            self._set_message(f"Click “{button_label}” again to remove it.", error=False)
            self._redraw()
            return
        self._confirm_clear = False
        error = self.app.lcd_clear_gif() if target_gif else self.app.lcd_clear_picture()
        if error:
            self._set_message(str(error), error=True)
        else:
            self._message = ""
            self._message_error = False
            self._success_message = ""
            self._job_error = ""
        self._redraw()

    def _activate(self, action: str) -> None:
        self.canvas.focus_set()
        if action.startswith("page:"):
            self._change_page(action.split(":", 1)[1])
        elif action == "sync_clock":
            self._sync_clock()
        elif action in ("clear_picture", "clear_gif"):
            self._clear_stored_media()
        elif action == "cancel_lcd":
            error = self.app.lcd_cancel_job()
            if error:
                self._set_message(str(error), error=True)
            self._redraw()
        elif action == "choose_picture":
            self._choose_picture()
        elif action == "choose_gif":
            self._choose_gif()
        elif action == "send":
            self._send_selected()
        elif action == "done":
            self.close()
        elif action.startswith("fit:"):
            self._confirm_clear = False
            fit = action.split(":", 1)[1]
            if fit != self._fit:
                self._fit = fit
                self._reload_source()
        elif action.startswith("rotation:"):
            self._confirm_clear = False
            try:
                rotation = int(action.split(":", 1)[1])
            except ValueError:
                return
            if rotation != self._rotation:
                self._rotation = rotation
                self._reload_source()
        elif action.startswith("gif_cap:"):
            self._confirm_clear = False
            try:
                cap = int(action.split(":", 1)[1])
            except ValueError:
                return
            if cap not in GIF_UPLOAD_CAPS or cap == self._gif_upload_cap:
                return
            previous_cap, previous_fps = self._gif_upload_cap, self._fps
            self._gif_upload_cap = cap
            if self._source_kind == "gif":
                # Let the loader recompute a playback rate that preserves the
                # animation's overall duration at the new frame count.
                self._fps = None
                if not self._reload_source():
                    self._gif_upload_cap, self._fps = previous_cap, previous_fps
                    self._redraw()
            else:
                self._redraw()
        elif action in ("fps_down", "fps_up"):
            self._confirm_clear = False
            if (self._source_kind == "gif" and self._timing == "uniform"
                    and self._fps is not None):
                self._fps = max(1, min(60, self._fps + (1 if action == "fps_up" else -1)))
                self._reload_source()
        elif action.startswith("tab:"):
            tab = action.split(":", 1)[1]
            if tab in LCD_TABS:
                self._tab = tab
                self._confirm_clear = False
                self._redraw()
        elif action.startswith("recent:"):
            try:
                index = int(action.split(":", 1)[1])
            except ValueError:
                return
            self._confirm_clear = False
            self._open_recent(index)
        elif action == "toggle_play":
            if self._source_kind == "gif" and self._animation is not None:
                self._preview_paused = not self._preview_paused
                if self._preview_paused:
                    if self._anim_after_id is not None:
                        try:
                            self.window.after_cancel(self._anim_after_id)
                        except tk.TclError:
                            pass
                        self._anim_after_id = None
                    self._anim_origin = None
                self._redraw()
        elif action in ("frame_prev", "frame_next"):
            self._step_frame(-1 if action == "frame_prev" else 1)
        elif action == "trim_start_minus":
            self._set_trim(start_delta=-1)
        elif action == "trim_start_plus":
            self._set_trim(start_delta=1)
        elif action == "trim_end_minus":
            self._set_trim(end_delta=-1)
        elif action == "trim_end_plus":
            self._set_trim(end_delta=1)
        elif action in ("timing:uniform", "timing:source"):
            self._set_timing(action.split(":", 1)[1])
        elif action == "reset_color":
            if self._source_kind in ("picture", "gif") and self._prepared is not None:
                self._brightness = lcd_image.DEFAULT_BRIGHTNESS
                self._gamma = lcd_image.DEFAULT_GAMMA
                self._reload_source()
        elif action == "reset_framing":
            if self._source_kind in ("picture", "gif") and self._prepared is not None:
                self._zoom = lcd_image.DEFAULT_ZOOM
                self._focus_x = lcd_image.DEFAULT_FOCUS
                self._focus_y = lcd_image.DEFAULT_FOCUS
                self._reload_source()

    def _step_frame(self, direction: int) -> None:
        if self._source_kind != "gif" or self._animation is None or self.app.lcd_busy:
            return
        frames = self._animation.frames
        if not frames:
            return
        self._preview_paused = True
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None
        self._anim_origin = None
        self._frame_index = (self._frame_index + direction) % len(frames)
        self._redraw()

    def _on_space(self, _event: tk.Event) -> str:
        if self._source_kind == "gif" and self._animation is not None:
            self._activate("toggle_play")
        return "break"

    def _set_timing(self, timing: str) -> None:
        if timing not in lcd_image.GIF_TIMING_MODES or timing == self._timing:
            return
        if self._source_kind != "gif" or self._animation is None or self.app.lcd_busy:
            return
        self._timing = timing
        # Returning to uniform should start from the natural rate for this
        # trimmed range instead of reusing a rate derived for original delays.
        if timing == "uniform":
            self._fps = None
        self._preview_paused = False
        self._reload_source()

    def _set_trim(self, *, start_delta: int = 0, end_delta: int = 0) -> None:
        if self._source_kind != "gif" or self._animation is None or self.app.lcd_busy:
            return
        total = self._animation.source_frames
        start = self._trim_start
        end = total - 1 if self._trim_end is None else self._trim_end
        if start_delta:
            start = max(0, min(end, start + start_delta))
        if end_delta:
            end = min(total - 1, max(start, end + end_delta))
        if start == self._trim_start and end == self._trim_end:
            return
        self._trim_start, self._trim_end = start, end
        self._frame_index = 0
        self._redraw()
        self._schedule_edit_reload()

    def _set_slider_from_x(self, name: str, x: float) -> None:
        spec = self._slider_specs.get(name)
        if spec is None:
            return
        x1, x2, low, high, step = spec
        if not self._can_edit_value(name):
            return
        ratio = max(0.0, min(1.0, (x - x1) / max(1.0, x2 - x1)))
        raw = low + ratio * (high - low)
        value = low + round((raw - low) / step) * step
        value = max(low, min(high, value))
        if name in ("trim_start", "trim_end"):
            if (self._source_kind != "gif" or self._animation is None
                    or self.app.lcd_busy):
                return
            total = self._animation.source_frames
            end = total - 1 if self._trim_end is None else self._trim_end
            wanted = int(round(value))
            if name == "trim_start":
                start = max(0, min(end, wanted))
                if start == self._trim_start:
                    return
                self._trim_start = start
            else:
                changed_end = max(self._trim_start, min(total - 1, wanted))
                if changed_end == end:
                    return
                self._trim_end = changed_end
            self._frame_index = 0
            self._redraw()
            self._schedule_edit_reload()
            return
        if name == "brightness":
            new_value: float | int = int(round(value))
        elif name == "focus_x" or name == "focus_y":
            new_value = round(float(value), 4)
        else:
            new_value = round(float(value), 3)
        current = getattr(self, "_" + name)
        if abs(float(current) - float(new_value)) < 1e-9:
            return
        # Pan and zoom are crop controls. Starting to adjust either while in
        # Fit/Stretch makes the framing mode explicit so the change is visible.
        if name in ("zoom", "focus_x", "focus_y") and self._fit != "crop":
            self._fit = "crop"
        setattr(self, "_" + name, new_value)
        self._redraw()
        self._schedule_edit_reload()

    def _can_edit_value(self, name: str) -> bool:
        if self.app.lcd_busy or self._prepared is None or self._source_kind not in ("picture", "gif"):
            return False
        if name in ("trim_start", "trim_end") and self._source_kind != "gif":
            return False
        return True

    # ----- app events ------------------------------------------------------

    def on_lcd_event(self, event: dict[str, Any]) -> None:
        """Refresh after the app's LCD worker reports progress or a result."""
        if self._closed:
            return
        kind = str(event.get("type", ""))
        snapshot = self.app.lcd_job_snapshot()
        if kind == "lcd_started":
            self._message = ""
            self._message_error = False
            self._success_message = ""
            self._job_error = ""
            self._confirm_clear = False
        elif kind == "lcd_progress":
            self._success_message = ""
            self._job_error = ""
        elif kind == "lcd_cancelled":
            self._message = str(snapshot.get("message", "LCD transfer cancelled."))
            self._message_error = False
            self._success_message = ""
            self._job_error = ""
            self._confirm_clear = False
        elif kind == "lcd_done":
            self._success_message = str(snapshot.get("message", ""))
            self._message = ""
            self._message_error = False
            self._job_error = ""
            self._confirm_clear = False
            action = str(event.get("action", snapshot.get("action", "")))
            if action in ("page", "upload_picture", "upload_gif", "delete_picture"):
                self._preview_page = self.app.lcd_current_page() or "home"
            if self._source_kind in ("picture", "gif"):
                self._frame_index = 0
        elif kind == "lcd_error":
            self._job_error = str(snapshot.get("message", "") or "The LCD didn't answer.")
            self._message = ""
            self._message_error = False
            self._success_message = ""
            action = str(event.get("action", snapshot.get("action", "")))
            if action == "page":
                self._preview_page = self.app.lcd_current_page() or "home"
        self._redraw()

    # ----- drawing helpers -------------------------------------------------

    def _box(self, action: str, box: tuple[float, float, float, float], enabled: bool) -> None:
        if enabled:
            self.hit_boxes[action] = box

    @staticmethod
    def _inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _on_motion(self, event: tk.Event) -> None:
        hit = any(self._inside(event.x, event.y, box) for box in self.hit_boxes.values())
        self.canvas.configure(cursor="hand2" if hit else "")

    def _on_click(self, event: tk.Event) -> None:
        for action, box in list(self.hit_boxes.items()):
            if self._inside(event.x, event.y, box):
                if action.startswith("slider:"):
                    self._drag_kind = action
                    self._drag_start_x = event.x
                    self._drag_start_y = event.y
                    self._drag_start_focus = (self._focus_x, self._focus_y)
                    self._set_slider_from_x(action.split(":", 1)[1], event.x)
                    return
                self._activate(action)
                return

    def _on_drag(self, event: tk.Event) -> None:
        if self._drag_kind is not None and self._drag_kind.startswith("slider:"):
            self._set_slider_from_x(self._drag_kind.split(":", 1)[1], event.x)

    def _on_release(self, _event: tk.Event) -> None:
        if self._drag_kind and self._edit_after_id is not None:
            self._apply_scheduled_edit()
        self._drag_kind = None

    def _small_button(
        self,
        c: tk.Canvas,
        box: tuple[float, float, float, float],
        label: str,
        action: str,
        *,
        enabled: bool,
        active: bool = False,
        font: tkfont.Font | None = None,
        danger: bool = False,
    ) -> None:
        x1, y1, x2, y2 = box
        if not enabled:
            fill, edge, fg = "#0C1623", "#1B2A3D", DIM
        elif active:
            fill, edge, fg = SELECT_FILL, SELECT_EDGE, ACCENT_TEXT
        elif danger:
            fill, edge, fg = "#24171D", "#75434A", "#FFC1C5"
        else:
            fill, edge, fg = INPUT, "#2C425E", MUTED
        rounded(c, x1, y1, x2, y2, 9, fill=fill, outline=edge, width=1)
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=label, fill=fg,
                      font=font or self.font_small)
        self._box(action, box, enabled)

    def _draw_preview(self, c: tk.Canvas) -> None:
        # A photo-inspired close-up of the keyboard's top-right corner: the
        # screen is set into the ivory deck beside the knob, not a generic card.
        rounded(c, 25, 122, 559, 405, 14, fill="#E8E2D4", outline="#B8AF9E",
                width=1, tag="lcd_device")
        c.create_line(40, 123.5, 543, 123.5, fill="#F7F3E8", width=1.2,
                      tags=("lcd_device",))
        c.create_line(33, 403, 551, 403, fill="#D7D0C0", width=1,
                      tags=("lcd_device",))
        rounded(c, 78, 142, 482, 386, 15, fill="#BEB6A6", outline="", width=0,
                tag="lcd_device")
        rounded(c, 80, 137, 480, 383, 14, fill="#05090B", outline="#1C2A2B",
                width=1.5, tag="lcd_device")
        c.create_line(94, 138.5, 465, 138.5, fill="#29393A", width=1,
                      tags=("lcd_device",))
        self._photo = None
        page = self._preview_page
        if page == "home":
            self._draw_home_screen(c)
        elif page == "picture" and self._picture is None:
            self._draw_page_placeholder(c, "picture")
        elif page == "gif" and self._animation is None:
            self._draw_page_placeholder(c, "gif")
        else:
            source = self._picture if page == "picture" else self._animation
            try:
                if page == "gif":
                    # Resize and build the Tk images once. Rebuilding them on
                    # every tick churned Tk/Python objects and made the preview
                    # hitch for hundreds of milliseconds between frames.
                    photos = self._animation_photos()
                    self._photo = photos[self._frame_index % len(photos)]
                else:
                    frame = source.image
                    resized = frame.convert("RGB").resize(
                        (SCREEN_W, SCREEN_H), Image.Resampling.NEAREST
                    )
                    self._photo = ImageTk.PhotoImage(resized, master=self.window)
                c.create_image(SCREEN_X, SCREEN_Y, anchor="nw", image=self._photo,
                               tags=("lcd_photo",))
            except Exception as exc:
                if page == "picture":
                    self._picture = None
                else:
                    self._animation = None
                    self._anim_photos.clear()
                if self._source_kind == page:
                    self._prepared = None
                self._set_message(f"Couldn't preview that file: {exc}", error=True)
                self._draw_page_placeholder(c, page)
        # The knob sits alongside the screen and in front of the ivory deck.
        self._draw_knob(c)

    def _draw_page_placeholder(self, c: tk.Canvas, page: str) -> None:
        """An empty-state screen that makes Home / Picture / GIF unmistakable."""
        x1, y1, x2, y2 = SCREEN_X, SCREEN_Y, SCREEN_X + SCREEN_W, SCREEN_Y + SCREEN_H
        tags = ("lcd_placeholder",)
        for index in range(10):
            top = y1 + SCREEN_H * index / 10
            bottom = y1 + SCREEN_H * (index + 1) / 10
            c.create_rectangle(x1, top, x2, bottom, outline="",
                               fill=blend("#0B1B26", "#050A10", index / 9),
                               tags=tags)
        accent = LCD_CYAN if page == "picture" else LCD_MINT
        cx, cy = x1 + SCREEN_W / 2, y1 + 76
        if page == "picture":
            # A small landscape / photo glyph.
            rounded(c, cx - 43, cy - 29, cx + 43, cy + 29, 8, fill="#0B202C",
                    outline=accent, width=2.2, tag=tags)
            c.create_oval(cx - 31, cy - 18, cx - 19, cy - 6, fill=accent, outline="", tags=tags)
            c.create_polygon(cx - 34, cy + 20, cx - 13, cy - 2, cx + 1, cy + 12,
                             cx + 13, cy + 1, cx + 35, cy + 20, fill=accent, outline="",
                             width=0, tags=tags)
        else:
            # A mini film strip with a play triangle.
            rounded(c, cx - 43, cy - 28, cx + 43, cy + 28, 8, fill="#0B2021",
                    outline=accent, width=2.2, tag=tags)
            for offset in (-31, 27):
                for hole in (-18, -6, 6, 18):
                    rounded(c, cx + offset, cy + hole - 3, cx + offset + 4, cy + hole + 3,
                            1.2, fill=accent, outline="", width=0, tag=tags)
            c.create_polygon(cx - 10, cy - 12, cx - 10, cy + 12, cx + 13, cy,
                             fill=accent, outline="", width=0, tags=tags)
        c.create_text(cx, y1 + 133, text=f"{page.upper()} SCREEN", fill=accent,
                      font=self.font_overline, tags=("lcd_placeholder", "lcd_placeholder_text"))
        action = "Choose a picture below to see it here." if page == "picture" else "Choose a GIF below to see it move here."
        c.create_text(cx, y1 + 158, text=action, fill=LCD_TEXT, font=self.font_body,
                      tags=("lcd_placeholder", "lcd_placeholder_text"))
        c.create_text(cx, y1 + 179, text="Local preview · nothing is sent yet",
                      fill="#8297A9", font=self.font_small, tags=("lcd_placeholder",))

    def _draw_knob(self, c: tk.Canvas) -> None:
        """The silver bezel and ivory cap of the volume knob, in local preview art."""
        cx, cy, radius = KNOB_CX, KNOB_CY, KNOB_RADIUS
        tags = ("lcd_knob",)
        c.create_oval(cx - radius - 2, cy - radius + 4, cx + radius + 2,
                      cy + radius + 5, fill="#C3BAAA", outline="", tags=tags)
        c.create_oval(cx - radius - 1, cy - radius - 1, cx + radius + 1,
                      cy + radius + 1, fill="#576367", outline="#313C40",
                      width=1, tags=tags)
        c.create_oval(cx - radius + 2, cy - radius + 2, cx + radius - 2,
                      cy + radius - 2, fill="#8D9DA2", outline="#D5DCD8",
                      width=1, tags=tags)
        c.create_oval(cx - radius + 6, cy - radius + 6, cx + radius - 6,
                      cy + radius - 6, fill="#BDC4BC", outline="#65777D",
                      width=1.4, tags=tags)
        c.create_oval(cx - radius + 9, cy - radius + 9, cx + radius - 9,
                      cy + radius - 9, fill="#DDDCCF", outline="#F4F0E4",
                      width=1.1, tags=tags)
        c.create_oval(cx - radius + 12, cy - radius + 12, cx + radius - 12,
                      cy + radius - 12, fill="#EEE8D8", outline="#FBF7EC",
                      width=1, tags=tags)
        c.create_arc(cx - radius + 14, cy - radius + 14, cx + radius - 14,
                     cy + radius - 14, start=205, extent=130, style="arc",
                     outline="#CEC5AF", width=1.2, tags=tags)
        c.create_arc(cx - radius + 10, cy - radius + 10, cx + radius - 10,
                     cy + radius - 10, start=112, extent=74, style="arc",
                     outline="#F8F6EA", width=1.4, tags=tags)

    def _draw_home_screen(self, c: tk.Canvas) -> None:
        """The stock clock / status page, matching the keyboard's LCD layout."""
        x1, y1, x2, y2 = SCREEN_X, SCREEN_Y, SCREEN_X + SCREEN_W, SCREEN_Y + SCREEN_H
        # A barely-there green-tinted glass gradient instead of a bright HUD.
        bands = 12
        for index in range(bands):
            band_y1 = y1 + SCREEN_H * index / bands
            band_y2 = y1 + SCREEN_H * (index + 1) / bands
            colour = blend(LCD_BG_TOP, LCD_BG_BOTTOM, index / (bands - 1))
            c.create_rectangle(x1, band_y1, x2, band_y2, fill=colour, outline="",
                               tags=("lcd_home", "lcd_home_bg"))
        # A soft diagonal reflection across the glossy cover glass.
        c.create_polygon(x1 + 5, y1, x1 + 154, y1, x1 + 52, y2, x1, y2,
                         x1, y1 + 25, fill="#0C1B1B", outline="",
                         tags=("lcd_home", "lcd_home_bg"))

        # Date and clock follow this PC, just like a live local illustration.
        now = datetime.now()
        c.create_text(x1 + 24, y1 + 19, anchor="nw", text=now.strftime("%m/%d"),
                      fill=LCD_TEXT, font=self.font_date,
                      tags=("lcd_home", "lcd_home_text"))
        c.create_text(x1 + 192, y1 + 119, text=now.strftime("%H:%M"), fill=LCD_TEXT,
                      font=self.font_clock,
                      tags=("lcd_home", "lcd_home_text", "lcd_home_clock"))

        # Battery: five mint bars inside a thin outline, followed by a cyan bolt.
        tag = ("lcd_home", "lcd_home_battery")
        bat_x, bat_y, bat_w, bat_h = x1 + 288, y1 + 32, 44, 21
        halo = blend(LCD_MINT, LCD_BG_TOP, 0.62)
        rounded(c, bat_x - 2, bat_y - 2, bat_x + bat_w + 6, bat_y + bat_h + 2,
                7, fill="", outline=halo, width=4, tag=tag)
        rounded(c, bat_x, bat_y, bat_x + bat_w, bat_y + bat_h, 5, fill="",
                outline=LCD_MINT, width=1.9, tag=tag)
        rounded(c, bat_x + bat_w - 1, bat_y + 6, bat_x + bat_w + 4, bat_y + 15,
                1.8, fill=LCD_MINT, outline="", width=0, tag=tag)
        for index in range(5):
            bar_x = bat_x + 8 + index * 5.9
            c.create_rectangle(bar_x, bat_y + 4, bar_x + 4.1, bat_y + bat_h - 4,
                               fill=LCD_MINT, outline="", tags=tag)
        bolt_x, bolt_y = bat_x + 55, bat_y - 5
        points = (bolt_x + 11, bolt_y, bolt_x, bolt_y + 15, bolt_x + 7, bolt_y + 15,
                  bolt_x + 5, bolt_y + 26, bolt_x + 18, bolt_y + 11,
                  bolt_x + 10, bolt_y + 11)
        c.create_polygon(points, fill=LCD_CYAN, outline="#A6F5FF", width=1,
                         tags=("lcd_home", "lcd_home_battery"))

        # Four status boxes along the bottom: lock, A, 2.4G and WIN.
        box_w, box_h, gap = 54, 45, 28
        box_y1 = y1 + 164
        box_y2 = box_y1 + box_h
        start_x = x1 + (SCREEN_W - (4 * box_w + 3 * gap)) / 2
        for index, label in enumerate(("lock", "A", "2.4G", "WIN")):
            bx1 = start_x + index * (box_w + gap)
            bx2 = bx1 + box_w
            cx, cy = (bx1 + bx2) / 2, (box_y1 + box_y2) / 2
            bright = index >= 2
            fg = (LCD_MINT, LCD_CYAN)[index - 2] if bright else (LCD_LOCK, LCD_A)[index]
            box_tags = ("lcd_home", "lcd_home_status")
            if bright:
                glow = blend(fg, LCD_BG_BOTTOM, 0.55)
                rounded(c, bx1 - 2, box_y1 - 2, bx2 + 2, box_y2 + 2, 10,
                        fill="", outline=glow, width=4.2, tag=box_tags)
            rounded(c, bx1, box_y1, bx2, box_y2, 8, fill="", outline=fg,
                    width=2.1, tag=box_tags)
            if index == 0:
                # Padlock: shackle, body and four short ribs.
                c.create_arc(cx - 5.5, cy - 13, cx + 5.5, cy + 2, start=0,
                             extent=180, style="arc", outline=fg, width=1.7,
                             tags=box_tags)
                rounded(c, cx - 8.5, cy - 3, cx + 8.5, cy + 10, 2.6, fill="",
                        outline=fg, width=1.7, tag=box_tags)
                for offset in (-4.5, -1.5, 1.5, 4.5):
                    c.create_line(cx + offset, cy + 1, cx + offset, cy + 6.5,
                                  fill=fg, width=1.2, tags=box_tags)
            elif index == 1:
                c.create_text(cx, cy - 0.5, text="A", fill=fg, font=self.font_lock,
                              tags=("lcd_home", "lcd_home_text", "lcd_home_status_text"))
            else:
                c.create_text(cx, cy - 0.5, text=label, fill=fg, font=self.font_lcd,
                              tags=("lcd_home", "lcd_home_text", "lcd_home_status_text"))

    def _draw_status_text(self, snapshot: dict[str, Any], *, busy: bool) -> tuple[str, str]:
        if busy:
            return str(snapshot.get("message") or "Sending to the LCD…"), ACCENT
        if self._message:
            return self._message, DANGER if self._message_error else ACCENT
        if self._job_error:
            return self._job_error, DANGER
        if self._success_message:
            return self._success_message, SUCCESS
        if not self.app._is_connected():
            return "Connect the keyboard over USB-C to send changes to its LCD.", ACCENT
        return "Ready. Choose a picture or GIF, then send it to the keyboard.", MUTED

    # ----- v2 layout --------------------------------------------------------

    def _draw_slider(
        self,
        c: tk.Canvas,
        name: str,
        x1: float,
        x2: float,
        y: float,
        value: float,
        low: float,
        high: float,
        step: float,
        *,
        enabled: bool,
    ) -> None:
        frac = max(0.0, min(1.0, (float(value) - low) / max(1e-9, high - low)))
        knx = x1 + (x2 - x1) * frac
        track = "#16263A" if enabled else "#101B29"
        rounded(c, x1, y - 3, x2, y + 3, 3, fill=track, outline="", width=0)
        if enabled and frac > 0:
            rounded(c, x1, y - 3, max(x1 + 5, knx), y + 3, 3, fill="#B86A37",
                    outline="", width=0)
        knob_fill = "#FBE9D7" if enabled else "#41536A"
        knob_edge = ACCENT if enabled else "#28394C"
        c.create_oval(knx - 6.5, y - 6.5, knx + 6.5, y + 6.5, fill=knob_fill,
                      outline=knob_edge, width=1.5)
        self._slider_specs[name] = (x1, x2, low, high, step)
        self._box(f"slider:{name}", (x1 - 7, y - 13, x2 + 7, y + 13), enabled)

    def _draw_compare_preview(self, c: tk.Canvas, busy: bool) -> None:
        """Unadjusted source (same crop/look) next to the final LCD preview."""
        cx = COMPARE_X + COMPARE_W / 2
        if self._prepared is None:
            rounded(c, COMPARE_X - 2, COMPARE_Y - 2, COMPARE_X + COMPARE_W + 2,
                    COMPARE_Y + COMPARE_H + 2, 11, fill="#0A1421", outline="#22364C", width=1)
            c.create_text(cx, COMPARE_Y + 47, text="SOURCE", fill=DIM, font=self.font_overline)
            c.create_text(cx, COMPARE_Y + 67, text="Before adjustments", fill=DIM,
                          font=self.font_small)
            return
        try:
            if self._source_kind == "gif" and self._animation is not None:
                self._animation_photos()
                self._compare_photo = self._anim_compare_photos[
                    self._frame_index % len(self._anim_compare_photos)
                ]
                src_index = self._animation.frame_indices[self._frame_index % len(self._animation.frame_indices)]
                detail = f"Source frame {src_index + 1} of {self._animation.source_frames}"
            else:
                frame = self._picture.compare_image if self._picture is not None else self._prepared.compare_image
                resized = frame.convert("RGB").resize((COMPARE_W, COMPARE_H), Image.Resampling.NEAREST)
                self._compare_photo = ImageTk.PhotoImage(resized, master=self.window)
                w, h = self._prepared.source_size
                detail = f"Original framing · {w} × {h} px"
            c.create_image(COMPARE_X, COMPARE_Y, anchor="nw", image=self._compare_photo,
                           tags=("lcd_compare_photo",))
            rounded(c, COMPARE_X - 2, COMPARE_Y - 2, COMPARE_X + COMPARE_W + 2,
                    COMPARE_Y + COMPARE_H + 2, 11, fill="", outline="#334B63", width=1)
            c.create_text(cx, 298, text="SOURCE · BEFORE ADJUSTMENTS", fill=MUTED,
                          font=self.font_overline)
            c.create_text(cx, 315, text=detail, fill=DIM, font=self.font_small,
                          tags=("lcd_compare_detail",))
            if self._source_kind == "gif" and self._animation is not None:
                n = len(self._animation.frames)
                c.create_text(cx, 337, text=f"Frame {self._frame_index + 1} / {n}",
                              fill=ACCENT_TEXT, font=self.font_small, tags=("lcd_frame_counter",))
                self._small_button(c, (594, 349, 654, 383), "Prev", "frame_prev",
                                   enabled=not busy, font=self.font_small)
                self._small_button(c, (662, 349, 734, 383),
                                   "Play" if self._preview_paused else "Pause",
                                   "toggle_play", enabled=not busy, font=self.font_small)
                self._small_button(c, (742, 349, 802, 383), "Next", "frame_next",
                                   enabled=not busy, font=self.font_small)
                c.create_text(cx, 402, text="← → step frames · Space to play/pause",
                              fill=DIM, font=self.font_small)
            else:
                c.create_text(cx, 343, text="Only the LCD copy is adjusted.", fill=DIM,
                              font=self.font_small)
                c.create_text(cx, 361, text="Your source file stays untouched.", fill=DIM,
                              font=self.font_small)
        except Exception:
            self._compare_photo = None
            c.create_text(cx, COMPARE_Y + 50, text="Source preview unavailable", fill=DIM,
                          font=self.font_small)

    def _draw_source_tab(self, c: tk.Canvas, busy: bool, has_source: bool, has_gif: bool) -> None:
        c.create_text(42, 544, anchor="w", text="FIT", fill=DIM, font=self.font_overline)
        for index, (key, label) in enumerate((("fit", "Fit"), ("crop", "Fill"), ("stretch", "Stretch"))):
            bx1 = 42 + index * 80
            self._small_button(c, (bx1, 560, bx1 + 74, 600), label, f"fit:{key}",
                               enabled=bool(has_source and not busy), active=self._fit == key)

        c.create_text(302, 544, anchor="w", text="ROTATION", fill=DIM, font=self.font_overline)
        for index, degrees in enumerate((0, 90, 180, 270)):
            bx1 = 302 + index * 59
            self._small_button(c, (bx1, 560, bx1 + 53, 600), f"{degrees}°", f"rotation:{degrees}",
                               enabled=bool(has_source and not busy), active=self._rotation == degrees)

        c.create_text(556, 544, anchor="w", text="GIF PLAYBACK FPS", fill=DIM, font=self.font_overline)
        has_fps = bool(has_gif and self._timing == "uniform" and not busy)
        self._small_button(c, (556, 560, 597, 600), "−", "fps_down", enabled=has_fps,
                           font=self.font_label)
        c.create_text(620, 580, text=str(self._fps) if has_gif and self._fps is not None else "—",
                      fill=TEXT if has_gif else DIM, font=self.font_label)
        self._small_button(c, (644, 560, 685, 600), "+", "fps_up", enabled=has_fps,
                           font=self.font_label)

        c.create_text(714, 544, anchor="w", fill=DIM, font=self.font_overline,
                      text="GIF UPLOAD SIZE  ·  FEWER = FASTER")
        for index, cap in enumerate(GIF_UPLOAD_CAPS):
            bx1 = 714 + index * 143
            label = f"Fast · {cap} frames" if cap == GIF_UPLOAD_CAPS[0] else f"Full · {cap} frames"
            self._small_button(c, (bx1, 560, bx1 + 135, 600), label, f"gif_cap:{cap}",
                               enabled=has_gif and not busy, active=self._gif_upload_cap == cap,
                               font=self.font_small)

        if has_source and self._source_kind == "gif" and self._animation is not None:
            hint = (f"{self._animation.source_frames} source frames · "
                    f"{len(self._animation.frames)} upload frames. Trim and timing live on the GIF timing tab.")
        elif has_source:
            hint = "Use Adjust image for brightness, gamma, zoom and pan. Your original file is never edited."
        else:
            hint = "Choose a PNG, JPEG or GIF. Preview and edits are local until you press Send."
        c.create_text(42, 622, anchor="w", text=self._shorten(hint, 130), fill=MUTED, font=self.font_small)

        c.create_line(42, 640, 1138, 640, fill="#1B2C42")
        c.create_text(42, 656, anchor="w", text="RECENT FILES  ·  REOPEN WITH YOUR SAVED LOOK",
                      fill=DIM, font=self.font_overline)
        recent = self._recent_files()
        if not recent:
            c.create_text(42, 681, anchor="w", fill=DIM, font=self.font_small,
                          text="No recent files yet. Files you open will appear here with their framing and color settings.")
        else:
            active_key = self._recipe_key(self._source_path) if self._source_path is not None else ""
            for index, item in enumerate(recent[:RECENT_FILE_LIMIT]):
                bx1 = 42 + index * 184
                active = self._recipe_key(item) == active_key
                label = ("● " if active else "") + self._shorten(Path(item).name, 21)
                self._small_button(c, (bx1, 674, bx1 + 176, 712), label, f"recent:{index}",
                                   enabled=not busy, active=active, font=self.font_small)
            c.create_text(42, 722, anchor="w", fill=DIM, font=self.font_small,
                          text="Reopening a file restores its crop, color settings and GIF timing. Save to keyboard still sends only when you choose it.")

    def _draw_gif_timing_tab(self, c: tk.Canvas, busy: bool, has_gif: bool) -> None:
        enabled = bool(has_gif and not busy and self._animation is not None)
        c.create_text(42, 544, anchor="w", text="TRIM  ·  INCLUSIVE SOURCE FRAMES", fill=ACCENT,
                      font=self.font_overline)
        if enabled and self._animation is not None:
            total = self._animation.source_frames
            start = self._trim_start
            end = self._animation.trim_end
            end = total - 1 if self._trim_end is None else end
            for name, label, y, value, minus_action, plus_action in (
                ("trim_start", "FIRST FRAME", 586, start, "trim_start_minus", "trim_start_plus"),
                ("trim_end", "LAST FRAME", 632, end, "trim_end_minus", "trim_end_plus"),
            ):
                c.create_text(42, y, anchor="w", text=label, fill=TEXT, font=self.font_label)
                self._small_button(c, (160, y - 15, 196, y + 15), "−", minus_action,
                                   enabled=enabled, font=self.font_label)
                self._small_button(c, (202, y - 15, 238, y + 15), "+", plus_action,
                                   enabled=enabled, font=self.font_label)
                self._draw_slider(c, name, 268, 790, y, value, 0, total - 1, 1, enabled=enabled)
                c.create_text(812, y, anchor="w", text=f"{value + 1:02d} / {total:02d}",
                              fill=TEXT, font=self.font_label)
            trim_note = (f"Previewing source frames {start + 1}–{end + 1} of {total}. "
                         "Drag the handles or use − / + to trim the loop.")
        else:
            for y, label in ((586, "FIRST FRAME"), (632, "LAST FRAME")):
                c.create_text(42, y, anchor="w", text=label, fill=DIM, font=self.font_label)
                self._small_button(c, (160, y - 15, 196, y + 15), "−", "trim_start_minus",
                                   enabled=False, font=self.font_label)
                self._small_button(c, (202, y - 15, 238, y + 15), "+", "trim_start_plus",
                                   enabled=False, font=self.font_label)
                c.create_line(268, y, 790, y, fill="#1C2D42", width=4)
                c.create_text(812, y, anchor="w", text="— / —", fill=DIM, font=self.font_label)
            trim_note = "Load a GIF to choose its frame range and timing."
        c.create_text(42, 657, anchor="w", text=trim_note, fill=DIM, font=self.font_small)

        c.create_text(42, 691, anchor="w", text="TIMING", fill=TEXT, font=self.font_label)
        self._small_button(c, (134, 672, 448, 710),
                           "Uniform · steady FPS", "timing:uniform",
                           enabled=enabled, active=self._timing == "uniform", font=self.font_small)
        self._small_button(c, (456, 672, 790, 710),
                           "Original timing · auto FPS", "timing:source",
                           enabled=enabled, active=self._timing == "source", font=self.font_small)
        timing_note = ("Uniform uses one editable FPS. Original timing repeats frames to approximate "
                       "the trimmed GIF's own delays at one LCD-safe FPS.")
        c.create_text(42, 724, anchor="w", text=self._shorten(timing_note, 144), fill=DIM,
                      font=self.font_small)

    def _draw_adjust_tab(self, c: tk.Canvas, busy: bool, has_source: bool) -> None:
        enabled = bool(has_source and not busy)
        c.create_text(42, 546, anchor="w", text="COLOR ADJUSTMENTS", fill=ACCENT,
                      font=self.font_overline)
        brightness_text = f"{self._brightness:+d}%" if self._brightness else "0%"
        c.create_text(42, 579, anchor="w", text="BRIGHTNESS", fill=TEXT, font=self.font_label)
        c.create_text(540, 579, anchor="e", text=brightness_text, fill=ACCENT_TEXT if enabled else DIM,
                      font=self.font_label)
        self._draw_slider(c, "brightness", 42, 540, 601, self._brightness,
                          *lcd_image.BRIGHTNESS_RANGE, 5, enabled=enabled)
        c.create_text(42, 632, anchor="w", text="GAMMA", fill=TEXT, font=self.font_label)
        c.create_text(540, 632, anchor="e", text=f"{self._gamma:.2f}×",
                      fill=ACCENT_TEXT if enabled else DIM, font=self.font_label)
        self._draw_slider(c, "gamma", 42, 540, 654, self._gamma,
                          *lcd_image.GAMMA_RANGE, 0.05, enabled=enabled)
        self._small_button(c, (42, 678, 206, 716), "Reset color", "reset_color",
                           enabled=enabled, font=self.font_small)
        c.create_text(224, 697, anchor="w", text="Brightness lifts the whole image; gamma shapes midtones.",
                      fill=DIM, font=self.font_small)

        c.create_text(620, 546, anchor="w", text="PAN & ZOOM  ·  FILL MODE", fill=ACCENT,
                      font=self.font_overline)
        self._small_button(c, (1006, 532, 1138, 560), "Reset framing", "reset_framing",
                           enabled=enabled, font=self.font_small)
        c.create_text(620, 579, anchor="w", text="ZOOM", fill=TEXT, font=self.font_label)
        c.create_text(1138, 579, anchor="e", text=f"{self._zoom:.2f}×",
                      fill=ACCENT_TEXT if enabled else DIM, font=self.font_label)
        self._draw_slider(c, "zoom", 620, 1138, 601, self._zoom,
                          *lcd_image.ZOOM_RANGE, 0.05, enabled=enabled)
        c.create_text(620, 632, anchor="w", text="PAN HORIZONTAL", fill=TEXT, font=self.font_label)
        c.create_text(1138, 632, anchor="e", text=f"{self._focus_x * 100:.0f}%",
                      fill=ACCENT_TEXT if enabled else DIM, font=self.font_label)
        self._draw_slider(c, "focus_x", 620, 1138, 654, self._focus_x, 0, 1, 0.01, enabled=enabled)
        c.create_text(620, 682, anchor="w", text="PAN VERTICAL", fill=TEXT, font=self.font_label)
        c.create_text(1138, 682, anchor="e", text=f"{self._focus_y * 100:.0f}%",
                      fill=ACCENT_TEXT if enabled else DIM, font=self.font_label)
        self._draw_slider(c, "focus_y", 620, 1138, 704, self._focus_y, 0, 1, 0.01, enabled=enabled)
        c.create_text(42, 724, anchor="w", fill=DIM, font=self.font_small,
                      text="Color settings change only the LCD copy. Moving Zoom or Pan switches Fit to Fill; Reset framing returns to 1.0× centered.")

    def _transfer_estimate_seconds(self) -> float | None:
        """Nominal transfer time for the prepared source, cached per render."""
        prepared = self._prepared
        if prepared is None:
            return None
        if self._source_kind == "gif":
            if self._fps is None:
                return None
            signature = int(self._fps)
            cached = self._transfer_estimate_cache
            if cached is not None and cached[0] is prepared and cached[1] == signature:
                return cached[2]
            steps = lcd_protocol.tx_gif(list(prepared.pixels), signature) + lcd_protocol.tx_page("gif")
        elif self._source_kind == "picture":
            signature = None
            cached = self._transfer_estimate_cache
            if cached is not None and cached[0] is prepared and cached[1] is None:
                return cached[2]
            steps = lcd_protocol.tx_picture(prepared.pixels)
        else:
            return None
        estimate = lcd_protocol.estimate_transfer_seconds(steps)
        self._transfer_estimate_cache = (prepared, signature, estimate)
        return estimate

    def _redraw(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete("all")
        self.hit_boxes.clear()
        self._slider_specs.clear()
        self._compare_photo = None
        self._photo = None
        snapshot = self.app.lcd_job_snapshot()
        busy = bool(self.app.lcd_busy or snapshot.get("state") == "busy")
        can_control = bool(self.app._is_connected() and not busy)
        page = self._preview_page
        has_source = self._prepared is not None
        has_gif = bool(self._source_kind == "gif" and self._animation is not None)

        # Header.
        rounded(c, 29, 25, 34, 52, 2.5, fill=ACCENT)
        c.create_text(47, 19, anchor="nw", text="Customize LCD", fill=TEXT, font=self.font_title)
        c.create_text(48, 53, anchor="nw", fill=MUTED, font=self.font_body,
                      text="Prepare pictures and GIFs for your keyboard's screen. Your lighting stays untouched.")
        rounded(c, 902, 27, 1156, 56, 14, fill="#101C2B", outline="#263A52", width=1)
        c.create_text(1029, 42, text="KEYBOARD LCD  ·  160 × 96 px", fill=ACCENT,
                      font=self.font_overline)

        # Preview card with the actual RGB565 output and an unadjusted source.
        rounded(c, 24, 88, 848, 434, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(42, 106, anchor="w", text="LCD PREVIEW", fill=MUTED, font=self.font_overline)
        if page == "home":
            badge = "HOME  ·  ILLUSTRATION"
        elif page == "gif" and has_gif:
            mode = "ORIGINAL TIMING" if self._timing == "source" else "UNIFORM TIMING"
            badge = f"GIF  ·  {mode}  ·  {self._fps} FPS"
        elif page == "picture" and self._picture is not None:
            badge = "PICTURE  ·  LOCAL PREVIEW"
        elif page == "gif":
            badge = "GIF  ·  NO FILE YET"
        else:
            badge = "PICTURE  ·  NO FILE YET"
        c.create_text(828, 106, anchor="e", text=badge, fill=ACCENT, font=self.font_overline)
        self._draw_preview(c)
        self._draw_compare_preview(c, busy)

        # LCD screens.
        rounded(c, 864, 88, 1156, 178, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(882, 104, anchor="w", text="LCD SCREENS", fill=MUTED, font=self.font_overline)
        page_specs = (("home", "Home"), ("picture", "Picture"), ("gif", "GIF"))
        for index, (key, label) in enumerate(page_specs):
            bx1 = 880 + index * 89
            box = (bx1, 124, bx1 + 82, 162)
            self._small_button(c, box, f"{label} ✓" if page == key else label, f"page:{key}",
                               enabled=can_control, active=page == key, font=self.font_small)

        # Live GIF status card (read-only; the editable speed is below).
        rounded(c, 864, 188, 1156, 300, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(882, 204, anchor="w", text="GIF SPEED", fill=MUTED, font=self.font_overline)
        if has_gif and self._fps is not None:
            c.create_text(882, 226, anchor="w", text=f"{self._fps} FPS", fill=TEXT, font=self.font_title)
            c.create_text(1138, 234, anchor="e", text=f"{len(self._animation.frames)} frames",
                          fill=ACCENT_TEXT, font=self.font_small)
            timing_label = ("Original delays · approximate" if self._timing == "source"
                            else "Uniform speed · editable")
            c.create_text(882, 262, anchor="w", text=timing_label, fill=MUTED, font=self.font_small)
            playback = self._animation.playback_duration_ms / 1000.0
            c.create_text(882, 280, anchor="w", text=f"Plays for about {playback:.1f} s on the LCD",
                          fill=DIM, font=self.font_small)
        else:
            c.create_text(882, 228, anchor="w", text="— FPS", fill=DIM, font=self.font_title)
            c.create_text(882, 267, anchor="w", text="Load a GIF to see its LCD playback speed.",
                          fill=DIM, font=self.font_small)

        # Device quick actions.
        rounded(c, 864, 310, 1156, 434, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(882, 326, anchor="w", text="KEYBOARD ACTIONS", fill=MUTED, font=self.font_overline)
        self._small_button(c, (882, 344, 1138, 379), "Sync clock to this PC", "sync_clock",
                           enabled=can_control, font=self.font_label)
        if page in ("picture", "gif"):
            is_gif = page == "gif"
            clear_label = "Click again to confirm removal" if self._confirm_clear else (
                "Clear stored GIF" if is_gif else "Clear stored picture"
            )
            self._small_button(
                c, (882, 386, 1138, 421), clear_label,
                "clear_gif" if is_gif else "clear_picture",
                enabled=can_control, font=self.font_label, danger=True,
            )

        # Source, timing and adjustment workspace.
        rounded(c, 24, 446, 1156, 766, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(42, 463, anchor="w", text="SOURCE  ·  YOUR PICTURE OR GIF", fill=ACCENT,
                      font=self.font_overline)
        self._small_button(c, (42, 478, 248, 518), "Choose picture…", "choose_picture",
                           enabled=not busy, active=self._source_kind == "picture",
                           font=self.font_label)
        self._small_button(c, (256, 478, 436, 518), "Choose GIF…", "choose_gif",
                           enabled=not busy, active=self._source_kind == "gif",
                           font=self.font_label)
        if not has_source or self._prepared is None:
            title_text = "No file chosen yet"
            detail_text = "Prepared on this PC only · nothing is sent until Send."
        else:
            title_text = self._shorten(str(self._prepared.title), 32)
            source_w, source_h = self._prepared.source_size
            if self._source_kind == "picture":
                detail_text = f"{source_w}×{source_h} source → 160×96 LCD"
            else:
                detail_text = (f"{source_w}×{source_h} · {self._animation.source_frames} source frames · "
                               f"{len(self._animation.frames)} in this preview")
        c.create_text(448, 488, anchor="w", text=title_text, fill=TEXT, font=self.font_label)
        c.create_text(448, 507, anchor="w", text=self._shorten(detail_text, 50), fill=MUTED,
                      font=self.font_small)
        for index, (tab, label) in enumerate((("source", "Source"), ("gif", "GIF timing"),
                                              ("adjust", "Adjust image"))):
            bx1 = 724 + index * 140
            self._small_button(c, (bx1, 478, bx1 + 132, 518), label, f"tab:{tab}",
                               enabled=True, active=self._tab == tab, font=self.font_label)
        c.create_line(42, 530, 1138, 530, fill="#1D3048")

        if self._tab == "source":
            self._draw_source_tab(c, busy, has_source, has_gif)
        elif self._tab == "gif":
            self._draw_gif_timing_tab(c, busy, has_gif)
        else:
            self._draw_adjust_tab(c, busy, has_source)

        # Status and transfer actions stay visible below the workspace. They
        # live outside the lower card so the footer always fits a 1080p screen
        # (including the window chrome and taskbar).
        status_text, status_color = self._draw_status_text(snapshot, busy=busy)
        c.create_text(30, 784, anchor="w", text=self._shorten(status_text, 116), fill=status_color,
                      font=self.font_body)
        if busy:
            total = max(0, int(snapshot.get("total", 0)))
            done = max(0, min(total, int(snapshot.get("done", 0))))
            rounded(c, 30, 800, 822, 809, 4.5, fill="#1A2A3D", outline="", width=0)
            if total and done:
                rounded(c, 30, 800, 30 + max(10, int(792 * done / total)), 809, 4.5,
                        fill=ACCENT, outline="", width=0)
            cancelling = bool(snapshot.get("cancelling"))
            step_text = ("Stopping after the current packet…" if cancelling
                         else f"{done} / {total} steps")
            c.create_text(834, 805, anchor="w", text=step_text, fill=MUTED, font=self.font_small)
        else:
            estimate_seconds = self._transfer_estimate_seconds()
            estimate_text = (
                f"Estimated transfer: about {format_transfer_estimate(estimate_seconds)}"
                if estimate_seconds is not None
                else ""
            )
            if has_source and not can_control and not self.app._is_connected():
                hint = (f"Connect wired USB to send · {estimate_text}." if estimate_text
                        else "Connect wired USB to send.")
            elif has_source and has_gif and not busy:
                frames = len(self._animation.frames)
                hint = (f"{frames} frames to send · {estimate_text} · USB-C required. "
                        "Nothing is sent until Send." if estimate_text
                        else f"{frames} frames to send · USB-C required. Nothing is sent until Send.")
            elif has_source:
                hint = (f"{estimate_text} · Nothing is sent while you adjust." if estimate_text
                        else "Nothing is sent while you adjust. Press Send when you're happy with it.")
            else:
                hint = "Local preview only · USB-C cable required for transfers."
            c.create_text(30, 804, anchor="w", fill=DIM, font=self.font_small,
                          text=self._shorten(hint, 130))

        send_box = (890, 774, 1050, 818)
        if busy:
            cancelling = bool(snapshot.get("cancelling"))
            is_gif = snapshot.get("action") == "upload_gif"
            cancel_enabled = not cancelling
            rounded(c, *send_box, 10,
                    fill="#34242A" if cancel_enabled else "#1B2533",
                    outline="#A76161" if cancel_enabled else "#263750", width=1)
            cancel_label = "Cancelling…" if cancelling else (
                "Cancel GIF transfer" if is_gif else "Cancel transfer"
            )
            c.create_text(970, 796, text=cancel_label, fill="#FFE0DC" if cancel_enabled else MUTED,
                          font=self.font_label)
            self._box("cancel_lcd", send_box, cancel_enabled)
        else:
            send_enabled = bool(has_source and can_control)
            rounded(c, *send_box, 10, fill=ACCENT if send_enabled else "#172536",
                    outline="" if send_enabled else "#263750", width=1)
            c.create_text(970, 796, text="Send to LCD", fill="#1A120B" if send_enabled else DIM,
                          font=self.font_label)
            self._box("send", send_box, send_enabled)
        done_box = (1062, 774, 1156, 818)
        rounded(c, *done_box, 10, fill=ACCENT if not busy else "#344052", outline="")
        c.create_text(1109, 796, text="Done", fill="#1A120B" if not busy else DIM,
                      font=self.font_button)
        self._box("done", done_box, not busy)

        self._schedule_animation(busy=busy)
        self._schedule_home_clock(busy=busy)

    # ----- local GIF preview ------------------------------------------------

    def _schedule_home_clock(self, *, busy: bool) -> None:
        """Keep the illustrated home screen's minutes in sync while it is shown."""
        if self._home_after_id is not None:
            try:
                self.window.after_cancel(self._home_after_id)
            except tk.TclError:
                pass
            self._home_after_id = None
        if self._closed or busy or self._preview_page != "home":
            return
        self._home_after_id = self.window.after(1000, self._tick_home_clock)

    def _tick_home_clock(self) -> None:
        self._home_after_id = None
        if self._closed or self.app.lcd_busy or self._preview_page != "home":
            return
        self._redraw()

    def _animation_photos(self) -> list[ImageTk.PhotoImage]:
        """Return the current animation's display frames, converting them once."""
        frames = self._animation.frames
        if len(self._anim_photos) != len(frames):
            self._anim_photos.clear()
            for frame in frames:
                decoded = lcd_image.from_rgb565(self._animation.pixels[len(self._anim_photos)])
                resized = decoded.resize(
                    (SCREEN_W, SCREEN_H), Image.Resampling.NEAREST
                )
                self._anim_photos.append(ImageTk.PhotoImage(resized, master=self.window))
        compares = self._animation.compare_frames
        if len(self._anim_compare_photos) != len(compares):
            self._anim_compare_photos.clear()
            for frame in compares:
                resized = frame.convert("RGB").resize(
                    (COMPARE_W, COMPARE_H), Image.Resampling.NEAREST
                )
                self._anim_compare_photos.append(
                    ImageTk.PhotoImage(resized, master=self.window)
                )
        return self._anim_photos

    def _reset_animation_cache(self, *, keep_timer: bool = False) -> None:
        if not keep_timer and self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None
        self._anim_origin = None
        self._anim_origin_index = 0
        self._anim_photos.clear()
        self._anim_compare_photos.clear()
        self._compare_photo = None

    def _schedule_animation(self, *, busy: bool) -> None:
        if (self._closed or busy or self._preview_paused
                or self._preview_page != "gif" or self._animation is None):
            if self._anim_after_id is not None:
                try:
                    self.window.after_cancel(self._anim_after_id)
                except tk.TclError:
                    pass
                self._anim_after_id = None
            self._anim_origin = None
            return
        frames = self._animation.frames
        if len(frames) <= 1:
            if self._anim_after_id is not None:
                try:
                    self.window.after_cancel(self._anim_after_id)
                except tk.TclError:
                    pass
                self._anim_after_id = None
            self._anim_origin = None
            return
        # A redraw for a hover or label change must not restart the animation.
        # Keep the existing timer and its monotonic deadline while it is valid.
        if self._anim_after_id is not None:
            return
        now = time.monotonic()
        if self._anim_origin is None:
            self._anim_origin = now
            self._anim_origin_index = self._frame_index % len(frames)
        interval = max(0.030, 1.0 / max(1, self._animation.fps))
        next_due = self._anim_origin + interval
        delay = max(1, int(round((next_due - now) * 1000)))
        self._anim_after_id = self.window.after(delay, self._advance_frame)

    def _advance_frame(self) -> None:
        self._anim_after_id = None
        if self._closed or self.app.lcd_busy or self._preview_paused:
            return
        if self._preview_page != "gif" or self._animation is None:
            return
        frames = self._animation.frames
        if len(frames) <= 1:
            return
        interval = max(0.030, 1.0 / max(1, self._animation.fps))
        now = time.monotonic()
        if self._anim_origin is None:
            self._anim_origin = now
            self._anim_origin_index = self._frame_index % len(frames)
        elapsed = max(0.0, now - self._anim_origin)
        steps = int(elapsed / interval)
        self._frame_index = (self._anim_origin_index + steps) % len(frames)
        try:
            photos = self._animation_photos()
            self._photo = photos[self._frame_index]
            self.canvas.itemconfigure("lcd_photo", image=self._photo)
            if self._anim_compare_photos:
                self._compare_photo = self._anim_compare_photos[
                    self._frame_index % len(self._anim_compare_photos)
                ]
                self.canvas.itemconfigure("lcd_compare_photo", image=self._compare_photo)
            self.canvas.itemconfigure(
                "lcd_frame_counter",
                text=f"Frame {self._frame_index + 1} / {len(frames)}",
            )
            frame_indices = self._animation.frame_indices
            if frame_indices:
                source_index = frame_indices[self._frame_index % len(frame_indices)]
                self.canvas.itemconfigure(
                    "lcd_compare_detail",
                    text=f"Source frame {source_index + 1} of {self._animation.source_frames}",
                )
        except tk.TclError:
            return
        # Schedule against the same monotonic timeline instead of adding the
        # drawing cost to every delay. If the PC was briefly busy, skip to the
        # frame that should be showing now rather than rushing through a backlog.
        next_due = self._anim_origin + (steps + 1) * interval
        delay = max(1, int(round((next_due - now) * 1000)))
        self._anim_after_id = self.window.after(delay, self._advance_frame)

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
        if getattr(self.app, "lcd_busy", False):
            self._set_message("An LCD transfer is still in progress. Use Cancel before closing.", error=True)
            self._redraw()
            return
        self._closed = True
        self._cancel_edit_reload()
        # Keep a look chosen just before closing, even if its preview reload
        # was still waiting for the slider debounce.
        if self._source_path is not None:
            self._remember_source(self._source_path)
        self._flush_settings()
        self._reset_animation_cache()
        if self._home_after_id is not None:
            try:
                self.window.after_cancel(self._home_after_id)
            except tk.TclError:
                pass
            self._home_after_id = None
        try:
            self.window.destroy()
        finally:
            if self._on_close is not None:
                self._on_close(self)
