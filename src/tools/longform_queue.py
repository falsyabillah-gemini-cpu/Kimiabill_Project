"""Auto-uploader & scheduler for Long-Form episodes queued in Google Drive (`Kimiabill_Studio/Long_Form_Ready`).

Series schedule rules (WIB, 19:00 WIB):
- Monday   (weekday=0): Daily Science   (`DS` / `daily_science`)
- Wednesday(weekday=2): Bedah Material  (`BM` / `bedah_material`)
- Friday   (weekday=4): Sejarah Sains   (`SJ` / `sejarah_sains`)

For each queued MP4 in `Long_Form_Ready` not yet recorded in `data/longform_uploaded.json`,
this module finds the next unscheduled Monday/Wednesday/Friday 19:00 WIB slot, schedules
the upload as YouTube `private` with `publishAt` (using Drive `video_file_id` via webhook),
and records the mapping so Related Shorts can match & link directly to the Long-Form video.
"""
from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import requests

from src.state import Agent7Output, PlatformCopy

WIB = ZoneInfo("Asia/Jakarta")
BASE_DIR = Path(__file__).resolve().parent.parent.parent
LONGFORM_UPLOADED_PATH = BASE_DIR / "data" / "longform_uploaded.json"
MASTER_CSV_PATH = BASE_DIR / "data" / "KIMIABILL_MASTER_DATABASE.csv"

LONGFORM_QUEUE_FOLDER_ID = "1scdfc8MLQQZn1RqUbLElc1EPoFqf27Ja"
LONGFORM_QUEUE_FOLDER_NAME = "Long_Form_Ready"
LONGFORM_QUEUE_FOLDER_URL = f"https://drive.google.com/drive/folders/{LONGFORM_QUEUE_FOLDER_ID}"

SERIES_WEEKDAY_MAP: dict[str, int] = {
    "Daily Science": 0,      # Senin
    "Bedah Material": 2,     # Rabu
    "Sejarah Sains": 4,      # Jumat
    "Sisi Gelap Sains": 4,   # Jumat (sub-pilar Sejarah Sains)
}

