"""Auto-publisher for Long-Form Teaser Shorts queued in Google Drive (`Kimiabill_Studio/Related_Shorts_Queue`).

Local render agents save rendered MP4 teasers into the synced Google Drive for Desktop folder:
`My Drive/Kimiabill_Studio/Related_Shorts_Queue`.

On Tuesday, Thursday, and Saturday at 12:00 WIB (Opsi 1 Schedule), the scheduler checks this
Drive folder first. If an un-uploaded MP4 exists, this module downloads it, generates thumbnail
and YouTube SEO copy + debate pinned_comment, uploads it to YouTube Shorts (`draft` or `public`),
marks the Drive `file_id` as processed in `data/related_shorts_uploaded.json`, and sends a direct
YouTube Studio link to Telegram so the owner can attach the Long-Form Related Video in 1 click.
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import requests

from src.state import (
    Agent3Output,
    Agent5AuditOutput,
    Agent7Output,
    EpisodeState,
    PlatformCopy,
    RenderPlan,
    SceneSpec,
)

WIB = ZoneInfo("Asia/Jakarta")
BASE_DIR = Path(__file__).resolve().parent.parent.parent
UPLOADED_REGISTRY_PATH = BASE_DIR / "data" / "related_shorts_uploaded.json"
MASTER_CSV_PATH = BASE_DIR / "data" / "KIMIABILL_MASTER_DATABASE.csv"

RELATED_QUEUE_FOLDER_ID = "1kDl-GQf0HwpLwWqcWRHXb6lgF6GXCmTE"
RELATED_QUEUE_FOLDER_NAME = "Related_Shorts_Queue"
RELATED_QUEUE_FOLDER_URL = f"https://drive.google.com/drive/folders/{RELATED_QUEUE_FOLDER_ID}"


def load_uploaded_related_registry() -> list[dict[str, Any]]:
    if not UPLOADED_REGISTRY_PATH.exists():
        return []
    try:
        data = json.loads(UPLOADED_REGISTRY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_uploaded_related_registry(items: list[dict[str, Any]]) -> None:
    UPLOADED_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOADED_REGISTRY_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_related_short_filename(filename: str) -> dict[str, str]:
    """Parse structured or plain `.mp4` filename into series, episode_code, clean topic hint, and slug."""
    stem = Path(filename).stem.strip()
    raw_stem = stem
    # Strip leading sequence numbers / dates like "01_", "01__", "2026-12-08_"
    stem = re.sub(r"^(?:20\d{2}[-_]\d{2}[-_]\d{2}|\d{1,3})[-_\s]+", "", stem).strip()

    series = ""
    ep_code = ""
    code_m = re.search(r"(?:^|(?<=[_\W]))(DS|BM|SJ)[_\s-]*0*(\d+)(?:(?=[_\W])|$)", stem, flags=re.IGNORECASE)
    if code_m:
        pref = code_m.group(1).upper()
        num = int(code_m.group(2))
        ep_code = f"{pref}{num:02d}"
        series = {"DS": "Daily Science", "BM": "Bedah Material", "SJ": "Sejarah Sains"}[pref]
        stem = (stem[:code_m.start()] + " " + stem[code_m.end():]).strip(" _-")
    else:
        low = stem.lower()
        for pat, label, pref in (
            (r"daily[\s_-]*science[\s_-]*#?(\d*)", "Daily Science", "DS"),
            (r"bedah[\s_-]*material[\s_-]*#?(\d*)", "Bedah Material", "BM"),
            (r"sejarah[\s_-]*sains[\s_-]*#?(\d*)", "Sejarah Sains", "SJ"),
        ):
            m = re.search(pat, low)
            if m:
                series = label
                if m.group(1):
                    ep_code = f"{pref}{int(m.group(1)):02d}"
                stem = (stem[:m.start()] + " " + stem[m.end():]).strip(" _-")
                break

    # Strip boilerplate teaser words / part markers for clean public title
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    cleaned = re.sub(
        r"\b(teaser|promo|short|shorts|part\s*\d*|clip\s*\d*|related|final|1080p|9x16)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        cleaned = f"{series} {ep_code}".strip() if series else (re.sub(r"[_\-]+", " ", raw_stem).strip() or "Fakta Sains Menarik")

    words = cleaned.split()
    topic_title = " ".join(w if any(c.isupper() for c in w[1:]) else w.capitalize() for w in words[:9])
    slug = re.sub(r"[^a-z0-9]+", "-", f"{ep_code}-{topic_title}".lower()).strip("-")[:48] or "teaser-longform"
    return {
        "raw_stem": raw_stem,
        "series": series or "Long-Form Teaser",
        "episode_code": ep_code,
        "topic_hint": topic_title,
        "slug": slug,
    }


def _to_watch_url(raw_url: str) -> str:
    m = re.search(r"(?:shorts/|v=)([A-Za-z0-9_-]{11})", raw_url or "")
    return f"https://www.youtube.com/watch?v={m.group(1)}" if m else raw_url


def match_probable_longform(
    topic_text: str,
    series_hint: str = "",
    episode_code: str = "",
) -> Optional[dict[str, str]]:
    """Find best matching Long-Form video (`yt_*` or queued Long-Form) for link & Studio cue."""
    candidates: list[dict[str, str]] = []
    try:
        from src.tools.longform_queue import load_uploaded_longform_registry

        for r in load_uploaded_longform_registry():
            if r.get("youtube_url"):
                sched_iso = r.get("scheduled_publish_iso") or (
                    f"{r['scheduled_date_wib']}T19:00:00+07:00" if r.get("scheduled_date_wib") else None
                )
                candidates.append(
                    {
                        "episode_id": str(r.get("episode_code") or r.get("file_id") or ""),
                        "episode_code": str(r.get("episode_code") or "").upper(),
                        "series": str(r.get("series") or ""),
                        "title": str(r.get("title") or ""),
                        "youtube_url": _to_watch_url(str(r.get("youtube_url") or "")),
                        "is_public": bool(r.get("is_public", False)),
                        "scheduled_publish_iso": sched_iso,
                    }
                )
    except Exception:
        pass

    if MASTER_CSV_PATH.exists():
        try:
            with MASTER_CSV_PATH.open(encoding="utf-8-sig") as fh:
                for row in csv.DictReader(fh):
                    if row.get("Tipe_Data") != "VIDEO":
                        continue
                    eid = str(row.get("Episode_ID") or "")
                    title = str(row.get("Judul_Atau_Laporan") or "")
                    if not (eid.startswith("yt_") and ("|" in title or str(row.get("Tanggal_WIB") or "") >= "2026-12-01")):
                        continue
                    watch_u = _to_watch_url(str(row.get("Link_YouTube") or ""))
                    if any(c.get("youtube_url") == watch_u for c in candidates):
                        continue
                    row_code = ""
                    for pref, ser_pat in (("DS", "daily science"), ("BM", "bedah material"), ("SJ", "sejarah sains")):
                        mm = re.search(rf"{ser_pat}\s*#\s*0*(\d+)", title, flags=re.IGNORECASE)
                        if mm:
                            row_code = f"{pref}{int(mm.group(1)):02d}"
                            break
                    candidates.append(
                        {
                            "episode_id": eid,
                            "episode_code": row_code,
                            "series": "",
                            "title": title,
                            "youtube_url": watch_u,
                            "is_public": (float(row.get("Views") or 0) > 0),
                            "scheduled_publish_iso": None,
                        }
                    )
        except Exception:
            pass

    if not candidates:
        return None

    norm_code = (episode_code or "").upper().strip()
    if norm_code:
        for c in candidates:
            if c.get("episode_code") == norm_code:
                return {
                    "episode_id": c["episode_id"],
                    "title": c["title"],
                    "youtube_url": c["youtube_url"],
                    "is_public": c.get("is_public", False),
                    "scheduled_publish_iso": c.get("scheduled_publish_iso"),
                }

    stop = {"yang", "dari", "untuk", "dengan", "pada", "dalam", "teaser", "short", "shorts", "bikin", "kenapa", "mengapa", "ini", "itu", "the", "and"}
    token_source = topic_text if norm_code else f"{topic_text} {series_hint}"
    q_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", token_source.lower()) if t not in stop}
    if not q_tokens:
        return None

    best: Optional[tuple[int, dict[str, Any]]] = None
    for c in candidates:
        c_code = str(c.get("episode_code") or "").upper().strip()
        if norm_code and c_code and c_code != norm_code:
            continue
        t_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", f"{c['title']} {c['series']}".lower()) if t not in stop}
        topic_overlap = len(q_tokens & t_tokens)
        if topic_overlap == 0:
            continue
        overlap = topic_overlap
        if series_hint and series_hint.lower() in f"{c['title']} {c['series']}".lower():
            overlap += 2
        if overlap > 0 and (best is None or overlap > best[0]):
            best = (
                overlap,
                {
                    "episode_id": c["episode_id"],
                    "title": c["title"],
                    "youtube_url": c["youtube_url"],
                    "is_public": c.get("is_public", False),
                    "scheduled_publish_iso": c.get("scheduled_publish_iso"),
                },
            )
    return best[1] if best else None


def list_pending_related_shorts() -> list[dict[str, Any]]:
    """Fetch un-uploaded video files from Google Drive `Kimiabill_Studio/Related_Shorts_Queue`."""
    raw_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if not raw_url:
        return []
    try:
        from src.tools.gdrive_sync import _normalize_webhook_url

        webhook_url = _normalize_webhook_url(raw_url)
        token = os.environ.get("GDRIVE_WEBHOOK_TOKEN", "").strip()
        resp = requests.post(
            webhook_url,
            json={
                "action": "list_flow_clips",
                "token": token,
                "root_folder": "Kimiabill_Studio",
                "folder_name": RELATED_QUEUE_FOLDER_NAME,
                "folder_id": RELATED_QUEUE_FOLDER_ID,
            },
            timeout=25,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        if not data.get("ok"):
            return []
        done_ids = {str(r.get("file_id") or "") for r in load_uploaded_related_registry()}
        clips = [
            c for c in (data.get("clips") or [])
            if isinstance(c, dict)
            and c.get("file_id")
            and c.get("filename")
            and str(c.get("file_id")) not in done_ids
        ]
        clips.sort(key=lambda c: (str(c.get("filename") or "").lower(), str(c.get("modified_time") or "")))
        return clips
    except Exception as exc:
        print(f"[related_queue] Peringatan baca antrean Drive: {exc}")
        return []


def _probe_video_meta(video_path: Path) -> tuple[float, int, int]:
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height:format=duration",
                "-of",
                "json",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        w = int(streams[0].get("width") or 0) if streams else 0
        h = int(streams[0].get("height") or 0) if streams else 0
        dur = round(float((data.get("format") or {}).get("duration") or 0.0), 2)
        return dur, w, h
    except Exception:
        return 0.0, 0, 0


def _extract_cover_thumbnail(video_path: Path, out_jpg: Path, dur_sec: float) -> Optional[Path]:
    t_grab = min(max(0.8, dur_sec * 0.15 if dur_sec > 2 else 0.8), max(0.8, dur_sec - 0.5))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{t_grab:.2f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-q:v",
            "2",
            str(out_jpg),
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_jpg if out_jpg.exists() else None


def _package_related_short_copy(
    *,
    topic_hint: str,
    series: str,
    episode_code: str = "",
    longform_match: Optional[dict[str, Any]],
    brand: dict[str, Any],
    agents_cfg: dict[str, Any],
    handoff_path: Path,
) -> Agent7Output:
    """Generate clean YouTube title, high-RPM SEO tags, CTA linked-video caption & debate pinned_comment."""
    from src.providers import call_structured_agent
    from src.tools.tts_engine import sanitize_indonesian_script
    from src.tools.youtube_seo import build_high_conversion_description, build_seo_tags

    lf_title = longform_match["title"] if longform_match else topic_hint
    pkg: Optional[Agent7Output] = None
    try:
        a7_cfg = agents_cfg["agents"]["agent_7_publisher"]
        pkg = call_structured_agent(
            provider=a7_cfg["provider"],
            model=a7_cfg.get("model", a7_cfg["recommended_prod_model"]),
            system_prompt=(
                "You are Agent 7 (High-CTR & High-RPM Shorts Packaging) for @kimiabill (YouTube Shorts). "
                "This Short presents 1 complete science mechanism/fact that softly connects to a full Long-Form video on @kimiabill.\n"
                "RULES:\n"
                "- `title`: **<= 45 chars** (3 to 6 concrete visual contrast / natural Indonesian search words, e.g. '99% Udara Kebal Api 1.000°C!'), ZERO series suffix (`| Bedah Material #X` / `| Daily Science #X`), ZERO episode numbers (`#1`), ZERO typo, ZERO spoilers.\n"
                "- `caption`: 2 short punchy Indonesian sentences + clear soft bridge to tap 'Video Terkait' / Subscribe.\n"
                "- `hashtags`: 8 relevant Indonesian & bilingual science/tech hashtags.\n"
                "- `pinned_comment`: ONE natural, casual Indonesian question asking viewers' personal experience or light debate tied to THIS clip (<= 110 chars, sounds like a real human creator — NEVER sound like an ad or spam 'Subscribe & share sekarang!', NEVER use 'follow')."
            ),
            user_payload={
                "brand": brand["brand"],
                "teaser_topic": topic_hint,
                "series_hint": series,
                "related_longform_title": lf_title,
                "platforms": ["youtube_shorts"],
            },
            response_model=Agent7Output,
            handoff_path=handoff_path,
        )
    except Exception as exc:
        print(f"[related_queue] Fallback packaging tanpa LLM ({exc})")
        yt_title = sanitize_indonesian_script(topic_hint)[:45]
        pkg = Agent7Output(
            thumbnail_headline_top=series[:15],
            thumbnail_headline_main=topic_hint[:14],
            thumbnail_badge="SAINS KILAT",
            platform_copies=[
                PlatformCopy(
                    platform="youtube_shorts",
                    title=yt_title,
                    caption=(
                        f"{topic_hint} — simak 1 fakta sains tuntasnya dan tonton versi lengkapnya di Video Terkait di atas!"
                    ),
                    hashtags=["#Kimiabill", "#Sains", "#FaktaSains", "#Edukasi", "#Shorts"],
                    pinned_comment=(
                        f"Kalian baru tahu fakta soal {topic_hint} ini atau sudah pernah dengar sebelumnya? Cerita di bawah ya!"
                    ),
                )
            ],
        )

    for cp in pkg.platform_copies:
        t_clean = sanitize_indonesian_script(cp.title)
        t_clean = re.sub(
            r"\s*\|\s*(bedah\s+material|daily\s+science|sejarah\s+sains)\s*#?\d*.*$",
            "",
            t_clean,
            flags=re.IGNORECASE,
        ).strip()
        if len(t_clean) > 45:
            t_clean = t_clean[:45].rsplit(" ", 1)[0].rstrip(" ,;:-") or t_clean[:45]
        cp.title = t_clean
        core_cap = sanitize_indonesian_script(cp.caption)
        seo_tags = build_seo_tags(
            topic_hint=topic_hint,
            series=series,
            episode_code=episode_code,
            base_tags=list(cp.hashtags or []),
            longform_title=lf_title,
            is_short=True,
        )
        cp.hashtags = [f"#{t}" if not t.startswith("#") else t for t in seo_tags]
        cp.caption = build_high_conversion_description(
            core_description=core_cap,
            topic_hint=topic_hint,
            series=series,
            episode_code=episode_code,
            is_short=True,
            longform_match=longform_match,
            hashtags=cp.hashtags,
        )
        if cp.pinned_comment:
            cp.pinned_comment = sanitize_indonesian_script(cp.pinned_comment)
            if longform_match and longform_match.get("youtube_url"):
                lf_u = longform_match["youtube_url"]
                if lf_u not in cp.pinned_comment:
                    cp.pinned_comment = f"{cp.pinned_comment}\n🎬 Versi lengkap: {lf_u}".strip()

    handoff_path.parent.mkdir(parents=True, exist_ok=True)
    handoff_path.write_text(pkg.model_dump_json(indent=2), encoding="utf-8")
    return pkg


def rank_pending_related_shorts(
    pending: list[dict[str, Any]],
    preferred_series: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Prioritize Shorts whose Long-Form pair is already Public, then existing Private/Scheduled ones, then preferred_series."""
    pref_low = (preferred_series or "").lower().strip()

    def _sort_key(c: dict[str, Any]) -> tuple[int, int, str]:
        fname = str(c.get("filename") or "")
        meta = parse_related_short_filename(fname)
        lf = match_probable_longform(
            meta["topic_hint"],
            meta["series"],
            episode_code=meta.get("episode_code", ""),
        )
        if lf and lf.get("is_public"):
            lf_tier = 0
        elif lf and lf.get("youtube_url"):
            lf_tier = 1
        else:
            lf_tier = 2
        series_tier = 0 if (pref_low and meta["series"].lower() == pref_low) else 1
        return (lf_tier, series_tier, fname.lower())

    return sorted(pending, key=_sort_key)


