"""Agent 7 Tool: High-CTR Full-Bleed 9:16 Shorts Cover & 16:9 Long-Form Thumbnail Generator."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from src.tools.mechanistic_animator import (
    CYAN,
    ORANGE,
    RED,
    WHITE,
    YELLOW,
    MascotLibrary,
    draw_outlined_text,
)
from src.tools.video_renderer import FONT_BOLD_CANDIDATES, _pick_font


def extract_bg_frame(
    video_path: Path,
    timestamp_sec: float,
    out_jpg: Path,
    *,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{max(0.0, timestamp_sec):.2f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
            "-q:v",
            "2",
            str(out_jpg),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_jpg


def pick_best_video_frame_timestamp(video_path: Path, duration_sec: float) -> float:
    """Sample candidate timestamps and pick the sharpest, well-lit, high-contrast frame."""
    dur = max(1.0, float(duration_sec or 10.0))
    candidates = [
        round(dur * frac, 2)
        for frac in (0.12, 0.22, 0.35, 0.48, 0.62, 0.75)
        if dur * frac < max(0.5, dur - 0.5)
    ] or [min(1.0, dur * 0.25)]
    try:
        import cv2  # type: ignore
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return candidates[0]
        best_ts = candidates[0]
        best_score = -1.0
        for ts in candidates:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness = float(np.mean(gray))
            if brightness < 18.0 or brightness > 245.0:
                continue
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            contrast = float(np.std(gray))
            # Favor crisp, punchy, well-exposed mid-brightness frames
            exposure_bonus = 1.0 - abs(brightness - 115.0) / 140.0
            score = (sharpness * 0.45) + (contrast * 2.2) + (max(0.0, exposure_bonus) * 40.0)
            if score > best_score:
                best_score = score
                best_ts = ts
        cap.release()
        return best_ts
    except Exception:
        return candidates[min(1, len(candidates) - 1)]


def _fit_headline_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_size: int,
    min_size: int,
    max_w: int = 880,
    max_lines: int = 2,
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """Auto-shrink & wrap headline text so characters NEVER clip off canvas edges."""
    clean = " ".join((text or "").strip().split()).upper()
    if not clean:
        return _pick_font(FONT_BOLD_CANDIDATES, start_size), [""]

    for sz in range(start_size, min_size - 1, -4):
        fnt = _pick_font(FONT_BOLD_CANDIDATES, sz)
        if draw.textbbox((0, 0), clean, font=fnt)[2] <= max_w:
            return fnt, [clean]

    words = clean.split()
    for sz in range(start_size - 6, min_size - 1, -4):
        fnt = _pick_font(FONT_BOLD_CANDIDATES, sz)
        lines: list[str] = []
        cur = ""
        overflow = False
        for w in words:
            cand = f"{cur} {w}".strip()
            if draw.textbbox((0, 0), cand, font=fnt)[2] <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                if draw.textbbox((0, 0), w, font=fnt)[2] > max_w:
                    overflow = True
                    break
                cur = w
        if cur:
            lines.append(cur)
        if not overflow and len(lines) <= max_lines:
            return fnt, lines

    fnt = _pick_font(FONT_BOLD_CANDIDATES, min_size)
    mid = max(1, len(words) // 2)
    return fnt, [" ".join(words[:mid]), " ".join(words[mid:])]


def _apply_vertical_gradient(
    base: Image.Image,
    top_alpha: int = 185,
    mid_alpha: int = 20,
    bottom_alpha: int = 205,
    top_end_ratio: float = 0.42,
    bottom_start_ratio: float = 0.62,
) -> None:
    """Apply smooth full-bleed top/bottom readability scrim without boxes or muddy full blur."""
    w, h = base.size
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    top_end = int(h * top_end_ratio)
    bot_start = int(h * bottom_start_ratio)
    for y in range(h):
        if y < top_end:
            t = y / max(1, top_end)
            a = int(top_alpha * (1.0 - t) + mid_alpha * t)
        elif y > bot_start:
            t = (y - bot_start) / max(1, h - bot_start)
            a = int(mid_alpha * (1.0 - t) + bottom_alpha * t)
        else:
            a = mid_alpha
        gd.line([(0, y), (w, y)], fill=(6, 11, 22, a))
    base.alpha_composite(grad)


def _apply_horizontal_gradient(
    base: Image.Image,
    left_alpha: int = 235,
    right_alpha: int = 15,
    fade_end_ratio: float = 0.68,
) -> None:
    """Apply crisp left-to-right dark gradient scrim so right-side visual stays vivid."""
    w, h = base.size
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    fade_end = int(w * fade_end_ratio)
    for x in range(w):
        if x < fade_end:
            t = (x / max(1, fade_end)) ** 1.25
            a = int(left_alpha * (1.0 - t) + right_alpha * t)
        else:
            a = right_alpha
        gd.line([(x, 0), (x, h)], fill=(7, 12, 24, a))
    base.alpha_composite(grad)


def generate_cover_thumbnail(
    bg_video_path: Path,
    bg_timestamp_sec: float,
    headline_top: str,
    headline_main: str,
    badge_text: str,
    out_jpg: Path,
    mascots_dir: Optional[Path] = None,
    use_mascot: bool = False,
) -> str:
    """Create a full-bleed native 1080x1920 Shorts cover (zero empty bottom void, zero corner pills)."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    tmp_frame = out_jpg.with_name(f"_tmp_{out_jpg.stem}.jpg")
    extract_bg_frame(bg_video_path, bg_timestamp_sec, tmp_frame, width=1080, height=1920)

    raw_src = Image.open(tmp_frame).convert("RGB")
    tmp_frame.unlink(missing_ok=True)

    # Full-bleed crisp cinematic grade (no blur, no boxed center card, no empty 45% bottom gap)
    hero = ImageEnhance.Contrast(raw_src).enhance(1.22)
    hero = ImageEnhance.Color(hero).enhance(1.24)
    hero = ImageEnhance.Sharpness(hero).enhance(1.25)
    base = hero.convert("RGBA")

    _apply_vertical_gradient(
        base,
        top_alpha=205,
        mid_alpha=18,
        bottom_alpha=215,
        top_end_ratio=0.45,
        bottom_start_ratio=0.66,
    )

    draw = ImageDraw.Draw(base)

    # Minimal accent pill above headline (kept clean, NO @kimiabill top-left pill)
    badge_clean = (badge_text or "FAKTA SAINS").strip().upper()[:20]
    safe_cx = 505  # Slightly left-of-center to clear YouTube right action rail
    if badge_clean:
        b_font = _pick_font(FONT_BOLD_CANDIDATES, 28)
        bb = draw.textbbox((0, 0), badge_clean, font=b_font)
        bw = min(440, (bb[2] - bb[0]) + 48)
        draw.rounded_rectangle(
            [safe_cx - bw // 2, 305, safe_cx + bw // 2, 362],
            radius=28,
            fill=(255, 118, 28, 240),
        )
        draw_outlined_text(draw, (safe_cx, 333), badge_clean, b_font, fill=WHITE, stroke_w=3)

    # Bold full-width upper-center hook headline inside safe zone (left >= 64, right >= 148)
    f_top, lines_top = _fit_headline_lines(draw, headline_top, start_size=82, min_size=50, max_w=850, max_lines=2)
    f_main, lines_main = _fit_headline_lines(draw, headline_main, start_size=104, min_size=60, max_w=850, max_lines=2)

    cur_y = 435
    for ln in lines_top:
        draw_outlined_text(draw, (safe_cx, cur_y), ln, f_top, fill=WHITE, stroke_w=9)
        cur_y += int(f_top.size * 1.12)
    cur_y += 10
    for ln in lines_main:
        draw_outlined_text(draw, (safe_cx, cur_y), ln, f_main, fill=YELLOW, stroke_w=11)
        cur_y += int(f_main.size * 1.10)

    # Crisp gold-to-cyan kinetic bar grounding the hook headline
    bar_y = cur_y + 6
    draw.rounded_rectangle([safe_cx - 190, bar_y, safe_cx + 190, bar_y + 10], radius=5, fill=CYAN)
    draw.rounded_rectangle([safe_cx - 190, bar_y, safe_cx + 40, bar_y + 10], radius=5, fill=YELLOW)

    # Optional bottom safe-zone mascots ONLY when explicitly enabled
    if use_mascot and mascots_dir:
        lib = MascotLibrary(mascots_dir)
        lib.paste(base, "male_curious", center_x=270, bottom_y=1540, target_h=420, local_t=1.0, appear_at=0.0)
        lib.paste(base, "female_curious", center_x=800, bottom_y=1540, target_h=410, local_t=1.0, appear_at=0.0)

    out_rgb = base.convert("RGB")
    out_rgb.save(out_jpg, quality=92, optimize=True)
    return str(out_jpg)


def generate_longform_thumbnail_16x9(
    bg_source: Path | Image.Image,
    headline_line1: str,
    headline_line2: str,
    out_jpg: Path,
    *,
    tag_text: str = "",
    accent_color: tuple[int, int, int] = YELLOW,
    timestamp_sec: Optional[float] = None,
    duration_sec: float = 0.0,
) -> str:
    """Create a high-CTR full-bleed 1280x720 Long-Form thumbnail (2-4 giant words + crisp subject)."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(bg_source, Image.Image):
        raw_src = bg_source.convert("RGB")
    else:
        src_path = Path(bg_source)
        if src_path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            raw_src = Image.open(src_path).convert("RGB")
        else:
            ts = (
                float(timestamp_sec)
                if timestamp_sec is not None
                else pick_best_video_frame_timestamp(src_path, duration_sec)
            )
            tmp_frame = out_jpg.with_name(f"_tmp_{out_jpg.stem}.jpg")
            extract_bg_frame(src_path, ts, tmp_frame, width=1280, height=720)
            raw_src = Image.open(tmp_frame).convert("RGB")
            tmp_frame.unlink(missing_ok=True)

    # Cover-crop to exact 1280x720 keeping the visual punch sharp & vibrant
    sw, sh = raw_src.size
    target_ratio = 1280 / 720
    cur_ratio = sw / max(1, sh)
    if cur_ratio > target_ratio:
        new_w = int(sh * target_ratio)
        left = (sw - new_w) // 2
        raw_src = raw_src.crop((left, 0, left + new_w, sh))
    else:
        new_h = int(sw / target_ratio)
        top = (sh - new_h) // 2
        raw_src = raw_src.crop((0, top, sw, top + new_h))
    raw_src = raw_src.resize((1280, 720), Image.Resampling.LANCZOS)

    hero = ImageEnhance.Contrast(raw_src).enhance(1.26)
    hero = ImageEnhance.Color(hero).enhance(1.28)
    hero = ImageEnhance.Sharpness(hero).enhance(1.30)
    base = hero.convert("RGBA")

    # Directional left dark scrim keeps right hero subject crisp & high-contrast on mobile feeds
    _apply_horizontal_gradient(base, left_alpha=240, right_alpha=12, fade_end_ratio=0.72)

    # Subtle glowing edge highlight frame on left accent strip
    draw = ImageDraw.Draw(base)
    draw.rectangle([0, 0, 14, 720], fill=accent_color)

    # Optional crisp minimal tag (<= 22 chars) above headline
    tag_clean = (tag_text or "").strip().upper()[:22]
    y_start = 195
    if tag_clean:
        t_font = _pick_font(FONT_BOLD_CANDIDATES, 30)
        tb = draw.textbbox((0, 0), tag_clean, font=t_font)
        tw = (tb[2] - tb[0]) + 42
        draw.rounded_rectangle([62, 118, 62 + tw, 172], radius=10, fill=RED)
        draw.text((83, 128), tag_clean, font=t_font, fill=WHITE)
        y_start = 212

    # Giant left-aligned 2-part typography (2-4 words total, readable at 160px mobile width!)
    l1 = " ".join((headline_line1 or "").strip().split()).upper()
    l2 = " ".join((headline_line2 or "").strip().split()).upper()
    f1, lines1 = _fit_headline_lines(draw, l1, start_size=118, min_size=68, max_w=680, max_lines=2)
    f2, lines2 = _fit_headline_lines(draw, l2, start_size=126, min_size=72, max_w=680, max_lines=2)

    def _draw_left_stroked(txt: str, y_pos: int, fnt: ImageFont.FreeTypeFont, color: tuple[int, int, int]) -> None:
        # Soft drop shadow + thick dark outline for instant readability at small sizes
        draw.text((70, y_pos + 6), txt, font=fnt, fill=(0, 0, 0, 220))
        draw.text(
            (64, y_pos),
            txt,
            font=fnt,
            fill=color,
            stroke_width=10,
            stroke_fill=(8, 12, 22),
        )

    cy = y_start
    for ln in lines1:
        _draw_left_stroked(ln, cy, f1, WHITE)
        cy += int(f1.size * 1.08)
    cy += 10
    for ln in lines2:
        _draw_left_stroked(ln, cy, f2, accent_color)
        cy += int(f2.size * 1.08)

    # Punchy underline bar grounding the hero text
    draw.rounded_rectangle([64, min(650, cy + 12), 340, min(662, cy + 24)], radius=6, fill=accent_color)

    out_rgb = base.convert("RGB")
    out_rgb.save(out_jpg, quality=93, optimize=True)
    return str(out_jpg)
