"""The LCD customization window for the B75 Pro Max.

This window edits the actual keyboard display: it can switch LCD pages, sync
the clock, upload a 160 x 96 picture and upload a GIF.  The preview here is
local; a change only reaches the display when the user picks a Send action.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import time
import tkinter as tk
import tkinter.filedialog as filedialog
import tkinter.font as tkfont
from typing import Any, Callable

from PIL import Image, ImageTk

from . import __version__, lcd_image
from .art import blend, rounded

WIDTH, HEIGHT = 1040, 752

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

    def load_picture(self, path: str | Path) -> bool:
        """Decode a local image and make it the next picture to send."""
        try:
            prepared = lcd_image.load_picture(path, fit=self._fit, rotation=self._rotation)
        except Exception as exc:
            self._source_error("picture", exc)
            self._redraw()
            return False
        self._prepared = prepared
        self._picture = prepared
        self._source_path = Path(path)
        self._source_kind = "picture"
        self._preview_page = "picture"
        self._fps = None
        self._frame_index = 0
        self._confirm_clear = False
        self._clear_notices()
        self._redraw()
        return True

    def load_animation(self, path: str | Path) -> bool:
        """Decode a local GIF and make it the next animation to send."""
        try:
            prepared = lcd_image.load_animation(
                path,
                fit=self._fit,
                rotation=self._rotation,
                max_frames=self._gif_upload_cap,
            )
        except Exception as exc:
            self._source_error("GIF", exc)
            self._redraw()
            return False
        self._prepared = prepared
        self._animation = prepared
        self._source_path = Path(path)
        self._source_kind = "gif"
        self._preview_page = "gif"
        self._fps = prepared.fps
        self._frame_index = 0
        self._reset_animation_cache()
        self._confirm_clear = False
        self._clear_notices()
        self._redraw()
        return True

    def _reload_source(self) -> bool:
        if self._source_path is None or self._source_kind is None:
            return False
        old_prepared, old_fps = self._prepared, self._fps
        try:
            if self._source_kind == "picture":
                prepared = lcd_image.load_picture(
                    self._source_path, fit=self._fit, rotation=self._rotation
                )
            else:
                prepared = lcd_image.load_animation(
                    self._source_path,
                    fit=self._fit,
                    rotation=self._rotation,
                    fps=self._fps,
                    max_frames=self._gif_upload_cap,
                )
        except Exception as exc:
            self._prepared, self._fps = old_prepared, old_fps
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
            if self._frame_index >= len(prepared.frames):
                self._frame_index = 0
            self._reset_animation_cache()
        elif self._animation is not None:
            # A picture load can fail before it replaces the cached animation.
            # Keep the timing state consistent with whichever object is live.
            self._reset_animation_cache(keep_timer=True)
        self._clear_notices()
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
            if self._source_kind == "gif" and self._fps is not None:
                self._fps = max(1, min(60, self._fps + (1 if action == "fps_up" else -1)))
                self._reload_source()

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
        for action, box in self.hit_boxes.items():
            if self._inside(event.x, event.y, box):
                self._activate(action)
                return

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

    def _redraw(self) -> None:
        if self._closed:
            return
        c = self.canvas
        c.delete("all")
        self.hit_boxes.clear()
        snapshot = self.app.lcd_job_snapshot()
        busy = bool(self.app.lcd_busy or snapshot.get("state") == "busy")
        can_control = bool(self.app._is_connected() and not busy)
        page = self._preview_page
        has_source = self._prepared is not None

        # Header.
        rounded(c, 29, 25, 34, 52, 2.5, fill=ACCENT)
        c.create_text(47, 19, anchor="nw", text="Customize LCD", fill=TEXT, font=self.font_title)
        c.create_text(48, 53, anchor="nw", fill=MUTED, font=self.font_body,
                      text="Change the screen on your keyboard. Your saved lighting and keycaps stay untouched.")
        rounded(c, 782, 27, 1016, 56, 14, fill="#101C2B", outline="#263A52", width=1)
        c.create_text(899, 42, text="KEYBOARD LCD  ·  160 × 96 px", fill=ACCENT,
                      font=self.font_overline)

        # Preview card.
        rounded(c, 24, 88, 560, 406, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(42, 106, anchor="w", text="LCD PREVIEW", fill=MUTED, font=self.font_overline)
        if page == "home":
            badge = "HOME  ·  ILLUSTRATION"
        elif page == "gif" and self._animation is not None:
            badge = f"GIF  ·  {len(self._animation.frames)} FRAMES"
        elif page == "picture" and self._picture is not None:
            badge = "PICTURE  ·  LOCAL PREVIEW"
        elif page == "gif":
            badge = "GIF  ·  NO FILE YET"
        else:
            badge = "PICTURE  ·  NO FILE YET"
        c.create_text(542, 106, anchor="e", text=badge, fill=ACCENT, font=self.font_overline)
        self._draw_preview(c)

        # LCD screens card.
        rounded(c, 576, 88, 1016, 234, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(596, 106, anchor="w", text="LCD SCREENS", fill=MUTED, font=self.font_overline)
        c.create_text(996, 106, anchor="e", fill=DIM, font=self.font_small,
                      text="Show a screen on the keyboard")
        page_specs = (("home", "Home"), ("picture", "Picture"), ("gif", "GIF"))
        for index, (key, label) in enumerate(page_specs):
            bx1 = 594 + index * 136
            box = (bx1, 140, bx1 + 126, 188)
            self._small_button(c, box, f"{label}  ✓" if page == key else label, f"page:{key}",
                               enabled=can_control,
                               active=page == key, font=self.font_label)

        # Quick actions card.
        rounded(c, 576, 248, 1016, 406, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(596, 265, anchor="w", text="QUICK ACTIONS", fill=MUTED, font=self.font_overline)
        self._small_button(c, (594, 286, 998, 330), "Sync clock to this PC", "sync_clock",
                           enabled=can_control, font=self.font_label)
        if page in ("picture", "gif"):
            is_gif = page == "gif"
            clear_label = "Click again to confirm removal" if self._confirm_clear else (
                "Clear stored GIF" if is_gif else "Clear stored picture"
            )
            self._small_button(
                c, (594, 342, 998, 386), clear_label,
                "clear_gif" if is_gif else "clear_picture",
                enabled=can_control, font=self.font_label, danger=True,
            )

        # Source and adjustment card.
        rounded(c, 24, 420, 1016, 690, 16, fill=CARD, outline=CARD_EDGE, width=1)
        c.create_text(42, 436, anchor="w", text="YOUR PICTURE OR GIF", fill=ACCENT,
                      font=self.font_overline)
        self._small_button(c, (42, 454, 246, 496), "Choose picture…", "choose_picture",
                           enabled=not busy, active=self._source_kind == "picture",
                           font=self.font_label)
        self._small_button(c, (256, 454, 436, 496), "Choose GIF…", "choose_gif",
                           enabled=not busy, active=self._source_kind == "gif",
                           font=self.font_label)
        if self._prepared is None:
            title_text = "No file chosen yet"
            detail_text = "Your file is prepared on this PC first. Nothing is sent until you press Send."
        else:
            title_text = self._shorten(str(self._prepared.title), 46)
            source_w, source_h = self._prepared.source_size
            if self._source_kind == "picture":
                detail_text = f"{source_w} × {source_h} source  →  160 × 96 on the LCD  ·  ready to send"
            else:
                detail_text = (
                    f"{source_w} × {source_h} source  ·  {len(self._prepared.frames)} frames  ·  "
                    f"{self._prepared.duration_ms / 1000:.1f} s  ·  ready to send"
                )
        c.create_text(452, 468, anchor="w", text=title_text, fill=TEXT, font=self.font_label)
        c.create_text(452, 486, anchor="w", text=self._shorten(detail_text, 74), fill=MUTED,
                      font=self.font_small)

        c.create_text(42, 520, anchor="w", text="FIT", fill=DIM, font=self.font_overline)
        for index, (key, label) in enumerate((("fit", "Fit"), ("crop", "Fill"), ("stretch", "Stretch"))):
            bx1 = 42 + index * 80
            self._small_button(c, (bx1, 534, bx1 + 74, 576), label, f"fit:{key}",
                               enabled=bool(has_source and not busy), active=self._fit == key)

        c.create_text(302, 520, anchor="w", text="ROTATION", fill=DIM, font=self.font_overline)
        for index, degrees in enumerate((0, 90, 180, 270)):
            bx1 = 302 + index * 60
            self._small_button(c, (bx1, 534, bx1 + 54, 576), f"{degrees}°", f"rotation:{degrees}",
                               enabled=bool(has_source and not busy),
                               active=self._rotation == degrees)

        c.create_text(562, 520, anchor="w", text="GIF PLAYBACK FPS", fill=DIM,
                      font=self.font_overline)
        has_gif = bool(self._source_kind == "gif" and not busy)
        self._small_button(c, (562, 534, 602, 576), "−", "fps_down", enabled=has_gif,
                           font=self.font_label)
        c.create_text(626, 555, text=str(self._fps) if has_gif and self._fps is not None else "—",
                      fill=TEXT if has_gif else DIM, font=self.font_label)
        self._small_button(c, (648, 534, 688, 576), "+", "fps_up", enabled=has_gif,
                           font=self.font_label)

        c.create_text(718, 520, anchor="w", fill=DIM, font=self.font_overline,
                      text="GIF UPLOAD SIZE  ·  FEWER = FASTER")
        for index, cap in enumerate(GIF_UPLOAD_CAPS):
            bx1 = 718 + index * 143
            label = f"Fast · {cap} frames" if cap == GIF_UPLOAD_CAPS[0] else f"Full · {cap} frames"
            self._small_button(
                c, (bx1, 534, bx1 + 135, 576), label, f"gif_cap:{cap}",
                enabled=has_gif, active=self._gif_upload_cap == cap,
                font=self.font_small,
            )

        c.create_line(42, 586, 996, 586, fill="#1B2C42")
        status_text, status_color = self._draw_status_text(snapshot, busy=busy)
        c.create_text(42, 603, anchor="w", text=self._shorten(status_text, 110), fill=status_color,
                      font=self.font_body)

        if busy:
            total = max(0, int(snapshot.get("total", 0)))
            done = max(0, min(total, int(snapshot.get("done", 0))))
            rounded(c, 42, 620, 762, 629, 4.5, fill="#1A2A3D", outline="", width=0)
            if total and done:
                rounded(c, 42, 620, 42 + max(10, int(720 * done / total)), 629, 4.5,
                        fill=ACCENT, outline="", width=0)
            c.create_text(762, 624, anchor="e", text=f"{done} / {total} steps", fill=MUTED,
                          font=self.font_small)
        else:
            c.create_text(42, 630, anchor="w", fill=DIM, font=self.font_small,
                          text="Nothing is sent while you adjust the preview. Press Send when you're happy with it.")

        send_box = (804, 612, 996, 660)
        if busy:
            cancelling = bool(snapshot.get("cancelling"))
            is_gif = snapshot.get("action") == "upload_gif"
            cancel_enabled = not cancelling
            rounded(
                c, *send_box, 11,
                fill="#34242A" if cancel_enabled else "#1B2533",
                outline="#A76161" if cancel_enabled else "#263750", width=1,
            )
            cancel_label = "Cancelling…" if cancelling else (
                "Cancel GIF transfer" if is_gif else "Cancel transfer"
            )
            c.create_text(900, 636, text=cancel_label, fill="#FFE0DC" if cancel_enabled else MUTED,
                          font=self.font_label)
            self._box("cancel_lcd", send_box, cancel_enabled)
            hint = (
                "Stopping after the current packet…" if cancelling
                else "Stops cleanly between packets."
            )
            c.create_text(900, 675, text=hint, fill=DIM, font=self.font_small)
        else:
            send_enabled = bool(has_source and can_control)
            rounded(c, *send_box, 11, fill=ACCENT if send_enabled else "#172536",
                    outline="" if send_enabled else "#263750", width=1)
            c.create_text(900, 636, text="Send to LCD", fill="#1A120B" if send_enabled else DIM,
                          font=self.font_label)
            self._box("send", send_box, send_enabled)
            c.create_text(900, 675, text="USB-C cable required for transfers.", fill=DIM,
                          font=self.font_small)

        # Footer.
        if busy:
            footer = "Transfer in progress — keep the USB-C cable connected."
            footer_color = ACCENT
        else:
            footer = "LCD changes are saved on the keyboard. Your lighting profile is not modified."
            footer_color = MUTED
        c.create_text(30, 718, anchor="w", text=footer, fill=footer_color, font=self.font_small)
        done_box = (896, 700, 1016, 740)
        rounded(c, *done_box, 10, fill=ACCENT if not busy else "#344052", outline="")
        c.create_text(956, 720, text="Done", fill="#1A120B" if not busy else DIM,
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
                resized = frame.convert("RGB").resize(
                    (SCREEN_W, SCREEN_H), Image.Resampling.NEAREST
                )
                self._anim_photos.append(ImageTk.PhotoImage(resized, master=self.window))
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

    def _schedule_animation(self, *, busy: bool) -> None:
        if self._closed or busy or self._preview_page != "gif" or self._animation is None:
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
        if self._closed or self.app.lcd_busy:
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