WEEKDAY_NAMES_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def load_uploaded_longform_registry() -> list[dict[str, Any]]:
    if not LONGFORM_UPLOADED_PATH.exists():
        return []
    try:
        data = json.loads(LONGFORM_UPLOADED_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_uploaded_longform_registry(items: list[dict[str, Any]]) -> None:
    LONGFORM_UPLOADED_PATH.parent.mkdir(parents=True, exist_ok=True)
    LONGFORM_UPLOADED_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_longform_filename(filename: str) -> dict[str, Any]:
    """Parse Long-Form `.mp4` filename into series, episode_code, numeric order, target weekday, and clean title."""
    stem = Path(filename).stem.strip()
    raw_stem = stem
    stem = re.sub(r"^20\d{2}[-_]\d{2}[-_]\d{2}[-_\s]+", "", stem).strip()

    series = "Daily Science"
    ep_code = ""
    ep_num = 999

    code_m = re.search(r"(?:^|(?<=[_\W]))(DS|BM|SJ|SG)[_\s-]*0*(\d+)(?:(?=[_\W])|$)", stem, flags=re.IGNORECASE)
    if code_m:
        prefix = code_m.group(1).upper()
        ep_num = int(code_m.group(2))
        ep_code = f"{prefix}{ep_num:02d}"
        series = {"DS": "Daily Science", "BM": "Bedah Material", "SJ": "Sejarah Sains", "SG": "Sisi Gelap Sains"}[prefix]
        stem = (stem[:code_m.start()] + " " + stem[code_m.end():]).strip(" _-")
    else:
        low = stem.lower()
        for pat, label, pref in (
            (r"daily[\s_-]*science[\s_-]*#?(\d*)", "Daily Science", "DS"),
            (r"bedah[\s_-]*material[\s_-]*#?(\d*)", "Bedah Material", "BM"),
            (r"sejarah[\s_-]*sains[\s_-]*#?(\d*)", "Sejarah Sains", "SJ"),
            (r"sisi[\s_-]*gelap(?:[\s_-]*sains)?[\s_-]*#?(\d*)", "Sisi Gelap Sains", "SG"),
        ):
            m = re.search(pat, low)
            if m:
                series = label
                if m.group(1):
                    ep_num = int(m.group(1))
                    ep_code = f"{pref}{ep_num:02d}"
                stem = (stem[:m.start()] + " " + stem[m.end():]).strip(" _-")
                break

    num_lead = re.match(r"^(\d{1,3})[-_\s]+", stem)
    if num_lead:
        if ep_num == 999:
            ep_num = int(num_lead.group(1))
        stem = stem[num_lead.end():].strip()

    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    cleaned = re.sub(r"\b(longform|long|final|1080p|16x9|hd)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        cleaned = re.sub(r"[_\-]+", " ", raw_stem).strip() or f"Misteri Sains {series}"

    words = cleaned.split()
    topic_title = " ".join(w if any(c.isupper() for c in w[1:]) else w.capitalize() for w in words[:12])
    return {
        "raw_stem": raw_stem,
        "series": series,
        "episode_code": ep_code,
        "episode_num": ep_num,
        "target_weekday": SERIES_WEEKDAY_MAP.get(series, 0),
        "topic_hint": topic_title,
    }


def collect_taken_longform_dates() -> set[str]:
    """Collect YYYY-MM-DD (WIB) dates already occupied by scheduled/published Long-Form episodes."""
    taken: set[str] = set()
    for r in load_uploaded_longform_registry():
        d = str(r.get("scheduled_date_wib") or "").strip()
        if re.match(r"^20\d{2}-\d{2}-\d{2}$", d):
            taken.add(d)
    if MASTER_CSV_PATH.exists():
        try:
            with MASTER_CSV_PATH.open(encoding="utf-8-sig") as fh:
                for row in csv.DictReader(fh):
                    if row.get("Tipe_Data") != "VIDEO":
                        continue
                    eid = str(row.get("Episode_ID") or "")
                    title = str(row.get("Judul_Atau_Laporan") or "")
                    if eid.startswith("yt_") and ("|" in title or str(row.get("Tanggal_WIB") or "") >= "2026-12-01"):
                        ts = str(row.get("Tanggal_WIB") or "")
                        if len(ts) >= 10:
                            try:
                                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                                if dt.tzinfo is None:
                                    dt = dt.replace(tzinfo=WIB)
                                taken.add(dt.astimezone(WIB).strftime("%Y-%m-%d"))
                            except Exception:
                                taken.add(ts[:10])
        except Exception:
            pass

    try:
        from src.tools.youtube_seo import _parse_wib_dt, fetch_live_youtube_schedule

        today_str = datetime.now(WIB).strftime("%Y-%m-%d")
        reg_ids = {str(r.get("youtube_video_id") or "") for r in load_uploaded_longform_registry() if isinstance(r, dict)}
        for v in fetch_live_youtube_schedule(max_results=200):
            vid = str(v.get("video_id") or "")
            dur = int(v.get("duration_sec") or 0)
            title = str(v.get("title") or "")
            if not (vid in reg_ids or dur > 90 or ("|" in title and dur == 0)):
                continue
            priv = str(v.get("privacy_status") or "").lower()
            dt = _parse_wib_dt(str(v.get("publish_at") or "")) if priv == "private" else _parse_wib_dt(str(v.get("published_at") or ""))
            if dt and dt.strftime("%Y-%m-%d") >= today_str and (priv == "private" or priv == "public"):
                taken.add(dt.strftime("%Y-%m-%d"))
    except Exception:
        pass
    return taken


def compute_next_open_longform_slot(
    target_weekday: int,
    taken_dates: set[str],
    now_wib: Optional[datetime] = None,
) -> datetime:
    """Find next available Mon/Wed/Fri 19:00 WIB slot (>=20 min ahead and not in taken_dates)."""
    now = now_wib or datetime.now(WIB)
    for offset in range(0, 91):
        cand_date = (now + timedelta(days=offset)).date()
        if cand_date.weekday() != target_weekday:
            continue
        date_str = cand_date.strftime("%Y-%m-%d")
        if date_str in taken_dates:
            continue
        slot_dt = datetime(cand_date.year, cand_date.month, cand_date.day, 19, 0, 0, tzinfo=WIB)
        if slot_dt >= now + timedelta(minutes=20):
            return slot_dt
    # Fallback 7 days ahead if somehow 90 days are packed
    fallback = now + timedelta(days=7)
    return datetime(fallback.year, fallback.month, fallback.day, 19, 0, 0, tzinfo=WIB)


def list_pending_longforms(max_size_mb: int = 512) -> list[dict[str, Any]]:
    """Fetch un-uploaded Long-Form MP4 files from `Kimiabill_Studio/Long_Form_Ready` via Apps Script webhook."""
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
                "folder_name": LONGFORM_QUEUE_FOLDER_NAME,
                "folder_id": LONGFORM_QUEUE_FOLDER_ID,
                "max_size_bytes": max_size_mb * 1024 * 1024,
            },
            timeout=25,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        if not data.get("ok"):
            return []
        done_ids = {str(r.get("file_id") or "") for r in load_uploaded_longform_registry()}
        files = [
            c for c in (data.get("clips") or [])
            if isinstance(c, dict)
            and c.get("file_id")
            and c.get("filename")
            and str(c.get("file_id")) not in done_ids
        ]
        files.sort(
            key=lambda c: (
                parse_longform_filename(str(c.get("filename") or ""))["episode_num"],
                str(c.get("filename") or "").lower(),
            )
        )
        return files
    except Exception as exc:
        print(f"[longform_queue] Peringatan baca antrean Drive: {exc}")
        return []


def _derive_longform_thumb_copy(topic_hint: str, series: str) -> tuple[str, str, str]:
    """Return punchy non-repeating (line1, line2, tag) for 16:9 Long-Form CTR thumbnails."""
    low = f"{topic_hint} {series}".lower()
    if "reaktor" in low or "stadion" in low:
        return "BOM NUKLIR", "BAWAH STADION?", "CHICAGO 1942"
    if "gugup" in low or "kupu" in low:
        return "OTAK KEDUA", "DI PERUTMU!", "SAINS TUBUH"
    if "vantablack" in low or "hitam" in low or "cahaya" in low:
        return "99,96% CAHAYA", "HILANG TOTAL!", "TERGELAP BUMI"
    if "grafena" in low or "pensil" in low:
        return "200X LEBIH KUAT", "DARI BAJA!", "UJUNG PENSIL"
    if "nitinol" in low or "memori" in low:
        return "LOGAM PUNYA", "INGATAN?!", "ANTI BENGKOK"
    if "rupert" in low or "peluru" in low:
        return "TAHAN PALU,", "PECUT EKOR HANCUR", "FISIKA KACA"
    if "aerogel" in low:
        return "99% UDARA", "KEBAL API!", "MATERIAL NASA"
    if "galium" in low or "aluminium" in low:
        return "MELELEH DI", "TANGANMU!", "PERUSAK LOGAM"
    if "oobleck" in low or "palu" in low or "lembek" in low:
        return "CAIRAN INI", "KEBAL PALU!", "NON-NEWTONIAN"
    if "lavoisier" in low or "penggal" in low or "korupsi" in low:
        return "BAPAK KIMIA", "DIPENGGAL?!", "TRAGEDI 1794"
    if "radium" in low or "kuas" in low:
        return "CAT MENYALA", "MAKAN TULANG!", "HOROR 1920"
    if "semmelweis" in low or "cuci tangan" in low:
        return "CUCI TANGAN", "MALAH RSJ?!", "SEJARAH MEDIS"
    if "kelsey" in low or "bayi" in low:
        return "1 TANDA TANGAN", "SELAMATKAN JUTAAN", "TRAGEDI OBAT"
    if "kopi" in low or "mules" in low:
        return "4 MENIT", "LANGSUNG MULES!", "BUKAN KAFEIN"
    if "waktu" in low or "dewasa" in low:
        return "KENAPA WAKTU", "MAKIN NGEBUT?", "ILUSI OTAK"
    if "menguap" in low or "ketawa" in low:
        return "OTAK KITA", "SINKRON?!", "EFEK MENULAR"
    if "es krim" in low or "brain freeze" in low:
        return "OTAKMU NGGAK", "MEMBEKU!", "BRAIN FREEZE"
    if "kesemutan" in low:
        return "BUKAN KURANG", "DARAH!", "EFEK TV SEMUT"
    if "kaget" in low or "jatuh" in low:
        return "OTAK KIRA", "KAMU JATUH!", "SAAT TIDUR"
    if "minyak" in low or "wajan" in low:
        return "1 TETES AIR", "JADI BOM!", "BAHAYA DAPUR"
    words = [w.upper() for w in re.findall(r"[A-Za-z0-9]+", topic_hint) if len(w) >= 3][:4]
    line1 = " ".join(words[:2]) or "FAKTA"
    line2 = " ".join(words[2:4]) or "GILA!"
    return line1, line2, series.upper()[:18]


def _build_and_upload_longform_thumbnail(
    video_file_id: str,
    filename: str,
    meta: dict[str, Any],
    webhook_url: str,
    *,
    thumb_text: Optional[tuple[str, str, str]] = None,
) -> Optional[str]:
    """Download queued Long-Form MP4 (or fallback poster), render 16:9 CTR thumbnail, upload to Drive."""
    import base64
    from src.tools.gdrive_sync import _post_webhook, download_drive_file_by_id
    from src.tools.thumbnail_maker import generate_longform_thumbnail_16x9

    tmp_dir = BASE_DIR / "episodes" / "_tmp_lf_thumbs"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(filename).stem
    local_mp4 = tmp_dir / f"{stem}.mp4"
    out_jpg = tmp_dir / f"THUMB_16x9_{meta.get('episode_code') or stem[:24]}.jpg"

    try:
        l1, l2, tag = thumb_text or _derive_longform_thumb_copy(meta.get("topic_hint", ""), meta.get("series", ""))
        dl = download_drive_file_by_id(video_file_id, local_mp4)
        if not dl or not local_mp4.exists():
            return None
        dur_s = 0.0
        try:
            import subprocess
            pr = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(local_mp4),
                ],
                capture_output=True, text=True, check=False,
            )
            dur_s = float(pr.stdout.strip()) if pr.stdout.strip() else 0.0
        except Exception:
            dur_s = 0.0
        generate_longform_thumbnail_16x9(
            local_mp4,
            headline_line1=l1,
            headline_line2=l2,
            tag_text=tag,
            out_jpg=out_jpg,
            duration_sec=dur_s,
        )
        if not out_jpg.exists() or out_jpg.stat().st_size < 4096:
            return None
        init_res = _post_webhook(
            webhook_url,
            {
                "action": "init_episode",
                "root_folder": "Kimiabill_Studio",
                "episode_name": "_Longform_Thumbnails_16x9",
            },
            timeout=60,
        )
        folder_id = init_res["folder_id"]
        b64 = base64.b64encode(out_jpg.read_bytes()).decode("ascii")
        up_res = _post_webhook(
            webhook_url,
            {
                "action": "upload_file",
                "folder_id": folder_id,
                "filename": out_jpg.name,
                "mime_type": "image/jpeg",
                "content_base64": b64,
            },
            timeout=120,
        )
        return str(up_res.get("file_id") or "").strip() or None
    except Exception as exc:
        print(f"[longform_queue] Peringatan gagal buat thumbnail 16:9 '{filename}': {exc}")
        return None
    finally:
        local_mp4.unlink(missing_ok=True)


