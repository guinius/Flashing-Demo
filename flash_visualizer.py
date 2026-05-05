"""
Red Light Flashing Pattern Visualizer

Requirements:
  - Flash rate must be between 1 and 4 Hz (flashes per second)
  - ON period is consistent throughout
  - OFF period is consistent throughout

Configuration:
  Adjust the sliders or type a value directly into the number boxes.
  The flash rate is derived automatically:
    rate (Hz) = 1000 / (on_ms + transition_ms * 2 + off_ms)

  Transition period is the fade duration between ON↔OFF.
  Set to 0 for instant (hard) switching.

GIF export requires Pillow:
  pip install Pillow
"""

import tkinter as tk
from tkinter import filedialog, messagebox

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False

# ---------------------------------------------------------------------------
# Configuration defaults (milliseconds) — edit these to change startup values
# ---------------------------------------------------------------------------
DEFAULT_ON_MS         = 150
DEFAULT_OFF_MS        = 100
DEFAULT_TRANSITION_MS = 0

SLIDER_MIN_MS        = 1    # minimum for ON and OFF periods
SLIDER_MAX_MS        = 450  # maximum for ON and OFF periods
TRANSITION_MAX_MS    = 200  # maximum for transition period

WAVEFORM_DURATION_S = 2.0   # seconds of pattern shown in the waveform view

GIF_SIZE        = 200       # exported GIF canvas size in pixels
GIF_FRAME_MS    = 20        # ms per frame (~50 fps; GIF floor is 20 ms)
GIF_GLOW_RADIUS = 18        # Gaussian blur radius for glow halo
# ---------------------------------------------------------------------------

VALID_HZ_MIN = 1.0
VALID_HZ_MAX = 4.0

# Colours
BG       = "#111111"
PANEL_BG = "#1e1e1e"
ACCENT   = "#ff2200"   # bright red  — ON
TRANS_C  = "#ff8800"   # orange      — transition
DIM_RED  = "#2a0000"   # dark red    — OFF
GREEN_OK = "#44cc44"
RED_ERR  = "#ff4444"
GREY     = "#555555"
WHITE    = "#eeeeee"
LABEL_FG = "#aaaaaa"

# OFF light: rgb(42, 0, 0)  →  ON light: rgb(255, 34, 0)
_OFF_RGB = (42,  0, 0)
_ON_RGB  = (255, 34, 0)

_FADE_STEP_MS = 16   # ~60 fps during live transitions


def _lerp_color_tk(t: float) -> str:
    r = int(_OFF_RGB[0] + (_ON_RGB[0] - _OFF_RGB[0]) * t)
    g = int(_OFF_RGB[1] + (_ON_RGB[1] - _OFF_RGB[1]) * t)
    return f"#{r:02x}{g:02x}00"


def _lerp_color_rgb(t: float) -> tuple[int, int, int]:
    r = int(_OFF_RGB[0] + (_ON_RGB[0] - _OFF_RGB[0]) * t)
    g = int(_OFF_RGB[1] + (_ON_RGB[1] - _OFF_RGB[1]) * t)
    return (r, g, 0)


def _intensity_at(t_ms: float, on_ms: int, off_ms: int, tr_ms: int) -> float:
    """Return light intensity [0–1] at time t_ms within one cycle."""
    if tr_ms > 0 and t_ms < tr_ms:
        return t_ms / tr_ms
    t_ms -= tr_ms
    if t_ms < on_ms:
        return 1.0
    t_ms -= on_ms
    if tr_ms > 0 and t_ms < tr_ms:
        return 1.0 - t_ms / tr_ms
    return 0.0


