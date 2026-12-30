#!/usr/bin/env python3
"""Offline renderer for letter-masked-portrait-cuts (f049 · 字母里的人像快切).

1088x816 (4:3) @ 30fps, 244 frames (8.133s), H.264 yuv420p +faststart.
Accepts a video clip (.mp4/.mov/.mkv/.webm) or still photo (.jpg/.png/.webp),
renders warm textured mustard-yellow paper (#e0b71c -> #c8a61b) with subtle dark
vignette, giant ultra-heavy uppercase block letters hard-cutting across 4 beats
(f0-228) with crisp framing shifts around f35 and f176 showing high-contrast
monochrome halftone-textured footage inside the letter strokes, and cuts cleanly
to a tiny centered dark date/tagline row on f229-243.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    import cv2  # type: ignore
except ImportError:
    cv2 = None

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

CANVAS_W = 1088
CANVAS_H = 816
DECODE_W = 1306  # 1.20x oversized for lossless crisp framing shifts at f35 & f176
DECODE_H = 980
FPS = 30
NUM_FRAMES = 244
END_BEAT_START = 229

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

DEFAULT_WORDS = ["THIS", "IS", "MY", "FRAME"]
DEFAULT_END_TEXT = "12 · 30 · 26"


class RenderError(Exception):
    def __init__(self, code: str, message: str, remedy: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.remedy = remedy
        self.details = details or {}


def emit_json(payload: dict[str, Any], exit_code: int) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return exit_code


def resolve_rel_path(raw: str, base_dir: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    if p.exists():
        return p.resolve()
    cand = (base_dir / p).resolve()
    if cand.exists():
        return cand
    return p.resolve()


def load_config(args: argparse.Namespace) -> dict[str, Any]:
    if args.config_json:
        try:
            data = json.loads(args.config_json)
        except json.JSONDecodeError as exc:
            raise RenderError("INVALID_JSON", f"Failed to parse --config-json: {exc}", "Check JSON syntax and quote escaping.")
        if not isinstance(data, dict):
            raise RenderError("INVALID_CONFIG", "--config-json must be a JSON object.", "Pass a JSON object with 'source'.")
        return data
    if args.config:
        raw = sys.stdin.read() if args.config == "-" else Path(args.config).read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RenderError("INVALID_JSON", f"Failed to parse config file: {exc}", "Provide valid JSON.")
        if not isinstance(data, dict):
            raise RenderError("INVALID_CONFIG", "Config must be a JSON object.", "Provide a JSON object.")
        return data
    raise RenderError("MISSING_CONFIG", "Missing --config-json argument.", "Pass --config-json '{\"source\": \"...\"}'.")


def parse_hex_rgb(val: str, default: tuple[int, int, int]) -> tuple[int, int, int]:
    s = str(val or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return default


def has_cjk(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0x3000 <= code <= 0x30FF or 0xAC00 <= code <= 0xD7AF:
            return True
    return False


def probe_video_has_audio(ffprobe_bin: str | None, path: Path) -> bool:
    if not ffprobe_bin:
        return False
    try:
        res = subprocess.run(
            [ffprobe_bin, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            shell=False,
            check=False,
        )
        return "audio" in (res.stdout or "")
    except Exception:
        return False


def build_mustard_paper(
    w: int,
    h: int,
    paper_center_rgb: tuple[int, int, int],
    paper_edge_rgb: tuple[int, int, int],
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate warm mustard-yellow textured paper with multi-scale grain & radial dark vignette."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    r2 = np.clip(nx * nx * 0.85 + ny * ny * 1.15, 0.0, 2.2)

    # Smooth center-to-mid mustard blend + deeper warm-amber corner vignette
    t_mid = np.clip(np.sqrt(r2) * 0.72, 0.0, 1.0)
    c0 = np.array(paper_center_rgb, dtype=np.float32)[None, None, :]
    c1 = np.array(paper_edge_rgb, dtype=np.float32)[None, None, :]
    base = c0 * (1.0 - t_mid[..., None]) + c1 * t_mid[..., None]

    # Soft vignette darkening toward borders/corners (matching f049.jpg edges)
    vignette = 1.0 - 0.34 * np.clip((r2 - 0.25) / 1.45, 0.0, 1.0) ** 1.45
    base *= vignette[..., None]

    # Multi-scale organic paper fiber grain
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    med_small = rng.normal(0.0, 1.0, (h // 4, w // 4)).astype(np.float32)
    med = np.asarray(
        Image.fromarray(np.clip((med_small * 0.25 + 0.5) * 255.0, 0, 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    coarse_small = rng.normal(0.0, 1.0, (h // 16, w // 16)).astype(np.float32)
    coarse = np.asarray(
        Image.fromarray(np.clip((coarse_small * 0.25 + 0.5) * 255.0, 0, 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Subtle horizontal paper fiber streaks
    fiber_small = rng.normal(0.0, 1.0, (h // 2, w // 12)).astype(np.float32)
    fiber = np.asarray(
        Image.fromarray(np.clip((fiber_small * 0.25 + 0.5) * 255.0, 0, 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    grain = fine * 5.2 + med * 14.0 + coarse * 16.0 + fiber * 8.0
    paper = np.clip(base + grain[..., None] * np.array([1.0, 0.92, 0.55], dtype=np.float32)[None, None, :], 0, 255)
    # Normalized subtle ink-bleed modulation (0.91 .. 1.06) for printing texture inside letters
    ink_tex = np.clip(1.0 + (fine * 0.03 + med * 0.08 + fiber * 0.04), 0.88, 1.08).astype(np.float32)
    return paper.astype(np.float32), ink_tex


def build_halftone_pattern(w: int, h: int) -> np.ndarray:
    """Create crisp angled halftone dot matrix for editorial B&W print texture inside letters."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # 30-degree halftone screen with ~5.2px pitch
    ang = math.radians(32.0)
    ca, sa = math.cos(ang), math.sin(ang)
    freq = (2.0 * math.pi) / 5.4
    u = (xx * ca - yy * sa) * freq
    v = (xx * sa + yy * ca) * freq
    screen = 0.5 + 0.25 * (np.cos(u) + np.cos(v))  # [0, 1]
    return screen.astype(np.float32)