def _package_longform_copy(
    topic_hint: str,
    series: str,
    episode_code: str = "",
) -> dict[str, Any]:
    """Generate CTR-optimized Indonesian Long-Form title (<=55 chars, NO '#1/#4' suffix), high-RPM tags & CTA description."""
    from src.pipeline import load_configs
    from src.providers import call_structured_agent
    from src.tools.tts_engine import sanitize_indonesian_script
    from src.tools.youtube_seo import build_high_conversion_description, build_seo_tags

    base_title = sanitize_indonesian_script(topic_hint)[:55]
    core_desc = (
        f"{topic_hint} — Pembahasan sains mendalam dalam seri {series} di @kimiabill. "
        "Dari mekanisme molekul hingga dampaknya di teknologi & kehidupan nyata."
    )
    raw_tags: list[str] = []
    pinned_cmt = (
        f"Bagian mana dari pembahasan {topic_hint} ini yang paling bikin kamu kaget? "
        "Tulis di bawah sekalian kasih ide topik sains berikutnya ya!"
    )

    try:
        brand, agents_cfg = load_configs()
        a7_cfg = agents_cfg["agents"]["agent_7_publisher"]
        pkg = call_structured_agent(
            provider=a7_cfg["provider"],
            model=a7_cfg.get("model", a7_cfg["recommended_prod_model"]),
            system_prompt=(
                "You are Agent 7 (High-CTR & High-RPM YouTube Long-Form Packager) for @kimiabill.\n"
                "PROVEN CHANNEL WINNER BENCHMARK (SJ08 — highest CTR & views): 'Bapak Kimia Dipenggal Karena Fitnah?' + pinned debate comment 'Menurut kalian, adilkah hukuman mati Lavoisier?'.\n"
                "RULES:\n"
                "- `title`: **<= 55 chars** (max 5-7 punchy Indonesian words). STRICTLY FORBIDDEN to append '| Daily Science #X' or '| Bedah Material #X' or episode numbers in the title (put series/episode numbers only in Description/Playlist). NEVER use bland textbook questions ('Kenapa X Bisa Y?'). ALWAYS lead with an iconic figure/object + dramatic human fate, betrayal/irony, or shocking concrete stakes (e.g. 'Bapak Kimia Dipenggal Karena Fitnah?', 'Mereka Bangun Reaktor Nuklir di Bawah Stadion!', 'Material Ini Menelan 99,96% Cahaya Bumi!').\n"
                "- `caption`: 2–3 clear Indonesian paragraphs explaining why this science phenomenon/story matters, mentioning high-value real-world tech/health/industry applications.\n"
                "- `hashtags`: 8 relevant Indonesian & bilingual science/tech tags.\n"
                "- `pinned_comment`: ONE punchy moral-dilemma or human-judgment debate question (SJ08 style, e.g. 'Menurut kalian, adilkah...?') or next-episode vote matching the final 10s of the video (NEVER sound spammy/robotic, NEVER use 'follow')."
            ),
            user_payload={
                "brand": brand["brand"],
                "topic_hint": topic_hint,
                "series": series,
                "platforms": ["youtube_shorts"],
            },
            response_model=Agent7Output,
            handoff_path=BASE_DIR / "episodes" / "_tmp_longform_pkg.json",
        )
        cp = pkg.platform_copies[0]
        base_title = sanitize_indonesian_script(cp.title)
        core_desc = sanitize_indonesian_script(cp.caption)
        raw_tags = list(cp.hashtags or [])
        if cp.pinned_comment:
            pinned_cmt = sanitize_indonesian_script(cp.pinned_comment)
    except Exception:
        pass

    base_title = re.sub(
        r"\s*\|\s*(bedah\s+material|daily\s+science|sejarah\s+sains)\s*#?\d*.*$",
        "",
        base_title,
        flags=re.IGNORECASE,
    ).strip()
    if len(base_title) > 55:
        base_title = base_title[:55].rsplit(" ", 1)[0].rstrip(" ,;:-") or base_title[:55]

    seo_tags = build_seo_tags(
        topic_hint=topic_hint,
        series=series,
        episode_code=episode_code,
        base_tags=raw_tags,
        longform_title=base_title,
        is_short=False,
    )
    full_desc = build_high_conversion_description(
        core_description=core_desc,
        topic_hint=topic_hint,
        series=series,
        episode_code=episode_code,
        is_short=False,
        hashtags=raw_tags,
    )
    return {
        "title": base_title,
        "description": full_desc,
        "tags": seo_tags,
        "pinned_comment": pinned_cmt,
    }