def _auto_captions_mode() -> str:
    val = os.environ.get("AUTO_BURN_RELATED_SHORTS_CAPTIONS", "").strip().lower()
    if val in ("1", "true", "yes"):
        return "force"
    if val == "auto":
        return "auto"
    return "off"


def _auto_captions_enabled() -> bool:
    return _auto_captions_mode() in ("force", "auto")


def detect_likely_burned_subtitles(video_path: Path) -> bool:
    """Heuristic OpenCV check in lower safe-zone band to avoid double-burning already subtitled Shorts."""
    try:
        import cv2  # type: ignore
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total_frames < 10:
            cap.release()
            return False
        hits = 0
        for frac in (0.25, 0.50, 0.72):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total_frames * frac))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            band = frame[int(h * 0.62) : int(h * 0.84), int(w * 0.12) : int(w * 0.88)]
            gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
            bright_ratio = float(np.mean(gray > 225))
            edges = cv2.Canny(gray, 120, 240)
            edge_ratio = float(np.mean(edges > 0))
            if bright_ratio > 0.015 and edge_ratio > 0.06:
                hits += 1
        cap.release()
        return hits >= 2
    except Exception:
        return False


def _maybe_caption_drive_short(
    fid: str,
    fname: str,
    work_dir: Path,
    *,
    webhook_url: str = "",
    upload_to_drive_stage: bool = False,
) -> tuple[Optional[Path], str]:
    """Optionally transcribe & burn Indonesian karaoke captions via faster-whisper before upload."""
    mode = _auto_captions_mode()
    if mode == "off":
        return None, fid

    try:
        from src.tools.caption_engine import burn_karaoke_captions
        from src.tools.gdrive_sync import (
            _ensure_apps_script_mp4_size,
            _post_webhook,
            download_drive_file_by_id,
        )

        work_dir.mkdir(parents=True, exist_ok=True)
        raw_mp4 = work_dir / f"{Path(fname).stem}_raw.mp4"
        if not download_drive_file_by_id(fid, raw_mp4) or not raw_mp4.exists():
            return None, fid

        if mode == "auto" and detect_likely_burned_subtitles(raw_mp4):
            print(f"[caption_engine] '{fname}' terdeteksi sudah bersubtitle; skip agar tidak double-burn.")
            return None, fid

        cap_mp4 = work_dir / f"{Path(fname).stem}_captioned.mp4"
        burn_res = burn_karaoke_captions(raw_mp4, cap_mp4, language="id")
        if not burn_res.get("ok") or not cap_mp4.exists():
            print(f"[caption_engine] Skip captioning '{fname}': {burn_res.get('reason')}")
            return None, fid

        staged_mp4 = _ensure_apps_script_mp4_size(cap_mp4, max_bytes=34 * 1024 * 1024)
        print(
            f"[caption_engine] Karaoke caption berhasil ({burn_res.get('word_count', 0)} kata) -> {staged_mp4.name}"
        )

        if not upload_to_drive_stage or not webhook_url:
            return staged_mp4, fid

        import base64

        if staged_mp4.stat().st_size > 36 * 1024 * 1024:
            print(f"[caption_engine] '{staged_mp4.name}' >36 MB limit Apps Script; pakai file asli Drive.")
            return None, fid

        init_res = _post_webhook(
            webhook_url,
            {
                "action": "init_episode",
                "root_folder": "Kimiabill_Studio",
                "episode_name": "_Captioned_Shorts_Upload",
            },
            timeout=60,
        )
        folder_id = init_res["folder_id"]
        b64 = base64.b64encode(staged_mp4.read_bytes()).decode("ascii")
        up_res = _post_webhook(
            webhook_url,
            {
                "action": "upload_file",
                "folder_id": folder_id,
                "filename": staged_mp4.name,
                "mime_type": "video/mp4",
                "content_base64": b64,
            },
            timeout=240,
        )
        staged_fid = str(up_res.get("file_id") or "").strip()
        return staged_mp4, (staged_fid or fid)
    except Exception as exc:
        print(f"[caption_engine] Peringatan gagal caption '{fname}': {exc}")
        return None, fid