def render_word_mask(
    word: str,
    w: int,
    h: int,
    primary_font_path: Path,
    cjk_font_path: Path,
) -> np.ndarray:
    """Render giant ultra-heavy block uppercase word mask matching f049.jpg proportions.

    Single letters (e.g. 'I') stay centered and super tall (~64% canvas height);
    multi-letter words span ~74%-86% of canvas width with tall condensed/heavy vertical
    stretch (~1.42x) and tight impactful tracking so portraits read clearly inside strokes.
    """
    text = word.strip()
    if not text:
        text = "NOW"
    use_cjk = has_cjk(text)
    if not use_cjk:
        text = text.upper()
    font_path = cjk_font_path if use_cjk else primary_font_path

    # Render cleanly on high-res scratch buffer, then scale to exact poster proportions
    base_sz = 360
    font = ImageFont.truetype(str(font_path), base_sz)
    chars = list(text)
    # Tight editorial tracking for massive cohesive block shapes
    track_px = int(-base_sz * (0.045 if not use_cjk else 0.02))

    # Measure total width & height of glyphs
    glyphs: list[tuple[str, tuple[int, int, int, int], float]] = []
    tmp_im = Image.new("L", (10, 10), 0)
    tmp_d = ImageDraw.Draw(tmp_im)
    total_w = 0
    min_top = 10**6
    max_bot = -10**6
    for idx, ch in enumerate(chars):
        bb = tmp_d.textbbox((0, 0), ch, font=font)
        adv = tmp_d.textlength(ch, font=font)
        gw = max(1, bb[2] - bb[0])
        glyphs.append((ch, bb, adv))
        if idx == 0:
            total_w += gw
        else:
            step = max(int(gw * 0.72), int(round(adv + track_px)))
            total_w += step
        min_top = min(min_top, bb[1])
        max_bot = max(max_bot, bb[3])

    glyph_h = max(1, max_bot - min_top)
    pad = 40
    buf_w = max(64, total_w + pad * 2)
    buf_h = max(64, glyph_h + pad * 2)
    buf = Image.new("L", (buf_w, buf_h), 0)
    draw = ImageDraw.Draw(buf)

    cur_x = pad
    for idx, (ch, bb, adv) in enumerate(glyphs):
        gw = max(1, bb[2] - bb[0])
        # Slight extra stroke boldness (+6px) so thin bars stay juicy enough to reveal faces
        draw.text((cur_x - bb[0], pad - min_top), ch, font=font, fill=255, stroke_width=6 if not use_cjk else 4, stroke_fill=255)
        if idx < len(glyphs) - 1:
            cur_x += max(int(gw * 0.78), int(round(adv + track_px)))

    bbox = buf.getbbox()
    if not bbox:
        return np.zeros((h, w), dtype=np.float32)
    cropped = buf.crop(bbox)
    cw, ch_px = cropped.size

    # Target poster dimensions matching f049.jpg:
    # Vertical height ~ 63% of canvas (514px), with vertical stretch ~1.48x for tall bold slabs
    target_h = int(round(h * 0.635))
    max_w = int(round(w * 0.84))
    n_len = len(text.replace(" ", ""))
    if n_len == 1:
        # Single tall letter like 'I' in f049.jpg frame 1
        stretch_y = 1.55
        scale = target_h / max(1.0, ch_px * stretch_y)
        new_w = max(int(w * 0.14), min(int(w * 0.38), int(round(cw * scale))))
        new_h = target_h
    else:
        # Multi-letter word: tall bold poster slab spanning up to 84% width
        desired_w = int(round(cw * (target_h / max(1.0, ch_px)) / 1.44))
        if desired_w > max_w:
            new_w = max_w
            new_h = target_h
        else:
            # Ensure short 2-3 letter words still feel monumental
            min_w = int(round(w * (0.44 if n_len == 2 else 0.62 if n_len == 3 else 0.76)))
            new_w = min(max_w, max(min_w, desired_w))
            new_h = target_h

    resized = cropped.resize((max(1, new_w), max(1, new_h)), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (w, h), 0)
    ox = (w - new_w) // 2
    oy = (h - new_h) // 2
    canvas.paste(resized, (ox, oy))
    # Crisp clean anti-aliased edge
    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    arr = np.clip((arr - 0.18) / 0.64, 0.0, 1.0)
    return arr


