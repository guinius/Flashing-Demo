"""
Red Light Flashing Pattern Visualizer

Requirements:
  - Flash rate must be between 2 and 4 Hz (flashes per second)
  - ON period is consistent throughout
  - OFF period is consistent throughout

Configuration:
  Adjust the ON and OFF sliders. The flash rate is derived automatically:
    rate (Hz) = 1000 / (on_ms + off_ms)
"""

import tkinter as tk
from tkinter import font as tkfont

# ---------------------------------------------------------------------------
# Configuration defaults (milliseconds) — edit these to change startup values
# ---------------------------------------------------------------------------
DEFAULT_ON_MS = 150
DEFAULT_OFF_MS = 100

SLIDER_MIN_MS = 50    # minimum allowed period for either ON or OFF
SLIDER_MAX_MS = 450   # maximum allowed period for either ON or OFF

WAVEFORM_DURATION_S = 2.0   # seconds of pattern shown in the waveform view
# ---------------------------------------------------------------------------

VALID_HZ_MIN = 2.0
VALID_HZ_MAX = 4.0

BG        = "#111111"
PANEL_BG  = "#1e1e1e"
ACCENT    = "#ff2200"
DIM_RED   = "#2a0000"
GREEN_OK  = "#44cc44"
RED_ERR   = "#ff4444"
GREY      = "#555555"
WHITE     = "#eeeeee"
LABEL_FG  = "#aaaaaa"


