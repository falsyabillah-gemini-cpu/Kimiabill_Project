"""Word-level speech transcription & ASS karaoke caption burn-in using faster-whisper."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional


def _extract_audio_wav(media_path: Path, wav_path: Path) -> bool:
    """Extract 16kHz mono PCM WAV for reliable Whisper speech recognition."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(media_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and wav_path.exists() and wav_path.stat().st_size > 1024


def transcribe_word_timings(
    media_path: Path,
    *,
    language: str = "id",
    model_size: str = "base",
    device: str = "cpu",
    compute_type: str = "int8",
) -> list[dict[str, Any]]:
    """Transcribe spoken audio into cleaned word-level timings [{word, start, end}]."""
    media = Path(media_path)
    if not media.exists():
        raise FileNotFoundError(f"Media file not found: {media}")

    from faster_whisper import WhisperModel

    model_name = (os.environ.get("WHISPER_MODEL_SIZE", "").strip() or model_size)
    model = WhisperModel(model_name, device=device, compute_type=compute_type)

    with tempfile.TemporaryDirectory(prefix="kimiabill_whisper_") as tmpdir:
        wav_path = Path(tmpdir) / "audio_16k.wav"
        source_audio = wav_path if _extract_audio_wav(media, wav_path) else media
        if source_audio == media:
            # Verify whether media actually contains an audio stream
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(media),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if "audio" not in (probe.stdout or "").lower():
                return []

        try:
            segments, _ = model.transcribe(
                str(source_audio),
                language=language,
                word_timestamps=True,
                vad_filter=True,
            )
            seg_list = list(segments)
        except Exception:
            segments, _ = model.transcribe(
                str(source_audio),
                language=language,
                word_timestamps=True,
                vad_filter=False,
            )
            seg_list = list(segments)

    words: list[dict[str, Any]] = []
    for seg in seg_list:
        for w in getattr(seg, "words", None) or []:
            text = str(getattr(w, "word", "") or "").strip()
            if not text:
                continue
            start = max(0.0, float(getattr(w, "start", 0.0) or 0.0))
            end = max(start + 0.08, float(getattr(w, "end", start + 0.12) or (start + 0.12)))
            words.append(
                {
                    "word": text,
                    "start": round(start, 3),
                    "end": round(end, 3),
                }
            )
    return words


def group_word_cues(
    words: list[dict[str, Any]],
    *,
    max_words: int = 3,
    max_chars: int = 24,
    max_gap_sec: float = 0.45,
) -> list[dict[str, Any]]:
    """Group sequential words into punchy 2-3 word vertical Shorts caption chunks."""
    chunks: list[dict[str, Any]] = []
    bucket: list[dict[str, Any]] = []

    def _flush() -> None:
        if not bucket:
            return
        chunks.append(
            {
                "start": float(bucket[0]["start"]),
                "end": float(bucket[-1]["end"]),
                "words": list(bucket),
            }
        )
        bucket.clear()

    for w in words:
        token = str(w.get("word") or "").strip()
        if not token:
            continue
        start = float(w.get("start") or 0.0)
        end = max(start + 0.08, float(w.get("end") or (start + 0.12)))
        norm = {"word": token, "start": start, "end": end}
        if bucket:
            prev_end = float(bucket[-1]["end"])
            joined_len = sum(len(item["word"]) + 1 for item in bucket) + len(token)
            if (
                len(bucket) >= max_words
                or joined_len > max_chars
                or (start - prev_end) > max_gap_sec
            ):
                _flush()
        bucket.append(norm)
        if token.endswith((".", "!", "?", ",")) and len(bucket) >= 2:
            _flush()
    _flush()
    return chunks


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs -= 100
    if s >= 60:
        m += 1
        s -= 60
    if m >= 60:
        h += 1
        m -= 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _fmt_srt_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms >= 1000:
        s += 1
        ms -= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", r"\{").replace("}", r"\}")