def apply_longform_ctr_upgrades(plan_path: Optional[Path] = None) -> list[dict[str, Any]]:
    """Apply rewritten high-CTR titles & custom 16:9 thumbnails from plan JSON to live YouTube Long-Forms."""
    from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook
    from src.tools.youtube_seo import enrich_existing_youtube_video

    p_path = plan_path or (BASE_DIR / "data" / "longform_ctr_upgrade_plan.json")
    if not p_path.exists():
        return []
    plan = json.loads(p_path.read_text(encoding="utf-8"))
    if not isinstance(plan, list):
        return []

    raw_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    yt_url, yt_tok = _resolve_youtube_webhook(raw_url) if raw_url else ("", None)
    reg = load_uploaded_longform_registry()
    reg_by_vid = {str(r.get("youtube_video_id") or ""): r for r in reg if isinstance(r, dict)}
    results: list[dict[str, Any]] = []
    dirty = False

    for entry in plan:
        if not isinstance(entry, dict) or entry.get("applied"):
            continue
        vid = str(entry.get("youtube_video_id") or "").strip()
        new_title = str(entry.get("new_title") or "").strip()
        if not vid or not new_title:
            continue
        rec_reg = reg_by_vid.get(vid, {})
        fid = str(rec_reg.get("file_id") or entry.get("file_id") or "").strip()
        thumb_fid: Optional[str] = None
        if fid and raw_url and entry.get("generate_thumbnail", True):
            t_l1 = str(entry.get("thumb_line1") or "")
            t_l2 = str(entry.get("thumb_line2") or "")
            t_tag = str(entry.get("thumb_tag") or "")
            thumb_fid = _build_and_upload_longform_thumbnail(
                fid,
                str(rec_reg.get("filename") or f"{vid}.mp4"),
                {"topic_hint": new_title, "series": entry.get("series", ""), "episode_code": entry.get("episode_code", "")},
                raw_url,
                thumb_text=(t_l1, t_l2, t_tag) if (t_l1 or t_l2) else None,
            )

        res = enrich_existing_youtube_video(
            vid,
            title=new_title,
            series=str(entry.get("series") or rec_reg.get("series") or ""),
        )
        if not res.get("ok") and yt_url:
            payload: dict[str, Any] = {"action": "update_youtube_metadata", "video_id": vid, "title": new_title}
            if thumb_fid:
                payload["thumbnail_file_id"] = thumb_fid
            try:
                res = _post_webhook(yt_url, payload, timeout=90, token_override=yt_tok)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
        elif res.get("ok") and thumb_fid and yt_url:
            try:
                _post_webhook(
                    yt_url,
                    {"action": "set_thumbnail", "video_id": vid, "thumbnail_file_id": thumb_fid},
                    timeout=60,
                    token_override=yt_tok,
                )
            except Exception:
                pass

        if res.get("ok"):
            entry["applied"] = True
            entry["applied_at_wib"] = datetime.now(WIB).isoformat(timespec="seconds")
            if vid in reg_by_vid:
                reg_by_vid[vid]["title"] = new_title
                reg_by_vid[vid]["ctr_upgraded"] = True
                dirty = True
        results.append({"video_id": vid, "new_title": new_title, "thumbnail_uploaded": bool(thumb_fid), "ok": bool(res.get("ok")), "detail": res})

    p_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if dirty:
        save_uploaded_longform_registry(reg)
    return results


