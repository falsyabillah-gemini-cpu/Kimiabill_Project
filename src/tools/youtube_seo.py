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


def append_shorts_title_hashtags(
    title: str,
    *,
    discipline: str = "kimia",
    section: str = "REGULER",
    max_len: int = 95,
) -> str:
    """Append 1-2 short relevant hashtags to YouTube Shorts title (+5% empirical edge, zero Long-Form clutter)."""
    base = re.sub(r"\s+", " ", str(title or "")).strip()
    if not base:
        return base
    low = base.lower()
    sec_up = str(section or "").upper()
    disc_low = str(discipline or "").lower()

    candidates: list[str] = ["#sains"]
    if "DAPUR" in sec_up:
        candidates.append("#kimiadapur")
    elif "KARAT" in sec_up:
        candidates.append("#risetsains")
    elif disc_low == "medisinal":
        candidates.append("#tubuh")
    else:
        candidates.append("#faktaunik")

    chosen: list[str] = []
    for tag in candidates:
        if tag.lower() in low:
            continue
        test_title = f"{base} {' '.join(chosen + [tag])}".strip()
        if len(test_title) <= max_len:
            chosen.append(tag)
        if len(chosen) >= 2:
            break
    return f"{base} {' '.join(chosen)}".strip() if chosen else base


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


def build_related_video_reminder_line(longform_match: Optional[dict[str, Any]]) -> str:
    """Return a 1-line YouTube Studio Related Video action reminder for Telegram notifications."""
    if not longform_match or not longform_match.get("youtube_url"):
        return "🔗 YouTube Studio: Tautkan *Related Video* ke Long-Form terkuat (mis. SJ08 Bapak Kimia Dipenggal) untuk dorong jam tayang 2027!"
    title = str(longform_match.get("title") or "Long-Form terkait").strip()
    url = str(longform_match.get("youtube_url") or "").strip()
    return f"🔗 YouTube Studio (*Related Video*): tautkan Short ini ke **{title}** ({url})!"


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
    title: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[list[str]] = None,
    series: Optional[str] = None,
) -> dict[str, Any]:
    """Update snippet title/tags/description/categoryId=27 on an existing YouTube video + sync playlist."""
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
        if title and title.strip():
            snip["title"] = title.strip()[:100]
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
        return {
            "ok": True,
            "video_id": vid,
            "title_updated": bool(title and title.strip()),
            "tags_count": len(snip.get("tags") or []),
            "playlist": pl_res,
        }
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