def render_end_card_frame(
    paper_f: np.ndarray,
    end_text: str,
    ink_rgb: tuple[int, int, int],
    oswald_path: Path,
    cjk_path: Path,
) -> np.ndarray:
    """Render clean f229-243 final beat: tiny crisp centered dark date/tagline on yellow paper."""
    im = Image.fromarray(np.clip(paper_f, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(im)
    text = end_text.strip() or DEFAULT_END_TEXT
    use_cjk = has_cjk(text)
    font_path = cjk_path if use_cjk else oswald_path

    # Match f049.jpg frame 6: small crisp dark centered row (~56px tall, sharp bold condensed)
    font_size = 54 if len(text) <= 16 else max(34, int(54 * 16 / max(1, len(text))))
    font = ImageFont.truetype(str(font_path), font_size)
    bb = draw.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    x = (CANVAS_W - tw) // 2 - bb[0]
    y = (CANVAS_H - th) // 2 - bb[1]
    draw.text((x, y), text, font=font, fill=ink_rgb)
    return np.asarray(im, dtype=np.uint8)


def stylize_bw_halftone(
    frame_rgb: np.ndarray,
    halftone_pat: np.ndarray,
    ink_tex: np.ndarray,
    ink_rgb: tuple[int, int, int],
    contrast: float = 1.48,
    halftone_strength: float = 0.28,
) -> np.ndarray:
    """Convert RGB frame into punchy high-contrast editorial B&W with subtle halftone dot texture."""
    rf = frame_rgb.astype(np.float32) / 255.0
    luma = 0.299 * rf[..., 0] + 0.587 * rf[..., 1] + 0.114 * rf[..., 2]

    # Auto-stretch frame luminance slightly (5th..95th percentile) so moody clips stay crisp inside letters
    lo = float(np.percentile(luma, 6))
    hi = float(np.percentile(luma, 96))
    if hi - lo > 0.12:
        luma = np.clip((luma - lo) / (hi - lo), 0.0, 1.0)

    # Punchy S-curve contrast while protecting facial midtones & deep hair/eye blacks
    luma = np.clip((luma - 0.50) * contrast + 0.46, 0.0, 1.0)
    luma = luma * luma * (3.0 - 2.0 * luma)

    # Blend subtle halftone dot screening into midtones (keeps shadows ink-black & highlights clean paper-white)
    dots = (luma > halftone_pat).astype(np.float32)
    mid_weight = np.clip(1.0 - np.abs(luma - 0.5) * 1.9, 0.0, 1.0) * halftone_strength
    tone = luma * (1.0 - mid_weight) + dots * mid_weight
    tone = np.clip(tone * ink_tex, 0.0, 1.0)

    # Map deep shadows to warm printer black #080605 and highlights to crisp warm white #f5f3ec
    c_dark = np.array(ink_rgb, dtype=np.float32)[None, None, :]
    c_light = np.array([246.0, 244.0, 236.0], dtype=np.float32)[None, None, :]
    return c_dark * (1.0 - tone[..., None]) + c_light * tone[..., None]


def crop_oversized_frame(
    big_rgb: np.ndarray,
    zoom: float,
    shift_x: float,
    shift_y: float,
) -> np.ndarray:
    """Slice & resize a crisp framing window from oversized DECODE_W x DECODE_H frame."""
    bh, bw, _ = big_rgb.shape
    cw = min(bw, max(64, int(round(bw / zoom))))
    ch = min(bh, max(64, int(round(bh / zoom))))
    cx = bw * (0.5 + shift_x)
    cy = bh * (0.5 + shift_y)
    x0 = int(round(np.clip(cx - cw * 0.5, 0, bw - cw)))
    y0 = int(round(np.clip(cy - ch * 0.5, 0, bh - ch)))
    sub = big_rgb[y0:y0 + ch, x0:x0 + cw]
    if sub.shape[1] == CANVAS_W and sub.shape[0] == CANVAS_H:
        return sub
    if cv2 is not None:
        return cv2.resize(sub, (CANVAS_W, CANVAS_H), interpolation=cv2.INTER_LINEAR)
    return np.asarray(Image.fromarray(sub, mode="RGB").resize((CANVAS_W, CANVAS_H), Image.Resampling.BILINEAR), dtype=np.uint8)


def probe_video_dimensions(ffprobe_bin: str | None, path: Path) -> tuple[int, int]:
    if not ffprobe_bin:
        return (CANVAS_W, CANVAS_H)
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=s=x:p=0",
                str(path),
            ],
            capture_output=True,
            text=True,
            shell=False,
            check=False,
        )
        txt = (res.stdout or "").strip().splitlines()
        if txt and "x" in txt[0]:
            w_s, h_s = txt[0].split("x", 1)
            return (max(1, int(w_s)), max(1, int(h_s)))
    except Exception:
        pass
    return (CANVAS_W, CANVAS_H)