class FlashVisualizer:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Red Light Pattern Visualizer")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.on_ms  = tk.IntVar(value=DEFAULT_ON_MS)
        self.off_ms = tk.IntVar(value=DEFAULT_OFF_MS)

        self._flashing  = False
        self._light_on  = False
        self._after_id  = None

        self.saved: list[dict] = []   # up to 3 saved patterns

        self._build_ui()
        self._refresh_rate_display()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        pad = dict(padx=16, pady=8)

        # ── Title ──────────────────────────────────────────────────────
        tk.Label(
            self.root, text="Red Light Pattern Visualizer",
            font=("Helvetica", 17, "bold"), bg=BG, fg=WHITE,
        ).pack(pady=(18, 4))

        # ── Light canvas ───────────────────────────────────────────────
        light_frame = tk.Frame(self.root, bg=BG)
        light_frame.pack(pady=(4, 0))

        self.light_canvas = tk.Canvas(
            light_frame, width=180, height=180,
            bg=BG, highlightthickness=0,
        )
        self.light_canvas.pack()
        self._draw_light(on=False)

        # ── Rate display ───────────────────────────────────────────────
        self.rate_label = tk.Label(
            self.root, text="", font=("Helvetica", 12),
            bg=BG, fg=WHITE,
        )
        self.rate_label.pack(pady=(6, 2))

        # ── Sliders ────────────────────────────────────────────────────
        slider_frame = tk.Frame(self.root, bg=PANEL_BG, bd=0)
        slider_frame.pack(fill=tk.X, padx=20, pady=8)

        self._make_slider(
            slider_frame, label="ON  period", var=self.on_ms,
            color=ACCENT, row=0,
        )
        self._make_slider(
            slider_frame, label="OFF period", var=self.off_ms,
            color=GREY, row=1,
        )

        # ── Buttons ────────────────────────────────────────────────────
        btn_frame = tk.Frame(self.root, bg=BG)
        btn_frame.pack(pady=10)

        self.start_btn = tk.Button(
            btn_frame, text="▶  Start", width=11,
            command=self._toggle_flash,
            bg="#1a5c1a", fg=WHITE,
            font=("Helvetica", 12, "bold"),
            relief=tk.FLAT, padx=8, pady=6, cursor="hand2",
        )
        self.start_btn.grid(row=0, column=0, padx=6)

        tk.Button(
            btn_frame, text="💾  Save Pattern", width=14,
            command=self._save_pattern,
            bg="#1a3a6a", fg=WHITE,
            font=("Helvetica", 12),
            relief=tk.FLAT, padx=8, pady=6, cursor="hand2",
        ).grid(row=0, column=1, padx=6)

        # ── Waveform ───────────────────────────────────────────────────
        wf_outer = tk.Frame(self.root, bg=PANEL_BG, bd=0)
        wf_outer.pack(fill=tk.X, padx=20, pady=(4, 8))

        tk.Label(
            wf_outer, text=f"Pattern waveform  ({WAVEFORM_DURATION_S:.0f} s view)",
            font=("Helvetica", 10), bg=PANEL_BG, fg=LABEL_FG,
        ).pack(anchor="w", padx=10, pady=(6, 2))

        self.wf_canvas = tk.Canvas(
            wf_outer, width=540, height=60,
            bg="#0a0a0a", highlightthickness=1,
            highlightbackground=GREY,
        )
        self.wf_canvas.pack(padx=10, pady=(0, 8))

        # ── Saved patterns ─────────────────────────────────────────────
        self.saved_outer = tk.Frame(self.root, bg=PANEL_BG, bd=0)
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
        var: tk.IntVar, color: str, row: int,
    ) -> None:
        tk.Label(
            parent, text=label, width=11, anchor="w",
            font=("Helvetica", 11), bg=PANEL_BG, fg=color,
        ).grid(row=row, column=0, padx=(14, 4), pady=6, sticky="w")

        sl = tk.Scale(
            parent,
            from_=SLIDER_MIN_MS, to=SLIDER_MAX_MS,
            orient=tk.HORIZONTAL, variable=var,
            command=self._on_slider_change,
            bg=PANEL_BG, fg=WHITE, troughcolor="#333333",
            highlightthickness=0, showvalue=False, length=320,
        )
        sl.grid(row=row, column=1, padx=4, pady=6)

        val_label = tk.Label(
            parent, text="", width=7, anchor="w",
            font=("Helvetica", 11, "bold"), bg=PANEL_BG, fg=WHITE,
        )
        val_label.grid(row=row, column=2, padx=(4, 14), pady=6, sticky="w")

        # Store references so we can update them
        if row == 0:
            self._on_val_label  = val_label
        else:
            self._off_val_label = val_label

    # ------------------------------------------------------------------
    # Light drawing
    # ------------------------------------------------------------------

    def _draw_light(self, on: bool) -> None:
        self.light_canvas.delete("all")
        cx, cy, r = 90, 90, 65

        if on:
            # Glow layers (outermost → innermost)
            for i, (radius, alpha_hex) in enumerate([
                (r + 30, "0d"), (r + 20, "22"), (r + 10, "44"),
            ]):
                glow_color = f"#ff{alpha_hex}00" if False else self._glow_color(i)
                self.light_canvas.create_oval(
                    cx - radius, cy - radius, cx + radius, cy + radius,
                    fill=glow_color, outline="",
                )
            fill, outline = ACCENT, "#ff6644"
        else:
            fill, outline = DIM_RED, "#440000"

        self.light_canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            fill=fill, outline=outline, width=2,
        )

    @staticmethod
    def _glow_color(layer: int) -> str:
        alphas = ["#330000", "#550000", "#770000"]
        return alphas[layer]

    # ------------------------------------------------------------------
    # Waveform
    # ------------------------------------------------------------------

    def _draw_waveform(self) -> None:
        c = self.wf_canvas
        c.delete("all")
        w = int(c["width"])
        h = int(c["height"])

        on_ms  = self.on_ms.get()
        off_ms = self.off_ms.get()
        total_ms = WAVEFORM_DURATION_S * 1000

        high_y = 8
        low_y  = h - 8
        mid    = (high_y + low_y) // 2

        # Baseline
        c.create_line(0, low_y, w, low_y, fill="#333333", width=1)

        t = 0.0
        phase = "on"   # start with ON
        x_prev = 0
        y_prev = high_y

        while t < total_ms:
            duration = on_ms if phase == "on" else off_ms
            t_end = min(t + duration, total_ms)

            x_start = int(t / total_ms * w)
            x_end   = int(t_end / total_ms * w)
            y_cur   = high_y if phase == "on" else low_y

            # Vertical edge from previous level
            if y_cur != y_prev:
                c.create_line(x_start, y_prev, x_start, y_cur,
                              fill=ACCENT, width=2)

            # Horizontal segment
            color = ACCENT if phase == "on" else GREY
            c.create_line(x_start, y_cur, x_end, y_cur,
                          fill=color, width=2)

            # Fill under ON segments
            if phase == "on":
                c.create_rectangle(
                    x_start, high_y + 1, x_end, low_y - 1,
                    fill="#2a0000", outline="",
                )
                c.create_line(x_start, y_cur, x_end, y_cur,
                              fill=ACCENT, width=2)

            y_prev = y_cur
            t = t_end
            phase = "off" if phase == "on" else "on"

        # Time axis labels
        for sec in range(int(WAVEFORM_DURATION_S) + 1):
            x = int(sec / WAVEFORM_DURATION_S * w)
            c.create_line(x, low_y, x, low_y + 4, fill=LABEL_FG, width=1)
            c.create_text(x, h - 2, text=f"{sec}s",
                          fill=LABEL_FG, font=("Helvetica", 8), anchor="s")

    # ------------------------------------------------------------------
    # Flash rate display
    # ------------------------------------------------------------------

    def _refresh_rate_display(self) -> None:
        on_ms  = self.on_ms.get()
        off_ms = self.off_ms.get()
        rate   = 1000.0 / (on_ms + off_ms)

        self._on_val_label.config(text=f"{on_ms} ms")
        self._off_val_label.config(text=f"{off_ms} ms")

        if VALID_HZ_MIN <= rate <= VALID_HZ_MAX:
            status_text  = f"  ✓ {rate:.2f} Hz  —  in range ({VALID_HZ_MIN}–{VALID_HZ_MAX} Hz)"
            status_color = GREEN_OK
        else:
            lo = 1000.0 / (SLIDER_MAX_MS * 2)
            hi = 1000.0 / (SLIDER_MIN_MS * 2)
            status_text  = (
                f"  ✗ {rate:.2f} Hz  —  out of range  "
                f"(need {VALID_HZ_MIN}–{VALID_HZ_MAX} Hz)"
            )
            status_color = RED_ERR

        self.rate_label.config(text=status_text, fg=status_color)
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
        self._flash_on()

    def _stop_flash(self) -> None:
        self._flashing = False
        self.start_btn.config(text="▶  Start", bg="#1a5c1a")
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self._draw_light(on=False)

    def _flash_on(self) -> None:
        if not self._flashing:
            return
        self._draw_light(on=True)
        self._after_id = self.root.after(self.on_ms.get(), self._flash_off)

    def _flash_off(self) -> None:
        if not self._flashing:
            return
        self._draw_light(on=False)
        self._after_id = self.root.after(self.off_ms.get(), self._flash_on)

    # ------------------------------------------------------------------
    # Saved patterns
    # ------------------------------------------------------------------

    def _save_pattern(self) -> None:
        if len(self.saved) >= 3:
            self._flash_widget(self.saved_outer)
            return

        on_ms  = self.on_ms.get()
        off_ms = self.off_ms.get()
        rate   = 1000.0 / (on_ms + off_ms)
        n      = len(self.saved) + 1

        self.saved.append({"n": n, "on": on_ms, "off": off_ms, "rate": rate})
        self._refresh_saved_display()

    def _load_pattern(self, pattern: dict) -> None:
        self.on_ms.set(pattern["on"])
        self.off_ms.set(pattern["off"])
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

            row = tk.Frame(self.saved_list_frame, bg="#252525")
            row.pack(fill=tk.X, pady=2)

            tk.Label(
                row, text=f"Pattern {p['n']}", width=10, anchor="w",
                font=("Helvetica", 11, "bold"), bg="#252525", fg=WHITE,
            ).pack(side=tk.LEFT, padx=(8, 4), pady=4)

            tk.Label(
                row,
                text=(
                    f"ON {p['on']} ms   OFF {p['off']} ms"
                    f"   {marker} {p['rate']:.2f} Hz"
                ),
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
            slots_left = 3 - len(self.saved)
            tk.Label(
                self.saved_list_frame,
                text=f"{slots_left} slot(s) remaining",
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
    app = FlashVisualizer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