class FlashVisualizer:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Red Light Pattern Visualizer")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.on_ms         = tk.IntVar(value=DEFAULT_ON_MS)
        self.off_ms        = tk.IntVar(value=DEFAULT_OFF_MS)
        self.transition_ms = tk.IntVar(value=DEFAULT_TRANSITION_MS)

        self._on_entry_var  = tk.StringVar(value=str(DEFAULT_ON_MS))
        self._off_entry_var = tk.StringVar(value=str(DEFAULT_OFF_MS))
        self._tr_entry_var  = tk.StringVar(value=str(DEFAULT_TRANSITION_MS))

        self._flashing     = False
        self._after_id     = None
        self._ignore_trace = False

        self.saved: list[dict] = []

        self._build_ui()
        self._setup_traces()
        self._refresh_rate_display()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        tk.Label(
            self.root, text="Red Light Pattern Visualizer",
            font=("Helvetica", 17, "bold"), bg=BG, fg=WHITE,
        ).pack(pady=(18, 4))

        # ── Light canvas ───────────────────────────────────────────────
        self.light_canvas = tk.Canvas(
            self.root, width=180, height=180, bg=BG, highlightthickness=0,
        )
        self.light_canvas.pack(pady=(4, 0))
        self._draw_light_intensity(0.0)

        # ── Rate display ───────────────────────────────────────────────
        self.rate_label = tk.Label(
            self.root, text="", font=("Helvetica", 12), bg=BG, fg=WHITE,
        )
        self.rate_label.pack(pady=(6, 2))

        # ── Sliders ────────────────────────────────────────────────────
        slider_frame = tk.Frame(self.root, bg=PANEL_BG)
        slider_frame.pack(fill=tk.X, padx=20, pady=8)

        self._make_slider(slider_frame, "ON  period", self.on_ms,
                          SLIDER_MIN_MS, SLIDER_MAX_MS,    ACCENT,  self._on_entry_var,  row=0)
        self._make_slider(slider_frame, "OFF period", self.off_ms,
                          SLIDER_MIN_MS, SLIDER_MAX_MS,    GREY,    self._off_entry_var, row=1)
        self._make_slider(slider_frame, "Transition", self.transition_ms,
                          0,             TRANSITION_MAX_MS, TRANS_C, self._tr_entry_var,  row=2)

        # ── Buttons ────────────────────────────────────────────────────
        btn_frame = tk.Frame(self.root, bg=BG)
        btn_frame.pack(pady=10)

        self.start_btn = tk.Button(
            btn_frame, text="▶  Start", width=11,
            command=self._toggle_flash,
            bg="#1a5c1a", fg=WHITE, font=("Helvetica", 12, "bold"),
            relief=tk.FLAT, padx=8, pady=6, cursor="hand2",
        )
        self.start_btn.grid(row=0, column=0, padx=6)

        tk.Button(
            btn_frame, text="💾  Save Pattern", width=14,
            command=self._save_pattern,
            bg="#1a3a6a", fg=WHITE, font=("Helvetica", 12),
            relief=tk.FLAT, padx=8, pady=6, cursor="hand2",
        ).grid(row=0, column=1, padx=6)

        tk.Button(
            btn_frame, text="🎞  Export GIF", width=13,
            command=self._export_gif,
            bg="#4a2a6a", fg=WHITE, font=("Helvetica", 12),
            relief=tk.FLAT, padx=8, pady=6, cursor="hand2",
        ).grid(row=0, column=2, padx=6)

        # ── Waveform ───────────────────────────────────────────────────
        wf_outer = tk.Frame(self.root, bg=PANEL_BG)
        wf_outer.pack(fill=tk.X, padx=20, pady=(4, 8))

        tk.Label(
            wf_outer, text=f"Pattern waveform  ({WAVEFORM_DURATION_S:.0f} s view)",
            font=("Helvetica", 10), bg=PANEL_BG, fg=LABEL_FG,
        ).pack(anchor="w", padx=10, pady=(6, 2))

        self.wf_canvas = tk.Canvas(
            wf_outer, width=580, height=60,
            bg="#0a0a0a", highlightthickness=1, highlightbackground=GREY,
        )
        self.wf_canvas.pack(padx=10, pady=(0, 8))

        # ── Saved patterns ─────────────────────────────────────────────
        self.saved_outer = tk.Frame(self.root, bg=PANEL_BG)
        self.saved_outer.pack(fill=tk.X, padx=20, pady=(0, 16))

        tk.Label(
            self.saved_outer, text="Saved Patterns  (max 3)",
            font=("Helvetica", 10, "bold"), bg=PANEL_BG, fg=LABEL_FG,
        ).pack(anchor="w", padx=10, pady=(8, 2))

        self.saved_list_frame = tk.Frame(self.saved_outer, bg=PANEL_BG)
        self.saved_list_frame.pack(fill=tk.X, padx=10, pady=(0, 8))

        self._refresh_saved_display()

    def _make_slider(
        self, parent: tk.Frame, label: str,
        var: tk.IntVar, from_: int, to: int,
        color: str, entry_var: tk.StringVar, row: int,
    ) -> None:
        tk.Label(
            parent, text=label, width=11, anchor="w",
            font=("Helvetica", 11), bg=PANEL_BG, fg=color,
        ).grid(row=row, column=0, padx=(14, 4), pady=6, sticky="w")

        tk.Scale(
            parent, from_=from_, to=to, orient=tk.HORIZONTAL,
            variable=var, command=self._on_slider_change,
            bg=PANEL_BG, fg=WHITE, troughcolor="#333333",
            highlightthickness=0, showvalue=False, length=300,
        ).grid(row=row, column=1, padx=4, pady=6)

        entry = tk.Entry(
            parent, textvariable=entry_var,
            width=5, font=("Helvetica", 11, "bold"),
            bg="#2a2a2a", fg=WHITE, insertbackground=WHITE,
            relief=tk.FLAT, justify="right",
            highlightthickness=1, highlightbackground=GREY,
            highlightcolor=color,
        )
        entry.grid(row=row, column=2, padx=(4, 2), pady=6, ipady=3)

        tk.Label(
            parent, text="ms", width=3, anchor="w",
            font=("Helvetica", 10), bg=PANEL_BG, fg=LABEL_FG,
        ).grid(row=row, column=3, padx=(0, 14), pady=6, sticky="w")

        commit = lambda e, v=var, ev=entry_var, lo=from_, hi=to: \
            self._commit_entry(v, ev, lo, hi)
        entry.bind("<Return>",   commit)
        entry.bind("<FocusOut>", commit)

    # ------------------------------------------------------------------
    # Entry ↔ slider sync
    # ------------------------------------------------------------------

    def _setup_traces(self) -> None:
        self.on_ms.trace_add("write",
            lambda *_: self._sync_entry(self.on_ms,         self._on_entry_var))
        self.off_ms.trace_add("write",
            lambda *_: self._sync_entry(self.off_ms,        self._off_entry_var))
        self.transition_ms.trace_add("write",
            lambda *_: self._sync_entry(self.transition_ms, self._tr_entry_var))

    def _sync_entry(self, int_var: tk.IntVar, str_var: tk.StringVar) -> None:
        if not self._ignore_trace:
            str_var.set(str(int_var.get()))

    def _commit_entry(
        self, int_var: tk.IntVar, str_var: tk.StringVar, lo: int, hi: int, _=None,
    ) -> None:
        try:
            val = int(str_var.get())
        except ValueError:
            str_var.set(str(int_var.get()))
            return
        val = max(lo, min(hi, val))
        self._ignore_trace = True
        int_var.set(val)
        str_var.set(str(val))
        self._ignore_trace = False
        self._refresh_rate_display()

    # ------------------------------------------------------------------
    # Light drawing (live canvas)
    # ------------------------------------------------------------------

    def _draw_light_intensity(self, t: float) -> None:
        c = self.light_canvas
        c.delete("all")
        cx, cy, r = 90, 90, 65

        if t > 0.01:
            for radius, base_r in [(r + 30, 0x22), (r + 20, 0x44), (r + 10, 0x66)]:
                rr  = int(base_r * t)
                col = f"#{max(0x10, rr):02x}0000"
                c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                              fill=col, outline="")

        fill    = _lerp_color_tk(t)
        out_r   = int(0x44 + (0xff - 0x44) * t)
        out_g   = int(0x66 * t)
        outline = f"#{out_r:02x}{out_g:02x}00"
        c.create_oval(cx - r, cy - r, cx + r, cy + r,
                      fill=fill, outline=outline, width=2)

    # ------------------------------------------------------------------
    # GIF frame rendering (PIL)
    # ------------------------------------------------------------------

    @staticmethod
    def _render_pil_frame(intensity: float, size: int = GIF_SIZE) -> "Image.Image":
        base = Image.new("RGB", (size, size), (17, 17, 17))
        cx = cy = size // 2
        r  = int(size * 65 / 180)   # scale radius proportionally

        if intensity > 0.01:
            # Soft glow: draw a solid circle then blur it
            glow = Image.new("RGB", (size, size), (0, 0, 0))
            gd   = ImageDraw.Draw(glow)
            gr, gg = int(220 * intensity), int(40 * intensity)
            gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(gr, gg, 0))
            blur_r = max(1, int(GIF_GLOW_RADIUS * intensity))
            glow   = glow.filter(ImageFilter.GaussianBlur(radius=blur_r))
            base   = ImageChops.add(base, glow)

        draw  = ImageDraw.Draw(base)
        fill  = _lerp_color_rgb(intensity)
        out_r = int(0x44 + (0xff - 0x44) * intensity)
        out_g = int(0x66 * intensity)
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            fill=fill,
            outline=(out_r, out_g, 0),
            width=2,
        )
        return base

    # ------------------------------------------------------------------
    # GIF export
    # ------------------------------------------------------------------

    def _export_gif(self) -> None:
        if not _PIL_AVAILABLE:
            messagebox.showerror(
                "Pillow not installed",
                "GIF export requires Pillow.\n\nInstall it with:\n  pip install Pillow",
            )
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".gif",
            filetypes=[("Animated GIF", "*.gif")],
            title="Export flashing pattern as GIF",
        )
        if not filepath:
            return

        on_ms  = self.on_ms.get()
        off_ms = self.off_ms.get()
        tr_ms  = self.transition_ms.get()
        cycle  = on_ms + off_ms + tr_ms * 2

        frames: list[Image.Image] = []
        t = 0.0
        while t < cycle:
            intensity = _intensity_at(t, on_ms, off_ms, tr_ms)
            frame     = self._render_pil_frame(intensity)
            # Quantise to 256-colour palette with dithering for smoother gradients
            frames.append(frame.quantize(colors=256, dither=1))
            t += GIF_FRAME_MS

        try:
            frames[0].save(
                filepath,
                save_all=True,
                append_images=frames[1:],
                loop=0,
                duration=GIF_FRAME_MS,
                optimize=False,
            )
            messagebox.showinfo(
                "GIF exported",
                f"Saved {len(frames)}-frame GIF ({cycle} ms cycle)\nto:\n{filepath}",
            )
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc))

    # ------------------------------------------------------------------
    # Waveform (trapezoidal when transition > 0)
    # ------------------------------------------------------------------

    def _draw_waveform(self) -> None:
        c = self.wf_canvas
        c.delete("all")
        W = int(c["width"])
        H = int(c["height"])

        on_ms  = self.on_ms.get()
        off_ms = self.off_ms.get()
        tr_ms  = self.transition_ms.get()
        total  = WAVEFORM_DURATION_S * 1000

        high_y = 8
        low_y  = H - 14

        def px(t_ms: float) -> int:
            return int(t_ms / total * W)

        c.create_line(0, low_y, W, low_y, fill="#333333", width=1)

        t = 0.0
        while t < total:
            for dur, kind in [(tr_ms, "rise"), (on_ms, "on"), (tr_ms, "fall"), (off_ms, "off")]:
                if t >= total:
                    break
                t_end = min(t + dur, total)
                x0, x1 = px(t), px(t_end)

                if kind == "on":
                    c.create_rectangle(x0, high_y + 1, x1, low_y - 1, fill="#2a0000", outline="")
                    c.create_line(x0, high_y, x1, high_y, fill=ACCENT, width=2)
                elif kind == "off":
                    c.create_line(x0, low_y, x1, low_y, fill=GREY, width=2)
                elif kind == "rise":
                    c.create_polygon(x0, low_y, x1, high_y, x1, low_y, fill="#1a0000", outline="")
                    c.create_line(x0, low_y, x1, high_y, fill=TRANS_C, width=2)
                elif kind == "fall":
                    c.create_polygon(x0, high_y, x1, low_y, x0, low_y, fill="#1a0000", outline="")
                    c.create_line(x0, high_y, x1, low_y, fill=TRANS_C, width=2)

                t = t_end

        for sec in range(int(WAVEFORM_DURATION_S) + 1):
            x = int(sec / WAVEFORM_DURATION_S * W)
            c.create_line(x, low_y, x, low_y + 4, fill=LABEL_FG, width=1)
            c.create_text(x, H - 2, text=f"{sec}s",
                          fill=LABEL_FG, font=("Helvetica", 8), anchor="s")

    # ------------------------------------------------------------------
    # Flash rate display
    # ------------------------------------------------------------------

    def _cycle_ms(self) -> float:
        return self.on_ms.get() + self.off_ms.get() + self.transition_ms.get() * 2

    def _refresh_rate_display(self) -> None:
        rate = 1000.0 / self._cycle_ms()

        if VALID_HZ_MIN <= rate <= VALID_HZ_MAX:
            text  = f"  ✓ {rate:.2f} Hz  —  in range ({VALID_HZ_MIN}–{VALID_HZ_MAX} Hz)"
            color = GREEN_OK
        else:
            text  = (f"  ✗ {rate:.2f} Hz  —  out of range  "
                     f"(need {VALID_HZ_MIN}–{VALID_HZ_MAX} Hz)")
            color = RED_ERR

        self.rate_label.config(text=text, fg=color)
        self._draw_waveform()

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_slider_change(self, _=None) -> None:
        self._refresh_rate_display()

    def _toggle_flash(self) -> None:
        if self._flashing:
            self._stop_flash()
        else:
            self._start_flash()

    def _start_flash(self) -> None:
        self._flashing = True
        self.start_btn.config(text="■  Stop", bg="#6a1a1a")
        self._phase_fade_in()

    def _stop_flash(self) -> None:
        self._flashing = False
        self.start_btn.config(text="▶  Start", bg="#1a5c1a")
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self._draw_light_intensity(0.0)

    def _phase_fade_in(self) -> None:
        self._fade(0.0, 1.0, self.transition_ms.get(), self._phase_on)

    def _phase_on(self) -> None:
        if not self._flashing:
            return
        self._draw_light_intensity(1.0)
        self._after_id = self.root.after(self.on_ms.get(), self._phase_fade_out)

    def _phase_fade_out(self) -> None:
        self._fade(1.0, 0.0, self.transition_ms.get(), self._phase_off)

    def _phase_off(self) -> None:
        if not self._flashing:
            return
        self._draw_light_intensity(0.0)
        self._after_id = self.root.after(self.off_ms.get(), self._phase_fade_in)

    # ------------------------------------------------------------------
    # Fade animation
    # ------------------------------------------------------------------

    def _fade(self, start: float, end: float, duration_ms: int, done_cb) -> None:
        if duration_ms <= 0:
            if self._flashing:
                self._draw_light_intensity(end)
                done_cb()
            return
        steps   = max(1, duration_ms // _FADE_STEP_MS)
        step_ms = duration_ms / steps
        self._fade_step(start, end, 0, steps, step_ms, done_cb)

    def _fade_step(
        self, start: float, end: float,
        step: int, total: int, step_ms: float, done_cb,
    ) -> None:
        if not self._flashing:
            return
        self._draw_light_intensity(start + (end - start) * step / total)
        if step >= total:
            done_cb()
        else:
            self._after_id = self.root.after(
                int(step_ms),
                lambda: self._fade_step(start, end, step + 1, total, step_ms, done_cb),
            )

    # ------------------------------------------------------------------
    # Saved patterns
    # ------------------------------------------------------------------

    def _save_pattern(self) -> None:
        if len(self.saved) >= 3:
            self._flash_widget(self.saved_outer)
            return
        on  = self.on_ms.get()
        off = self.off_ms.get()
        tr  = self.transition_ms.get()
        self.saved.append({
            "n": len(self.saved) + 1,
            "on": on, "off": off, "tr": tr,
            "rate": 1000.0 / (on + off + tr * 2),
        })
        self._refresh_saved_display()

    def _load_pattern(self, pattern: dict) -> None:
        self._ignore_trace = True
        self.on_ms.set(pattern["on"])
        self.off_ms.set(pattern["off"])
        self.transition_ms.set(pattern["tr"])
        self._on_entry_var.set(str(pattern["on"]))
        self._off_entry_var.set(str(pattern["off"]))
        self._tr_entry_var.set(str(pattern["tr"]))
        self._ignore_trace = False
        self._refresh_rate_display()

    def _delete_pattern(self, index: int) -> None:
        self.saved.pop(index)
        for i, p in enumerate(self.saved):
            p["n"] = i + 1
        self._refresh_saved_display()

    def _refresh_saved_display(self) -> None:
        for w in self.saved_list_frame.winfo_children():
            w.destroy()

        if not self.saved:
            tk.Label(
                self.saved_list_frame,
                text="No patterns saved yet — configure then click 'Save Pattern'.",
                font=("Helvetica", 10), bg=PANEL_BG, fg=GREY,
            ).pack(anchor="w", pady=6)
            return

        for i, p in enumerate(self.saved):
            valid  = VALID_HZ_MIN <= p["rate"] <= VALID_HZ_MAX
            color  = GREEN_OK if valid else RED_ERR
            marker = "✓" if valid else "✗"
            tr_str = f"  Tr {p['tr']} ms" if p["tr"] > 0 else ""

            row = tk.Frame(self.saved_list_frame, bg="#252525")
            row.pack(fill=tk.X, pady=2)

            tk.Label(
                row, text=f"Pattern {p['n']}", width=10, anchor="w",
                font=("Helvetica", 11, "bold"), bg="#252525", fg=WHITE,
            ).pack(side=tk.LEFT, padx=(8, 4), pady=4)

            tk.Label(
                row,
                text=f"ON {p['on']} ms   OFF {p['off']} ms{tr_str}   {marker} {p['rate']:.2f} Hz",
                font=("Helvetica", 11), bg="#252525", fg=color,
            ).pack(side=tk.LEFT, padx=4)

            tk.Button(
                row, text="Load", command=lambda p=p: self._load_pattern(p),
                bg="#1a3a6a", fg=WHITE, font=("Helvetica", 10),
                relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
            ).pack(side=tk.RIGHT, padx=(4, 4), pady=4)

            tk.Button(
                row, text="Delete", command=lambda i=i: self._delete_pattern(i),
                bg="#5a1a1a", fg=WHITE, font=("Helvetica", 10),
                relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
            ).pack(side=tk.RIGHT, padx=(0, 4), pady=4)

        if len(self.saved) < 3:
            tk.Label(
                self.saved_list_frame,
                text=f"{3 - len(self.saved)} slot(s) remaining",
                font=("Helvetica", 9), bg=PANEL_BG, fg=GREY,
            ).pack(anchor="w", pady=(2, 0))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _flash_widget(self, widget: tk.Widget) -> None:
        orig = widget.cget("bg")
        widget.config(bg=RED_ERR)
        self.root.after(200, lambda: widget.config(bg=orig))


def main() -> None:
    root = tk.Tk()
    FlashVisualizer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