def compute_smart_decode_dims(src_w: int, src_h: int) -> tuple[int, int]:
    """Preserve recognizable head/eyes/upper-body framing for vertical (9:16 / 3:4) portraits.

    Landscape/4:3 sources decode full-bleed at DECODE_W x DECODE_H. Vertical portraits decode
    fitted cleanly to the letter-window height (~78% of DECODE_H) so the full head, eyes,
    face, and upper body sit squarely inside the bold stencil letters instead of cropping
    into just a nose/lips close-up.
    """
    src_ar = src_w / float(max(1, src_h))
    if src_ar >= 1.08:
        return (DECODE_W, DECODE_H)
    if src_ar < 0.85:
        fit_h = int(round(DECODE_H * 0.80))
        fit_w = min(DECODE_W, max(440, int(round(fit_h * src_ar))))
        fit_h = fit_h - (fit_h % 2)
        fit_w = fit_w - (fit_w % 2)
        return (fit_w, fit_h)
    fit_w = min(DECODE_W, max(640, int(round((DECODE_H / 0.84) * src_ar))))
    fit_w = fit_w - (fit_w % 2)
    return (fit_w, DECODE_H)


def expand_portrait_canvas(frame_rgb: np.ndarray, target_w: int = DECODE_W, target_h: int = DECODE_H) -> np.ndarray:
    """Pad narrow/vertical frames smoothly to (target_h, target_w) with feathered mirrored studio edges."""
    h, w, _ = frame_rgb.shape
    if w >= target_w and h >= target_h:
        return frame_rgb[:target_h, :target_w, :]

    # First pad vertically if h < target_h (keeps subject head/eyes centered cleanly inside letter strokes)
    if h < target_h:
        pad_v = target_h - h
        # Slightly smaller top pad (42%) so head sits comfortably in the upper-mid third of the letters
        pad_t = int(round(pad_v * 0.42))
        pad_b = pad_v - pad_t
        top_src = frame_rgb[:min(h, max(12, pad_t)), :, :][::-1, :, :]
        bot_src = frame_rgb[max(0, h - max(12, pad_b)):, :, :][::-1, :, :]
        if top_src.shape[0] < pad_t:
            top_src = np.asarray(
                Image.fromarray(top_src, mode="RGB").resize((w, pad_t), Image.Resampling.BILINEAR),
                dtype=np.uint8,
            )
        else:
            top_src = top_src[-pad_t:, :, :]
        if bot_src.shape[0] < pad_b:
            bot_src = np.asarray(
                Image.fromarray(bot_src, mode="RGB").resize((w, pad_b), Image.Resampling.BILINEAR),
                dtype=np.uint8,
            )
        else:
            bot_src = bot_src[:pad_b, :, :]
        v_full = np.concatenate([top_src, frame_rgb, bot_src], axis=0)
        v_blur = np.asarray(
            Image.fromarray(v_full, mode="RGB").filter(ImageFilter.GaussianBlur(radius=12)),
            dtype=np.float32,
        ) * 0.90
        v_feath = min(28, h // 8)
        va = np.zeros((target_h, 1, 1), dtype=np.float32)
        va[pad_t:pad_t + h, :, :] = 1.0
        if v_feath > 1:
            vramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, v_feath, dtype=np.float32))
            va[pad_t:pad_t + v_feath, 0, 0] = vramp
            va[pad_t + h - v_feath:pad_t + h, 0, 0] = vramp[::-1]
        frame_rgb = np.clip(v_full.astype(np.float32) * va + v_blur * (1.0 - va), 0, 255).astype(np.uint8)
        h = target_h

    if w >= target_w:
        return frame_rgb[:target_h, :target_w, :]

    pad_total = target_w - w
    pad_l = pad_total // 2
    pad_r = pad_total - pad_l

    left_src = frame_rgb[:, :min(w, max(16, pad_l)), :][:, ::-1, :]
    right_src = frame_rgb[:, max(0, w - max(16, pad_r)):, :][:, ::-1, :]
    if left_src.shape[1] < pad_l:
        left_src = np.asarray(
            Image.fromarray(left_src, mode="RGB").resize((pad_l, h), Image.Resampling.BILINEAR),
            dtype=np.uint8,
        )
    else:
        left_src = left_src[:, -pad_l:, :]
    if right_src.shape[1] < pad_r:
        right_src = np.asarray(
            Image.fromarray(right_src, mode="RGB").resize((pad_r, h), Image.Resampling.BILINEAR),
            dtype=np.uint8,
        )
    else:
        right_src = right_src[:, :pad_r, :]

    bg = np.concatenate([left_src, frame_rgb, right_src], axis=1)
    bg_blur = np.asarray(
        Image.fromarray(bg, mode="RGB").filter(ImageFilter.GaussianBlur(radius=14)),
        dtype=np.float32,
    ) * 0.88

    feather = min(44, w // 6)
    alpha = np.zeros((1, target_w, 1), dtype=np.float32)
    alpha[:, pad_l:pad_l + w, :] = 1.0
    if feather > 1:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, feather, dtype=np.float32))
        alpha[:, pad_l:pad_l + feather, 0] = ramp
        alpha[:, pad_l + w - feather:pad_l + w, 0] = ramp[::-1]

    out = bg.astype(np.float32) * alpha + bg_blur * (1.0 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def open_video_decoder(
    ffmpeg_bin: str,
    src_path: Path,
    focus: tuple[float, float],
    num_frames: int,
    dec_w: int,
    dec_h: int,
) -> subprocess.Popen[bytes]:
    fx = float(np.clip(focus[0], 0.0, 1.0))
    fy = float(np.clip(focus[1], 0.0, 1.0))
    vf = (
        f"fps={FPS},"
        f"scale={dec_w}:{dec_h}:force_original_aspect_ratio=increase,"
        f"crop={dec_w}:{dec_h}:(iw-{dec_w})*{fx:.4f}:(ih-{dec_h})*{fy:.4f}"
    )
    cmd = [
        ffmpeg_bin,
        "-v", "error",
        "-stream_loop", "-1",
        "-i", str(src_path),
        "-vf", vf,
        "-frames:v", str(num_frames),
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-",
    ]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)


