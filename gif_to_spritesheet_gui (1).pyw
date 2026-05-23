# -*- coding: utf-8 -*-
"""
gif_to_spritesheet_gui.pyw

GUI tool to convert GIFs into vertical sprite sheets (Minecraft-style).
Frames stacked top-to-bottom. Supports PNG (default), JPEG, BMP, TIFF, WEBP.

Features:
  - PNG highlighted as default export format
  - Background: static image OR animated GIF
  - Foreground: static image overlay (for animated background use-case)
  - Frame picker: choose which GIF frame to use as static output
  - Preview window: see how bg + frame composite looks before converting

Requirements:
    pip install Pillow
"""

import sys
import traceback
import threading
import datetime
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from typing import Optional

SCRIPT_DIR = str(Path(__file__).parent)

try:
    from PIL import Image, ImageTk
except ImportError:
    import tkinter.messagebox as mb
    _root = tk.Tk()
    _root.withdraw()
    mb.showerror("Missing Dependency", "Pillow is not installed.\n\nRun:  pip install Pillow")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------
BG         = "#0f0f13"
PANEL      = "#1a1a22"
BORDER     = "#2e2e3e"
ACCENT     = "#5865f2"
ACCENT2    = "#7c85ff"
SUCCESS    = "#3ba55c"
WARNING    = "#faa61a"
ERROR      = "#ed4245"
TEXT       = "#e8e8f0"
MUTED      = "#72727e"
ENTRY_BG   = "#12121a"
DEFAULT_HL = "#27ae60"


# ---------------------------------------------------------------------------
# Frame loading
# ---------------------------------------------------------------------------
def load_frames(path):
    img = Image.open(path)
    frames = []
    try:
        while True:
            frames.append(img.convert("RGBA").copy())
            img.seek(img.tell() + 1)
    except EOFError:
        pass
    if not frames:
        frames.append(img.convert("RGBA"))
    return frames


def composite_onto_bg(fg_frame, bg_frame, fw, fh, fit_resample=Image.LANCZOS):
    bg = bg_frame.copy().resize((fw, fh), fit_resample)
    bg.paste(fg_frame, (0, 0), mask=fg_frame.split()[3])
    return bg


# ---------------------------------------------------------------------------
# Core conversion
# ---------------------------------------------------------------------------
def build_composited_frames(
    input_path,
    bg_path=None,
    bg_is_gif=False,
    fg_path=None,
    static_frame_index=None,
    fit_resample=Image.NEAREST,
    master_size="gif",
    log_fn=None
):
    """Return (list_of_RGBA_frames, fw, fh) after applying bg/fg compositing.
    master_size: 'gif' | 'background' | 'foreground' — which input sets the frame dimensions.
    """
    def log(msg, tag="info"):
        if log_fn:
            log_fn(msg, tag)

    input_file = Path(input_path)
    result_frames = []

    # ------------------------------------------------------------------ #
    # Helper: pick master (fw, fh) from the three possible sources        #
    # ------------------------------------------------------------------ #
    def _get_master_wh(gif_frames, bg_img_or_frames, fg_img):
        """Return (fw, fh) according to master_size setting."""
        gif_w, gif_h = gif_frames[0].size if gif_frames else (0, 0)

        if master_size == "background" and bg_img_or_frames is not None:
            if isinstance(bg_img_or_frames, list):
                bw, bh = bg_img_or_frames[0].size
            else:
                bw, bh = bg_img_or_frames.size
            log("Master size: background (" + str(bw) + " x " + str(bh) + " px)", "data")
            return bw, bh

        if master_size == "foreground" and fg_img is not None:
            fw2, fh2 = fg_img.size
            log("Master size: foreground (" + str(fw2) + " x " + str(fh2) + " px)", "data")
            return fw2, fh2

        log("Master size: GIF (" + str(gif_w) + " x " + str(gif_h) + " px)", "data")
        return gif_w, gif_h

    # ------------------------------------------------------------------ #
    # MODE A: static foreground + animated GIF background                 #
    # ------------------------------------------------------------------ #
    if fg_path:
        log("Mode: static foreground + animated GIF background", "data")
        bg_frames = load_frames(input_path)
        fg_img    = Image.open(fg_path).convert("RGBA")
        log("BG GIF: " + input_file.name, "info")
        log("Foreground: " + Path(fg_path).name, "data")

        fw, fh = _get_master_wh(bg_frames, None, fg_img)

        fg_img    = fg_img.resize((fw, fh), fit_resample)
        log("Frames   : " + str(len(bg_frames)), "data")
        log("Frame    : " + str(fw) + " x " + str(fh) + " px", "data")
        for bg_f in bg_frames:
            comp = bg_f.copy().resize((fw, fh), fit_resample)
            comp.paste(fg_img, (0, 0), mask=fg_img.split()[3])
            result_frames.append(comp)

    # ------------------------------------------------------------------ #
    # MODE B: single frame used as static image                           #
    # ------------------------------------------------------------------ #
    elif static_frame_index is not None:
        log("Mode: single frame (" + str(static_frame_index) + ")", "data")
        all_frames = load_frames(input_path)
        idx   = max(0, min(static_frame_index, len(all_frames) - 1))
        frame = all_frames[idx]
        log("Opening: " + input_file.name, "info")
        log("Using frame " + str(idx) + " of " + str(len(all_frames)), "data")

        bg_frames_loaded = load_frames(bg_path) if (bg_path and bg_is_gif) else None
        bg_img_loaded    = Image.open(bg_path).convert("RGBA") if (bg_path and not bg_is_gif) else None
        fg_img_loaded    = None  # no separate fg in this mode

        fw, fh = _get_master_wh([frame],
                                 bg_frames_loaded or bg_img_loaded,
                                 fg_img_loaded)

        frame = frame.resize((fw, fh), fit_resample)
        log("Frame    : " + str(fw) + " x " + str(fh) + " px", "data")

        if bg_path and bg_is_gif:
            log("BG GIF frames: " + str(len(bg_frames_loaded)), "data")
            for bg_f in bg_frames_loaded:
                result_frames.append(composite_onto_bg(frame, bg_f, fw, fh, fit_resample))
        elif bg_path:
            bg_img = bg_img_loaded.resize((fw, fh), fit_resample)
            comp   = bg_img.copy()
            comp.paste(frame, (0, 0), mask=frame.split()[3])
            result_frames.append(comp)
        else:
            result_frames.append(frame.copy())

    # ------------------------------------------------------------------ #
    # MODE C: normal — all GIF frames, optional bg                        #
    # ------------------------------------------------------------------ #
    else:
        log("Opening: " + input_file.name, "info")
        frames     = load_frames(input_path)
        num_frames = len(frames)

        bg_gif_frs = load_frames(bg_path) if (bg_path and bg_is_gif)     else None
        bg_img_raw = Image.open(bg_path).convert("RGBA") if (bg_path and not bg_is_gif) else None

        fw, fh = _get_master_wh(frames,
                                 bg_gif_frs or bg_img_raw,
                                 None)

        log("Frames   : " + str(num_frames), "data")
        log("Frame    : " + str(fw) + " x " + str(fh) + " px", "data")

        bg_tile = bg_img_raw.resize((fw, fh), fit_resample) if bg_img_raw else None
        if bg_path and bg_is_gif:
            log("BG GIF: " + Path(bg_path).name + " (" + str(len(bg_gif_frs)) + " frames)", "data")
        elif bg_tile:
            log("Background: " + Path(bg_path).name, "data")

        for i, frame in enumerate(frames):
            frame = frame.resize((fw, fh), fit_resample)
            if bg_gif_frs:
                result_frames.append(composite_onto_bg(frame, bg_gif_frs[i % len(bg_gif_frs)], fw, fh, fit_resample))
            elif bg_tile:
                comp = bg_tile.copy()
                comp.paste(frame, (0, 0), mask=frame.split()[3])
                result_frames.append(comp)
            else:
                result_frames.append(frame.copy())

    fw, fh = result_frames[0].size
    return result_frames, fw, fh


# ---------------------------------------------------------------------------
# Spritesheet -> Animated GIF
# ---------------------------------------------------------------------------
def spritesheet_to_gif(
    input_path,
    output_path,
    layout="vertical",
    frame_w=0,
    frame_h=0,
    frame_count=0,
    frame_duration=100,
    loop=0,
    log_fn=None
):
    """Slice a spritesheet into frames and save as an animated GIF.
    Supply either (frame_w + frame_h) OR frame_count to auto-calculate the other.
    """
    def log(msg, tag="info"):
        if log_fn:
            log_fn(msg, tag)

    sheet = Image.open(input_path).convert("RGBA")
    sw, sh = sheet.size
    log("Sheet: " + Path(input_path).name + "  (" + str(sw) + " x " + str(sh) + " px)", "info")

    if layout == "vertical":
        if frame_h and frame_h > 0:
            fw = sw
            fh = frame_h
            n  = sh // fh
        elif frame_count and frame_count > 0:
            n  = frame_count
            fw = sw
            fh = sh // n
        else:
            raise ValueError("Vertical layout: supply frame height or frame count.")
    else:
        if frame_w and frame_w > 0:
            fw = frame_w
            fh = sh
            n  = sw // fw
        elif frame_count and frame_count > 0:
            n  = frame_count
            fw = sw // n
            fh = sh
        else:
            raise ValueError("Horizontal layout: supply frame width or frame count.")

    log("Layout   : " + layout, "data")
    log("Frame    : " + str(fw) + " x " + str(fh) + " px", "data")
    log("Frames   : " + str(n), "data")
    log("Duration : " + str(frame_duration) + " ms/frame", "data")

    frames = []
    for i in range(n):
        box = (0, i * fh, fw, (i + 1) * fh) if layout == "vertical" else \
              (i * fw, 0, (i + 1) * fw, fh)
        frames.append(sheet.crop(box).convert("RGBA"))

    if not frames:
        raise ValueError("No frames sliced. Check frame size / count settings.")

    # Build a single shared palette from all frames combined so colours
    # don't shift between frames. Composite each RGBA frame onto white
    # before quantizing so transparent pixels don't produce artefacts.
    def _to_gif_frame(rgba_img, palette_img=None):
        """Convert one RGBA frame to palette mode using a shared palette."""
        # Flatten onto white background so transparency doesn't confuse the palette
        bg = Image.new("RGBA", rgba_img.size, (255, 255, 255, 255))
        bg.paste(rgba_img, mask=rgba_img.split()[3])
        rgb = bg.convert("RGB")
        if palette_img is None:
            return rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
        else:
            return rgb.quantize(palette=palette_img)

    # Derive master palette from all frames combined
    combined_w = frames[0].width * len(frames)
    combined_h = frames[0].height
    strip = Image.new("RGB", (combined_w, combined_h))
    for idx, f in enumerate(frames):
        bg = Image.new("RGBA", f.size, (255, 255, 255, 255))
        bg.paste(f, mask=f.split()[3])
        strip.paste(bg.convert("RGB"), (idx * f.width, 0))
    master = strip.quantize(colors=256, method=Image.Quantize.MEDIANCUT)

    p_frames = [_to_gif_frame(f, master) for f in frames]

    # Set disposal=2 (restore to background) on every frame so the previous
    # frame is cleared before the next one is drawn — prevents ghosting.
    for pf in p_frames:
        pf.info["disposal"] = 2

    p_frames[0].save(
        output_path,
        save_all=True,
        append_images=p_frames[1:],
        duration=frame_duration,
        loop=loop,
        disposal=2,
        optimize=False
    )
    log("Saved: " + Path(output_path).name, "success")