def validate_longform_script_and_metadata(
    *,
    title: str,
    description: str,
    narration_text: str,
    tts_script: str = "",
    episode_code: str = "",
) -> dict[str, Any]:
    """Validate Long-Form script (spoken engagement trigger in last 10s + Dual-Script TTS) & <=60 char title via 5-Gate QC."""
    from src.tools.qa_gate import evaluate_5_gate_qc

    return evaluate_5_gate_qc(
        content_type="longform",
        title=title,
        description=description,
        narration_text=narration_text,
        tts_script=tts_script or narration_text,
        episode_code=episode_code,
    )


def enrich_scheduled_longforms_metadata() -> list[dict[str, Any]]:
    """Enrich previously scheduled new Long-Forms (e.g. BM03/BM04) with full SEO tags, CTA description, and playlist."""
    from src.tools.youtube_seo import enrich_existing_youtube_video

    reg = load_uploaded_longform_registry()
    updated_items: list[dict[str, Any]] = []
    dirty = False
    for row in reg:
        if not isinstance(row, dict):
            continue
        if row.get("status") == "existing_on_youtube" or row.get("seo_enriched"):
            continue
        vid = str(row.get("youtube_video_id") or "").strip()
        if not vid:
            continue
        fname = str(row.get("filename") or "")
        meta = parse_longform_filename(fname) if fname else {
            "topic_hint": str(row.get("title") or ""),
            "series": str(row.get("series") or "Bedah Material"),
            "episode_code": str(row.get("episode_code") or ""),
        }
        pkg = _package_longform_copy(meta["topic_hint"], meta["series"], episode_code=meta["episode_code"])
        res = enrich_existing_youtube_video(
            vid,
            description=pkg["description"],
            tags=pkg["tags"],
            series=meta["series"],
        )
        if res.get("ok"):
            row["tags"] = pkg["tags"]
            row["pinned_comment"] = pkg["pinned_comment"]
            row.setdefault("comment_posted", False)
            row["seo_enriched"] = True
            row["playlist_sync"] = res.get("playlist")
            dirty = True
            updated_items.append({"video_id": vid, "episode_code": meta["episode_code"], "tags_count": res.get("tags_count")})
    if dirty:
        save_uploaded_longform_registry(reg[-200:])
    return updated_items