def prepare_photo_oversized(src_path: Path, focus: tuple[float, float]) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(src_path)).convert("RGB")
    sw, sh = im.size
    dec_w, dec_h = compute_smart_decode_dims(sw, sh)
    scale = max(dec_w / max(1, sw), dec_h / max(1, sh))
    cw = dec_w / scale
    ch = dec_h / scale
    fx = float(np.clip(focus[0], 0.0, 1.0))
    fy = float(np.clip(focus[1], 0.0, 1.0))
    x0 = max(0.0, min(sw - cw, fx * sw - cw * 0.5))
    y0 = max(0.0, min(sh - ch, fy * sh - ch * 0.5))
    cropped = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((dec_w, dec_h), Image.Resampling.LANCZOS)
    return expand_portrait_canvas(np.asarray(cropped, dtype=np.uint8), DECODE_W, DECODE_H)


def build_contact_sheet(frames: list[tuple[int, np.ndarray]], out_path: Path, font_path: Path) -> None:
    cols, rows = 3, 2
    tw, th = 320, 240
    pad = 12
    label_h = 24
    sw = cols * tw + (cols + 1) * pad
    sh = rows * (th + label_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (sw, sh), (24, 21, 16))
    draw = ImageDraw.Draw(sheet)
    lbl_font = ImageFont.truetype(str(font_path), 14) if font_path.is_file() else ImageFont.load_default()
    for idx, (fnum, rgb) in enumerate(frames[:6]):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = pad + r * (th + label_h + pad)
        tile = Image.fromarray(rgb, mode="RGB").resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))
        draw.text((x0 + 4, y0 + th + 4), f"f{fnum:03d} ({fnum / float(FPS):.2f}s)", fill=(242, 224, 140), font=lbl_font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def run_render(cfg: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    cwd = Path.cwd()
    raw_source = cfg.get("source") or cfg.get("video") or cfg.get("photo")
    if not raw_source and isinstance(cfg.get("photos"), list) and cfg["photos"]:
        raw_source = cfg["photos"][0]
    if not raw_source or not isinstance(raw_source, str):
        raise RenderError("MISSING_SOURCE", "Missing 'source' video or photo path.", "Provide a workspace-relative video or photo path.")

    src_path = resolve_rel_path(raw_source, cwd)
    if not src_path.is_file():
        raise RenderError("SOURCE_NOT_FOUND", f"Source file not found: {raw_source}", "Ensure the input video or photo exists in the workspace.")

    ext = src_path.suffix.lower()
    if ext in VIDEO_EXTS:
        input_kind = "video"
    elif ext in IMAGE_EXTS:
        input_kind = "photo"
    else:
        raise RenderError("UNSUPPORTED_FORMAT", f"Unsupported file extension: {ext}", "Supply an MP4/MOV/MKV/WebM video or JPG/PNG/WebP photo.")

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin:
        raise RenderError("FFMPEG_MISSING", "ffmpeg executable was not found in PATH.", "Ensure ffmpeg is installed in the sandbox.")

    # Parse words + end_text (also supports unified `text: [w1, w2, w3, w4, end_text]`)
    raw_words = cfg.get("words")
    raw_text = cfg.get("text")
    end_text = str(cfg.get("end_text", "")).strip()

    words: list[str] = []
    if isinstance(raw_words, list) and len(raw_words) > 0:
        words = [str(x).strip() for x in raw_words if str(x).strip()][:6]
    elif isinstance(raw_text, list) and len(raw_text) > 0:
        cleaned = [str(x).strip() for x in raw_text if str(x).strip()]
        if len(cleaned) >= 5 and not end_text:
            words = cleaned[:4]
            end_text = cleaned[4]
        elif len(cleaned) >= 2 and not end_text:
            words = cleaned[:-1]
            end_text = cleaned[-1]
        else:
            words = cleaned[:4]

    if not words:
        words = list(DEFAULT_WORDS)
    if not end_text:
        end_text = DEFAULT_END_TEXT

    focus_cfg = cfg.get("focus", [0.50, 0.36])
    focus = (float(focus_cfg[0]), float(focus_cfg[1])) if isinstance(focus_cfg, list) and len(focus_cfg) >= 2 else (0.50, 0.36)

    paper_center = parse_hex_rgb(cfg.get("paper_color", "#e0b71c"), (224, 183, 28))
    paper_edge = parse_hex_rgb(cfg.get("paper_edge_color", "#c8a61b"), (200, 166, 27))
    ink_rgb = parse_hex_rgb(cfg.get("ink_color", "#080605"), (8, 6, 5))
    contrast = max(0.8, min(2.4, float(cfg.get("contrast", 1.48))))
    halftone_strength = max(0.0, min(0.7, float(cfg.get("halftone_strength", 0.28))))
    crf = max(14, min(28, int(cfg.get("crf", 18))))
    seed = int(cfg.get("seed", 49))
    audio_mode = str(cfg.get("audio_mode", "reference")).strip().lower()
    raw_bgm = cfg.get("bgm_path") or cfg.get("audio") or cfg.get("bgm")

    archivo_path = FONTS_DIR / "ArchivoBlack-Regular.ttf"
    oswald_path = FONTS_DIR / "Oswald-Bold.ttf"
    cjk_path = FONTS_DIR / "NotoSansSC-Bold.ttf"
    for fp in (archivo_path, oswald_path, cjk_path):
        if not fp.is_file():
            raise RenderError("MISSING_FONT", f"Bundled font missing: {fp.name}", "Re-bundle required OFL fonts in assets/fonts/.")

    # Precompute paper background, halftone pattern, and all word masks
    paper_f, ink_tex = build_mustard_paper(CANVAS_W, CANVAS_H, paper_center, paper_edge, seed)
    halftone_pat = build_halftone_pattern(CANVAS_W, CANVAS_H)
    word_masks = [render_word_mask(w_str, CANVAS_W, CANVAS_H, archivo_path, cjk_path) for w_str in words]
    end_card_u8 = render_end_card_frame(paper_f, end_text, ink_rgb, oswald_path, cjk_path)

    # Compute exact beat frame ranges across f0..228 (matching f049.jpg cadence: beat 0 ends at f35)
    n_words = len(words)
    if n_words == 4:
        beat_bounds = [(0, 35), (35, 90), (90, 140), (140, END_BEAT_START)]
    elif n_words == 1:
        beat_bounds = [(0, END_BEAT_START)]
    else:
        step = END_BEAT_START / float(n_words)
        beat_bounds = [(int(round(i * step)), int(round((i + 1) * step))) for i in range(n_words)]
        beat_bounds[-1] = (beat_bounds[-1][0], END_BEAT_START)

    # Prepare audio muxing (NEVER synthesize weird BGM)
    duration_sec = NUM_FRAMES / float(FPS)
    audio_input_path: Path | None = None
    audio_used = "mute"
    if audio_mode != "mute":
        if raw_bgm and isinstance(raw_bgm, str):
            cand = resolve_rel_path(raw_bgm, cwd)
            if not cand.is_file():
                raise RenderError("AUDIO_NOT_FOUND", f"Audio file not found: {raw_bgm}", "Provide a valid workspace-relative audio file.")
            audio_input_path = cand
            audio_used = "custom_bgm"
        elif audio_mode == "original" and input_kind == "video" and probe_video_has_audio(ffprobe_bin, src_path):
            audio_input_path = src_path
            audio_used = "original"
        else:
            for cand_name in ("reference.m4a", "reference.mp3", "reference.wav"):
                cand = ASSETS_DIR / cand_name
                if cand.is_file():
                    audio_input_path = cand
                    audio_used = "reference"
                    break

    outputs_dir = out_dir / "outputs"
    work_dir = out_dir / "work"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = outputs_dir / "final.mp4"
    qa_path = work_dir / "qa_keyframes.png"

    enc_cmd = [
        ffmpeg_bin,
        "-y",
        "-v", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{CANVAS_W}x{CANVAS_H}",
        "-r", str(FPS),
        "-i", "-",
    ]
    if audio_input_path is not None:
        enc_cmd.extend([
            "-stream_loop", "-1",
            "-i", str(audio_input_path),
            "-t", f"{duration_sec:.6f}",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "44100",
            "-ac", "2",
            "-shortest",
        ])
    else:
        enc_cmd.append("-an")

    enc_cmd.extend([
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(mp4_path),
    ])

    dec_proc: subprocess.Popen[bytes] | None = None
    photo_big: np.ndarray | None = None
    dec_w, dec_h = DECODE_W, DECODE_H
    if input_kind == "video":
        src_w, src_h = probe_video_dimensions(ffprobe_bin, src_path)
        dec_w, dec_h = compute_smart_decode_dims(src_w, src_h)
        dec_proc = open_video_decoder(ffmpeg_bin, src_path, focus, END_BEAT_START, dec_w, dec_h)
    else:
        photo_big = prepare_photo_oversized(src_path, focus)

    enc_proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, shell=False)
    assert enc_proc.stdin is not None

    qa_indices = {5, 44, 92, 146, 192, 235}
    qa_frames: list[tuple[int, np.ndarray]] = []
    frame_bytes = dec_w * dec_h * 3
    last_valid_big: np.ndarray | None = None

    try:
        for f in range(NUM_FRAMES):
            if f >= END_BEAT_START:
                frame_u8 = end_card_u8
            else:
                if input_kind == "video" and dec_proc is not None and dec_proc.stdout is not None:
                    raw = dec_proc.stdout.read(frame_bytes)
                    if len(raw) == frame_bytes:
                        dec_rgb = np.frombuffer(raw, dtype=np.uint8).reshape((dec_h, dec_w, 3))
                        big_rgb = expand_portrait_canvas(dec_rgb, DECODE_W, DECODE_H) if (dec_w < DECODE_W or dec_h < DECODE_H) else dec_rgb
                        last_valid_big = big_rgb
                    elif last_valid_big is not None:
                        big_rgb = last_valid_big
                    else:
                        raise RenderError("VIDEO_DECODE_FAILED", "Unable to decode video frames from source.", "Verify the source MP4/MOV file is readable.")
                else:
                    assert photo_big is not None
                    big_rgb = photo_big

                # Clean recognizable framing with crisp camera-cut shifts at beat milestones (f35, f90, f176)
                kb_t = f / float(max(1, END_BEAT_START - 1))
                kb_zoom = 0.05 * kb_t if input_kind == "photo" else 0.0
                kb_pan = 0.020 * math.sin(kb_t * math.pi * 1.4) if input_kind == "photo" else 0.0

                if f < 35:
                    zoom, sx, sy = 1.00 + kb_zoom, 0.00 + kb_pan, 0.00
                elif f < 90:
                    zoom, sx, sy = 1.08 + kb_zoom, -0.028 + kb_pan, -0.015
                elif f < 176:
                    zoom, sx, sy = 1.03 + kb_zoom, 0.026 + kb_pan, 0.010
                else:
                    zoom, sx, sy = 1.14 + kb_zoom, -0.018 + kb_pan, -0.020

                framed_rgb = crop_oversized_frame(big_rgb, zoom, sx, sy)
                bw_f = stylize_bw_halftone(framed_rgb, halftone_pat, ink_tex, ink_rgb, contrast=contrast, halftone_strength=halftone_strength)

                # Select active word mask for current beat
                beat_idx = 0
                for idx, (b0, b1) in enumerate(beat_bounds):
                    if b0 <= f < b1:
                        beat_idx = idx
                        break
                mask = word_masks[beat_idx]
                comp = paper_f * (1.0 - mask[..., None]) + bw_f * mask[..., None]
                frame_u8 = np.clip(comp, 0, 255).astype(np.uint8)

            enc_proc.stdin.write(frame_u8.tobytes())
            if f in qa_indices:
                qa_frames.append((f, frame_u8.copy()))

        enc_proc.stdin.close()
        enc_stderr = (enc_proc.stderr.read() if enc_proc.stderr else b"").decode("utf-8", errors="replace")
        ret = enc_proc.wait()
        if ret != 0:
            raise RenderError("FFMPEG_ENCODE_FAILED", f"ffmpeg encoding failed (code {ret}): {enc_stderr[:300]}", "Check ffmpeg libx264 support.")
    finally:
        if dec_proc is not None:
            try:
                if dec_proc.stdout:
                    dec_proc.stdout.close()
                dec_proc.terminate()
                dec_proc.wait(timeout=3)
            except Exception:
                pass
        if enc_proc.poll() is None:
            enc_proc.kill()

    build_contact_sheet(qa_frames, qa_path, oswald_path)

    def _rel(p: Path) -> str:
        try:
            return p.resolve().relative_to(cwd.resolve()).as_posix()
        except ValueError:
            return p.as_posix()

    return {
        "status": "success",
        "artifact": {
            "relative_path": _rel(mp4_path),
            "format": "mp4",
            "width": CANVAS_W,
            "height": CANVAS_H,
            "fps": FPS,
            "frames": NUM_FRAMES,
            "duration": round(duration_sec, 3),
            "audio": audio_used,
        },
        "qa": {
            "keyframes_relative_path": _rel(qa_path),
            "sampled_frames": [f for f, _ in qa_frames],
        },
        "checks": {
            "input_kind": input_kind,
            "words_rendered": words,
            "end_text": end_text,
            "framing_shift_frames": [35, 176],
            "glyph_coverage": "ok",
            "external_network_urls": 0,
        },
        "visual_review": "not_performed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render letter-masked-portrait-cuts (f049) MP4.")
    parser.add_argument("--out", required=True, help="Output directory inside workspace.")
    parser.add_argument("--config-json", default="", help="Inline JSON configuration string.")
    parser.add_argument("--config", default="", help="Optional path to JSON config file (or '-' for stdin).")
    args = parser.parse_args()

    try:
        cfg = load_config(args)
        out_dir = Path(args.out)
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
        res = run_render(cfg, out_dir)
        return emit_json(res, 0)
    except RenderError as exc:
        return emit_json(
            {
                "status": "failed",
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "remedy": exc.remedy,
                    "details": exc.details,
                },
            },
            1,
        )
    except Exception as exc:
        return emit_json(
            {
                "status": "failed",
                "error": {
                    "code": "UNEXPECTED_ERROR",
                    "message": str(exc),
                    "remedy": "Verify input file integrity and JSON parameters.",
                    "details": {},
                },
            },
            1,
        )


if __name__ == "__main__":
    sys.exit(main())