def fetch_live_youtube_schedule(max_results: int = 200) -> list[dict[str, Any]]:
    """Fetch live privacyStatus & publishAt across channel uploads via Apps Script or YouTube OAuth."""
    webhook_url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    if webhook_url:
        try:
            from src.tools.gdrive_sync import _post_webhook, _resolve_youtube_webhook

            yt_url, yt_tok = _resolve_youtube_webhook(webhook_url)
            res = _post_webhook(
                yt_url,
                {"action": "list_youtube_schedule", "max_results": max_results},
                timeout=45,
                token_override=yt_tok,
            )
            if isinstance(res, dict) and res.get("ok") and isinstance(res.get("videos"), list):
                return list(res["videos"])
        except Exception:
            pass

    token = _get_youtube_access_token()
    if not token:
        return []
    try:
        headers = {"Authorization": f"Bearer {token}"}
        ch_r = requests.get(
            "https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true",
            headers=headers,
            timeout=15,
        )
        ch_items = (ch_r.json() or {}).get("items") or [] if ch_r.ok else []
        uploads_id = (((ch_items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") if ch_items else None)
        if not uploads_id:
            return []
        video_ids: list[str] = []
        page_tok = ""
        while len(video_ids) < max_results:
            params: dict[str, Any] = {"part": "contentDetails", "playlistId": uploads_id, "maxResults": min(50, max_results - len(video_ids))}
            if page_tok:
                params["pageToken"] = page_tok
            pl_r = requests.get("https://www.googleapis.com/youtube/v3/playlistItems", headers=headers, params=params, timeout=15)
            if not pl_r.ok:
                break
            pl_d = pl_r.json() or {}
            items = pl_d.get("items") or []
            for it in items:
                vid = (it.get("contentDetails") or {}).get("videoId")
                if vid:
                    video_ids.append(vid)
            page_tok = str(pl_d.get("nextPageToken") or "")
            if not page_tok or not items:
                break
        out: list[dict[str, Any]] = []
        for i in range(0, len(video_ids), 50):
            chunk = video_ids[i : i + 50]
            vr = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                headers=headers,
                params={"part": "snippet,status,contentDetails", "id": ",".join(chunk)},
                timeout=20,
            )
            if not vr.ok:
                continue
            for v in (vr.json() or {}).get("items") or []:
                sn = v.get("snippet") or {}
                st = v.get("status") or {}
                cd = v.get("contentDetails") or {}
                dur_m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", str(cd.get("duration") or ""), flags=re.I)
                dur_sec = (
                    (int(dur_m.group(1) or 0) * 3600 + int(dur_m.group(2) or 0) * 60 + int(dur_m.group(3) or 0))
                    if dur_m
                    else 0
                )
                out.append(
                    {
                        "video_id": v.get("id"),
                        "title": sn.get("title") or "",
                        "published_at": sn.get("publishedAt") or "",
                        "privacy_status": st.get("privacyStatus") or "",
                        "publish_at": st.get("publishAt") or "",
                        "duration_sec": dur_sec,
                    }
                )
        return out
    except Exception:
        return []


def _parse_wib_dt(iso_str: str) -> Optional[datetime]:
    raw = str(iso_str or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.replace(tzinfo=WIB) if dt.tzinfo is None else dt.astimezone(WIB)
    except Exception:
        return None


def audit_and_resolve_youtube_conflicts(*, fix_conflicts: bool = False) -> dict[str, Any]:
    """Audit live YouTube Studio + local registries for schedule collisions and optionally move colliding slots."""
    from datetime import timedelta

    now_wib = datetime.now(WIB)
    live_videos = fetch_live_youtube_schedule(max_results=200)
    live_available = len(live_videos) > 0

    lf_path = BASE_DIR / "data" / "longform_uploaded.json"
    rs_path = BASE_DIR / "data" / "related_shorts_uploaded.json"
    vf_path = BASE_DIR / "data" / "viral_fb_morning.json"

    lf_rows: list[dict[str, Any]] = json.loads(lf_path.read_text("utf-8")) if lf_path.exists() else []
    rs_rows: list[dict[str, Any]] = json.loads(rs_path.read_text("utf-8")) if rs_path.exists() else []
    vf_rows: list[dict[str, Any]] = json.loads(vf_path.read_text("utf-8")) if vf_path.exists() else []

    lf_by_vid = {str(r.get("youtube_video_id") or ""): r for r in lf_rows if isinstance(r, dict) and r.get("youtube_video_id")}
    rs_by_vid = {str(r.get("youtube_video_id") or ""): r for r in rs_rows if isinstance(r, dict) and r.get("youtube_video_id")}

    def _norm_title(t: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", str(t or "").lower()).strip()

    lf_norm_titles = {_norm_title(r.get("title") or "") for r in lf_rows if isinstance(r, dict) and r.get("title")}
    lf_norm_titles.discard("")

    synced_legacy = 0
    lf_dirty = False
    rs_dirty = False

    # 1. Sync live YouTube Studio status & hidden legacy publishAt into longform_uploaded.json
    future_lf: list[dict[str, Any]] = []
    future_shorts: list[dict[str, Any]] = []
    taken_lf_dates: set[str] = set()
    taken_short_noon_dates: set[str] = set()
    taken_short_eve_dates: set[str] = set()

    for v in live_videos:
        vid = str(v.get("video_id") or "").strip()
        if not vid:
            continue
        priv = str(v.get("privacy_status") or "").lower()
        dur = int(v.get("duration_sec") or 0)
        title = str(v.get("title") or "")
        norm_t = _norm_title(title)
        is_lf = (vid in lf_by_vid) or dur > 90 or ("|" in title and dur == 0) or (bool(norm_t) and norm_t in lf_norm_titles)

        pub_at_dt = _parse_wib_dt(str(v.get("publish_at") or ""))
        published_dt = _parse_wib_dt(str(v.get("published_at") or ""))

        if vid in lf_by_vid:
            row = lf_by_vid[vid]
            if priv == "public" and row.get("is_public") is not True:
                row["is_public"] = True
                if published_dt:
                    row["scheduled_date_wib"] = published_dt.strftime("%Y-%m-%d")
                    row["scheduled_publish_iso"] = published_dt.isoformat(timespec="seconds")
                lf_dirty = True
                synced_legacy += 1
            elif priv == "private" and pub_at_dt and pub_at_dt > now_wib:
                new_d = pub_at_dt.strftime("%Y-%m-%d")
                new_iso = pub_at_dt.isoformat(timespec="seconds")
                if row.get("scheduled_publish_iso") != new_iso or row.get("scheduled_date_wib") != new_d:
                    row["scheduled_date_wib"] = new_d
                    row["scheduled_publish_iso"] = new_iso
                    lf_dirty = True
                    synced_legacy += 1

        if priv == "private" and pub_at_dt and pub_at_dt > now_wib:
            d_str = pub_at_dt.strftime("%Y-%m-%d")
            item = {"video_id": vid, "title": title, "dt": pub_at_dt, "date": d_str, "iso": pub_at_dt.isoformat(timespec="seconds")}
            if is_lf:
                future_lf.append(item)
                taken_lf_dates.add(d_str)
            else:
                future_shorts.append(item)
                if pub_at_dt.hour >= 16:
                    taken_short_eve_dates.add(d_str)
                else:
                    taken_short_noon_dates.add(d_str)
        elif priv == "public" and published_dt and published_dt >= (now_wib - timedelta(days=2)):
            d_str = published_dt.strftime("%Y-%m-%d")
            if is_lf:
                taken_lf_dates.add(d_str)
            elif published_dt.hour >= 16:
                taken_short_eve_dates.add(d_str)
            else:
                taken_short_noon_dates.add(d_str)

    # Also fold local registries into taken dates if live wasn't available
    for r in lf_rows:
        if isinstance(r, dict):
            sd = str(r.get("scheduled_date_wib") or "")[:10]
            if sd >= now_wib.strftime("%Y-%m-%d"):
                taken_lf_dates.add(sd)
    for r in rs_rows:
        if isinstance(r, dict):
            sd = str(r.get("scheduled_date_wib") or "")[:10]
            if sd >= now_wib.strftime("%Y-%m-%d"):
                taken_short_noon_dates.add(sd)

    # 2. Detect YouTube Studio collisions
    lf_by_date: dict[str, list[dict[str, Any]]] = {}
    for it in future_lf:
        lf_by_date.setdefault(it["date"], []).append(it)

    short_by_slot: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for it in future_shorts:
        slot_lbl = "malam" if it["dt"].hour >= 16 else "siang"
        short_by_slot.setdefault((it["date"], slot_lbl), []).append(it)

    lf_conflicts = {d: items for d, items in lf_by_date.items() if len(items) > 1}
    short_conflicts = {f"{d}_{sl}": items for (d, sl), items in short_by_slot.items() if len(items) > 1}

    # 3. Local Facebook slot overlap audit (within 07:00 viral or 12:00 series)
    fb_viral_dates: dict[str, list[str]] = {}
    for r in vf_rows:
        if isinstance(r, dict) and r.get("facebook_video_id"):
            fb_viral_dates.setdefault(str(r.get("scheduled_date_wib") or ""), []).append(str(r.get("facebook_video_id")))
    fb_series_dates: dict[str, list[str]] = {}
    for r in rs_rows:
        if isinstance(r, dict) and r.get("facebook_video_id"):
            fb_series_dates.setdefault(str(r.get("scheduled_date_wib") or ""), []).append(str(r.get("facebook_video_id")))
    fb_conflicts = {
        **{f"fb_07_{d}": v for d, v in fb_viral_dates.items() if d and len(v) > 1},
        **{f"fb_12_{d}": v for d, v in fb_series_dates.items() if d and len(v) > 1},
    }

    # Detect exact normalized-title duplicates anywhere across future_lf + future_shorts (even across buckets/dates)
    all_future_by_title: dict[str, list[dict[str, Any]]] = {}
    for bucket_lbl, lst in (("longform", future_lf), ("short", future_shorts)):
        for it in lst:
            nt = _norm_title(it["title"])
            if nt:
                all_future_by_title.setdefault(nt, []).append({**it, "_bucket": bucket_lbl})
    cross_title_dups = {nt: items for nt, items in all_future_by_title.items() if len(items) > 1}

    moved: list[dict[str, Any]] = []
    errors: list[str] = []
    unscheduled_vids: set[str] = set()

    if fix_conflicts and (lf_conflicts or short_conflicts or cross_title_dups):
        from src.tools.gdrive_sync import update_youtube_publish_status

        def _unschedule_duplicate(vid_id: str) -> dict[str, Any]:
            # Setting unlisted clears any YouTube Studio publishAt; returning to private keeps it an unscheduled private draft
            r1 = update_youtube_publish_status(vid_id, privacy_status="unlisted")
            if r1.get("ok"):
                r2 = update_youtube_publish_status(vid_id, privacy_status="private")
                return r2 if r2.get("ok") else r1
            return r1

        # Resolve Long-Form collisions: keep newly scheduled queue entries, then legacy mapped, then unmapped
        for d_str, items in sorted(lf_conflicts.items()):
            items_sorted = sorted(
                items,
                key=lambda it: (
                    0 if (it["video_id"] in lf_by_vid and lf_by_vid[it["video_id"]].get("status") != "existing_on_youtube")
                    else (1 if it["video_id"] in lf_by_vid else 2),
                    it["dt"],
                ),
            )
            seen_titles = {_norm_title(items_sorted[0]["title"])}
            for loser in items_sorted[1:]:
                vid = loser["video_id"]
                norm_t = _norm_title(loser["title"])
                if norm_t and norm_t in seen_titles:
                    res = _unschedule_duplicate(vid)
                    if res.get("ok"):
                        unscheduled_vids.add(vid)
                        moved.append({"type": "longform", "action": "unscheduled_duplicate", "video_id": vid, "title": loser["title"], "from": d_str, "to": None})
                    else:
                        errors.append(f"Gagal nonaktifkan duplikat Long-Form {vid}: {res}")
                    continue
                seen_titles.add(norm_t)
                row = lf_by_vid.get(vid, {})
                ep_code = str(row.get("episode_code") or "").upper()
                pref_wd = 0 if ep_code.startswith("DS") else (2 if ep_code.startswith("BM") else (4 if ep_code.startswith("SJ") else -1))
                chosen_dt: Optional[datetime] = None
                for allow_any_mwf in (False, True):
                    for offset in range(1, 120):
                        cand_d = (now_wib + timedelta(days=offset)).date()
                        wd = cand_d.weekday()
                        if wd not in (0, 2, 4):
                            continue
                        if not allow_any_mwf and pref_wd in (0, 2, 4) and wd != pref_wd:
                            continue
                        cand_str = cand_d.strftime("%Y-%m-%d")
                        if cand_str not in taken_lf_dates:
                            chosen_dt = datetime(cand_d.year, cand_d.month, cand_d.day, 19, 0, 0, tzinfo=WIB)
                            break
                    if chosen_dt is not None:
                        break
                if chosen_dt is None:
                    errors.append(f"Tidak ditemukan slot Long-Form kosong untuk {vid}")
                    continue
                new_iso = chosen_dt.isoformat(timespec="seconds")
                new_d = chosen_dt.strftime("%Y-%m-%d")
                res = update_youtube_publish_status(vid, privacy_status="private", publish_at_iso=new_iso)
                if res.get("ok"):
                    taken_lf_dates.add(new_d)
                    if vid in lf_by_vid:
                        lf_by_vid[vid]["scheduled_date_wib"] = new_d
                        lf_by_vid[vid]["scheduled_publish_iso"] = new_iso
                        lf_dirty = True
                    moved.append({"type": "longform", "action": "rescheduled", "video_id": vid, "title": loser["title"], "from": d_str, "to": new_iso})
                else:
                    errors.append(f"Gagal geser Long-Form {vid}: {res}")

        # Resolve Short collisions: keep registered `related_shorts_uploaded.json` item first
        for key, items in sorted(short_conflicts.items()):
            items_sorted = sorted(
                items,
                key=lambda it: (0 if it["video_id"] in rs_by_vid else 1, it["dt"]),
            )
            seen_titles = {_norm_title(items_sorted[0]["title"])}
            for loser in items_sorted[1:]:
                vid = loser["video_id"]
                norm_t = _norm_title(loser["title"])
                if norm_t and norm_t in seen_titles:
                    res = _unschedule_duplicate(vid)
                    if res.get("ok"):
                        unscheduled_vids.add(vid)
                        moved.append({"type": "short", "action": "unscheduled_duplicate", "video_id": vid, "title": loser["title"], "from": key, "to": None})
                    else:
                        errors.append(f"Gagal nonaktifkan duplikat Short {vid}: {res}")
                    continue
                seen_titles.add(norm_t)
                chosen_dt = None
                for offset in range(1, 150):
                    cand_d = (now_wib + timedelta(days=offset)).date()
                    if cand_d.weekday() == 0:
                        continue
                    cand_str = cand_d.strftime("%Y-%m-%d")
                    if cand_str not in taken_short_noon_dates:
                        chosen_dt = datetime(cand_d.year, cand_d.month, cand_d.day, 12, 0, 0, tzinfo=WIB)
                        break
                if chosen_dt is None:
                    errors.append(f"Tidak ditemukan slot Short kosong untuk {vid}")
                    continue
                new_iso = chosen_dt.isoformat(timespec="seconds")
                new_d = chosen_dt.strftime("%Y-%m-%d")
                res = update_youtube_publish_status(vid, privacy_status="private", publish_at_iso=new_iso)
                if res.get("ok"):
                    taken_short_noon_dates.add(new_d)
                    if vid in rs_by_vid:
                        rs_by_vid[vid]["scheduled_date_wib"] = new_d
                        rs_by_vid[vid]["scheduled_publish_iso"] = new_iso
                        rs_dirty = True
                    moved.append({"type": "short", "action": "rescheduled", "video_id": vid, "title": loser["title"], "from": key, "to": new_iso})
                else:
                    errors.append(f"Gagal geser Short {vid}: {res}")

        # Sweep any remaining cross-bucket / cross-date exact-title duplicates
        for nt, items in sorted(cross_title_dups.items()):
            active = [it for it in items if it["video_id"] not in unscheduled_vids]
            if len(active) <= 1:
                continue
            active_sorted = sorted(
                active,
                key=lambda it: (
                    0 if (it["video_id"] in lf_by_vid and lf_by_vid[it["video_id"]].get("status") != "existing_on_youtube")
                    else (1 if (it["video_id"] in lf_by_vid or it["video_id"] in rs_by_vid) else 2),
                    it["dt"],
                ),
            )
            for loser in active_sorted[1:]:
                vid = loser["video_id"]
                res = _unschedule_duplicate(vid)
                if res.get("ok"):
                    unscheduled_vids.add(vid)
                    moved.append({"type": loser.get("_bucket", "video"), "action": "unscheduled_duplicate", "video_id": vid, "title": loser["title"], "from": loser["date"], "to": None})
                else:
                    errors.append(f"Gagal nonaktifkan duplikat lintas-slot {vid}: {res}")

    if lf_dirty:
        lf_path.write_text(json.dumps(lf_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if rs_dirty:
        rs_path.write_text(json.dumps(rs_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": not errors,
        "live_available": live_available,
        "live_videos_scanned": len(live_videos),
        "synced_legacy_records": synced_legacy,
        "future_longform_count": len(future_lf),
        "future_shorts_count": len(future_shorts),
        "longform_conflicts": {k: [x["video_id"] for x in v] for k, v in lf_conflicts.items()},
        "short_conflicts": {k: [x["video_id"] for x in v] for k, v in short_conflicts.items()},
        "fb_conflicts": fb_conflicts,
        "moved": moved,
        "errors": errors,
    }