def build_karaoke_ass(
    words: list[dict[str, Any]],
    out_ass: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    margin_v: int = 470,
    margin_l: int = 64,
    margin_r: int = 148,
    font_size: int = 72,
) -> Path:
    """Write a safe-zone 9:16 ASS karaoke subtitle file highlighting each word in gold (#FFD633)."""
    chunks = group_word_cues(words)
    header = "\n".join(
        [
            "[Script Info]",
            "Title: Kimiabill Shorts Karaoke Captions",
            "ScriptType: v4.00+",
            f"PlayResX: {width}",
            f"PlayResY: {height}",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Karaoke,DejaVu Sans,{font_size},&H0033D6FF,&H00FFFFFF,&H00120A06,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,{margin_l},{margin_r},{margin_v},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for chunk in chunks:
        c_words = chunk["words"]
        c_start = float(chunk["start"])
        c_end = max(c_start + 0.12, float(chunk["end"]))
        parts: list[str] = []
        cursor = c_start
        for w in c_words:
            ws = max(cursor, float(w["start"]))
            we = max(ws + 0.06, float(w["end"]))
            lead_cs = max(0, int(round((ws - cursor) * 100)))
            word_cs = max(8, int(round((we - ws) * 100)))
            if lead_cs > 0:
                parts.append(f"{{\\k{lead_cs}}}")
            parts.append(f"{{\\kf{word_cs}}}{_escape_ass_text(w['word'].upper())}")
            cursor = we
        line_text = " ".join(parts)
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(c_start)},{_fmt_ass_time(c_end)},Karaoke,,0,0,0,,{line_text}"
        )

    out_ass = Path(out_ass)
    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n" + "\n".join(events) + "\n", encoding="utf-8")
    return out_ass


def extract_srt(words: list[dict[str, Any]], out_srt: Path) -> Path:
    """Export grouped SRT subtitle file from word timings."""
    chunks = group_word_cues(words)
    lines: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        text = " ".join(w["word"] for w in chunk["words"]).strip()
        lines.append(f"{idx}")
        lines.append(f"{_fmt_srt_time(chunk['start'])} --> {_fmt_srt_time(chunk['end'])}")
        lines.append(text)
        lines.append("")
    out_srt = Path(out_srt)
    out_srt.parent.mkdir(parents=True, exist_ok=True)
    out_srt.write_text("\n".join(lines), encoding="utf-8")
    return out_srt


def burn_karaoke_captions(
    video_path: Path,
    out_path: Path,
    *,
    language: str = "id",
    model_size: str = "base",
    words: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Transcribe (if needed) and burn safe-zone 9:16 ASS karaoke captions onto an MP4."""
    src = Path(video_path)
    dst = Path(out_path)
    if not src.exists():
        return {"ok": False, "reason": "input_missing", "word_count": 0}

    word_list = (
        words
        if words is not None
        else transcribe_word_timings(src, language=language, model_size=model_size)
    )
    if not word_list:
        return {"ok": False, "reason": "no_speech_detected", "word_count": 0}

    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kimiabill_ass_") as tmpdir:
        ass_path = Path(tmpdir) / "captions.ass"
        build_karaoke_ass(word_list, ass_path)
        ass_filter_arg = str(ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-vf",
                f"ass='{ass_filter_arg}'",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(dst),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not dst.exists() or dst.stat().st_size < 4096:
            return {
                "ok": False,
                "reason": f"ffmpeg_failed:{proc.returncode}",
                "stderr": (proc.stderr or "")[-300:],
                "word_count": len(word_list),
            }

    return {
        "ok": True,
        "output_path": str(dst),
        "word_count": len(word_list),
        "chunk_count": len(group_word_cues(word_list)),
    }


def main() -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Generate & burn Indonesian karaoke captions via faster-whisper")
    parser.add_argument("input", type=Path, help="Input MP4 path")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output captioned MP4 path")
    parser.add_argument("--lang", default="id", help="Whisper language code (default: id)")
    parser.add_argument("--model", default="base", help="Whisper model size (default: base)")
    args = parser.parse_args()

    res = burn_karaoke_captions(args.input, args.output, language=args.lang, model_size=args.model)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
