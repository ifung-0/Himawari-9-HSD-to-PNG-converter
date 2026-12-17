"""Interactive Tkinter image viewers: Zoom/Pan Quick Look & Split-Slider Comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


class InteractiveImageViewer:
    """Zoomable, pannable Tkinter preview dialog with clean memory teardown."""

    def __init__(
        self,
        parent_root: Any,
        image_path: Path,
        ui_colors: dict[str, str],
        font_family: str,
        apply_bg: Callable[[Any], None],
        open_file_cb: Callable[[Path], None] | None = None,
        on_destroy_cb: Callable[[], None] | None = None,
        max_source_dim: int = 2400,
    ) -> None:
        import tkinter as tk
        from tkinter import ttk
        from PIL import Image

        self.root = parent_root
        self.image_path = Path(image_path)
        self._colors = ui_colors
        self._open_file_cb = open_file_cb
        self._on_destroy_cb = on_destroy_cb
        self._photo: Any = None
        self._base_image: Any = None
        self._zoom = 1.0
        self._fit_mode = True
        self._offset_x = 0.0
        self._offset_y = 0.0
        self._drag_last: tuple[int, int] | None = None

        with Image.open(self.image_path) as opened:
            self.orig_size = opened.size
            working = opened.convert("RGBA") if opened.mode not in {"RGB", "RGBA"} else opened.copy()
        if max(working.size) > max_source_dim:
            working.thumbnail((max_source_dim, max_source_dim), Image.Resampling.LANCZOS)
        self._base_image = working

        self.window = tk.Toplevel(parent_root)
        self.window.title(f"Quick Look — {self.image_path.name}")
        self.window.geometry("940x720")
        self.window.transient(parent_root)
        apply_bg(self.window)
        self.window.bind("<Escape>", lambda _e: self.window.destroy())

        # Header
        header = ttk.Frame(self.window, style="Header.TFrame", padding=(16, 10))
        header.pack(fill="x")
        ttk.Label(
            header,
            text=f"Quick Look  \u2022  {self.image_path.name}",
            style="Header.TLabel",
            font=(font_family, 12, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            header,
            text=f"{self.orig_size[0]:,} \u00d7 {self.orig_size[1]:,} px  \u2022  Scroll to zoom, drag to pan",
            style="HeaderSub.TLabel",
        ).pack(anchor="w", pady=(1, 0))
        ttk.Frame(self.window, style="HeaderAccent.TFrame", height=2).pack(fill="x")

        # Controls toolbar
        toolbar = ttk.Frame(self.window, padding=(12, 8, 12, 4))
        toolbar.pack(fill="x")
        self.zoom_var = tk.StringVar(value="Fit")
        ttk.Button(toolbar, text="Fit", style="Small.TButton", command=self.fit_to_window).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="100%", style="Small.TButton", command=lambda: self.set_zoom(1.0)).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="Zoom +", style="Small.TButton", command=lambda: self.step_zoom(1.25)).pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="Zoom -", style="Small.TButton", command=lambda: self.step_zoom(0.8)).pack(side="left", padx=(0, 10))
        ttk.Label(toolbar, textvariable=self.zoom_var, style="Muted.TLabel").pack(side="left")

        ttk.Button(toolbar, text="Close", style="Primary.TButton", command=self.window.destroy).pack(side="right")
        if open_file_cb is not None:
            ttk.Button(
                toolbar,
                text="Open File",
                style="Small.TButton",
                command=lambda: open_file_cb(self.image_path),
            ).pack(side="right", padx=(0, 8))

        # Canvas viewport
        self.canvas = tk.Canvas(
            self.window,
            background=ui_colors.get("log_bg", "#0b1120"),
            highlightthickness=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda _e: self.step_zoom(1.15))
        self.canvas.bind("<Button-5>", lambda _e: self.step_zoom(1.0 / 1.15))
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag_last", None))

        def _cleanup(event: Any) -> None:
            if event.widget is self.window:
                self._photo = None
                if self._base_image is not None:
                    try:
                        self._base_image.close()
                    except Exception:
                        pass
                    self._base_image = None
                if self._on_destroy_cb is not None:
                    self._on_destroy_cb()

        self.window.bind("<Destroy>", _cleanup)
        self.window.after_idle(self.fit_to_window)

    def _on_canvas_configure(self, _event: Any = None) -> None:
        if self._fit_mode:
            self.fit_to_window()
        else:
            self._redraw()

    def fit_to_window(self) -> None:
        if self._base_image is None:
            return
        self._fit_mode = True
        cw = max(200, self.canvas.winfo_width() or 880)
        ch = max(200, self.canvas.winfo_height() or 560)
        iw, ih = self._base_image.size
        self._zoom = min(cw / float(iw), ch / float(ih))
        self._offset_x = 0.0
        self._offset_y = 0.0
        self._redraw()

    def set_zoom(self, factor: float) -> None:
        self._fit_mode = False
        self._zoom = max(0.15, min(6.0, float(factor)))
        self._redraw()

    def step_zoom(self, mult: float) -> None:
        self.set_zoom(self._zoom * mult)

    def _on_wheel(self, event: Any) -> None:
        delta = getattr(event, "delta", 0)
        self.step_zoom(1.15 if delta > 0 else (1.0 / 1.15))

    def _on_press(self, event: Any) -> None:
        self._drag_last = (event.x, event.y)

    def _on_drag(self, event: Any) -> None:
        if self._drag_last is None:
            return
        self._fit_mode = False
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        self._offset_x += dx
        self._offset_y += dy
        self._redraw()

    def _redraw(self) -> None:
        if self._base_image is None:
            return
        from PIL import Image, ImageTk

        cw = max(100, self.canvas.winfo_width() or 880)
        ch = max(100, self.canvas.winfo_height() or 560)
        iw, ih = self._base_image.size
        rw = max(1, int(round(iw * self._zoom)))
        rh = max(1, int(round(ih * self._zoom)))
        # Cap rendered Tk bitmap to prevent runaway RAM on extreme zoom.
        if rw > 4096 or rh > 4096:
            cap = min(4096.0 / rw, 4096.0 / rh)
            self._zoom *= cap
            rw = max(1, int(round(iw * self._zoom)))
            rh = max(1, int(round(ih * self._zoom)))

        resized = self._base_image.resize((rw, rh), Image.Resampling.BILINEAR)
        try:
            self._photo = ImageTk.PhotoImage(resized)
        finally:
            resized.close()
        self.canvas.delete("all")
        self.canvas.create_image(cw / 2.0 + self._offset_x, ch / 2.0 + self._offset_y, image=self._photo, anchor="center")
        self.zoom_var.set(f"{int(round(self._zoom * 100))}%")


class StyleCompareDialog:
    """Interactive split-slider side-by-side image comparator for 2 renders."""

    def __init__(
        self,
        parent_root: Any,
        left_path: Path,
        right_path: Path,
        ui_colors: dict[str, str],
        font_family: str,
        apply_bg: Callable[[Any], None],
        max_dim: int = 1000,
    ) -> None:
        import tkinter as tk
        from tkinter import ttk
        from PIL import Image

        self.root = parent_root
        self._left_path = Path(left_path)
        self._right_path = Path(right_path)
        self._split_ratio = 0.5
        self._photo: Any = None

        with Image.open(self._left_path) as l_open, Image.open(self._right_path) as r_open:
            left_img = l_open.convert("RGB")
            right_img = r_open.convert("RGB")
        target_w = min(max_dim, max(left_img.width, right_img.width))
        aspect = left_img.height / float(max(1, left_img.width))
        target_h = max(120, min(int(max_dim * 0.78), int(round(target_w * aspect))))
        self._left_img = left_img.resize((target_w, target_h), Image.Resampling.LANCZOS)
        self._right_img = right_img.resize((target_w, target_h), Image.Resampling.LANCZOS)
        left_img.close()
        right_img.close()

        self.window = tk.Toplevel(parent_root)
        self.window.title("Compare Outputs (Split Slider)")
        self.window.geometry(f"{min(1120, target_w + 48)}x{min(840, target_h + 150)}")
        self.window.minsize(480, 360)
        self.window.transient(parent_root)
        apply_bg(self.window)
        self.window.bind("<Escape>", lambda _e: self.window.destroy())

        header = ttk.Frame(self.window, style="Header.TFrame", padding=(16, 10))
        header.pack(fill="x")
        ttk.Label(
            header,
            text="Side-by-Side Split Comparison",
            style="Header.TLabel",
            font=(font_family, 12, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            header,
            text=f"Left: {self._left_path.name}   |   Right: {self._right_path.name}   (drag divider)",
            style="HeaderSub.TLabel",
        ).pack(anchor="w", pady=(1, 0))
        ttk.Frame(self.window, style="HeaderAccent.TFrame", height=2).pack(fill="x")

        body = ttk.Frame(self.window, padding=12)
        body.pack(fill="both", expand=True)
        self._rendered_box = (0, 0, target_w, target_h)
        self.canvas = tk.Canvas(
            body,
            width=target_w,
            height=target_h,
            background=ui_colors.get("log_bg", "#0b1120"),
            highlightthickness=1,
            highlightbackground=ui_colors.get("border_strong", "#334155"),
            cursor="sb_h_double_arrow",
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self._redraw())
        self.canvas.bind("<ButtonPress-1>", self._on_slide)
        self.canvas.bind("<B1-Motion>", self._on_slide)

        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(footer, text="Drag anywhere across the image to compare. Resize window freely.", style="Muted.TLabel").pack(side="left")
        ttk.Button(footer, text="Close", style="Primary.TButton", command=self.window.destroy).pack(side="right")

        def _cleanup(event: Any) -> None:
            if event.widget is self.window:
                self._photo = None
                for img in (self._left_img, self._right_img):
                    try:
                        img.close()
                    except Exception:
                        pass
                self._left_img = None
                self._right_img = None

        self.window.bind("<Destroy>", _cleanup)
        self._redraw()

    def _on_slide(self, event: Any) -> None:
        if self._left_img is None:
            return
        ox, _oy, rw, _rh = getattr(self, "_rendered_box", (0, 0, self._left_img.width, self._left_img.height))
        w = max(1, rw)
        self._split_ratio = max(0.02, min(0.98, (event.x - ox) / float(w)))
        self._redraw()

    def _redraw(self) -> None:
        if self._left_img is None or self._right_img is None:
            return
        from PIL import Image, ImageTk

        src_w, src_h = self._left_img.size
        cw = max(120, int(self.canvas.winfo_width() or src_w))
        ch = max(120, int(self.canvas.winfo_height() or src_h))
        scale = min(cw / float(max(1, src_w)), ch / float(max(1, src_h)))
        w = max(4, int(round(src_w * scale)))
        h = max(4, int(round(src_h * scale)))
        ox = max(0, (cw - w) // 2)
        oy = max(0, (ch - h) // 2)
        self._rendered_box = (ox, oy, w, h)

        split_x = max(1, min(w - 1, int(round(w * self._split_ratio))))
        left_fit = self._left_img.resize((w, h), Image.Resampling.BILINEAR) if (w, h) != (src_w, src_h) else self._left_img
        right_fit = self._right_img.resize((w, h), Image.Resampling.BILINEAR) if (w, h) != (src_w, src_h) else self._right_img
        composite = Image.new("RGB", (w, h))
        try:
            left_crop = left_fit.crop((0, 0, split_x, h))
            right_crop = right_fit.crop((split_x, 0, w, h))
            try:
                composite.paste(left_crop, (0, 0))
                composite.paste(right_crop, (split_x, 0))
            finally:
                left_crop.close()
                right_crop.close()
            self._photo = ImageTk.PhotoImage(composite)
        finally:
            composite.close()
            if left_fit is not self._left_img:
                left_fit.close()
            if right_fit is not self._right_img:
                right_fit.close()

        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, image=self._photo, anchor="nw")
        sx = ox + split_x
        self.canvas.create_line(sx, oy, sx, oy + h, fill="#38bdf8", width=2)
        self.canvas.create_oval(sx - 10, oy + h // 2 - 10, sx + 10, oy + h // 2 + 10, fill="#0f172a", outline="#38bdf8", width=2)
        self.canvas.create_text(sx, oy + h // 2, text="<>", fill="#f8fafc", font=("Segoe UI", 8, "bold"))