def schedule_queued_longforms(max_per_run: int = 3) -> list[dict[str, Any]]:
    """Auto-upload & schedule queued Long-Form videos from Drive to Mon (DS) / Wed (BM) / Fri (SJ) 19:00 WIB."""
    from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook
    from src.tools.telegram_notify import send_telegram_message, telegram_enabled
    from src.tools.youtube_seo import ensure_series_playlist_and_add, fetch_live_youtube_schedule

    raw_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if not raw_url:
        return []

    pending = list_pending_longforms()
    if not pending:
        print("[longform_queue] Folder Drive Long_Form_Ready kosong atau semua sudah dijadwalkan.")
        return []

    yt_url, yt_tok = _resolve_youtube_webhook(raw_url)
    taken_dates = collect_taken_longform_dates()
    reg = load_uploaded_longform_registry()
    live_videos = fetch_live_youtube_schedule(max_results=200)
    registered_vids = {str(r.get("youtube_video_id") or "") for r in reg if isinstance(r, dict) and r.get("youtube_video_id")}
    now_wib = datetime.now(WIB)
    results: list[dict[str, Any]] = []

    def _norm_words(txt: str) -> set[str]:
        return {w for w in re.sub(r"[^a-z0-9]+", " ", str(txt or "").lower()).split() if len(w) >= 4}

    for item in pending[: max(1, max_per_run)]:
        fid = str(item["file_id"])
        fname = str(item["filename"])
        meta = parse_longform_filename(fname)
        slot_dt = compute_next_open_longform_slot(meta["target_weekday"], taken_dates, now_wib=now_wib)
        slot_date = slot_dt.strftime("%Y-%m-%d")
        slot_iso = slot_dt.isoformat(timespec="seconds")
        day_name = WEEKDAY_NAMES_ID[slot_dt.weekday()]

        copy_pkg = _package_longform_copy(meta["topic_hint"], meta["series"], episode_code=meta["episode_code"])
        copy_norm = re.sub(r"[^a-z0-9]+", " ", copy_pkg["title"].lower()).strip()
        hint_words = _norm_words(meta["topic_hint"])

        adopted_live: Optional[dict[str, Any]] = None
        for lv in live_videos:
            lvid = str(lv.get("video_id") or "").strip()
            if not lvid or lvid in registered_vids:
                continue
            if str(lv.get("privacy_status") or "").lower() != "private":
                continue
            pub_raw = str(lv.get("publish_at") or "").strip()
            if not pub_raw:
                continue
            try:
                pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00")).astimezone(WIB)
            except Exception:
                continue
            if pub_dt <= now_wib:
                continue
            dur_s = int(lv.get("duration_sec") or 0)
            if dur_s <= 90 and pub_dt.hour != 19:
                continue
            l_title = str(lv.get("title") or "")
            l_norm = re.sub(r"[^a-z0-9]+", " ", l_title.lower()).strip()
            l_words = _norm_words(l_title)
            shared = len(hint_words & l_words)
            min_len = min(len(hint_words), len(l_words))
            if (copy_norm and l_norm == copy_norm) or (shared >= 3 and min_len > 0 and shared / min_len >= 0.5):
                adopted_live = {"video_id": lvid, "title": l_title, "pub_dt": pub_dt}
                break

        try:
            if adopted_live:
                vid = adopted_live["video_id"]
                actual_dt = adopted_live["pub_dt"]
                slot_date = actual_dt.strftime("%Y-%m-%d")
                slot_iso = actual_dt.isoformat(timespec="seconds")
                day_name = WEEKDAY_NAMES_ID[actual_dt.weekday()]
                final_title = adopted_live["title"] or copy_pkg["title"]
                print(f"[longform_queue] Mengadopsi upload YouTube yang sudah terjadwal untuk '{fname}': {vid} -> {slot_date}")
            else:
                thumb_fid = _build_and_upload_longform_thumbnail(fid, fname, meta, raw_url)
                yt_payload: dict[str, Any] = {
                    "action": "upload_youtube",
                    "video_file_id": fid,
                    "title": copy_pkg["title"],
                    "description": copy_pkg["description"],
                    "tags": copy_pkg["tags"],
                    "privacy": "private",
                    "publish_at": slot_iso,
                    "is_longform": True,
                }
                if thumb_fid:
                    yt_payload["thumbnail_file_id"] = thumb_fid
                yt_res = _post_webhook(
                    yt_url,
                    yt_payload,
                    timeout=400,
                    token_override=yt_tok,
                    max_retries=1,
                )
                vid = str(yt_res.get("video_id") or "")
                final_title = copy_pkg["title"]
                if vid and thumb_fid and not yt_res.get("thumbnail_set"):
                    try:
                        _post_webhook(
                            yt_url,
                            {"action": "set_thumbnail", "video_id": vid, "thumbnail_file_id": thumb_fid},
                            timeout=60,
                            token_override=yt_tok,
                        )
                    except Exception:
                        pass

            if vid:
                registered_vids.add(vid)
            watch_url = f"https://www.youtube.com/watch?v={vid}" if vid else ""
            pl_res = ensure_series_playlist_and_add(vid, meta["series"]) if vid else {"ok": False}

            fb_res: dict[str, Any] = {}
            fb_comment_final = copy_pkg["pinned_comment"]
            try:
                from src.tools.social_publisher import (
                    facebook_enabled,
                    format_fb_comment_with_youtube,
                    publish_to_facebook_page,
                )

                fb_comment_final = format_fb_comment_with_youtube(
                    copy_pkg["pinned_comment"],
                    full_video_url=watch_url,
                )
                # Facebook fokus ke Reels saja: long-form tidak diunggah ke FB (set FACEBOOK_LONGFORM=1 untuk mengaktifkan)
                if facebook_enabled() and os.environ.get("FACEBOOK_LONGFORM", "").strip() == "1":
                    fb_res = publish_to_facebook_page(
                        None,
                        title=final_title,
                        description=copy_pkg["description"],
                        hashtags=[f"#{t}" for t in copy_pkg["tags"][:8]],
                        is_reel=False,
                        publish_at_iso=slot_iso,
                        first_comment=fb_comment_final,
                        mode="public",
                        drive_file_id=fid,
                    )
                    if fb_res.get("ok"):
                        print(f"[facebook] Terjadwal/Upload Long-Form '{final_title}': {fb_res.get('facebook_url')} ({fb_res.get('video_state')})")
            except Exception as fb_exc:
                print(f"[facebook] Peringatan gagal upload Long-Form '{fname}': {fb_exc}")

            taken_dates.add(slot_date)
            rec = {
                "file_id": fid,
                "filename": fname,
                "series": meta["series"],
                "episode_code": meta["episode_code"],
                "title": final_title,
                "youtube_video_id": vid or None,
                "youtube_url": watch_url,
                "facebook_video_id": fb_res.get("facebook_video_id"),
                "facebook_url": fb_res.get("facebook_url"),
                "facebook_state": fb_res.get("video_state"),
                "fb_comment_posted": bool(fb_res.get("comment_posted")),
                "tags": copy_pkg["tags"],
                "pinned_comment": fb_comment_final,
                "comment_posted": False,
                "seo_enriched": True,
                "playlist_sync": pl_res,
                "scheduled_date_wib": slot_date,
                "scheduled_publish_iso": slot_iso,
                "uploaded_at_wib": datetime.now(WIB).isoformat(timespec="seconds"),
            }
            reg.append(rec)
            save_uploaded_longform_registry(reg[-200:])
            results.append(rec)
            print(
                f"[longform_queue] Terjadwal {meta['series']} '{final_title}' "
                f"-> {day_name} {slot_date} 19:00 WIB ({watch_url})"
            )
            if telegram_enabled():
                studio_url = f"https://studio.youtube.com/video/{vid}/edit" if vid else "-"
                send_telegram_message(
                    "\n".join(
                        [
                            f"🎬 [LONG-FORM TERJADWAL] `{final_title}`",
                            f"• Seri: {meta['series']}" + (f" ({meta['episode_code']})" if meta["episode_code"] else ""),
                            f"• Tayang Otomatis: {day_name}, {slot_date} pukul 19:00 WIB",
                            f"• SEO Tags: {len(copy_pkg['tags'])} tag (high-RPM & bilingual)",
                            f"• YouTube: {watch_url or '-'}",
                            f"• Cek/Tambah Thumbnail di Studio: {studio_url}",
                        ]
                    )
                )
        except Exception as exc:
            err_msg = str(exc)
            print(f"[longform_queue] Gagal upload/jadwalkan '{fname}': {err_msg}")
            if telegram_enabled():
                send_telegram_message(
                    f"⚠️ [LONG-FORM GAGAL UPLOAD] File `{fname}` gagal di-upload otomatis: {err_msg[:180]}\n"
                    "(Jika terkena limit kuota upload harian YouTube, file sisanya akan otomatis dilanjutkan di jadwal berikutnya.)"
                )
            if "quota" in err_msg.lower() or "uploadLimit" in err_msg or "403" in err_msg:
                break

    return results