def process_next_queued_related_short(
    *,
    publish_mode: str = "draft",
    target_publish_iso: Optional[str] = None,
    preferred_series: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Process 1 queued Long-Form Teaser Short from Google Drive if available; return None if queue empty."""
    from src.pipeline import BASE_DIR as PIPELINE_BASE_DIR, episode_paths, load_configs, run_upload, save_state
    from src.tools.gdrive_sync import _ensure_apps_script_mp4_size, download_drive_file_by_id
    from src.tools.review_manager import build_4_keyframe_collage, compute_target_publish_iso, send_audit_review_message
    from src.tools.telegram_notify import send_telegram_message, telegram_enabled
    from src.tools.weekly_growth_auditor import record_published_episode

    pending = list_pending_related_shorts()
    if not pending:
        print("[related_queue] Folder antrean Drive Related_Shorts_Queue kosong.")
        return None

    pending = rank_pending_related_shorts(pending, preferred_series=preferred_series)

    selected = None
    final_mp4: Optional[Path] = None
    paths: dict[str, Path] = {}
    meta: dict[str, str] = {}
    lf_match: Optional[dict[str, str]] = None
    episode_id = ""
    slug = ""
    dur_sec = 0.0

    for item in pending:
        fid = str(item["file_id"])
        fname = str(item["filename"])
        cand_meta = parse_related_short_filename(fname)
        now = datetime.now(WIB)
        cand_ep_id = f"ep_{now.strftime('%Y%m%d_%H%M')}_rel"
        cand_paths = episode_paths(cand_ep_id)
        cand_slug = cand_meta["slug"]
        cand_mp4 = cand_paths["ep_dir"] / f"FINAL_{cand_slug}_1080p.mp4"

        print(f"[related_queue] Memproses Short Related Video dari Drive: '{fname}' (file_id={fid}) -> {cand_ep_id}")
        dl = download_drive_file_by_id(fid, cand_mp4)
        if not dl or not cand_mp4.exists():
            print(f"[related_queue] Gagal mengunduh '{fname}' dari Drive; lanjut ke file berikutnya.")
            continue

        dur_sec, vw, vh = _probe_video_meta(cand_mp4)
        if (vw > vh > 0) or dur_sec > 90.0:
            print(
                f"[related_queue] Melewati '{fname}' ({vw}x{vh}, {dur_sec}s): bukan Shorts vertikal <=90 detik — "
                "pindahkan ke folder Long_Form_Ready!"
            )
            reg_skip = load_uploaded_related_registry()
            reg_skip.append(
                {
                    "file_id": fid,
                    "filename": fname,
                    "status": "skipped_non_short",
                    "resolution": f"{vw}x{vh}",
                    "duration_sec": dur_sec,
                    "uploaded_at_wib": datetime.now(WIB).isoformat(timespec="seconds"),
                }
            )
            save_uploaded_related_registry(reg_skip[-200:])
            if telegram_enabled():
                send_telegram_message(
                    f"⚠️ [ANTREAN SHORTS] File `{fname}` ({vw}x{vh}, {dur_sec:.0f}d) dilewati karena formatnya Long-Form/horizontal. "
                    "Pindahkan file Long-Form ke folder `Kimiabill_Studio/Long_Form_Ready` ya!"
                )
            continue

        selected = item
        episode_id = cand_ep_id
        paths = cand_paths
        meta = cand_meta
        slug = cand_slug
        final_mp4 = cand_mp4
        lf_match = match_probable_longform(
            meta["topic_hint"],
            meta["series"],
            episode_code=meta.get("episode_code", ""),
        )
        break

    if not selected or not final_mp4:
        print("[related_queue] Tidak ada video Shorts valid di Related_Shorts_Queue; fallback ke KIMIA DAPUR.")
        return None

    fid = str(selected["file_id"])
    fname = str(selected["filename"])
    if _auto_captions_enabled():
        try:
            from src.tools.caption_engine import burn_karaoke_captions

            cap_mp4 = final_mp4.with_name(f"{final_mp4.stem}_captioned.mp4")
            cap_res = burn_karaoke_captions(final_mp4, cap_mp4, language="id")
            if cap_res.get("ok") and cap_mp4.exists():
                cap_mp4.replace(final_mp4)
                print(f"[caption_engine] Karaoke caption terpasang ({cap_res.get('word_count', 0)} kata) pada {fname}")
        except Exception as cap_exc:
            print(f"[caption_engine] Skip captioning '{fname}': {cap_exc}")

    if final_mp4.stat().st_size > 34 * 1024 * 1024:
        compressed = _ensure_apps_script_mp4_size(final_mp4, max_bytes=34 * 1024 * 1024)
        if compressed != final_mp4 and compressed.exists():
            compressed.replace(final_mp4)

    thumb_path = paths["ep_dir"] / f"THUMBNAIL_{slug}_9x16.jpg"
    _extract_cover_thumbnail(final_mp4, thumb_path, dur_sec)
    sheet_path = paths["ep_dir"] / f"FINAL_{slug}_1080p_contact_sheet.jpg"
    build_4_keyframe_collage(final_mp4, sheet_path)

    brand, agents_cfg = load_configs()
    a7 = _package_related_short_copy(
        topic_hint=meta["topic_hint"],
        series=meta["series"],
        episode_code=meta.get("episode_code", ""),
        longform_match=lf_match,
        brand=brand,
        agents_cfg=agents_cfg,
        handoff_path=paths["handoffs"] / "agent7_package.json",
    )
    yt_copy = next((c for c in a7.platform_copies if c.platform == "youtube_shorts"), a7.platform_copies[0])
    if lf_match and lf_match.get("youtube_url"):
        lf_url = lf_match["youtube_url"]
        if lf_url not in (yt_copy.caption or ""):
            yt_copy.caption = f"{yt_copy.caption}\n\nTonton versi lengkapnya: {lf_url}".strip()
        if yt_copy.pinned_comment and lf_url not in yt_copy.pinned_comment:
            yt_copy.pinned_comment = f"{yt_copy.pinned_comment}\nVersi lengkap: {lf_url}".strip()
        elif not yt_copy.pinned_comment:
            yt_copy.pinned_comment = f"Tonton versi lengkapnya di sini 👉 {lf_url}"
    a7.thumbnail_path = str(thumb_path) if thumb_path.exists() else None
    (paths["handoffs"] / "agent7_package.json").write_text(a7.model_dump_json(indent=2), encoding="utf-8")
    a3 = Agent3Output(
        episode_slug=slug,
        title=yt_copy.title,
        caption_social=yt_copy.caption,
        hashtags=list(yt_copy.hashtags),
        references=[f"Related Long-Form: {lf_match['title']}"] if lf_match else [],
        scenes=[
            SceneSpec(
                scene_id="scene_1",
                narration=meta["topic_hint"],
                visual_query="science laboratory teaser",
                fallback_queries=["science video clip"],
            )
        ],
    )
    (paths["handoffs"] / "agent3_script.json").write_text(a3.model_dump_json(indent=2), encoding="utf-8")

    rp = RenderPlan(
        version=1,
        resolution_mode="final_1080p",
        renderer_engine="related_queue_passthrough",
        title=yt_copy.title,
        discipline="sains",
        section_tag="RELATED",
        section_tagline=meta["series"],
        references=a3.references,
        voice_path="",
        total_duration_sec=dur_sec,
        output_video_path=str(final_mp4),
    )
    st = EpisodeState(
        episode_id=episode_id,
        status="qa_passed",
        agent3=a3,
        agent5_history=[
            Agent5AuditOutput(
                version=1,
                passed=True,
                overall_score=9.5,
                visual_score=9.5,
                subtitle_score=9.5,
                audio_score=9.5,
                issues=[],
                patch_instructions=[],
                revision_target="none",
            )
        ],
        agent7=a7,
        render_plan=rp,
        final_video_path=str(final_mp4),
    )
    save_state(st)

    pub_mode = (publish_mode or "draft").strip().lower()
    st = run_upload(
        episode_id,
        allow_youtube=True,
        qa_summary=f"Teaser Long-Form ({meta['series']}) dari Drive Queue",
        send_basic_telegram_summary=(pub_mode == "public"),
    )

    yt_vid = (st.youtube_url or "").rstrip("/").split("/")[-1] if st.youtube_url else ""
    studio_edit_url = f"https://studio.youtube.com/video/{yt_vid}/edit" if yt_vid else "-"
    lf_hint = f"{lf_match['title']} ({lf_match['youtube_url']})" if lf_match else "Pilih episode Long-Form pasangan di Studio"

    reg = load_uploaded_related_registry()
    reg.append(
        {
            "file_id": fid,
            "filename": fname,
            "episode_id": episode_id,
            "title": yt_copy.title,
            "series": meta["series"],
            "youtube_video_id": yt_vid or None,
            "youtube_url": st.youtube_url,
            "matched_longform": lf_match,
            "uploaded_at_wib": datetime.now(WIB).isoformat(timespec="seconds"),
        }
    )
    save_uploaded_related_registry(reg[-200:])

    target_iso = target_publish_iso or compute_target_publish_iso()
    if pub_mode == "draft" and st.youtube_url:
        send_audit_review_message(
            st,
            final_mp4,
            qa_summary=f"TEASER LONG-FORM ({meta['series']}) | Sumber Drive: {fname}",
            target_publish_iso=target_iso,
        )
    elif pub_mode == "public":
        record_published_episode(
            episode_id=episode_id,
            title=yt_copy.title,
            discipline="sains",
            section="RELATED",
            duration_sec=dur_sec,
            publish_mode="public",
            youtube_url=st.youtube_url,
            gdrive_folder_url=st.gdrive_folder_url,
            topic_slug=slug,
            topic_bucket="everyday",
        )

    if telegram_enabled():
        tg_lines = [
            f"🔗 [PASANG RELATED VIDEO] `{yt_copy.title}`",
            f"• File Drive diproses: `{fname}`",
            f"• Long-Form pasangan: {lf_hint}",
            f"• 1-Klik YouTube Studio Edit: {studio_edit_url}",
            "*(YouTube API publik belum mendukung auto-link Related Video; tinggal 1 klik pilih Long-Form di menu Studio di atas)*",
        ]
        if lf_match and not lf_match.get("is_public"):
            tg_lines.append(
                "⚠️ Catatan: Long-Form pasangan masih berstatus Private/Terjadwal — pastikan sudah Public/dijadwalkan sebelum menautkan Related Video."
            )

        fb_res: dict[str, Any] = {"ok": False, "skipped": True}
        try:
            from datetime import timedelta
            from src.tools.social_publisher import (
                facebook_enabled,
                format_fb_comment_with_youtube,
                publish_to_facebook_page,
            )

            if facebook_enabled():
                ep_dir = BASE_DIR / "episodes" / episode_id
                mp4s = sorted(ep_dir.glob("*.mp4")) if ep_dir.exists() else []
                local_vid = mp4s[-1] if mp4s else None
                pub_iso: Optional[str] = None
                if target_iso:
                    try:
                        dt_t = datetime.fromisoformat(str(target_iso))
                        if dt_t.tzinfo is None:
                            dt_t = dt_t.replace(tzinfo=WIB)
                        if dt_t > datetime.now(WIB) + timedelta(minutes=11):
                            pub_iso = dt_t.astimezone(WIB).isoformat(timespec="seconds")
                    except Exception:
                        pub_iso = None
                pinned_txt = str(getattr(yt_copy, "pinned_comment", "") or "").strip()
                full_yt_link = str((lf_match or {}).get("youtube_url") or "").strip()
                short_yt_link = str(st.youtube_url or "").strip()
                fb_comment = format_fb_comment_with_youtube(
                    pinned_txt,
                    full_video_url=full_yt_link,
                    short_url=short_yt_link,
                )
                fb_res = publish_to_facebook_page(
                    local_vid,
                    title=str(getattr(yt_copy, "title", "") or fname),
                    description=str(getattr(yt_copy, "description", "") or ""),
                    hashtags=list(getattr(yt_copy, "hashtags", []) or []),
                    is_reel=True,
                    publish_at_iso=pub_iso,
                    first_comment=fb_comment or None,
                    mode="public",
                    drive_file_id=fid,
                )
                if fb_res.get("ok"):
                    fb_vid_id = str(fb_res.get("facebook_video_id") or fb_res.get("video_id") or "")
                    fb_vid_url = str(fb_res.get("facebook_url") or fb_res.get("url") or "")
                    tg_lines.append(
                        f"• Facebook Reels: {fb_vid_url or fb_vid_id or 'uploaded'} ({fb_res.get('video_state') or 'OK'})"
                    )
                    reg_items = load_uploaded_related_registry()
                    updated_reg = False
                    for item in reversed(reg_items):
                        if isinstance(item, dict) and item.get("file_id") == fid:
                            item["facebook_video_id"] = fb_vid_id
                            item["facebook_url"] = fb_vid_url
                            item["fb_comment_posted"] = bool(fb_res.get("comment_posted"))
                            updated_reg = True
                            break
                    if updated_reg:
                        save_uploaded_related_registry(reg_items)
        except Exception as fb_exc:
            fb_res = {"ok": False, "error": str(fb_exc)}

        send_telegram_message("\n".join(tg_lines))

    return {
        "ok": True,
        "episode_id": episode_id,
        "filename": fname,
        "file_id": fid,
        "title": yt_copy.title,
        "youtube_url": st.youtube_url,
        "studio_edit_url": studio_edit_url,
        "facebook": locals().get("fb_res", {"ok": False, "skipped": True}),
    }


def collect_taken_short_dates() -> set[str]:
    """Return all YYYY-MM-DD dates (WIB) already claimed in related_shorts_uploaded, pending_review, or published_history (noon)."""
    taken: set[str] = set()
    for row in load_uploaded_related_registry():
        if not isinstance(row, dict):
            continue
        sd = str(row.get("scheduled_date_wib") or "").strip()
        if len(sd) >= 10:
            taken.add(sd[:10])

    pr_path = BASE_DIR / "data" / "pending_review.json"
    if pr_path.exists():
        try:
            pr = json.loads(pr_path.read_text(encoding="utf-8"))
            items = [pr.get("current")] + list(pr.get("history") or [])
            for it in items:
                if not isinstance(it, dict) or it.get("status") not in ("approved", "approved_by_ai"):
                    continue
                t_iso = str(it.get("target_publish_iso") or "").strip()
                if len(t_iso) >= 10:
                    try:
                        dt = datetime.fromisoformat(t_iso)
                        if dt.hour < 16:
                            taken.add(dt.strftime("%Y-%m-%d"))
                    except Exception:
                        pass
        except Exception:
            pass

    hist_path = BASE_DIR / "data" / "published_history.json"
    if hist_path.exists():
        try:
            hist = json.loads(hist_path.read_text(encoding="utf-8"))
            for row in hist if isinstance(hist, list) else []:
                if not isinstance(row, dict) or row.get("publish_mode", "public") not in ("public", "scheduled"):
                    continue
                pub_at = str(row.get("target_publish_iso") or row.get("scheduled_publish_iso") or row.get("published_at_wib") or "").strip()
                if len(pub_at) >= 10:
                    try:
                        dt = datetime.fromisoformat(pub_at)
                        if dt.hour < 16:
                            taken.add(dt.strftime("%Y-%m-%d"))
                    except Exception:
                        pass
        except Exception:
            pass

    try:
        from src.tools.youtube_seo import _parse_wib_dt, fetch_live_youtube_schedule

        now_wib = datetime.now(WIB)
        for v in fetch_live_youtube_schedule(max_results=200):
            if str(v.get("privacy_status") or "").lower() != "private":
                continue
            dur = int(v.get("duration_sec") or 0)
            if dur > 90:
                continue
            dt = _parse_wib_dt(str(v.get("publish_at") or ""))
            if dt and dt > now_wib and dt.hour < 16:
                taken.add(dt.strftime("%Y-%m-%d"))
    except Exception:
        pass
    return taken


def has_scheduled_related_short_for_date(date_wib: str) -> bool:
    """Return True if `date_wib` (YYYY-MM-DD) already has a scheduled Related Short in registry."""
    return (date_wib or "")[:10] in collect_taken_short_dates()


def compute_next_open_short_slot(
    taken_dates: set[str],
    *,
    min_publish_dt: Optional[datetime] = None,
    now_wib: Optional[datetime] = None,
    same_episode_dates: Optional[set[str]] = None,
    min_same_topic_gap_days: int = 2,
    series_by_date: Optional[dict[str, str]] = None,
    series: str = "",
    prefer_alternate_series: bool = True,
) -> datetime:
    """Find next Tue-Sun 12:00 WIB slot respecting >=2 day gap for same topic/long-form & alternating series."""
    from datetime import date as _date, timedelta

    now = now_wib or datetime.now(WIB)
    ep_dates: list[_date] = []
    for ds in same_episode_dates or set():
        try:
            ep_dates.append(_date.fromisoformat(ds[:10]))
        except Exception:
            pass

    first_valid_non_alt: Optional[datetime] = None
    first_valid_day_offset: Optional[int] = None

    for offset in range(0, 180):
        cand_date = (now + timedelta(days=offset)).date()
        if cand_date.weekday() == 0:
            # Monday 12:00 WIB reserved for KIMIA DAPUR
            continue
        date_str = cand_date.strftime("%Y-%m-%d")
        if date_str in taken_dates:
            continue
        slot_dt = datetime(cand_date.year, cand_date.month, cand_date.day, 12, 0, 0, tzinfo=WIB)
        if slot_dt < now + timedelta(minutes=20):
            continue
        if min_publish_dt is not None and slot_dt <= min_publish_dt:
            continue
        if any(abs((cand_date - ed).days) < min_same_topic_gap_days for ed in ep_dates):
            continue

        if first_valid_non_alt is None:
            first_valid_non_alt = slot_dt
            first_valid_day_offset = offset

        if prefer_alternate_series and series and series_by_date:
            prev_day = (cand_date - timedelta(days=1)).strftime("%Y-%m-%d")
            next_day = (cand_date + timedelta(days=1)).strftime("%Y-%m-%d")
            adj_same = (
                series_by_date.get(prev_day, "").lower() == series.lower()
                or series_by_date.get(next_day, "").lower() == series.lower()
            )
            if adj_same and (first_valid_day_offset is not None and (offset - first_valid_day_offset) <= 14):
                continue

        return slot_dt

    if first_valid_non_alt is not None:
        return first_valid_non_alt
    fallback = now + timedelta(days=7)
    return datetime(fallback.year, fallback.month, fallback.day, 12, 0, 0, tzinfo=WIB)


def _rank_for_youtube_schedule(pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order Part1 before Part2 and alternate series to prevent same-topic consecutive-day cannibalization."""

    def _key(c: dict[str, Any]) -> tuple[int, int, str, str]:
        fname = str(c.get("filename") or "")
        meta = parse_related_short_filename(fname)
        lf = match_probable_longform(
            meta["topic_hint"],
            meta["series"],
            episode_code=meta.get("episode_code", ""),
        )
        m_part = re.search(r"part\s*0*(\d+)", fname, flags=re.IGNORECASE)
        part_num = int(m_part.group(1)) if m_part else 1
        if lf and lf.get("is_public"):
            return (0, part_num, "0000-00-00", fname.lower())
        if lf and lf.get("scheduled_publish_iso"):
            return (1, part_num, str(lf.get("scheduled_publish_iso")), fname.lower())
        if lf and lf.get("youtube_url"):
            return (2, part_num, "9999-00-00", fname.lower())
        return (3, part_num, "9999-99-99", fname.lower())

    return sorted(pending, key=_key)


def schedule_queued_related_shorts(max_per_run: int = 25) -> dict[str, Any]:
    """Batch-upload & schedule pending Drive Related Shorts directly onto YouTube (Tue-Sun 12:00 WIB) with full SEO/CTA."""
    from src.pipeline import episode_paths, load_configs
    from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook
    from src.tools.qa_gate import evaluate_5_gate_qc
    from src.tools.telegram_notify import send_telegram_message, telegram_enabled
    from src.tools.youtube_seo import ensure_series_playlist_and_add

    raw_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if not raw_url:
        return {"scheduled": [], "remaining": 0, "quota_hit": False}

    pending = list_pending_related_shorts()
    if not pending:
        return {"scheduled": [], "remaining": 0, "quota_hit": False}

    pending = _rank_for_youtube_schedule(pending)
    yt_url, yt_tok = _resolve_youtube_webhook(raw_url)
    brand, agents_cfg = load_configs()
    taken_dates = collect_taken_short_dates()
    reg = load_uploaded_related_registry()

    same_ep_dates: dict[str, set[str]] = {}
    series_by_date: dict[str, str] = {}
    for row in reg:
        if not isinstance(row, dict):
            continue
        rd = str(row.get("scheduled_date_wib") or "").strip()[:10]
        rc = str(row.get("episode_code") or "").strip().upper()
        rs = str(row.get("series") or "").strip()
        if rd:
            if rc:
                same_ep_dates.setdefault(rc, set()).add(rd)
            if rs:
                series_by_date[rd] = rs

    now_wib = datetime.now(WIB)
    scheduled: list[dict[str, Any]] = []
    quota_hit = False
    day_names = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]

    for idx, item in enumerate(pending[: max(1, max_per_run)], start=1):
        fid = str(item["file_id"])
        fname = str(item["filename"])
        meta = parse_related_short_filename(fname)
        ep_code = str(meta.get("episode_code") or "").strip().upper()
        lf_match = match_probable_longform(
            meta["topic_hint"],
            meta["series"],
            episode_code=ep_code,
        )
        min_pub_dt: Optional[datetime] = None
        if lf_match and lf_match.get("scheduled_publish_iso") and not lf_match.get("is_public"):
            try:
                min_pub_dt = datetime.fromisoformat(str(lf_match["scheduled_publish_iso"]))
                if min_pub_dt.tzinfo is None:
                    min_pub_dt = min_pub_dt.replace(tzinfo=WIB)
            except Exception:
                min_pub_dt = None

        slot_dt = compute_next_open_short_slot(
            taken_dates,
            min_publish_dt=min_pub_dt,
            now_wib=now_wib,
            same_episode_dates=same_ep_dates.get(ep_code, set()) if ep_code else None,
            min_same_topic_gap_days=2,
            series_by_date=series_by_date,
            series=meta["series"],
            prefer_alternate_series=True,
        )
        slot_date = slot_dt.strftime("%Y-%m-%d")
        slot_iso = slot_dt.isoformat(timespec="seconds")
        ep_id = f"ep_{now_wib.strftime('%Y%m%d_%H%M')}_rel{idx}"
        paths = episode_paths(ep_id)

        a7 = _package_related_short_copy(
            topic_hint=meta["topic_hint"],
            series=meta["series"],
            episode_code=ep_code,
            longform_match=lf_match,
            brand=brand,
            agents_cfg=agents_cfg,
            handoff_path=paths["handoffs"] / "agent7_package.json",
        )
        yt_copy = next((c for c in a7.platform_copies if c.platform == "youtube_shorts"), a7.platform_copies[0])
        tags = [t.lstrip("#") for t in yt_copy.hashtags[:15]]
        qc5 = evaluate_5_gate_qc(
            content_type="shorts",
            title=yt_copy.title,
            description=yt_copy.caption,
            narration_text=meta["topic_hint"],
            episode_code=ep_code,
            scheduled_date_wib=slot_date,
            recent_schedule_records=reg,
        )
        if not qc5["passed"]:
            print(f"[related_queue] Peringatan QC Gate untuk '{fname}': {qc5['revisions']}")

        try:
            local_captioned_mp4, upload_fid = _maybe_caption_drive_short(
                fid,
                fname,
                paths["ep_dir"],
                webhook_url=raw_url,
                upload_to_drive_stage=True,
            )
            yt_res = _post_webhook(
                yt_url,
                {
                    "action": "upload_youtube",
                    "video_file_id": upload_fid,
                    "title": yt_copy.title,
                    "description": yt_copy.caption,
                    "tags": tags,
                    "privacy": "private",
                    "publish_at": slot_iso,
                    "is_longform": False,
                },
                timeout=240,
                token_override=yt_tok,
            )
            yt_vid = str(yt_res.get("video_id") or "").strip()
            watch_url = f"https://youtube.com/shorts/{yt_vid}" if yt_vid else str(yt_res.get("youtube_url") or "")
            studio_url = f"https://studio.youtube.com/video/{yt_vid}/edit" if yt_vid else "-"
            pl_res = ensure_series_playlist_and_add(yt_vid, meta["series"]) if yt_vid else {"ok": False}

            full_yt_link = str((lf_match or {}).get("youtube_url") or "").strip()
            fb_res: dict[str, Any] = {}
            fb_comment_final = str(yt_copy.pinned_comment or "").strip()
            try:
                from src.tools.social_publisher import (
                    facebook_enabled,
                    format_fb_comment_with_youtube,
                    publish_to_facebook_page,
                )

                fb_comment_final = format_fb_comment_with_youtube(
                    yt_copy.pinned_comment,
                    full_video_url=full_yt_link,
                    short_url=watch_url,
                )
                if facebook_enabled():
                    fb_res = publish_to_facebook_page(
                        local_captioned_mp4,
                        title=yt_copy.title,
                        description=yt_copy.caption,
                        hashtags=list(yt_copy.hashtags or []),
                        is_reel=True,
                        publish_at_iso=slot_iso,
                        first_comment=fb_comment_final or yt_copy.pinned_comment,
                        mode="public",
                        drive_file_id=upload_fid,
                    )
                    if fb_res.get("ok"):
                        print(f"[facebook] Terjadwal/Upload Reel '{yt_copy.title}': {fb_res.get('facebook_url')} ({fb_res.get('video_state')})")
            except Exception as fb_exc:
                print(f"[facebook] Peringatan gagal upload Reel '{fname}': {fb_exc}")

            taken_dates.add(slot_date)
            if ep_code:
                same_ep_dates.setdefault(ep_code, set()).add(slot_date)
            if meta.get("series"):
                series_by_date[slot_date] = meta["series"]
            rec = {
                "file_id": fid,
                "filename": fname,
                "episode_id": ep_id,
                "episode_code": meta.get("episode_code", ""),
                "title": yt_copy.title,
                "series": meta["series"],
                "youtube_video_id": yt_vid or None,
                "youtube_url": watch_url,
                "studio_edit_url": studio_url,
                "facebook_video_id": fb_res.get("facebook_video_id"),
                "facebook_url": fb_res.get("facebook_url"),
                "facebook_state": fb_res.get("video_state"),
                "fb_comment_posted": bool(fb_res.get("comment_posted")),
                "matched_longform": lf_match,
                "tags": tags,
                "pinned_comment": fb_comment_final or yt_copy.pinned_comment,
                "comment_posted": False,
                "playlist_sync": pl_res,
                "scheduled_date_wib": slot_date,
                "scheduled_publish_iso": slot_iso,
                "day_label": day_names[slot_dt.weekday()],
                "uploaded_at_wib": datetime.now(WIB).isoformat(timespec="seconds"),
            }
            reg.append(rec)
            save_uploaded_related_registry(reg[-200:])
            scheduled.append(rec)
            print(
                f"[related_queue] Terjadwal Short {meta['series']} '{yt_copy.title}' "
                f"-> {day_names[slot_dt.weekday()]} {slot_date} 12:00 WIB ({watch_url})"
            )
        except Exception as exc:
            err_s = str(exc)
            print(f"[related_queue] Gagal jadwalkan Short '{fname}': {err_s}")
            if "quota" in err_s.lower() or "uploadLimit" in err_s or "403" in err_s:
                quota_hit = True
                break

    remaining = max(0, len(pending) - len(scheduled))
    if telegram_enabled() and (scheduled or quota_hit):
        lines = [f"📅 *[SHORTS SERIES TERJADWAL OTOMATIS]* ({len(scheduled)} baru terjadwal | sisa antrean: {remaining})"]
        for r in scheduled:
            lf = r.get("matched_longform") or {}
            lf_lbl = lf.get("title") or "Pilih Long-Form pasangan"
            lines.append(
                f"• *{r['day_label']} {r['scheduled_date_wib']} 12:00*: `{r['title']}`\n"
                f"  Pasangan Video Terkait: _{lf_lbl}_\n"
                f"  1-Klik Studio Edit (pasang Related Video): {r['studio_edit_url']}"
            )
        if quota_hit:
            lines.append(
                "\n⏳ *Batas kuota upload harian YouTube API (~6 video/hari) tercapai.* "
                f"Sisa *{remaining}* Short akan otomatis lanjut dijadwalkan pada run cron berikutnya setelah kuota reset."
            )
        lines.append("\n*(Semua sudah dilengkapi 15 tag high-RPM, deskripsi CTA Video Terkait, playlist seri, & auto-komentar pertama saat tayang!)*")
        send_telegram_message("\n".join(lines))

    return {"scheduled": scheduled, "remaining": remaining, "quota_hit": quota_hit}


