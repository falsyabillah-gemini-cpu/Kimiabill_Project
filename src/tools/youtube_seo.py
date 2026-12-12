"""YouTube SEO, high-RPM keyword tags, CTA packaging, playlist sync & scheduled first-comment helper."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import requests

WIB = ZoneInfo("Asia/Jakarta")
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# High-RPM Indonesian + bilingual technical keyword banks by series & topic tokens
SERIES_HIGH_RPM_TAGS: dict[str, list[str]] = {
    "Bedah Material": [
        "bedah material",
        "teknologi material",
        "inovasi teknologi",
        "material masa depan",
        "rekayasa material",
        "sains populer indonesia",
        "kimia material",
        "edukasi sains",
    ],
    "Sejarah Sains": [
        "sejarah sains",
        "sejarah teknologi",
        "penemuan sains",
        "tokoh ilmuwan dunia",
        "kisah nyata sains",
        "sains populer indonesia",
        "kimia medisinal",
        "edukasi sains",
    ],
    "Daily Science": [
        "daily science",
        "sains sehari hari",
        "kimia dapur",
        "fakta sains unik",
        "sains kehidupan",
        "sains populer indonesia",
        "edukasi kesehatan",
        "edukasi sains",
    ],
}

TOPIC_KEYWORD_EXPANSIONS: list[tuple[str, list[str]]] = [
    (r"aerogel|udara", ["aerogel", "silica aerogel", "material teringan", "insulasi termal", "teknologi nasa"]),
    (r"nitinol|memori|kristal|martensit|austenit", ["nitinol", "shape memory alloy", "logam pintar", "titanium nikel", "teknologi medis"]),
    (r"grafena|graphene|pensil|karbon", ["grafena", "graphene", "baterai kendaraan listrik", "semikonduktor", "nanoteknologi"]),
    (r"vantablack|hitam|cahaya|9996", ["vantablack", "carbon nanotube", "penyerap cahaya", "teknologi optik", "teleskop luar angkasa"]),
    (r"rupert|peluru|layar|smartphone|kaca", ["prince rupert drop", "kaca anti peluru", "gorilla glass", "tegangan kaca", "fisika material"]),
    (r"timbal|patterson|bensin|umur bumi", ["clair patterson", "bahaya timbal", "bensin bertimbal", "pencemaran lingkungan", "kimia analitik"]),
    (r"haber|pupuk|roti|nobel", ["fritz haber", "proses haber bosch", "amonia industri", "sejarah kimia", "ketahanan pangan"]),
    (r"radium|kalsium|tulang|kuas", ["radium girls", "radiasi radioaktif", "toksikologi industri", "keselamatan kerja", "sejarah medis"]),
    (r"klorin|cuci tangan|semmelweis|kuman", ["ignaz semmelweis", "sejarah kedokteran", "desinfektan klorin", "mikrobiologi", "kesehatan publik"]),
    (r"kiralitas|molekul|kelsey|farmasi|thalidomide", ["frances kelsey", "kiralitas molekul", "farmakologi", "keamanan obat fda", "kimia organik"]),
]

PLAYLIST_DESCRIPTIONS: dict[str, str] = {
    "Bedah Material": "Kupas tuntas material tercanggih di dunia, sifat kimia-fisika ekstremnya, dan aplikasi teknologi masa depan — setiap Rabu 19:00 WIB di @kimiabill.",
    "Sejarah Sains": "Kisah nyata ilmuwan, penemuan paling berpengaruh, dan dilema etika di balik sejarah sains dunia — setiap Jumat 19:00 WIB di @kimiabill.",
    "Daily Science": "Penjelasan sains sehari-hari dari dapur sampai tubuh manusia secara ringkas & logis — setiap Senin 19:00 WIB di @kimiabill.",
}


def _dedupe_tags_within_limit(tags: list[str], *, max_count: int = 15, max_total_chars: int = 460) -> list[str]:
    """Return clean, deduplicated YouTube tags keeping total comma-joined size safely under 500 chars."""
    seen: set[str] = set()
    cleaned: list[str] = []
    total_len = 0
    for raw in tags:
        t = re.sub(r"\s+", " ", str(raw or "").lstrip("#").strip())
        if len(t) < 2 or len(t) > 48:
            continue
        low = t.lower()
        if low in seen:
            continue
        add_len = len(t) + (1 if cleaned else 0)
        if len(cleaned) >= max_count or (total_len + add_len) > max_total_chars:
            continue
        seen.add(low)
        cleaned.append(t)
        total_len += add_len
    return cleaned


def build_seo_tags(
    *,
    topic_hint: str,
    series: str,
    episode_code: str = "",
    base_tags: Optional[list[str]] = None,
    longform_title: str = "",
    is_short: bool = False,
) -> list[str]:
    """Build up to 15 high-RPM + bilingual topic SEO tags for YouTube."""
    candidates: list[str] = []
    if base_tags:
        candidates.extend(base_tags)

    candidates.append("kimiabill")
    if series:
        candidates.append(series.lower())

    blob = f"{topic_hint} {longform_title} {episode_code}".lower()
    for pattern, exp_tags in TOPIC_KEYWORD_EXPANSIONS:
        if re.search(pattern, blob, flags=re.IGNORECASE):
            candidates.extend(exp_tags)

    # Extract meaningful Indonesian topic tokens from title/hint
    stop = {
        "yang", "dari", "untuk", "dengan", "pada", "dalam", "kenapa", "mengapa", "cara",
        "rahasia", "misteri", "part1", "part2", "part", "ini", "itu", "lebih", "paling",
        "belum", "sudah", "punya", "bikin", "saat", "karena", "menolak", "dituduh",
    }
    words = [w for w in re.findall(r"[a-z0-9]{4,}", blob) if w not in stop and not w.startswith(("bm0", "sj0", "ds0"))]
    for w in words[:4]:
        candidates.append(w)

    candidates.extend(SERIES_HIGH_RPM_TAGS.get(series, ["sains populer indonesia", "edukasi sains", "fakta sains"]))
    if is_short:
        candidates.append("youtube shorts sains")
    return _dedupe_tags_within_limit(candidates, max_count=15, max_total_chars=460)


def build_high_conversion_description(
    *,
    core_description: str,
    topic_hint: str,
    series: str,
    episode_code: str = "",
    is_short: bool = False,
    longform_match: Optional[dict[str, Any]] = None,
    hashtags: Optional[list[str]] = None,
) -> str:
    """Build structured above-the-fold CTA + binge-watch + high-RPM description."""
    lines: list[str] = []
    if is_short:
        if longform_match and longform_match.get("youtube_url"):
            lf_url = longform_match["youtube_url"]
            lf_title = longform_match.get("title") or topic_hint
            lines.append(
                f"🎬 Tonton versi lengkapnya via tombol 'Video Terkait' di atas layar atau klik 👉 {lf_url}"
            )
            lines.append(f"Episode Penuh: {lf_title}")
            lines.append("")
        else:
            lines.append("🎬 Tonton pembahasan sains lengkapnya di menu 'Video Terkait' pada layar Shorts ini!")
            lines.append("")

    if core_description.strip():
        lines.append(core_description.strip())
        lines.append("")

    if not is_short:
        lines.extend(
            [
                "💡 Poin Penting Episode Ini:",
                f"• Topik Utama: {topic_hint}",
                f"• Seri: {series}" + (f" ({episode_code})" if episode_code else ""),
                "",
                "💬 Diskusi: Menurutmu bagian mana yang paling mengejutkan, atau topik sains/teknologi apa berikutnya yang wajib kita bedah? Tulis di komentar!",
                "🔔 Subscribe @kimiabill & cek playlist seri lainnya biar maraton belajarmu makin seru!",
                "",
            ]
        )
    else:
        lines.extend(
            [
                f"📚 Seri: {series}" + (f" ({episode_code})" if episode_code else "") + " — tayang lengkap setiap minggu di @kimiabill",
                "💬 Tim yang baru tahu fakta ini atau udah pernah dengar? Vote di kolom komentar & Subscribe biar nggak ketinggalan episode berikutnya!",
                "",
            ]
        )

    series_tag = "#" + re.sub(r"\s+", "", series) if series else "#FaktaSains"
    default_tags = ["#Kimiabill", "#Sains", series_tag, "#Edukasi", "#Shorts" if is_short else "#SainsPopuler"]
    merged_hash: list[str] = []
    seen_h: set[str] = set()
    for raw_h in list(hashtags or []) + default_tags:
        h = "#" + str(raw_h or "").lstrip("#").strip()
        if len(h) > 1 and h.lower() not in seen_h:
            seen_h.add(h.lower())
            merged_hash.append(h)
        if len(merged_hash) >= 6:
            break
    lines.append(" ".join(merged_hash))
    return "\n".join(lines).strip()


def _get_youtube_access_token() -> Optional[str]:
    try:
        from src.tools.gdrive_sync import _get_direct_youtube_access_token

        return _get_direct_youtube_access_token()
    except Exception:
        return None


def ensure_series_playlist_and_add(video_id: str, series: str) -> dict[str, Any]:
    """Find or create the @kimiabill series playlist and add `video_id` into it (idempotent)."""
    vid = (video_id or "").strip()
    ser = (series or "").strip()
    if not vid or not ser:
        return {"ok": False, "reason": "missing_args"}
    token = _get_youtube_access_token()
    if not token:
        return {"ok": False, "reason": "no_youtube_oauth"}

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50",
            headers=headers,
            timeout=20,
        )
        r.raise_for_status()
        items = r.json().get("items") or []
        playlist_id: Optional[str] = None
        for pl in items:
            pl_title = str((pl.get("snippet") or {}).get("title") or "").strip().lower()
            if ser.lower() in pl_title:
                playlist_id = pl.get("id")
                break

        if not playlist_id:
            desc = PLAYLIST_DESCRIPTIONS.get(ser, f"Kumpulan episode seri {ser} di channel @kimiabill.")
            cr = requests.post(
                "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status",
                headers=headers,
                json={
                    "snippet": {"title": f"{ser} | Kimiabill", "description": desc, "defaultLanguage": "id"},
                    "status": {"privacyStatus": "public"},
                },
                timeout=20,
            )
            cr.raise_for_status()
            playlist_id = cr.json().get("id")

        if not playlist_id:
            return {"ok": False, "reason": "playlist_create_failed"}

        # Check if video already inside this playlist
        chk = requests.get(
            f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId={playlist_id}&videoId={vid}&maxResults=5",
            headers=headers,
            timeout=20,
        )
        if chk.status_code == 200 and (chk.json().get("items") or []):
            return {"ok": True, "playlist_id": playlist_id, "already_in_playlist": True}

        ins = requests.post(
            "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
            headers=headers,
            json={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": vid},
                }
            },
            timeout=20,
        )
        ins.raise_for_status()
        return {"ok": True, "playlist_id": playlist_id, "added": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def enrich_existing_youtube_video(
    video_id: str,
    *,
    description: Optional[str] = None,
    tags: Optional[list[str]] = None,
    series: Optional[str] = None,
) -> dict[str, Any]:
    """Update snippet tags/description/categoryId=27 on an existing YouTube video + sync playlist."""
    vid = (video_id or "").strip()
    if not vid:
        return {"ok": False, "reason": "missing_video_id"}
    token = _get_youtube_access_token()
    if not token:
        return {"ok": False, "reason": "no_youtube_oauth"}

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        r = requests.get(
            f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={vid}",
            headers=headers,
            timeout=20,
        )
        r.raise_for_status()
        items = r.json().get("items") or []
        if not items:
            return {"ok": False, "reason": "video_not_found"}
        snip = dict(items[0].get("snippet") or {})
        if description:
            snip["description"] = description
        if tags:
            snip["tags"] = _dedupe_tags_within_limit(tags, max_count=15, max_total_chars=460)
        snip["categoryId"] = "27"
        snip["defaultLanguage"] = "id"

        upd = requests.put(
            "https://www.googleapis.com/youtube/v3/videos?part=snippet",
            headers=headers,
            json={"id": vid, "snippet": snip},
            timeout=25,
        )
        upd.raise_for_status()
        pl_res = ensure_series_playlist_and_add(vid, series) if series else {"ok": True, "skipped_playlist": True}
        return {"ok": True, "video_id": vid, "tags_count": len(snip.get("tags") or []), "playlist": pl_res}
    except Exception as exc:
        return {"ok": False, "video_id": vid, "error": str(exc)}


def post_scheduled_first_comments_if_live() -> list[dict[str, Any]]:
    """Auto-post saved engagement/CTA `first_comment` once a scheduled Short or Long-Form turns Public."""
    token = _get_youtube_access_token()
    webhook_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if not token and not webhook_url:
        return []

    now_wib = datetime.now(WIB)
    results: list[dict[str, Any]] = []
    registry_paths = [
        BASE_DIR / "data" / "related_shorts_uploaded.json",
        BASE_DIR / "data" / "longform_uploaded.json",
        BASE_DIR / "data" / "viral_fb_morning.json",
    ]
    for path in registry_paths:
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(rows, list):
                continue
        except Exception:
            continue

        dirty = False
        for row in rows:
            if not isinstance(row, dict):
                continue
            yt_done = bool(row.get("comment_posted"))
            fb_vid = str(row.get("facebook_video_id") or "").strip()
            fb_done = bool(row.get("fb_comment_posted")) or not fb_vid
            if yt_done and fb_done:
                continue
            vid = str(row.get("youtube_video_id") or "").strip()
            comment_txt = str(row.get("pinned_comment") or "").strip()
            sched_iso = str(row.get("scheduled_publish_iso") or "").strip()
            if not (comment_txt and sched_iso and (vid or fb_vid)):
                continue
            try:
                sched_dt = datetime.fromisoformat(sched_iso)
                if sched_dt.tzinfo is None:
                    sched_dt = sched_dt.replace(tzinfo=WIB)
                if sched_dt > now_wib:
                    continue
            except Exception:
                continue

            if not yt_done and vid:
                # Verify public status first when direct token is available
                posted = False
                if token:
                    try:
                        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
                        yt_public = True
                        vr = requests.get(
                            f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}",
                            headers=headers,
                            timeout=15,
                        )
                        if vr.status_code == 200:
                            v_items = vr.json().get("items") or []
                            priv = ((v_items[0].get("status") or {}).get("privacyStatus") if v_items else "")
                            if priv != "public":
                                yt_public = False
                        if yt_public:
                            cr = requests.post(
                                "https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
                                headers=headers,
                                json={
                                    "snippet": {
                                        "videoId": vid,
                                        "topLevelComment": {"snippet": {"textOriginal": comment_txt[:800]}},
                                    }
                                },
                                timeout=20,
                            )
                            posted = cr.status_code in (200, 201)
                    except Exception:
                        posted = False
                elif webhook_url:
                    try:
                        from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook

                        yt_url, yt_tok = _resolve_youtube_webhook(webhook_url)
                        cres = _post_webhook(
                            yt_url,
                            {"action": "post_comment", "video_id": vid, "comment_text": comment_txt[:800]},
                            timeout=45,
                            token_override=yt_tok,
                        )
                        posted = bool(cres.get("ok"))
                    except Exception:
                        posted = False

                if posted:
                    row["comment_posted"] = True
                    row["comment_posted_at_wib"] = now_wib.isoformat(timespec="seconds")
                    dirty = True
                    results.append({"video_id": vid, "registry": path.name, "comment_posted": True})

            if not fb_done and fb_vid:
                try:
                    from src.tools.social_publisher import (
                        facebook_enabled,
                        format_fb_comment_with_youtube,
                        post_facebook_comment,
                    )

                    if facebook_enabled():
                        lf_info = row.get("matched_longform") or {}
                        full_yt_url = str(lf_info.get("youtube_url") or "").strip()
                        if not full_yt_url and row.get("episode_code") and path.name == "related_shorts_uploaded.json":
                            try:
                                from src.tools.related_shorts_queue import match_probable_longform

                                looked_lf = match_probable_longform(
                                    str(row.get("title") or ""),
                                    str(row.get("series") or ""),
                                    episode_code=str(row.get("episode_code") or ""),
                                )
                                if looked_lf and looked_lf.get("youtube_url"):
                                    full_yt_url = str(looked_lf["youtube_url"]).strip()
                                    row["matched_longform"] = looked_lf
                                    dirty = True
                            except Exception:
                                pass
                        yt_url_row = str(row.get("youtube_url") or "").strip()
                        if not full_yt_url and "/watch?v=" in yt_url_row:
                            full_yt_url = yt_url_row
                        fb_comment_txt = format_fb_comment_with_youtube(
                            comment_txt,
                            full_video_url=full_yt_url,
                            short_url=yt_url_row,
                        )
                        fb_cres = post_facebook_comment(fb_vid, fb_comment_txt)
                        if fb_cres.get("ok"):
                            row["fb_comment_posted"] = True
                            row["fb_comment_posted_at_wib"] = now_wib.isoformat(timespec="seconds")
                            dirty = True
                            results.append({"facebook_video_id": fb_vid, "registry": path.name, "fb_comment_posted": True})
                except Exception:
                    pass

        if dirty:
            path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return results