def gif_to_spritesheet(
    input_path,
    output_path,
    bg_path=None,
    bg_is_gif=False,
    fg_path=None,
    static_frame_index=None,
    layout="vertical",
    export_as_gif=False,
    upscale_factor=1,
    upscale_method="NEAREST",
    scale_direction="up",
    scale_mode="factor",
    scale_px_w=0,
    scale_px_h=0,
    sheet_target_px=0,
    fit_method="NONE",
    master_size="gif",
    log_fn=None
):
    def log(msg, tag="info"):
        if log_fn:
            log_fn(msg, tag)

    _RESAMPLE = {
        "NONE":     Image.NEAREST,
        "NEAREST":  Image.NEAREST,
        "BILINEAR": Image.BILINEAR,
        "BICUBIC":  Image.BICUBIC,
        "LANCZOS":  Image.LANCZOS,
    }
    resample     = _RESAMPLE.get(upscale_method, Image.NEAREST)
    fit_resample = _RESAMPLE.get(fit_method, Image.NEAREST)

    frames, fw, fh = build_composited_frames(
        input_path, bg_path=bg_path, bg_is_gif=bg_is_gif,
        fg_path=fg_path, static_frame_index=static_frame_index,
        fit_resample=fit_resample,
        master_size=master_size,
        log_fn=log_fn
    )
    num_frames = len(frames)

    # --- Export as animated GIF ---
    if export_as_gif:
        log("Export mode: animated GIF (" + str(num_frames) + " frames)", "data")
        if upscale_factor > 1 or scale_mode == "pixels":
            if scale_mode == "pixels":
                uw = scale_px_w if scale_px_w and scale_px_w > 0 else fw
                uh = scale_px_h if scale_px_h and scale_px_h > 0 else fh
                log("Scale to: " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
            elif scale_direction == "down":
                uw = max(1, fw // upscale_factor)
                uh = max(1, fh // upscale_factor)
                log("Downscale: /" + str(upscale_factor) + " -> " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
            else:
                uw = fw * upscale_factor
                uh = fh * upscale_factor
                log("Upscale: " + str(upscale_factor) + "x -> " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
            frames = [f.resize((uw, uh), resample) for f in frames]
        # Read original durations
        try:
            src = Image.open(input_path)
            durations = []
            try:
                while True:
                    d = src.info.get("duration", 100)
                    durations.append(d)
                    src.seek(src.tell() + 1)
            except EOFError:
                pass
        except Exception:
            durations = [100] * num_frames

        # Pad/trim durations to match frame count
        while len(durations) < num_frames:
            durations.append(durations[-1] if durations else 100)
        durations = durations[:num_frames]

        pil_frames = [f.convert("RGBA") for f in frames]
        pil_frames[0].save(
            output_path,
            save_all=True,
            append_images=pil_frames[1:],
            loop=0,
            duration=durations,
            disposal=2
        )
        log("Saved GIF: " + Path(output_path).name, "success")
        return

    # --- Export as sprite sheet ---
    # -- Lock sheet dimension: resize all frames so total W or H hits the target --
    if sheet_target_px and sheet_target_px > 0 and not export_as_gif:
        if layout == "horizontal":
            # target = total width = fw * num_frames  ->  new fw = target / num_frames
            new_fw = max(1, sheet_target_px // num_frames)
            new_fh = max(1, round(fh * new_fw / fw)) if fw > 0 else fh
            log("Sheet lock: horizontal total width = " + str(sheet_target_px) +
                " px  ->  frame " + str(new_fw) + " x " + str(new_fh) + " px", "data")
        else:
            # target = total height = fh * num_frames  ->  new fh = target / num_frames
            new_fh = max(1, sheet_target_px // num_frames)
            new_fw = max(1, round(fw * new_fh / fh)) if fh > 0 else fw
            log("Sheet lock: vertical total height = " + str(sheet_target_px) +
                " px  ->  frame " + str(new_fw) + " x " + str(new_fh) + " px", "data")
        frames = [f.resize((new_fw, new_fh), resample) for f in frames]
        fw, fh = new_fw, new_fh

    if layout == "horizontal":
        sheet_w = fw * num_frames
        sheet_h = fh
        log("Layout   : horizontal (" + str(sheet_w) + " x " + str(sheet_h) + " px)", "data")
        sheet = Image.new("RGBA", (sheet_w, sheet_h))
        for i, frame in enumerate(frames):
            sheet.paste(frame, (i * fw, 0))
    else:
        sheet_w = fw
        sheet_h = fh * num_frames
        log("Layout   : vertical (" + str(sheet_w) + " x " + str(sheet_h) + " px)", "data")
        sheet = Image.new("RGBA", (sheet_w, sheet_h))
        for i, frame in enumerate(frames):
            sheet.paste(frame, (0, i * fh))

    # Scale the sheet if requested
    if upscale_factor > 1 or scale_mode == "pixels":
        sw, sh = sheet.size
        if scale_mode == "pixels":
            uw = scale_px_w if scale_px_w and scale_px_w > 0 else sw
            uh = scale_px_h if scale_px_h and scale_px_h > 0 else sh
            log("Scale to: " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
        elif scale_direction == "down":
            uw = max(1, sw // upscale_factor)
            uh = max(1, sh // upscale_factor)
            log("Downscale: /" + str(upscale_factor) + " -> " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
        else:
            uw = sw * upscale_factor
            uh = sh * upscale_factor
            log("Upscale: " + str(upscale_factor) + "x -> " + str(uw) + " x " + str(uh) + " px  [" + upscale_method + "]", "data")
        sheet = sheet.resize((uw, uh), resample)

    # Flatten alpha for formats that don't support it
    ext = Path(output_path).suffix.lower()
    if ext in (".jpg", ".jpeg", ".bmp"):
        flat = Image.new("RGB", sheet.size, (255, 255, 255))
        flat.paste(sheet, mask=sheet.split()[3])
        sheet = flat

    sheet.save(output_path)
    log("Saved: " + Path(output_path).name, "success")


# ---------------------------------------------------------------------------
# Preview window
# ---------------------------------------------------------------------------
class PreviewWindow(tk.Toplevel):
    MAX_DISPLAY = 256

    def __init__(self, parent, gif_path, bg_path, bg_is_gif, fg_path, frame_index, on_confirm):
        super().__init__(parent)
        self.title("Preview")
        self.configure(bg=BG)
        self.resizable(False, False)

        self._gif_path   = gif_path
        self._bg_path    = bg_path
        self._bg_is_gif  = bg_is_gif
        self._fg_path    = fg_path
        self._on_confirm = on_confirm
        self._tk_img     = None

        self._gif_frames = load_frames(gif_path) if gif_path else []
        self._num_frames = len(self._gif_frames)
        self._frame_idx  = tk.IntVar(value=max(0, min(frame_index, self._num_frames - 1)))

        self._build()
        self._render()
        self._center(parent)

    def _build(self):
        tk.Label(self, text="FRAME PREVIEW", font=("Courier New", 9, "bold"),
                 fg=MUTED, bg=BG).pack(pady=(12, 4))

        self._canvas = tk.Canvas(
            self, bg=ENTRY_BG, bd=0, highlightthickness=1,
            highlightbackground=BORDER,
            width=self.MAX_DISPLAY, height=self.MAX_DISPLAY
        )
        self._canvas.pack(padx=20, pady=(0, 8))

        if self._num_frames > 1 and not self._fg_path:
            ctrl = tk.Frame(self, bg=BG)
            ctrl.pack(fill="x", padx=20, pady=(0, 8))
            tk.Label(ctrl, text="Frame:", font=("Courier New", 9),
                     fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
            tk.Scale(
                ctrl, from_=0, to=self._num_frames - 1,
                variable=self._frame_idx, orient="horizontal",
                bg=BG, fg=TEXT, troughcolor=ENTRY_BG,
                highlightthickness=0, bd=0,
                font=("Courier New", 8),
                command=lambda v: self._render()
            ).pack(side="left", fill="x", expand=True)
            self._frame_count_lbl = tk.Label(ctrl,
                text="0 / " + str(self._num_frames - 1),
                font=("Courier New", 8), fg=MUTED, bg=BG, width=8)
            self._frame_count_lbl.pack(side="left", padx=(6, 0))
        else:
            self._frame_count_lbl = None

        self._info_lbl = tk.Label(self, text="", font=("Courier New", 8), fg=MUTED, bg=BG)
        self._info_lbl.pack(pady=(0, 8))

        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(pady=(0, 14))
        pill_btn(btn_row, "Use this frame", self._confirm, ACCENT,
                 font=("Courier New", 9, "bold")).pack(side="left", padx=(0, 8))
        pill_btn(btn_row, "Close", self.destroy, "#444",
                 font=("Courier New", 9)).pack(side="left")

    def _render(self):
        idx = self._frame_idx.get()
        if self._frame_count_lbl:
            try:
                self._frame_count_lbl.config(text=str(idx) + " / " + str(self._num_frames - 1))
            except Exception:
                pass
        if not self._gif_frames:
            return

        if self._fg_path:
            bg_f   = self._gif_frames[idx % len(self._gif_frames)].copy()
            fw, fh = bg_f.size
            fg_i   = Image.open(self._fg_path).convert("RGBA").resize((fw, fh), Image.LANCZOS)
            result = bg_f
            result.paste(fg_i, (0, 0), mask=fg_i.split()[3])
        else:
            frame  = self._gif_frames[idx].copy()
            fw, fh = frame.size
            if self._bg_path:
                if self._bg_is_gif:
                    bg_fs  = load_frames(self._bg_path)
                    bg_f   = bg_fs[idx % len(bg_fs)].copy().resize((fw, fh), Image.LANCZOS)
                else:
                    bg_f   = Image.open(self._bg_path).convert("RGBA").resize((fw, fh), Image.LANCZOS)
                result = bg_f
                result.paste(frame, (0, 0), mask=frame.split()[3])
            else:
                result = frame

        rw, rh  = result.size
        scale   = min(self.MAX_DISPLAY / max(rw, 1), self.MAX_DISPLAY / max(rh, 1), 1.0)
        dw      = max(1, int(rw * scale))
        dh      = max(1, int(rh * scale))
        display = result.resize((dw, dh), Image.NEAREST)

        self._canvas.config(width=dw, height=dh)
        self._canvas.update_idletasks()
        self._tk_img = ImageTk.PhotoImage(display)
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._tk_img)
        self._info_lbl.config(text=str(rw) + " x " + str(rh) + " px  |  frame " + str(idx))

    def _confirm(self):
        self._on_confirm(self._frame_idx.get())
        self.destroy()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w  = self.winfo_width()
        h  = self.winfo_height()
        self.geometry("+" + str(pw - w // 2) + "+" + str(ph - h // 2))




# ---------------------------------------------------------------------------
# Thumbnail frame picker window
# ---------------------------------------------------------------------------
class ThumbnailPickerWindow(tk.Toplevel):
    MAX_DISPLAY = 320

    def __init__(self, parent, gif_path, bg_path, bg_is_gif, fg_path,
                 fit_resample, master_size, current_index, on_confirm):
        super().__init__(parent)
        self.title("Pick Thumbnail Frame")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(380, 480)

        self._gif_path    = gif_path
        self._bg_path     = bg_path
        self._bg_is_gif   = bg_is_gif
        self._fg_path     = fg_path
        self._fit_res     = fit_resample
        self._master_size = master_size
        self._on_confirm  = on_confirm
        self._tk_img      = None
        self._cached_frames = {}  # index -> composited PIL image

        self._gif_frames = load_frames(gif_path) if gif_path else []
        self._num_frames = len(self._gif_frames)
        self._frame_idx  = tk.IntVar(value=max(0, min(current_index, self._num_frames - 1)))

        self._build()
        self._render()
        self._center(parent)

    def _build(self):
        tk.Label(self, text="PICK THUMBNAIL FRAME",
                 font=("Courier New", 10, "bold"), fg=ACCENT2, bg=BG).pack(pady=(14, 6))

        self._canvas = tk.Canvas(
            self, bg=ENTRY_BG, bd=0, highlightthickness=1,
            highlightbackground=BORDER,
            width=self.MAX_DISPLAY, height=self.MAX_DISPLAY
        )
        self._canvas.pack(padx=20, pady=(0, 6))

        self._info_lbl = tk.Label(self, text="", font=("Courier New", 8), fg=MUTED, bg=BG)
        self._info_lbl.pack(pady=(0, 4))

        # Slider
        slider_row = tk.Frame(self, bg=BG)
        slider_row.pack(fill="x", padx=20, pady=(0, 6))
        tk.Label(slider_row, text="Frame:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._slider = tk.Scale(
            slider_row, from_=0, to=max(0, self._num_frames - 1),
            variable=self._frame_idx, orient="horizontal",
            bg=BG, fg=TEXT, troughcolor=ENTRY_BG,
            highlightthickness=0, bd=0, font=("Courier New", 8),
            command=lambda v: self._render()
        )
        self._slider.pack(side="left", fill="x", expand=True)
        self._idx_lbl = tk.Label(slider_row,
            text="0 / " + str(max(0, self._num_frames - 1)),
            font=("Courier New", 8), fg=MUTED, bg=BG, width=10)
        self._idx_lbl.pack(side="left", padx=(6, 0))

        # Step buttons for fine control
        step_row = tk.Frame(self, bg=BG)
        step_row.pack(pady=(0, 10))
        pill_btn(step_row, "<<", lambda: self._step(-10), "#333",
                 font=("Courier New", 9), padx=8, pady=4).pack(side="left", padx=2)
        pill_btn(step_row, "<", lambda: self._step(-1), "#333",
                 font=("Courier New", 9), padx=10, pady=4).pack(side="left", padx=2)
        self._frame_entry_var = tk.StringVar(value="0")
        tk.Entry(step_row, textvariable=self._frame_entry_var, width=5,
                 font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
                 insertbackground=TEXT, relief="flat",
                 justify="center").pack(side="left", padx=4)
        self._frame_entry_var.trace_add("write", self._on_entry_change)
        pill_btn(step_row, ">", lambda: self._step(1), "#333",
                 font=("Courier New", 9), padx=10, pady=4).pack(side="left", padx=2)
        pill_btn(step_row, ">>", lambda: self._step(10), "#333",
                 font=("Courier New", 9), padx=8, pady=4).pack(side="left", padx=2)

        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(pady=(0, 16))
        pill_btn(btn_row, "Set as thumbnail frame", self._confirm, ACCENT,
                 font=("Courier New", 9, "bold"), padx=16, pady=8).pack(side="left", padx=(0, 8))
        pill_btn(btn_row, "Cancel", self.destroy, "#444",
                 font=("Courier New", 9)).pack(side="left")

    def _step(self, delta):
        new = max(0, min(self._num_frames - 1, self._frame_idx.get() + delta))
        self._frame_idx.set(new)
        self._frame_entry_var.set(str(new))
        self._render()

    def _on_entry_change(self, *_):
        try:
            val = int(self._frame_entry_var.get())
            val = max(0, min(self._num_frames - 1, val))
            if val != self._frame_idx.get():
                self._frame_idx.set(val)
                self._render()
        except ValueError:
            pass

    def _get_composited(self, idx):
        if idx in self._cached_frames:
            return self._cached_frames[idx]
        if not self._gif_frames:
            return None
        frame = self._gif_frames[idx].copy()
        fw, fh = frame.size
        if self._fg_path:
            fg_i = Image.open(self._fg_path).convert("RGBA").resize((fw, fh), self._fit_res)
            result = frame.copy()
            result.paste(fg_i, (0, 0), mask=fg_i.split()[3])
        elif self._bg_path:
            if self._bg_is_gif:
                bg_fs  = load_frames(self._bg_path)
                bg_f   = bg_fs[idx % len(bg_fs)].copy().resize((fw, fh), self._fit_res)
            else:
                bg_f   = Image.open(self._bg_path).convert("RGBA").resize((fw, fh), self._fit_res)
            result = bg_f
            result.paste(frame, (0, 0), mask=frame.split()[3])
        else:
            result = frame
        self._cached_frames[idx] = result
        return result

    def _render(self):
        idx = self._frame_idx.get()
        self._idx_lbl.config(text=str(idx) + " / " + str(max(0, self._num_frames - 1)))
        try:
            self._frame_entry_var.set(str(idx))
        except Exception:
            pass

        result = self._get_composited(idx)
        if result is None:
            return

        rw, rh = result.size
        scale  = min(self.MAX_DISPLAY / max(rw, 1), self.MAX_DISPLAY / max(rh, 1), 1.0)
        dw = max(1, int(rw * scale))
        dh = max(1, int(rh * scale))
        display = result.resize((dw, dh), Image.NEAREST)

        self._canvas.config(width=dw, height=dh)
        self._canvas.update_idletasks()
        self._tk_img = ImageTk.PhotoImage(display)
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._tk_img)
        self._info_lbl.config(
            text=str(rw) + " x " + str(rh) + " px  |  frame " + str(idx) +
                 " of " + str(self._num_frames))

    def _confirm(self):
        self._on_confirm(self._frame_idx.get())
        self.destroy()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w  = self.winfo_width()
        h  = self.winfo_height()
        self.geometry("+" + str(pw - w // 2) + "+" + str(ph - h // 2))



def divider(parent):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", padx=24, pady=4)


def section(parent, title, expand=False):
    outer = tk.Frame(parent, bg=BG)
    outer.pack(fill="both", expand=expand, padx=24, pady=(8, 4))
    tk.Label(outer, text=title, font=("Courier New", 8, "bold"),
             fg=MUTED, bg=BG).pack(anchor="w", pady=(0, 6))
    return outer


def pill_btn(parent, text, command, color,
             font=("Courier New", 9, "bold"), padx=14, pady=6):
    return tk.Button(
        parent, text=text, command=command, font=font,
        fg="#ffffff" if color not in ("#444", "#333") else MUTED,
        bg=color,
        activebackground=ACCENT2 if color == ACCENT else "#555555",
        activeforeground="#ffffff",
        relief="flat", bd=0, padx=padx, pady=pady, cursor="hand2"
    )


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("GIF to Sprite Sheet")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(680, 640)

        self._gif_paths   = []
        self._bg_path     = None
        self._bg_is_gif   = False
        self._fg_path     = None
        self._out_format  = tk.StringVar(value="PNG")
        self._layout      = tk.StringVar(value="vertical")
        self._export_mode = tk.StringVar(value="spritesheet")
        self._save_loc    = tk.StringVar(value="script")   # "script", "downloads", "custom"
        self._custom_save_dir = None
        self._upscale_enabled = tk.BooleanVar(value=False)
        self._upscale_factor  = tk.StringVar(value="2")
        self._upscale_method  = tk.StringVar(value="NONE")
        self._scale_direction = tk.StringVar(value="up")
        self._scale_mode      = tk.StringVar(value="factor")  # "factor" or "pixels"
        self._scale_px_w      = tk.StringVar(value="0")
        self._scale_px_h      = tk.StringVar(value="0")
        self._thumb_enabled   = tk.BooleanVar(value=False)
        self._thumb_fmt       = tk.StringVar(value="PNG")
        self._thumb_size      = tk.StringVar(value="0")
        self._thumb_frame_idx = 0
        self._fit_method      = tk.StringVar(value="NONE")
        self._master_size     = tk.StringVar(value="gif")
        # Sheet -> GIF mode state
        self._input_mode      = tk.StringVar(value="gif2sheet")
        self._sheet_path      = None
        self._sheet_layout    = tk.StringVar(value="vertical")
        self._sheet_frame_w   = tk.StringVar(value="0")
        self._sheet_frame_h   = tk.StringVar(value="0")
        self._sheet_frame_cnt = tk.StringVar(value="0")
        self._sheet_duration  = tk.StringVar(value="100")
        self._sheet_loop      = tk.BooleanVar(value=True)
        self._sheet_target_enabled = tk.BooleanVar(value=False)
        self._sheet_target_dim     = tk.StringVar(value="0")  # target W or H in px
        self._bg_enabled  = tk.BooleanVar(value=False)
        self._fg_enabled  = tk.BooleanVar(value=False)
        self._use_frame   = tk.BooleanVar(value=False)
        self._frame_index = 0
        self._fmt_buttons = []
        self._layout_buttons = []

        self._build_ui()
        # Force scroll region to include all widgets after everything is packed
        self.update_idletasks()
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))
        self._center()
        self._on_save_loc_change()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        # Scrollable container
        outer  = tk.Frame(self, bg=BG)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, bg=BG, bd=0, highlightthickness=0)
        vscroll = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vscroll.set)
        vscroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self._sf = tk.Frame(canvas, bg=BG)
        self._sw = canvas.create_window((0, 0), window=self._sf, anchor="nw")

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(e):
            canvas.itemconfig(self._sw, width=e.width)

        self._sf.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)
        canvas.bind_all("<MouseWheel>",
            lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        # Store ref so we can force scroll region update after build
        self._scroll_canvas = canvas
        p = self._sf

        # Header
        hdr = tk.Frame(p, bg=BG, pady=18)
        hdr.pack(fill="x", padx=24)
        self._header_lbl = tk.Label(hdr, text="GIF  ->  SPRITE SHEET",
                 font=("Courier New", 17, "bold"), fg=ACCENT2, bg=BG)
        self._header_lbl.pack(side="left")
        self._header_sub = tk.Label(hdr, text="Minecraft-style vertical stack",
                 font=("Courier New", 9), fg=MUTED, bg=BG)
        self._header_sub.pack(side="left", padx=(12, 0), pady=(5, 0))

        divider(p)

        # INPUT MODE TOGGLE
        imode_sec = section(p, "INPUT MODE")
        imode_row = tk.Frame(imode_sec, bg=BG)
        imode_row.pack(fill="x")
        self._imode_buttons = []
        for ival, ilabel in (("gif2sheet", "GIF  ->  Sprite Sheet"),
                             ("sheet2gif", "Sprite Sheet  ->  GIF")):
            ib = tk.Radiobutton(
                imode_row, text=ilabel,
                variable=self._input_mode, value=ival,
                font=("Courier New", 10, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=14, pady=7, cursor="hand2",
                command=self._on_input_mode_change
            )
            ib.pack(side="left", padx=3)
            ib._ival = ival
            self._imode_buttons.append(ib)

        divider(p)

        # GIF FILES panel (gif2sheet mode)
        self._gif_panel = tk.Frame(p, bg=BG)
        self._gif_panel.pack(fill="x")
        sec = section(self._gif_panel, "GIF FILES")
        lf  = tk.Frame(sec, bg=PANEL, bd=0, highlightthickness=1, highlightbackground=BORDER)
        lf.pack(fill="both", expand=False, pady=(0, 8))
        lf.config(height=90)
        lf.pack_propagate(False)
        sb = tk.Scrollbar(lf, bg=PANEL, troughcolor=BORDER, relief="flat", bd=0)
        self._listbox = tk.Listbox(
            lf, bg=ENTRY_BG, fg=TEXT,
            selectbackground=ACCENT, selectforeground="#ffffff",
            font=("Courier New", 9), bd=0, highlightthickness=0,
            activestyle="none", yscrollcommand=sb.set
        )
        sb.config(command=self._listbox.yview)
        sb.pack(side="right", fill="y")
        self._listbox.pack(fill="both", expand=True, padx=1, pady=1)
        br = tk.Frame(sec, bg=BG)
        br.pack(fill="x")
        pill_btn(br, "+ Add GIFs",        self._add_files,       ACCENT).pack(side="left", padx=(0, 6))
        pill_btn(br, "x Remove Selected", self._remove_selected, "#444").pack(side="left", padx=(0, 6))
        pill_btn(br, "o Clear All",        self._clear_files,     "#444").pack(side="left")
        divider(self._gif_panel)

        # SHEET INPUT panel (sheet2gif mode) — hidden by default
        self._sheet_panel = tk.Frame(p, bg=BG)
        sh_sec = section(self._sheet_panel, "SPRITESHEET FILE")
        sh_file_row = tk.Frame(sh_sec, bg=BG)
        sh_file_row.pack(fill="x", pady=(0, 6))
        self._sheet_path_lbl = tk.Label(sh_file_row, text="No spritesheet selected",
                                        font=("Courier New", 9), fg=MUTED, bg=BG, anchor="w")
        self._sheet_path_lbl.pack(side="left", fill="x", expand=True)
        pill_btn(sh_file_row, "x Clear", self._clear_sheet, "#333",
                 font=("Courier New", 9)).pack(side="right")
        pill_btn(sh_file_row, "Browse", self._pick_sheet, ACCENT,
                 font=("Courier New", 9)).pack(side="right", padx=(0, 6))

        # Layout
        sh_layout_row = tk.Frame(sh_sec, bg=BG)
        sh_layout_row.pack(fill="x", pady=(0, 4))
        tk.Label(sh_layout_row, text="Layout:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._sheet_layout_buttons = []
        for lval, llabel in (("vertical", "Vertical (frames stacked top-to-bottom)"),
                             ("horizontal", "Horizontal (frames stacked left-to-right)")):
            lb = tk.Radiobutton(
                sh_layout_row, text=llabel,
                variable=self._sheet_layout, value=lval,
                font=("Courier New", 9, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                command=self._refresh_sheet_layout_buttons
            )
            lb.pack(side="left", padx=2)
            lb._lval = lval
            self._sheet_layout_buttons.append(lb)

        # Frame size / count
        sh_dims_row = tk.Frame(sh_sec, bg=BG)
        sh_dims_row.pack(fill="x", pady=(6, 0))
        tk.Label(sh_dims_row, text="Frame W:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        tk.Entry(sh_dims_row, textvariable=self._sheet_frame_w, width=6,
                 font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
                 insertbackground=TEXT, relief="flat").pack(side="left", padx=(4, 2))
        pill_btn(sh_dims_row, "Auto", self._auto_frame_w, "#333",
                 font=("Courier New", 8), padx=6, pady=3).pack(side="left", padx=(0, 10))
        tk.Label(sh_dims_row, text="Frame H:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        tk.Entry(sh_dims_row, textvariable=self._sheet_frame_h, width=6,
                 font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
                 insertbackground=TEXT, relief="flat").pack(side="left", padx=(4, 2))
        pill_btn(sh_dims_row, "Auto", self._auto_frame_h, "#333",
                 font=("Courier New", 8), padx=6, pady=3).pack(side="left", padx=(0, 10))
        tk.Label(sh_dims_row, text="OR  Frame count:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        tk.Entry(sh_dims_row, textvariable=self._sheet_frame_cnt, width=6,
                 font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
                 insertbackground=TEXT, relief="flat").pack(side="left", padx=(4, 0))
        tk.Label(sh_dims_row, text="  (0 = use frame size instead)",
                 font=("Courier New", 8), fg=MUTED, bg=BG).pack(side="left", padx=(6, 0))

        # Auto hint label
        self._auto_hint_lbl = tk.Label(sh_sec, text="",
                                       font=("Courier New", 8, "italic"),
                                       fg=MUTED, bg=BG, anchor="w")
        self._auto_hint_lbl.pack(fill="x", pady=(2, 0))

        # Duration + loop
        sh_timing_row = tk.Frame(sh_sec, bg=BG)
        sh_timing_row.pack(fill="x", pady=(6, 0))
        tk.Label(sh_timing_row, text="Frame duration:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        tk.Entry(sh_timing_row, textvariable=self._sheet_duration, width=6,
                 font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
                 insertbackground=TEXT, relief="flat").pack(side="left", padx=(4, 4))
        tk.Label(sh_timing_row, text="ms/frame", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 16))
        tk.Checkbutton(sh_timing_row, text="Loop forever",
                       variable=self._sheet_loop,
                       font=("Courier New", 9), fg=TEXT, bg=BG,
                       selectcolor=ENTRY_BG, activebackground=BG,
                       activeforeground=ACCENT2, cursor="hand2").pack(side="left")

        divider(self._sheet_panel)

        self._refresh_imode_buttons()
        self._refresh_sheet_layout_buttons()

        # Wrapper frame for all gif2sheet-only sections (hidden in sheet2gif mode)
        self._gif2sheet_opts = tk.Frame(p, bg=BG)
        self._gif2sheet_opts.pack(fill="x")
        p = self._gif2sheet_opts  # redirect section packing into wrapper

        # EXPORT FORMAT
        opt_sec = section(p, "EXPORT FORMAT")

        # -- Output mode row --
        mode_row = tk.Frame(opt_sec, bg=BG)
        mode_row.pack(fill="x", pady=(0, 8))
        tk.Label(mode_row, text="Output:", font=("Courier New", 10),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._mode_buttons = []
        for mode, label in (("spritesheet", "Sprite Sheet"), ("gif", "Animated GIF")):
            mb = tk.Radiobutton(
                mode_row, text=label,
                variable=self._export_mode, value=mode,
                font=("Courier New", 10, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=12, pady=5, cursor="hand2",
                command=self._refresh_mode_and_format
            )
            mb.pack(side="left", padx=3)
            mb._mode = mode
            self._mode_buttons.append(mb)

        # -- Format row (hidden when GIF mode) --
        self._fmt_row_frame = tk.Frame(opt_sec, bg=BG)
        self._fmt_row_frame.pack(fill="x", pady=(0, 6))
        tk.Label(self._fmt_row_frame, text="Format:", font=("Courier New", 10),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        for fmt in ("PNG", "JPEG", "BMP", "TIFF", "WEBP"):
            rb = tk.Radiobutton(
                self._fmt_row_frame, text=fmt,
                variable=self._out_format, value=fmt,
                font=("Courier New", 10, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=12, pady=5, cursor="hand2",
                command=self._refresh_format_buttons
            )
            rb.pack(side="left", padx=3)
            rb._fmt = fmt
            self._fmt_buttons.append(rb)
        self._default_lbl = tk.Label(self._fmt_row_frame, text="  PNG is the default",
                                     font=("Courier New", 8, "italic"),
                                     fg=DEFAULT_HL, bg=BG)
        self._default_lbl.pack(side="left", padx=(10, 0))

        # -- Layout row (hidden when GIF mode) --
        self._layout_row_frame = tk.Frame(opt_sec, bg=BG)
        self._layout_row_frame.pack(fill="x", pady=(0, 4))
        tk.Label(self._layout_row_frame, text="Layout:", font=("Courier New", 10),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        for lval, llabel in (("vertical", "Vertical (top to bottom)"),
                              ("horizontal", "Horizontal (left to right)")):
            lb = tk.Radiobutton(
                self._layout_row_frame, text=llabel,
                variable=self._layout, value=lval,
                font=("Courier New", 10, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=12, pady=5, cursor="hand2",
                command=self._refresh_layout_buttons
            )
            lb.pack(side="left", padx=3)
            lb._lval = lval
            self._layout_buttons.append(lb)

        # -- GIF note row (shown only in GIF mode) --
        self._gif_note_frame = tk.Frame(opt_sec, bg=BG)
        tk.Label(
            self._gif_note_frame,
            text="Output will be saved as an animated .gif file with original frame timing.",
            font=("Courier New", 9, "italic"), fg=MUTED, bg=BG
        ).pack(side="left")

        # -- Sheet target dimension row (shown only in spritesheet mode) --
        self._sheet_dim_frame = tk.Frame(opt_sec, bg=BG)
        tk.Checkbutton(
            self._sheet_dim_frame,
            text="Lock sheet dimension:",
            variable=self._sheet_target_enabled,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_sheet_target_toggle
        ).pack(side="left")
        self._sheet_target_entry = tk.Entry(
            self._sheet_dim_frame, textvariable=self._sheet_target_dim,
            width=7, font=("Courier New", 10), bg=ENTRY_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat",
            disabledbackground=PANEL, state="disabled"
        )
        self._sheet_target_entry.pack(side="left", padx=(6, 4))
        tk.Label(self._sheet_dim_frame, text="px",
                 font=("Courier New", 9), fg=MUTED, bg=BG).pack(side="left", padx=(0, 10))
        tk.Label(self._sheet_dim_frame,
                 text="Vertical: locks total height  |  Horizontal: locks total width",
                 font=("Courier New", 8, "italic"), fg=MUTED, bg=BG).pack(side="left")

        self._refresh_mode_and_format()
        self._refresh_layout_buttons()

        divider(p)

        # BACKGROUND
        bg_sec = section(p, "BACKGROUND  (optional)")
        bg_en  = tk.Frame(bg_sec, bg=BG)
        bg_en.pack(fill="x", pady=(0, 6))
        tk.Checkbutton(
            bg_en, text="Apply background behind each frame",
            variable=self._bg_enabled,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_bg_toggle
        ).pack(side="left")

        # Static image row
        bg_img_row = tk.Frame(bg_sec, bg=BG)
        bg_img_row.pack(fill="x", pady=(0, 4))
        tk.Label(bg_img_row, text="Image:", font=("Courier New", 9),
                 fg=MUTED, bg=BG, width=8, anchor="w").pack(side="left")
        self._bg_path_lbl = tk.Label(bg_img_row, text="No image selected",
                                     font=("Courier New", 9), fg=MUTED, bg=BG, anchor="w")
        self._bg_path_lbl.pack(side="left", fill="x", expand=True)
        self._bg_clear_btn = pill_btn(bg_img_row, "x Clear", self._clear_bg_image,
                                      "#333", font=("Courier New", 9))
        self._bg_clear_btn.pack(side="right")
        self._bg_browse_btn = pill_btn(bg_img_row, "Browse Image", self._pick_bg_image,
                                       "#333", font=("Courier New", 9))
        self._bg_browse_btn.pack(side="right", padx=(0, 6))

        # GIF row
        bg_gif_row = tk.Frame(bg_sec, bg=BG)
        bg_gif_row.pack(fill="x")
        tk.Label(bg_gif_row, text="GIF:", font=("Courier New", 9),
                 fg=MUTED, bg=BG, width=8, anchor="w").pack(side="left")
        self._bg_gif_lbl = tk.Label(bg_gif_row, text="No GIF selected",
                                    font=("Courier New", 9), fg=MUTED, bg=BG, anchor="w")
        self._bg_gif_lbl.pack(side="left", fill="x", expand=True)
        self._bg_gif_clear_btn = pill_btn(bg_gif_row, "x Clear", self._clear_bg_gif,
                                          "#333", font=("Courier New", 9))
        self._bg_gif_clear_btn.pack(side="right")
        self._bg_gif_browse_btn = pill_btn(bg_gif_row, "Browse GIF", self._pick_bg_gif,
                                           "#333", font=("Courier New", 9))
        self._bg_gif_browse_btn.pack(side="right", padx=(0, 6))

        for btn in (self._bg_browse_btn, self._bg_clear_btn,
                    self._bg_gif_browse_btn, self._bg_gif_clear_btn):
            btn.config(state="disabled")

        divider(p)

        # FIT METHOD
        fit_sec = section(p, "FIT METHOD  (how background/foreground is stretched to match frame size)")
        fit_row = tk.Frame(fit_sec, bg=BG)
        fit_row.pack(fill="x", pady=(0, 4))
        tk.Label(fit_row, text="Method:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._fit_method_buttons = []
        fit_methods = [
            ("NONE",     "None"),
            ("NEAREST",  "Nearest"),
            ("BILINEAR", "Bilinear"),
            ("BICUBIC",  "Bicubic"),
            ("LANCZOS",  "Lanczos"),
        ]
        for fval, flabel in fit_methods:
            fb = tk.Radiobutton(
                fit_row, text=flabel,
                variable=self._fit_method, value=fval,
                font=("Courier New", 9, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                command=self._refresh_fit_buttons
            )
            fb.pack(side="left", padx=2)
            fb._fval = fval
            self._fit_method_buttons.append(fb)

        self._fit_desc_lbl = tk.Label(
            fit_sec, text="", font=("Courier New", 8, "italic"),
            fg=MUTED, bg=BG, anchor="w"
        )
        self._fit_desc_lbl.pack(fill="x")

        # Master size row
        master_row = tk.Frame(fit_sec, bg=BG)
        master_row.pack(fill="x", pady=(8, 0))
        tk.Label(master_row, text="Master size:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._master_size_buttons = []
        for mval, mlabel, mdesc in (
            ("gif",        "GIF  (default)", "Everything else stretches to match the GIF frame size."),
            ("background", "Background",     "GIF and foreground stretch to match the background size."),
            ("foreground", "Foreground",     "GIF and background stretch to match the foreground size."),
        ):
            mb = tk.Radiobutton(
                master_row, text=mlabel,
                variable=self._master_size, value=mval,
                font=("Courier New", 9, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                command=self._refresh_master_size_buttons
            )
            mb.pack(side="left", padx=2)
            mb._mval  = mval
            mb._mdesc = mdesc
            self._master_size_buttons.append(mb)

        self._master_size_desc_lbl = tk.Label(
            fit_sec, text="", font=("Courier New", 8, "italic"),
            fg=MUTED, bg=BG, anchor="w"
        )
        self._master_size_desc_lbl.pack(fill="x")
        self._refresh_fit_buttons()
        self._refresh_master_size_buttons()

        divider(p)

        # FOREGROUND
        fg_sec = section(p, "FOREGROUND IMAGE  (optional - makes the GIF the animated background)")
        fg_en  = tk.Frame(fg_sec, bg=BG)
        fg_en.pack(fill="x", pady=(0, 6))
        tk.Checkbutton(
            fg_en,
            text="Use a static image as foreground  (GIF becomes animated background)",
            variable=self._fg_enabled,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_fg_toggle
        ).pack(side="left")
        fg_row = tk.Frame(fg_sec, bg=BG)
        fg_row.pack(fill="x")
        self._fg_path_lbl = tk.Label(fg_row, text="No foreground image selected",
                                     font=("Courier New", 9), fg=MUTED, bg=BG, anchor="w")
        self._fg_path_lbl.pack(side="left", fill="x", expand=True)
        self._fg_clear_btn = pill_btn(fg_row, "x Clear", self._clear_fg_image,
                                      "#333", font=("Courier New", 9))
        self._fg_clear_btn.pack(side="right")
        self._fg_browse_btn = pill_btn(fg_row, "Browse", self._pick_fg_image,
                                       "#333", font=("Courier New", 9))
        self._fg_browse_btn.pack(side="right", padx=(0, 6))
        self._fg_browse_btn.config(state="disabled")
        self._fg_clear_btn.config(state="disabled")

        divider(p)

        # FRAME SELECTION
        fr_sec = section(p, "FRAME SELECTION  (optional - output one frame instead of all)")
        fr_en  = tk.Frame(fr_sec, bg=BG)
        fr_en.pack(fill="x", pady=(0, 6))
        tk.Checkbutton(
            fr_en, text="Use a specific frame instead of all frames",
            variable=self._use_frame,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_use_frame_toggle
        ).pack(side="left")
        fr_ctrl = tk.Frame(fr_sec, bg=BG)
        fr_ctrl.pack(fill="x")
        tk.Label(fr_ctrl, text="Frame index:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 8))
        self._frame_spin_var = tk.StringVar(value="0")
        self._frame_spin = tk.Spinbox(
            fr_ctrl, from_=0, to=9999,
            textvariable=self._frame_spin_var,
            width=6, font=("Courier New", 10),
            bg=ENTRY_BG, fg=TEXT, insertbackground=TEXT,
            buttonbackground=PANEL, relief="flat",
            disabledbackground=PANEL, disabledforeground=MUTED,
            state="disabled"
        )
        self._frame_spin.pack(side="left", padx=(0, 10))
        tk.Label(fr_ctrl, text="(0 = first frame, default)",
                 font=("Courier New", 8), fg=MUTED, bg=BG).pack(side="left")
        self._preview_btn = pill_btn(fr_ctrl, "Preview", self._open_preview,
                                     "#333", font=("Courier New", 9))
        self._preview_btn.pack(side="right")

        divider(p)

        # SCALE
        up_sec = section(p, "SCALE  (optional - resize output before saving)")
        up_en  = tk.Frame(up_sec, bg=BG)
        up_en.pack(fill="x", pady=(0, 8))
        tk.Checkbutton(
            up_en, text="Scale output",
            variable=self._upscale_enabled,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_upscale_toggle
        ).pack(side="left")

        # Scale mode toggle (Factor / Pixels)
        up_mode_row = tk.Frame(up_sec, bg=BG)
        up_mode_row.pack(fill="x", pady=(0, 6))
        tk.Label(up_mode_row, text="Mode:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._scale_mode_buttons = []
        for sval, slabel in (("factor", "Factor  (x multiplier)"), ("pixels", "Pixels  (exact size)")):
            sm = tk.Radiobutton(
                up_mode_row, text=slabel,
                variable=self._scale_mode, value=sval,
                font=("Courier New", 9, "bold"),
                fg=MUTED, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                state="disabled",
                command=self._on_scale_mode_change
            )
            sm.pack(side="left", padx=2)
            sm._sval = sval
            self._scale_mode_buttons.append(sm)

        # Factor row
        self._scale_factor_row = tk.Frame(up_sec, bg=BG)
        self._scale_factor_row.pack(fill="x", pady=(0, 4))
        tk.Label(self._scale_factor_row, text="Direction:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._scale_dir_buttons = []
        for dval, dlabel in (("up", "Upscale"), ("down", "Downscale")):
            db = tk.Radiobutton(
                self._scale_factor_row, text=dlabel,
                variable=self._scale_direction, value=dval,
                font=("Courier New", 9, "bold"),
                fg=MUTED, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                state="disabled",
                command=self._refresh_scale_dir_buttons
            )
            db.pack(side="left", padx=2)
            db._dval = dval
            self._scale_dir_buttons.append(db)
        tk.Label(self._scale_factor_row, text="   Factor:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._upscale_spin = tk.Spinbox(
            self._scale_factor_row, from_=2, to=32,
            textvariable=self._upscale_factor,
            width=4, font=("Courier New", 10),
            bg=ENTRY_BG, fg=TEXT, insertbackground=TEXT,
            buttonbackground=PANEL, relief="flat",
            disabledbackground=PANEL, disabledforeground=MUTED,
            state="disabled"
        )
        self._upscale_spin.pack(side="left", padx=(0, 4))
        tk.Label(self._scale_factor_row, text="x", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")

        # Pixels row (hidden by default)
        self._scale_pixels_row = tk.Frame(up_sec, bg=BG)
        tk.Label(self._scale_pixels_row, text="Width:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        self._scale_px_w_entry = tk.Entry(
            self._scale_pixels_row, textvariable=self._scale_px_w,
            width=6, font=("Courier New", 10),
            bg=ENTRY_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", disabledbackground=PANEL,
            state="disabled"
        )
        self._scale_px_w_entry.pack(side="left", padx=(4, 12))
        tk.Label(self._scale_pixels_row, text="Height:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left")
        self._scale_px_h_entry = tk.Entry(
            self._scale_pixels_row, textvariable=self._scale_px_h,
            width=6, font=("Courier New", 10),
            bg=ENTRY_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", disabledbackground=PANEL,
            state="disabled"
        )
        self._scale_px_h_entry.pack(side="left", padx=(4, 12))
        tk.Label(self._scale_pixels_row, text="(0 = keep original dimension)",
                 font=("Courier New", 8), fg=MUTED, bg=BG).pack(side="left")

        # Method buttons
        up_method_row = tk.Frame(up_sec, bg=BG)
        up_method_row.pack(fill="x", pady=(4, 4))
        tk.Label(up_method_row, text="Method:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._upscale_method_buttons = []
        methods = [
            ("NONE",     "None"),
            ("NEAREST",  "Nearest  (pixel art)"),
            ("BILINEAR", "Bilinear"),
            ("BICUBIC",  "Bicubic"),
            ("LANCZOS",  "Lanczos  (sharpest)"),
        ]
        for mval, mlabel in methods:
            mb = tk.Radiobutton(
                up_method_row, text=mlabel,
                variable=self._upscale_method, value=mval,
                font=("Courier New", 9, "bold"),
                fg=MUTED, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                state="disabled",
                command=self._refresh_upscale_buttons
            )
            mb.pack(side="left", padx=2)
            mb._mval = mval
            self._upscale_method_buttons.append(mb)

        # Method description label
        self._upscale_desc_lbl = tk.Label(
            up_sec, text="", font=("Courier New", 8, "italic"),
            fg=MUTED, bg=BG, anchor="w"
        )
        self._upscale_desc_lbl.pack(fill="x")
        self._refresh_upscale_buttons()

        # End of gif2sheet-only options — restore p to main scroll frame
        p = self._sf

        divider(p)

        # SAVE LOCATION
        save_sec = section(p, "SAVE LOCATION")
        save_row = tk.Frame(save_sec, bg=BG)
        save_row.pack(fill="x", pady=(0, 6))
        self._save_loc_buttons = []
        for sval, slabel in (("script",    "Same folder as this script"),
                             ("downloads", "Downloads folder"),
                             ("custom",    "Custom folder...")):
            sb = tk.Radiobutton(
                save_row, text=slabel,
                variable=self._save_loc, value=sval,
                font=("Courier New", 9, "bold"),
                fg=TEXT, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=5, cursor="hand2",
                command=self._on_save_loc_change
            )
            sb.pack(side="left", padx=3)
            sb._sval = sval
            self._save_loc_buttons.append(sb)

        self._custom_dir_lbl = tk.Label(
            save_sec, text="", font=("Courier New", 8),
            fg=MUTED, bg=BG, anchor="w"
        )
        self._custom_dir_lbl.pack(fill="x")
        self._refresh_save_loc_buttons()

        divider(p)

        # THUMBNAIL EXPORT
        thumb_sec = section(p, "THUMBNAIL  (optional - export a chosen frame as a separate image)")
        thumb_en  = tk.Frame(thumb_sec, bg=BG)
        thumb_en.pack(fill="x", pady=(0, 6))
        tk.Checkbutton(
            thumb_en, text="Export a frame as thumbnail",
            variable=self._thumb_enabled,
            font=("Courier New", 9), fg=TEXT, bg=BG,
            selectcolor=ENTRY_BG, activebackground=BG, activeforeground=ACCENT2,
            cursor="hand2", command=self._on_thumb_toggle
        ).pack(side="left")

        # Frame picker row
        thumb_pick_row = tk.Frame(thumb_sec, bg=BG)
        thumb_pick_row.pack(fill="x", pady=(0, 6))
        tk.Label(thumb_pick_row, text="Frame:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._thumb_frame_lbl = tk.Label(thumb_pick_row,
            text="frame 0  (default - pick to change)",
            font=("Courier New", 9), fg=MUTED, bg=BG)
        self._thumb_frame_lbl.pack(side="left", fill="x", expand=True)
        self._thumb_pick_btn = pill_btn(thumb_pick_row, "Pick frame...",
                                        self._open_thumb_picker, "#333",
                                        font=("Courier New", 9))
        self._thumb_pick_btn.pack(side="right")
        self._thumb_pick_btn.config(state="disabled")

        thumb_ctrl = tk.Frame(thumb_sec, bg=BG)
        thumb_ctrl.pack(fill="x", pady=(0, 4))

        # Format
        tk.Label(thumb_ctrl, text="Format:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._thumb_fmt_buttons = []
        for fmt in ("PNG", "JPEG", "WEBP"):
            rb = tk.Radiobutton(
                thumb_ctrl, text=fmt,
                variable=self._thumb_fmt, value=fmt,
                font=("Courier New", 9, "bold"),
                fg=MUTED, bg=BG, selectcolor=BG,
                activebackground=BG, activeforeground=ACCENT2,
                indicatoron=0, relief="flat", bd=0,
                padx=10, pady=4, cursor="hand2",
                state="disabled",
                command=self._refresh_thumb_fmt_buttons
            )
            rb.pack(side="left", padx=2)
            rb._fmt = fmt
            self._thumb_fmt_buttons.append(rb)

        # Max size
        tk.Label(thumb_ctrl, text="   Max size:", font=("Courier New", 9),
                 fg=MUTED, bg=BG).pack(side="left", padx=(0, 6))
        self._thumb_size_entry = tk.Entry(
            thumb_ctrl, textvariable=self._thumb_size,
            width=6, font=("Courier New", 10),
            bg=ENTRY_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", disabledbackground=PANEL,
            state="disabled"
        )
        self._thumb_size_entry.pack(side="left", padx=(0, 4))
        tk.Label(thumb_ctrl, text="px  (0 = original size, keeps aspect ratio)",
                 font=("Courier New", 8), fg=MUTED, bg=BG).pack(side="left")

        self._refresh_thumb_fmt_buttons()

        divider(p)

        # CONVERT
        go_frame = tk.Frame(p, bg=BG, pady=10)
        go_frame.pack(fill="x", padx=24)
        self._go_btn = pill_btn(go_frame, "Convert All", self._start_conversion,
                                ACCENT, font=("Courier New", 11, "bold"), padx=20, pady=9)
        self._go_btn.pack(side="left", padx=(0, 6))
        self._go_sheet_btn = pill_btn(go_frame, "Sheet only",
                                      lambda: self._start_conversion("sheet"),
                                      "#2a5a3a", font=("Courier New", 9, "bold"), padx=12, pady=9)
        self._go_sheet_btn.pack(side="left", padx=(0, 4))
        self._go_gif_btn   = pill_btn(go_frame, "GIF only",
                                      lambda: self._start_conversion("gif"),
                                      "#2a3a5a", font=("Courier New", 9, "bold"), padx=12, pady=9)
        self._go_gif_btn.pack(side="left", padx=(0, 4))
        self._go_thumb_btn = pill_btn(go_frame, "Thumbnail only",
                                      lambda: self._start_conversion("thumb"),
                                      "#4a2a5a", font=("Courier New", 9, "bold"), padx=12, pady=9)
        self._go_thumb_btn.pack(side="left", padx=(0, 4))
        self._status_lbl = tk.Label(go_frame, text="", font=("Courier New", 9),
                                    fg=MUTED, bg=BG)
        self._status_lbl.pack(side="left", padx=10)

        divider(p)

        # LOG
        log_sec = section(p, "LOG")
        log_f   = tk.Frame(log_sec, bg=PANEL, bd=0,
                           highlightthickness=1, highlightbackground=BORDER)
        log_f.pack(fill="both", expand=False)
        log_f.config(height=150)
        log_f.pack_propagate(False)
        log_sb = tk.Scrollbar(log_f, bg=PANEL, troughcolor=BORDER, relief="flat", bd=0)
        self._log = tk.Text(
            log_f, bg=ENTRY_BG, fg=TEXT, font=("Courier New", 9),
            bd=0, highlightthickness=0, state="disabled",
            wrap="word", yscrollcommand=log_sb.set, insertbackground=TEXT
        )
        self._log.tag_config("info",    foreground=TEXT)
        self._log.tag_config("data",    foreground=MUTED)
        self._log.tag_config("success", foreground=SUCCESS)
        self._log.tag_config("warning", foreground=WARNING)
        self._log.tag_config("error",   foreground=ERROR)
        self._log.tag_config("header",  foreground=ACCENT2)
        self._log.tag_config("ts",      foreground="#44444e")
        log_sb.config(command=self._log.yview)
        log_sb.pack(side="right", fill="y")
        self._log.pack(fill="both", expand=True, padx=1, pady=1)
        clr = tk.Frame(log_sec, bg=BG, pady=4)
        clr.pack(fill="x")
        pill_btn(clr, "o Clear Log", self._clear_log, "#333",
                 font=("Courier New", 8)).pack(side="right")

        self._log_entry("Ready. Add GIF files and click CONVERT.", "header")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _center(self):
        self.update_idletasks()
        w, h = 760, 860
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        # Don't make window taller than the screen
        h = min(h, sh - 60)
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(str(w) + "x" + str(h) + "+" + str(x) + "+" + str(y))

    def _refresh_format_buttons(self):
        sel = self._out_format.get()
        for rb in self._fmt_buttons:
            if rb._fmt == sel:
                if rb._fmt == "PNG":
                    rb.config(fg="#ffffff", bg=DEFAULT_HL, activebackground=DEFAULT_HL)
                else:
                    rb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                rb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
        if sel == "PNG":
            self._default_lbl.config(text="  PNG is the default", fg=DEFAULT_HL)
        else:
            self._default_lbl.config(text="  default is PNG", fg=MUTED)

    def _refresh_mode_and_format(self):
        sel = self._export_mode.get()
        is_gif = (sel == "gif")
        for mb in self._mode_buttons:
            if mb._mode == sel:
                mb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                mb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
        if is_gif:
            self._fmt_row_frame.pack_forget()
            self._layout_row_frame.pack_forget()
            self._sheet_dim_frame.pack_forget()
            self._gif_note_frame.pack(fill="x", pady=(0, 4))
        else:
            self._gif_note_frame.pack_forget()
            self._fmt_row_frame.pack(fill="x", pady=(0, 6))
            self._layout_row_frame.pack(fill="x", pady=(0, 4))
            self._sheet_dim_frame.pack(fill="x", pady=(4, 0))
            self._refresh_format_buttons()
            self._refresh_layout_buttons()

    def _refresh_layout_buttons(self):
        sel = self._layout.get()
        for lb in self._layout_buttons:
            if lb._lval == sel:
                lb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                lb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _on_sheet_target_toggle(self):
        state = "normal" if self._sheet_target_enabled.get() else "disabled"
        self._sheet_target_entry.config(state=state)
        if self._sheet_target_enabled.get():
            layout = self._layout.get()
            dim = "height" if layout == "vertical" else "width"
            self._log_entry("Sheet lock enabled. Enter target " + dim + " in px.", "info")
        else:
            self._log_entry("Sheet lock disabled.", "data")

    def _refresh_save_loc_buttons(self):
        sel = self._save_loc.get()
        for sb in self._save_loc_buttons:
            if sb._sval == sel:
                sb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                sb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _on_save_loc_change(self):
        sel = self._save_loc.get()
        self._refresh_save_loc_buttons()
        if sel == "custom":
            folder = filedialog.askdirectory(
                title="Choose save folder", initialdir=SCRIPT_DIR
            )
            if folder:
                self._custom_save_dir = folder
                self._custom_dir_lbl.config(
                    text="Saving to: " + folder, fg=TEXT)
                self._log_entry("Custom save folder: " + folder, "info")
            else:
                # Revert to script if user cancels
                self._save_loc.set("script")
                self._custom_save_dir = None
                self._custom_dir_lbl.config(text="", fg=MUTED)
                self._refresh_save_loc_buttons()
        elif sel == "script":
            self._custom_dir_lbl.config(
                text="Saving to: " + SCRIPT_DIR, fg=MUTED)
            self._custom_save_dir = None
        elif sel == "downloads":
            dl = self._get_downloads_dir()
            self._custom_dir_lbl.config(
                text="Saving to: " + dl, fg=MUTED)
            self._custom_save_dir = None

    def _get_downloads_dir(self):
        home = Path.home()
        dl   = home / "Downloads"
        if dl.exists():
            return str(dl)
        return str(home)

    def _resolve_save_dir(self):
        sel = self._save_loc.get()
        if sel == "downloads":
            return self._get_downloads_dir()
        if sel == "custom" and self._custom_save_dir:
            return self._custom_save_dir
        return SCRIPT_DIR  # default: same folder as the script

    # ------------------------------------------------------------------
    # Upscale
    # ------------------------------------------------------------------
    _METHOD_DESCS = {
        "NONE":     "None - no resampling filter applied. Fastest, same as Nearest on most images.",
        "NEAREST":  "Nearest neighbour - keeps hard pixel edges. Best for pixel art.",
        "BILINEAR": "Bilinear - smooth blend between pixels. Good general purpose.",
        "BICUBIC":  "Bicubic - smoother curves, slightly sharper than bilinear.",
        "LANCZOS":  "Lanczos - highest quality, sharpest result. Slower on large images.",
    }

    def _on_upscale_toggle(self):
        enabled = self._upscale_enabled.get()
        state   = "normal" if enabled else "disabled"
        self._upscale_spin.config(state=state)
        for mb in self._upscale_method_buttons:
            mb.config(state=state)
        for db in self._scale_dir_buttons:
            db.config(state=state)
        for sm in self._scale_mode_buttons:
            sm.config(state=state)
        self._scale_px_w_entry.config(state=state)
        self._scale_px_h_entry.config(state=state)
        if enabled:
            self._refresh_upscale_buttons()
            self._refresh_scale_dir_buttons()
            self._refresh_scale_mode_buttons()
            self._on_scale_mode_change()
            self._log_entry("Scale enabled. Set mode, direction, factor/size and method.", "info")
        else:
            self._upscale_desc_lbl.config(text="")
            for w in self._upscale_method_buttons + self._scale_dir_buttons + self._scale_mode_buttons:
                w.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
            self._log_entry("Scale disabled.", "data")

    def _refresh_scale_mode_buttons(self):
        sel = self._scale_mode.get()
        for sm in self._scale_mode_buttons:
            if sm._sval == sel:
                sm.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                sm.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _on_scale_mode_change(self):
        self._refresh_scale_mode_buttons()
        if self._scale_mode.get() == "pixels":
            self._scale_factor_row.pack_forget()
            self._scale_pixels_row.pack(fill="x", pady=(0, 4))
        else:
            self._scale_pixels_row.pack_forget()
            self._scale_factor_row.pack(fill="x", pady=(0, 4))

    # ------------------------------------------------------------------
    # Thumbnail
    # ------------------------------------------------------------------
    def _on_thumb_toggle(self):
        enabled = self._thumb_enabled.get()
        state   = "normal" if enabled else "disabled"
        for rb in self._thumb_fmt_buttons:
            rb.config(state=state)
        self._thumb_size_entry.config(state=state)
        self._thumb_pick_btn.config(state=state)
        if enabled:
            self._refresh_thumb_fmt_buttons()
            self._log_entry("Thumbnail export enabled. Use 'Pick frame' to choose which frame.", "info")
        else:
            for rb in self._thumb_fmt_buttons:
                rb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
            self._log_entry("Thumbnail export disabled.", "data")

    def _open_thumb_picker(self):
        gif_path = self._gif_paths[0] if self._gif_paths else None
        if not gif_path:
            self._log_entry("Add at least one GIF to pick a thumbnail frame.", "warning")
            return
        bg_path  = self._bg_path  if self._bg_enabled.get() else None
        bg_isgif = self._bg_is_gif if self._bg_enabled.get() else False
        fg_path  = self._fg_path  if self._fg_enabled.get() else None

        _RESAMPLE = {
            "NONE": Image.NEAREST, "NEAREST": Image.NEAREST,
            "BILINEAR": Image.BILINEAR, "BICUBIC": Image.BICUBIC,
            "LANCZOS": Image.LANCZOS,
        }
        fit_res = _RESAMPLE.get(self._fit_method.get(), Image.NEAREST)

        def on_pick(idx):
            self._thumb_frame_idx = idx
            self._thumb_frame_lbl.config(
                text="frame " + str(idx) + "  (selected)", fg=TEXT)
            self._log_entry("Thumbnail frame set to: " + str(idx), "info")

        ThumbnailPickerWindow(
            self, gif_path, bg_path, bg_isgif, fg_path,
            fit_res, self._master_size.get(),
            self._thumb_frame_idx, on_pick
        )

    def _refresh_thumb_fmt_buttons(self):
        sel = self._thumb_fmt.get()
        for rb in self._thumb_fmt_buttons:
            if rb._fmt == sel:
                rb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                rb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _refresh_scale_dir_buttons(self):
        sel = self._scale_direction.get()
        for db in self._scale_dir_buttons:
            if db._dval == sel:
                db.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                db.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _refresh_upscale_buttons(self):
        sel = self._upscale_method.get()
        for mb in self._upscale_method_buttons:
            if mb._mval == sel:
                mb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                mb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
        self._upscale_desc_lbl.config(
            text=self._METHOD_DESCS.get(sel, "")
        )

    _FIT_DESCS = {
        "NONE":     "None - no resampling filter. Fastest, effectively same as Nearest.",
        "NEAREST":  "Nearest - hard pixel edges, no blending. Fast. Good for pixel art backgrounds.",
        "BILINEAR": "Bilinear - smooth blend. Good general purpose fit.",
        "BICUBIC":  "Bicubic - smoother than bilinear, slightly sharper result.",
        "LANCZOS":  "Lanczos - highest quality stretch. Best for photos or detailed images.",
    }

    def _refresh_fit_buttons(self):
        sel = self._fit_method.get()
        for fb in self._fit_method_buttons:
            if fb._fval == sel:
                fb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                fb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")
        self._fit_desc_lbl.config(text=self._FIT_DESCS.get(sel, ""))

    def _refresh_master_size_buttons(self):
        sel = self._master_size.get()
        for mb in self._master_size_buttons:
            if mb._mval == sel:
                mb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
                self._master_size_desc_lbl.config(text=mb._mdesc)
            else:
                mb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    # ------------------------------------------------------------------
    # File list
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Input mode (gif2sheet <-> sheet2gif)
    # ------------------------------------------------------------------
    def _refresh_imode_buttons(self):
        sel = self._input_mode.get()
        for ib in self._imode_buttons:
            if ib._ival == sel:
                ib.config(fg=BG, bg=ACCENT2, activebackground=ACCENT2)
            else:
                ib.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _on_input_mode_change(self):
        self._refresh_imode_buttons()
        sel = self._input_mode.get()
        if sel == "gif2sheet":
            self._sheet_panel.pack_forget()
            self._gif_panel.pack(fill="x")
            self._gif2sheet_opts.pack(fill="x")
            self._header_lbl.config(text="GIF  ->  SPRITE SHEET")
            self._header_sub.config(text="Minecraft-style vertical stack")
            self._log_entry("Mode: GIF -> Sprite Sheet", "header")
        else:
            self._gif_panel.pack_forget()
            self._gif2sheet_opts.pack_forget()
            self._sheet_panel.pack(fill="x")
            self._header_lbl.config(text="SPRITE SHEET  ->  GIF")
            self._header_sub.config(text="Slice a spritesheet into an animated GIF")
            self._log_entry("Mode: Sprite Sheet -> GIF", "header")
        self.update_idletasks()
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))

    def _pick_sheet(self):
        path = filedialog.askopenfilename(
            title="Select spritesheet image", initialdir=SCRIPT_DIR,
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp"),
                       ("All files", "*.*")]
        )
        if path:
            self._sheet_path = path
            self._sheet_path_lbl.config(
                text=Path(path).name + "   -   " + str(Path(path).parent), fg=TEXT)
            self._log_entry("Spritesheet: " + Path(path).name, "info")

    def _clear_sheet(self):
        self._sheet_path = None
        self._sheet_path_lbl.config(text="No spritesheet selected", fg=MUTED)
        self._log_entry("Spritesheet cleared.", "data")

    def _refresh_sheet_layout_buttons(self):
        sel = self._sheet_layout.get()
        for lb in self._sheet_layout_buttons:
            if lb._lval == sel:
                lb.config(fg=BG, bg=ACCENT, activebackground=ACCENT)
            else:
                lb.config(fg=MUTED, bg="#1e1e28", activebackground="#1e1e28")

    def _get_sheet_dims(self):
        """Return (width, height) of the loaded sheet, or (0,0) if not loaded."""
        if not self._sheet_path:
            self._log_entry("No spritesheet loaded — browse a file first.", "warning")
            return 0, 0
        try:
            img = Image.open(self._sheet_path)
            return img.size
        except Exception as e:
            self._log_entry("Could not read sheet: " + str(e), "error")
            return 0, 0

    def _auto_frame_w(self):
        """Auto-fill Frame W = sheet_width / frame_count  (horizontal layout only).
        For vertical layout, frame W = sheet width (frames span the full width)."""
        sw, sh = self._get_sheet_dims()
        if not sw:
            return
        layout = self._sheet_layout.get()
        if layout == "vertical":
            # In vertical mode each frame IS the full width of the sheet
            self._sheet_frame_w.set(str(sw))
            self._auto_hint_lbl.config(
                text="Auto W: sheet is vertical so frame width = sheet width (" + str(sw) + " px)", fg=ACCENT2)
            self._log_entry("Auto frame W = " + str(sw) + " px (full sheet width, vertical layout)", "info")
        else:
            # Horizontal: need frame count to divide width
            try:
                cnt = int(self._sheet_frame_cnt.get() or 0)
            except ValueError:
                cnt = 0
            if cnt <= 0:
                self._auto_hint_lbl.config(
                    text="Auto W: set Frame count first, then press Auto W.", fg=WARNING)
                self._log_entry("Set frame count first to auto-calculate frame width.", "warning")
                return
            fw = sw // cnt
            self._sheet_frame_w.set(str(fw))
            self._auto_hint_lbl.config(
                text="Auto W: " + str(sw) + " px / " + str(cnt) + " frames = " + str(fw) + " px per frame", fg=ACCENT2)
            self._log_entry("Auto frame W = " + str(fw) + " px  (" + str(sw) + " / " + str(cnt) + ")", "info")

    def _auto_frame_h(self):
        """Auto-fill Frame H = sheet_height / frame_count  (vertical layout only).
        For horizontal layout, frame H = sheet height (frames span the full height)."""
        sw, sh = self._get_sheet_dims()
        if not sh:
            return
        layout = self._sheet_layout.get()
        if layout == "horizontal":
            # In horizontal mode each frame IS the full height of the sheet
            self._sheet_frame_h.set(str(sh))
            self._auto_hint_lbl.config(
                text="Auto H: sheet is horizontal so frame height = sheet height (" + str(sh) + " px)", fg=ACCENT2)
            self._log_entry("Auto frame H = " + str(sh) + " px (full sheet height, horizontal layout)", "info")
        else:
            # Vertical: need frame count to divide height
            try:
                cnt = int(self._sheet_frame_cnt.get() or 0)
            except ValueError:
                cnt = 0
            if cnt <= 0:
                self._auto_hint_lbl.config(
                    text="Auto H: set Frame count first, then press Auto H.", fg=WARNING)
                self._log_entry("Set frame count first to auto-calculate frame height.", "warning")
                return
            fh = sh // cnt
            self._sheet_frame_h.set(str(fh))
            self._auto_hint_lbl.config(
                text="Auto H: " + str(sh) + " px / " + str(cnt) + " frames = " + str(fh) + " px per frame", fg=ACCENT2)
            self._log_entry("Auto frame H = " + str(fh) + " px  (" + str(sh) + " / " + str(cnt) + ")", "info")

    # ------------------------------------------------------------------
    # File list (gif2sheet)
    # ------------------------------------------------------------------
    def _add_files(self):
        paths = filedialog.askopenfilenames(
            title="Select GIF file(s)", initialdir=SCRIPT_DIR,
            filetypes=[("GIF files", "*.gif"), ("All files", "*.*")]
        )
        added = 0
        for p in paths:
            if p not in self._gif_paths:
                self._gif_paths.append(p)
                self._listbox.insert("end", Path(p).name + "   -   " + str(Path(p).parent))
                added += 1
        if added:
            self._log_entry("Added " + str(added) + " file(s). Total: " + str(len(self._gif_paths)), "info")

    def _remove_selected(self):
        sel = list(self._listbox.curselection())
        for i in reversed(sel):
            self._listbox.delete(i)
            self._gif_paths.pop(i)
        if sel:
            self._log_entry("Removed " + str(len(sel)) + " file(s).", "warning")

    def _clear_files(self):
        self._listbox.delete(0, "end")
        self._gif_paths.clear()
        self._log_entry("File list cleared.", "warning")

    # ------------------------------------------------------------------
    # Background
    # ------------------------------------------------------------------
    def _on_bg_toggle(self):
        enabled = self._bg_enabled.get()
        state   = "normal" if enabled else "disabled"
        for btn in (self._bg_browse_btn, self._bg_clear_btn,
                    self._bg_gif_browse_btn, self._bg_gif_clear_btn):
            btn.config(state=state)
        if not enabled:
            self._bg_path   = None
            self._bg_is_gif = False
            self._bg_path_lbl.config(text="No image selected", fg=MUTED)
            self._bg_gif_lbl.config(text="No GIF selected", fg=MUTED)
            self._log_entry("Background disabled.", "data")
        else:
            self._log_entry("Background enabled. Pick an image or GIF.", "info")

    def _pick_bg_image(self):
        path = filedialog.askopenfilename(
            title="Select background image", initialdir=SCRIPT_DIR,
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp"),
                       ("All files", "*.*")]
        )
        if path:
            self._bg_path   = path
            self._bg_is_gif = False
            self._bg_gif_lbl.config(text="No GIF selected", fg=MUTED)
            self._bg_path_lbl.config(
                text=Path(path).name + "   -   " + str(Path(path).parent), fg=TEXT)
            self._log_entry("Background image: " + Path(path).name, "info")

    def _clear_bg_image(self):
        if not self._bg_is_gif:
            self._bg_path = None
        self._bg_path_lbl.config(text="No image selected", fg=MUTED)
        self._log_entry("Background image cleared.", "data")

    def _pick_bg_gif(self):
        path = filedialog.askopenfilename(
            title="Select background GIF", initialdir=SCRIPT_DIR,
            filetypes=[("GIF files", "*.gif"), ("All files", "*.*")]
        )
        if path:
            self._bg_path   = path
            self._bg_is_gif = True
            self._bg_path_lbl.config(text="No image selected", fg=MUTED)
            self._bg_gif_lbl.config(
                text=Path(path).name + "   -   " + str(Path(path).parent), fg=TEXT)
            self._log_entry("Background GIF: " + Path(path).name, "info")

    def _clear_bg_gif(self):
        if self._bg_is_gif:
            self._bg_path   = None
            self._bg_is_gif = False
        self._bg_gif_lbl.config(text="No GIF selected", fg=MUTED)
        self._log_entry("Background GIF cleared.", "data")

    # ------------------------------------------------------------------
    # Foreground
    # ------------------------------------------------------------------
    def _on_fg_toggle(self):
        enabled = self._fg_enabled.get()
        state   = "normal" if enabled else "disabled"
        self._fg_browse_btn.config(state=state)
        self._fg_clear_btn.config(state=state)
        if not enabled:
            self._fg_path = None
            self._fg_path_lbl.config(text="No foreground image selected", fg=MUTED)
            self._log_entry("Foreground disabled.", "data")
        else:
            self._log_entry("Foreground enabled. Pick an image.", "info")

    def _pick_fg_image(self):
        path = filedialog.askopenfilename(
            title="Select foreground image", initialdir=SCRIPT_DIR,
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp"),
                       ("All files", "*.*")]
        )
        if path:
            self._fg_path = path
            self._fg_path_lbl.config(
                text=Path(path).name + "   -   " + str(Path(path).parent), fg=TEXT)
            self._log_entry("Foreground image: " + Path(path).name, "info")

    def _clear_fg_image(self):
        self._fg_path = None
        self._fg_path_lbl.config(text="No foreground image selected", fg=MUTED)
        self._log_entry("Foreground cleared.", "data")

    # ------------------------------------------------------------------
    # Frame selection
    # ------------------------------------------------------------------
    def _on_use_frame_toggle(self):
        enabled = self._use_frame.get()
        self._frame_spin.config(state="normal" if enabled else "disabled")
        if enabled:
            self._log_entry("Frame selection enabled. Set index or use Preview.", "info")
        else:
            self._log_entry("Frame selection disabled. All frames will be used.", "data")

    def _open_preview(self):
        gif_path = self._gif_paths[0] if self._gif_paths else None
        if not gif_path:
            self._log_entry("Add at least one GIF to use Preview.", "warning")
            return
        bg_path  = self._bg_path  if self._bg_enabled.get() else None
        bg_isgif = self._bg_is_gif if self._bg_enabled.get() else False
        fg_path  = self._fg_path  if self._fg_enabled.get() else None
        try:
            idx = int(self._frame_spin_var.get())
        except ValueError:
            idx = 0

        def on_confirm(chosen):
            self._frame_index = chosen
            self._frame_spin_var.set(str(chosen))
            self._log_entry("Frame " + str(chosen) + " selected via preview.", "info")

        PreviewWindow(self, gif_path, bg_path, bg_isgif, fg_path, idx, on_confirm)

    # ------------------------------------------------------------------
    # Log
    # ------------------------------------------------------------------
    def _log_entry(self, msg, tag="info"):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self._log.config(state="normal")
        self._log.insert("end", "[" + ts + "] ", "ts")
        self._log.insert("end", msg + "\n", tag)
        self._log.config(state="disabled")
        self._log.see("end")

    def _clear_log(self):
        self._log.config(state="normal")
        self._log.delete("1.0", "end")
        self._log.config(state="disabled")

    # ------------------------------------------------------------------
    # Conversion
    # ------------------------------------------------------------------
    def _start_conversion(self, what="all"):
        if self._input_mode.get() == "gif2sheet" and not self._gif_paths:
            self._log_entry("No GIF files added.", "warning")
            return
        if self._input_mode.get() == "sheet2gif" and not self._sheet_path:
            self._log_entry("No spritesheet selected.", "warning")
            return
        if what == "thumb" and not self._thumb_enabled.get():
            self._log_entry("Enable the Thumbnail option first.", "warning")
            return
        self._set_all_go_btns("disabled")
        self._status_lbl.config(text="Converting...", fg=WARNING)
        threading.Thread(target=self._run_conversion, args=(what,), daemon=True).start()

    def _set_all_go_btns(self, state):
        for btn in (self._go_btn, self._go_sheet_btn,
                    self._go_gif_btn, self._go_thumb_btn):
            btn.config(state=state)

    def _run_conversion(self, what="all"):
        if self._input_mode.get() == "sheet2gif":
            self._run_sheet_to_gif()
            return

        export_mode   = self._export_mode.get()
        export_as_gif = (export_mode == "gif")
        fmt      = self._out_format.get()
        layout   = self._layout.get()
        if export_as_gif:
            ext = ".gif"
        else:
            ext = {"JPEG": ".jpg", "TIFF": ".tif"}.get(fmt, "." + fmt.lower())
        bg       = self._bg_path  if self._bg_enabled.get() else None
        bg_isgif = self._bg_is_gif if self._bg_enabled.get() else False
        fg       = self._fg_path  if self._fg_enabled.get() else None
        frame_index = None
        if self._use_frame.get():
            try:
                frame_index = int(self._frame_spin_var.get())
            except ValueError:
                frame_index = 0

        upscale_factor = 1
        upscale_method = "NEAREST"
        scale_direction = "up"
        scale_mode = "factor"
        scale_px_w = 0
        scale_px_h = 0
        if self._upscale_enabled.get():
            scale_mode = self._scale_mode.get()
            upscale_method = self._upscale_method.get()
            if scale_mode == "pixels":
                try:
                    scale_px_w = int(self._scale_px_w.get() or 0)
                    scale_px_h = int(self._scale_px_h.get() or 0)
                except ValueError:
                    scale_px_w = scale_px_h = 0
            else:
                try:
                    upscale_factor = max(1, int(self._upscale_factor.get()))
                except ValueError:
                    upscale_factor = 2
                scale_direction = self._scale_direction.get()

        total   = len(self._gif_paths)
        success = 0
        errors  = 0

        mode_str = "GIF" if export_as_gif else (fmt + " " + layout + " sheet")
        what_str = {"all": "all outputs", "sheet": "spritesheet only",
                    "gif": "animated GIF only", "thumb": "thumbnail only"}.get(what, what)
        self._log_entry("Starting batch: " + str(total) + " file(s) -> " + mode_str +
                        "  [" + what_str + "]", "header")
        save_dir = self._resolve_save_dir()
        self._log_entry("Save folder: " + save_dir, "data")
        if bg:
            self._log_entry("Background: " + Path(bg).name + (" (GIF)" if bg_isgif else " (image)"), "data")
        if fg:
            self._log_entry("Foreground: " + Path(fg).name, "data")
        if frame_index is not None:
            self._log_entry("Using frame index: " + str(frame_index), "data")
        if self._upscale_enabled.get():
            if scale_mode == "pixels":
                self._log_entry("Scale to: " + str(scale_px_w) + " x " + str(scale_px_h) + " px  [" + upscale_method + "]", "data")
            else:
                direction_str = "up" if scale_direction == "up" else "down"
                self._log_entry("Scale " + direction_str + ": " + str(upscale_factor) + "x  [" + upscale_method + "]", "data")
        self._log_entry("Fit method: " + self._fit_method.get(), "data")

        for i, path in enumerate(self._gif_paths, 1):
            self._log_entry("[" + str(i) + "/" + str(total) + "]", "data")
            try:
                in_p   = Path(path)
                save_d = Path(save_dir)

                # --- Spritesheet / GIF export ---
                if what in ("all", "sheet", "gif"):
                    suffix = "_spritesheet" if not export_as_gif else "_export"
                    out_p  = str(save_d / (in_p.stem + suffix + ext))
                    gif_to_spritesheet(
                        path, out_p,
                        bg_path=bg, bg_is_gif=bg_isgif,
                        fg_path=fg,
                        static_frame_index=frame_index,
                        layout=layout,
                        export_as_gif=export_as_gif,
                        upscale_factor=upscale_factor,
                        upscale_method=upscale_method,
                        scale_direction=scale_direction,
                        scale_mode=scale_mode,
                        scale_px_w=scale_px_w,
                        scale_px_h=scale_px_h,
                        sheet_target_px=int(self._sheet_target_dim.get() or 0) if self._sheet_target_enabled.get() else 0,
                        fit_method=self._fit_method.get(),
                        master_size=self._master_size.get(),
                        log_fn=self._log_entry
                    )

                # --- Thumbnail export ---
                if what in ("all", "thumb") and self._thumb_enabled.get():
                    try:
                        thumb_fmt = self._thumb_fmt.get()
                        thumb_ext = ".jpg" if thumb_fmt == "JPEG" else "." + thumb_fmt.lower()
                        thumb_p   = str(save_d / (in_p.stem + "_thumb" + thumb_ext))
                        _RESAMPLE = {
                            "NONE": Image.NEAREST, "NEAREST": Image.NEAREST,
                            "BILINEAR": Image.BILINEAR, "BICUBIC": Image.BICUBIC,
                            "LANCZOS": Image.LANCZOS,
                        }
                        fit_res = _RESAMPLE.get(self._fit_method.get(), Image.NEAREST)
                        frames_for_thumb, _, _ = build_composited_frames(
                            path, bg_path=bg, bg_is_gif=bg_isgif,
                            fg_path=fg,
                            static_frame_index=self._thumb_frame_idx,
                            fit_resample=fit_res,
                            master_size=self._master_size.get(),
                            log_fn=None
                        )
                        thumb_img = frames_for_thumb[0].copy()
                        try:
                            max_px = int(self._thumb_size.get() or 0)
                        except ValueError:
                            max_px = 0
                        if max_px > 0:
                            thumb_img.thumbnail((max_px, max_px), Image.LANCZOS)
                        if thumb_fmt == "JPEG":
                            flat = Image.new("RGB", thumb_img.size, (255, 255, 255))
                            flat.paste(thumb_img, mask=thumb_img.split()[3])
                            flat.save(thumb_p, "JPEG")
                        else:
                            thumb_img.save(thumb_p)
                        self._log_entry("Thumbnail: " + Path(thumb_p).name +
                                        "  (frame " + str(self._thumb_frame_idx) + ")", "success")
                    except Exception as te:
                        self._log_entry("Thumbnail error: " + str(te), "error")
                elif what == "thumb" and not self._thumb_enabled.get():
                    self._log_entry("Thumbnail skipped (not enabled).", "data")

                success += 1
            except Exception as e:
                self._log_entry("Error: " + str(e), "error")
                errors += 1

        self._log_entry("Done: " + str(success) + " succeeded, " + str(errors) + " failed", "header")
        self.after(0, self._conversion_done, success, errors)

    def _conversion_done(self, success, errors):
        self._set_all_go_btns("normal")
        if errors == 0:
            self._status_lbl.config(text=str(success) + " converted", fg=SUCCESS)
        else:
            self._status_lbl.config(text=str(success) + " ok  " + str(errors) + " failed", fg=WARNING)

    def _run_sheet_to_gif(self):
        def _do():
            try:
                fw  = int(self._sheet_frame_w.get()   or 0)
                fh  = int(self._sheet_frame_h.get()   or 0)
                cnt = int(self._sheet_frame_cnt.get() or 0)
                dur = int(self._sheet_duration.get()  or 100)
            except ValueError:
                self._log_entry("Invalid number in frame settings.", "error")
                self.after(0, self._conversion_done, 0, 1)
                return

            loop_val = 0 if self._sheet_loop.get() else 1
            layout   = self._sheet_layout.get()
            save_dir = self._resolve_save_dir()
            in_p     = Path(self._sheet_path)
            out_p    = str(Path(save_dir) / (in_p.stem + "_animated.gif"))

            self._log_entry("Sheet -> GIF: " + in_p.name, "header")
            self._log_entry("Save folder: " + save_dir, "data")
            try:
                spritesheet_to_gif(
                    self._sheet_path, out_p,
                    layout=layout,
                    frame_w=fw, frame_h=fh,
                    frame_count=cnt,
                    frame_duration=dur,
                    loop=loop_val,
                    log_fn=self._log_entry
                )
                self._log_entry("Done.", "header")
                self.after(0, self._conversion_done, 1, 0)
            except Exception as e:
                self._log_entry("Error: " + str(e), "error")
                self.after(0, self._conversion_done, 0, 1)

        threading.Thread(target=_do, daemon=True).start()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    try:
        app = App()
        app.mainloop()
    except Exception:
        log_file = Path(__file__).parent / "gif_spritesheet_error.log"
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        sys.exit(1)