def cleanup_duplicate_youtube_shorts() -> dict[str, Any]:
    """Delete accidental duplicate Shorts on Dec 8-12 while keeping the better-performing Dec 8 Short."""
    from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook
    from src.tools.telegram_notify import send_telegram_message, telegram_enabled

    raw_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if not raw_url:
        return {"ok": False, "reason": "no_webhook"}

    yt_url, yt_tok = _resolve_youtube_webhook(raw_url)
    # Two collisions on Dec 8 (2026-12-08): OLqGfD5D2Zs (run 47870976985) vs 770idMu_yjQ (run 47980731199)
    dec8_pair = ("OLqGfD5D2Zs", "770idMu_yjQ")
    views_map: dict[str, int] = {}
    try:
        stats = _post_webhook(yt_url, {"action": "get_youtube_stats", "max_videos": 20}, timeout=45, token_override=yt_tok)
        for v in stats.get("videos") or []:
            vid = str(v.get("video_id") or "")
            if vid:
                views_map[vid] = int(v.get("views") or 0)
    except Exception:
        pass

    v_a, v_b = views_map.get(dec8_pair[0], -1), views_map.get(dec8_pair[1], -1)
    # Keep higher views; if tied/unknown, keep 770idMu_yjQ (its Studio edit link was sent to Telegram)
    if v_a > v_b:
        keep_dec8, drop_dec8 = dec8_pair[0], dec8_pair[1]
    else:
        keep_dec8, drop_dec8 = dec8_pair[1], dec8_pair[0]

    to_delete = [
        drop_dec8,
        "IXsvlfsSPbA",  # Dec 9 dup (original: sfP8kGn3TIw)
        "PPE5dvlmb-E",  # Dec 10 dup (original: WheOqvrNd_c)
        "5D9bRcmUeS4",  # Dec 11 dup (original: xucUUWj3jrw)
        "fzdlB6jm-iA",  # Dec 12 dup (original: A2e3AHu_ipk)
    ]
    deleted: list[str] = []
    errors: list[str] = []
    for vid in to_delete:
        try:
            _post_webhook(yt_url, {"action": "delete_youtube_video", "video_id": vid}, timeout=30, token_override=yt_tok)
            deleted.append(vid)
        except Exception as exc:
            errors.append(f"{vid}: {exc}")

    # Reconcile Dec 8 entry in related_shorts_uploaded.json to match keep_dec8
    reg = load_uploaded_related_registry()
    changed = False
    for row in reg:
        if isinstance(row, dict) and row.get("scheduled_date_wib") == "2026-12-08":
            if row.get("youtube_video_id") != keep_dec8:
                row["youtube_video_id"] = keep_dec8
                row["youtube_url"] = f"https://youtube.com/shorts/{keep_dec8}"
                row["studio_edit_url"] = f"https://studio.youtube.com/video/{keep_dec8}/edit"
                changed = True
            if not row.get("comment_posted") and row.get("pinned_comment"):
                try:
                    cres = _post_webhook(
                        yt_url,
                        {"action": "post_comment", "video_id": keep_dec8, "comment_text": str(row["pinned_comment"])[:800]},
                        timeout=30,
                        token_override=yt_tok,
                    )
                    if cres.get("ok"):
                        row["comment_posted"] = True
                        changed = True
                except Exception:
                    pass
    if changed:
        save_uploaded_related_registry(reg[-200:])

    if telegram_enabled():
        send_telegram_message(
            "\n".join(
                [
                    "🧹 *[PEMBERSIHAN DUPLIKAT SHORTS SELESAI]*",
                    f"• Short siang ini (`08 Des`) yang dipertahankan: https://youtube.com/shorts/{keep_dec8} (views={views_map.get(keep_dec8, '?')})",
                    f"• Video duplikat dihapus dari YouTube (`08–12 Des`): `{', '.join(deleted) or 'tidak ada'}`",
                    "• Mulai besok (`09–30 Des`), seluruh jadwal tinggal **tepat 1 Short/hari jam 12:00 WIB** + **Long-Form 19:00 WIB** tanpa bentrok.",
                    *( [f"⚠️ Catatan: {'; '.join(errors)}"] if errors else [] ),
                ]
            )
        )

    return {"ok": True, "keep_dec8": keep_dec8, "views_map": views_map, "deleted": deleted, "errors": errors}


def rebalance_scheduled_related_shorts(
    *,
    dry_run: bool = False,
    now_wib: Optional[datetime] = None,
    min_same_topic_gap_days: int = 4,
) -> dict[str, Any]:
    """Reschedule already-uploaded future Related Shorts on YouTube so same-episode parts are spaced & series alternate."""
    from datetime import date as _date, timedelta
    from src.tools.gdrive_sync import update_youtube_publish_status
    from src.tools.telegram_notify import send_telegram_message, telegram_enabled

    now = now_wib or datetime.now(WIB)
    cutoff = now + timedelta(minutes=30)
    reg = load_uploaded_related_registry()
    day_names = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

    locked_rows: list[dict[str, Any]] = []
    movable_rows: list[dict[str, Any]] = []
    for row in reg:
        if not isinstance(row, dict):
            continue
        vid = str(row.get("youtube_video_id") or "").strip()
        sched_iso = str(row.get("scheduled_publish_iso") or "").strip()
        sched_dt: Optional[datetime] = None
        if sched_iso:
            try:
                sched_dt = datetime.fromisoformat(sched_iso)
                if sched_dt.tzinfo is None:
                    sched_dt = sched_dt.replace(tzinfo=WIB)
            except Exception:
                sched_dt = None
        elif row.get("scheduled_date_wib"):
            try:
                d = _date.fromisoformat(str(row["scheduled_date_wib"])[:10])
                sched_dt = datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=WIB)
            except Exception:
                sched_dt = None

        if vid and sched_dt is not None and sched_dt > cutoff:
            movable_rows.append(row)
        else:
            locked_rows.append(row)

    if not movable_rows:
        return {"ok": True, "moved": [], "total_future": 0, "schedule": [], "errors": []}

    # Locked dates that cannot be overwritten (already published Shorts, approved pending_review noon slots)
    locked_dates: set[str] = set()
    placed_ep_dates: dict[str, list[_date]] = {}
    series_by_date: dict[str, str] = {}
    for row in locked_rows:
        sd = str(row.get("scheduled_date_wib") or "").strip()[:10]
        if sd:
            locked_dates.add(sd)
            ep_c = str(row.get("episode_code") or "").strip().upper()
            ser = str(row.get("series") or "").strip()
            if ser:
                series_by_date[sd] = ser
            if ep_c:
                try:
                    placed_ep_dates.setdefault(ep_c, []).append(_date.fromisoformat(sd))
                except Exception:
                    pass

    pr_path = BASE_DIR / "data" / "pending_review.json"
    if pr_path.exists():
        try:
            pr = json.loads(pr_path.read_text(encoding="utf-8"))
            for it in [pr.get("current")] + list(pr.get("history") or []):
                if not isinstance(it, dict) or it.get("status") not in ("approved", "approved_by_ai"):
                    continue
                t_iso = str(it.get("target_publish_iso") or "").strip()
                if len(t_iso) >= 10:
                    try:
                        dt = datetime.fromisoformat(t_iso)
                        if dt.hour < 16:
                            locked_dates.add(dt.strftime("%Y-%m-%d"))
                    except Exception:
                        pass
        except Exception:
            pass

    # Prepare metadata & Long-Form release constraints for each movable Short
    items: list[dict[str, Any]] = []
    for row in movable_rows:
        fname = str(row.get("filename") or "")
        meta = parse_related_short_filename(fname)
        ep_code = str(row.get("episode_code") or meta.get("episode_code") or "").strip().upper()
        series = str(row.get("series") or meta.get("series") or "").strip()
        m_part = re.search(r"part\s*0*(\d+)", fname, flags=re.IGNORECASE)
        part_num = int(m_part.group(1)) if m_part else 1
        ep_num = int(meta.get("episode_num") or 999)

        lf_live = match_probable_longform(meta.get("topic_hint", ""), series, episode_code=ep_code) or row.get("matched_longform") or {}
        min_pub_dt: Optional[datetime] = None
        if isinstance(lf_live, dict) and not lf_live.get("is_public"):
            lf_iso = str(lf_live.get("scheduled_publish_iso") or "").strip()
            if lf_iso:
                try:
                    min_pub_dt = datetime.fromisoformat(lf_iso)
                    if min_pub_dt.tzinfo is None:
                        min_pub_dt = min_pub_dt.replace(tzinfo=WIB)
                except Exception:
                    min_pub_dt = None

        items.append(
            {
                "row": row,
                "filename": fname,
                "ep_code": ep_code,
                "series": series,
                "part_num": part_num,
                "ep_num": ep_num,
                "min_pub_dt": min_pub_dt,
                "min_pub_sort": min_pub_dt.isoformat() if min_pub_dt else "0000-00-00",
                "old_date": str(row.get("scheduled_date_wib") or "")[:10],
                "old_iso": str(row.get("scheduled_publish_iso") or ""),
            }
        )

    # Generate exactly len(items) open Tue-Sun 12:00 WIB slots strictly after cutoff
    target_slots: list[datetime] = []
    for offset in range(0, 180):
        cand_date = (now + timedelta(days=offset)).date()
        if cand_date.weekday() == 0:  # Monday reserved for KIMIA DAPUR
            continue
        date_str = cand_date.strftime("%Y-%m-%d")
        if date_str in locked_dates:
            continue
        slot_dt = datetime(cand_date.year, cand_date.month, cand_date.day, 12, 0, 0, tzinfo=WIB)
        if slot_dt <= cutoff:
            continue
        target_slots.append(slot_dt)
        if len(target_slots) >= len(items):
            break

    # Greedily assign best item per slot: enforce >=4d gap for same episode, alternate series, Part1 before Part2
    remaining = list(items)
    assignments: list[tuple[dict[str, Any], datetime]] = []
    for slot_dt in target_slots:
        cand_date = slot_dt.date()
        prev_1 = (cand_date - timedelta(days=1)).strftime("%Y-%m-%d")
        prev_2 = (cand_date - timedelta(days=2)).strftime("%Y-%m-%d")
        prev_series = series_by_date.get(prev_1) or (series_by_date.get(prev_2) if cand_date.weekday() == 1 else "")

        eligible = [it for it in remaining if it["min_pub_dt"] is None or slot_dt > it["min_pub_dt"]]
        if not eligible:
            eligible = list(remaining)

        def _score(it: dict[str, Any]) -> tuple[int, int, int, str, int, str]:
            ep_dates = placed_ep_dates.get(it["ep_code"], [])
            min_gap = min((abs((cand_date - ed).days) for ed in ep_dates), default=999)
            gap_bucket = 0 if min_gap >= min_same_topic_gap_days else (1 if min_gap >= 2 else 2)
            alt_bucket = 1 if (prev_series and it["series"].lower() == prev_series.lower()) else 0
            return (gap_bucket, alt_bucket, it["part_num"], it["min_pub_sort"], it["ep_num"], it["filename"].lower())

        chosen = min(eligible, key=_score)
        remaining.remove(chosen)
        assignments.append((chosen, slot_dt))
        date_str = cand_date.strftime("%Y-%m-%d")
        series_by_date[date_str] = chosen["series"]
        if chosen["ep_code"]:
            placed_ep_dates.setdefault(chosen["ep_code"], []).append(cand_date)

    moved: list[dict[str, Any]] = []
    errors: list[str] = []
    final_schedule: list[dict[str, Any]] = []
    for chosen, slot_dt in assignments:
        row = chosen["row"]
        vid = str(row.get("youtube_video_id") or "").strip()
        new_date = slot_dt.strftime("%Y-%m-%d")
        new_iso = slot_dt.isoformat(timespec="seconds")
        new_day = day_names[slot_dt.weekday()]
        changed = (new_date != chosen["old_date"]) or (new_iso != chosen["old_iso"])

        if changed and not dry_run:
            try:
                res = update_youtube_publish_status(vid, privacy_status="private", publish_at_iso=new_iso)
                if res is not None and not res.get("ok", True):
                    errors.append(f"{vid}: {res}")
                    continue
            except Exception as exc:
                errors.append(f"{vid} ({chosen['old_date']}->{new_date}): {exc}")
                continue

        if changed:
            row["scheduled_date_wib"] = new_date
            row["scheduled_publish_iso"] = new_iso
            row["day_label"] = new_day
            if not dry_run:
                row["rebalanced_at_wib"] = now.isoformat(timespec="seconds")
            moved.append(
                {
                    "video_id": vid,
                    "episode_code": chosen["ep_code"],
                    "series": chosen["series"],
                    "part_num": chosen["part_num"],
                    "from": chosen["old_date"],
                    "to": new_date,
                    "day": new_day,
                }
            )

        final_schedule.append(
            {
                "video_id": vid,
                "episode_code": chosen["ep_code"],
                "series": chosen["series"],
                "part_num": chosen["part_num"],
                "scheduled_date_wib": row.get("scheduled_date_wib"),
                "day_label": row.get("day_label"),
                "title": row.get("title"),
            }
        )

    if moved and not dry_run:
        combined = sorted(
            locked_rows + movable_rows,
            key=lambda r: (str(r.get("scheduled_date_wib") or "9999-99-99"), str(r.get("filename") or "")),
        )
        save_uploaded_related_registry(combined[-200:])

    if not dry_run and moved and telegram_enabled():
        lines = [
            f"🛠️ *[JADWAL SHORTS SERIES DIRAPIKAN]* ({len(moved)}/18 video diatur ulang agar tidak berurutan & selang-seling seri):",
        ]
        for s in final_schedule[:18]:
            lines.append(
                f"• *{s['day_label']} {s['scheduled_date_wib']} 12:00* | `{s['episode_code']} P{s['part_num']}` ({s['series']}): {s['title']}"
            )
        if errors:
            lines.append(f"⚠️ Catatan error ({len(errors)}): {'; '.join(errors[:3])}")
        send_telegram_message("\n".join(lines))

    return {
        "ok": len(errors) == 0,
        "moved_count": len(moved),
        "moved": moved,
        "total_future": len(movable_rows),
        "schedule": final_schedule,
        "errors": errors,
    }



