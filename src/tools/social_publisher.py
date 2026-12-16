"""Agent 7 Tool: Multi-Platform Social Media Publisher (YouTube Shorts, Instagram Reels, TikTok).

Supports:
- Safe `dry_run` mode (builds thumbnail + SEO copy package without uploading).
- Safe `draft` mode (YouTube `unlisted`, TikTok `inbox/draft`).
- Full `public` mode for 24/7 hands-off automation once credentials are configured in `.env`.
- Optional 1-API Social Bridge (`SOCIAL_BRIDGE_WEBHOOK_URL`) for Upload-Post / Ayrshare / Late.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Literal, Optional

import requests

from src.state import Agent7Output, PlatformCopy, PlatformPublishResult


PublishMode = Literal["dry_run", "draft", "public"]


def _format_full_caption(copy: PlatformCopy) -> str:
    tags = " ".join(copy.hashtags)
    return f"{copy.caption}\n\n{tags}".strip()


def _publish_youtube_shorts(
    video_path: Path,
    thumbnail_path: Path | None,
    copy: PlatformCopy,
    mode: PublishMode,
) -> PlatformPublishResult:
    if mode == "dry_run":
        return PlatformPublishResult(
            platform="youtube_shorts",
            mode=mode,
            status="packaged_only",
            detail="Dry-run: judul, deskripsi, dan thumbnail YouTube Shorts siap diunggah.",
        )

    client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    if not (client_id and client_secret and refresh_token):
        return PlatformPublishResult(
            platform="youtube_shorts",
            mode=mode,
            status="skipped_missing_creds",
            detail="Isi YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN di .env untuk auto-upload YouTube Shorts.",
        )

    # 1. Exchange refresh token for access token
    tok_resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    tok_resp.raise_for_status()
    access_token = tok_resp.json()["access_token"]
    auth_hdr = {"Authorization": f"Bearer {access_token}"}

    # 2. Initiate resumable upload to YouTube Data API v3
    privacy = "public" if mode == "public" else "unlisted"
    metadata = {
        "snippet": {
            "title": copy.title[:95],
            "description": _format_full_caption(copy),
            "tags": [t.lstrip("#") for t in copy.hashtags],
            "categoryId": "27",  # Education
            "defaultLanguage": "id",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    init_resp = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={**auth_hdr, "Content-Type": "application/json; charset=UTF-8"},
        json=metadata,
        timeout=30,
    )
    init_resp.raise_for_status()
    upload_url = init_resp.headers["Location"]

    # 3. Upload video binary
    with open(video_path, "rb") as vf:
        up_resp = requests.put(
            upload_url,
            headers={**auth_hdr, "Content-Type": "video/mp4"},
            data=vf,
            timeout=300,
        )
    up_resp.raise_for_status()
    vid_id = up_resp.json()["id"]

    # 4. Upload custom thumbnail if available
    if thumbnail_path and thumbnail_path.exists():
        with open(thumbnail_path, "rb") as tf:
            requests.post(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid_id}",
                headers={**auth_hdr, "Content-Type": "image/jpeg"},
                data=tf,
                timeout=60,
            )

    return PlatformPublishResult(
        platform="youtube_shorts",
        mode=mode,
        status="published" if mode == "public" else "uploaded_draft",
        post_id=vid_id,
        post_url=f"https://youtube.com/shorts/{vid_id}",
        detail=f"Berhasil upload YouTube Shorts (privacy={privacy}).",
    )


def _publish_instagram_reels(
    video_path: Path,
    thumbnail_path: Path | None,
    copy: PlatformCopy,
    mode: PublishMode,
) -> PlatformPublishResult:
    if mode == "dry_run":
        return PlatformPublishResult(
            platform="instagram_reels",
            mode=mode,
            status="packaged_only",
            detail="Dry-run: caption, hashtag, dan cover Instagram Reels siap diunggah.",
        )

    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    ig_user_id = os.environ.get("INSTAGRAM_IG_USER_ID")
    public_base = os.environ.get("PUBLIC_MEDIA_BASE_URL", "").rstrip("/")
    if not (token and ig_user_id and public_base):
        return PlatformPublishResult(
            platform="instagram_reels",
            mode=mode,
            status="skipped_missing_creds",
            detail="Isi INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_IG_USER_ID, dan PUBLIC_MEDIA_BASE_URL di .env untuk auto-upload IG Reels.",
        )

    video_url = f"{public_base}/{video_path.name}"
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": _format_full_caption(copy),
        "share_to_feed": "true",
        "access_token": token,
    }
    if thumbnail_path and thumbnail_path.exists():
        payload["cover_url"] = f"{public_base}/{thumbnail_path.name}"

    c_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{ig_user_id}/media",
        data=payload,
        timeout=60,
    )
    c_resp.raise_for_status()
    creation_id = c_resp.json()["id"]

    # Poll processing status up to 90s
    for _ in range(18):
        st = requests.get(
            f"https://graph.facebook.com/v21.0/{creation_id}",
            params={"fields": "status_code", "access_token": token},
            timeout=20,
        ).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram container error: {st}")
        time.sleep(5)

    if mode != "public":
        return PlatformPublishResult(
            platform="instagram_reels",
            mode=mode,
            status="uploaded_draft",
            post_id=creation_id,
            detail="IG Reels container siap (mode=draft; belum di-publish ke feed publik).",
        )

    pub_resp = requests.post(
        f"https://graph.facebook.com/v21.0/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=60,
    )
    pub_resp.raise_for_status()
    media_id = pub_resp.json()["id"]
    return PlatformPublishResult(
        platform="instagram_reels",
        mode=mode,
        status="published",
        post_id=media_id,
        detail="Berhasil publish Instagram Reels.",
    )


def _publish_tiktok(
    video_path: Path,
    copy: PlatformCopy,
    mode: PublishMode,
) -> PlatformPublishResult:
    if mode == "dry_run":
        return PlatformPublishResult(
            platform="tiktok",
            mode=mode,
            status="packaged_only",
            detail="Dry-run: caption, hashtag, dan cover TikTok siap diunggah.",
        )

    token = os.environ.get("TIKTOK_ACCESS_TOKEN")
    if not token:
        return PlatformPublishResult(
            platform="tiktok",
            mode=mode,
            status="skipped_missing_creds",
            detail="Isi TIKTOK_ACCESS_TOKEN di .env (atau gunakan SOCIAL_BRIDGE_WEBHOOK_URL) untuk auto-upload TikTok.",
        )

    file_size = video_path.stat().st_size
    endpoint = (
        "https://open.tiktokapis.com/v2/post/publish/video/init/"
        if mode == "public"
        else "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
    )
    body = {
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": file_size,
            "chunk_size": file_size,
            "total_chunk_count": 1,
        }
    }
    if mode == "public":
        body["post_info"] = {
            "title": _format_full_caption(copy)[:2200],
            "privacy_level": "PUBLIC_TO_EVERYONE",
        }

    init_resp = requests.post(
        endpoint,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=body,
        timeout=30,
    )
    init_resp.raise_for_status()
    data = init_resp.json().get("data", {})
    upload_url = data["upload_url"]
    publish_id = data.get("publish_id")

    with open(video_path, "rb") as vf:
        put_resp = requests.put(
            upload_url,
            headers={
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
                "Content-Type": "video/mp4",
            },
            data=vf,
            timeout=300,
        )
    put_resp.raise_for_status()
    return PlatformPublishResult(
        platform="tiktok",
        mode=mode,
        status="published" if mode == "public" else "uploaded_draft",
        post_id=publish_id,
        detail="Berhasil kirim ke TikTok (" + ("Direct Publish" if mode == "public" else "Draft Inbox") + ").",
    )


def facebook_enabled() -> bool:
    return bool(
        os.environ.get("FACEBOOK_PAGE_ID", "").strip()
        and os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    )


def _redact_fb_token(text: str, *tokens: str) -> str:
    out = text or ""
    for tok in tokens:
        if tok and out:
            out = out.replace(tok, "***FB_TOKEN***")
    return out


_FB_PAGE_TOKEN_CACHE: dict[tuple[str, str], str] = {}


def _resolve_fb_page_token(page_id: str, raw_token: str) -> str:
    """Resolve a Facebook Page Access Token (auto-exchanging a User Token via Graph API when needed)."""
    pid = (page_id or "").strip()
    tok = (raw_token or "").strip()
    if not (pid and tok):
        return tok
    key = (pid, tok)
    if key in _FB_PAGE_TOKEN_CACHE:
        return _FB_PAGE_TOKEN_CACHE[key]
    try:
        r = requests.get(
            f"https://graph.facebook.com/v21.0/{pid}",
            params={"fields": "access_token", "access_token": tok},
            timeout=10,
        )
        if r.status_code == 200:
            ptok = str((r.json() or {}).get("access_token") or "").strip()
            if ptok:
                _FB_PAGE_TOKEN_CACHE[key] = ptok
                return ptok
    except Exception:
        pass
    try:
        r_acc = requests.get(
            "https://graph.facebook.com/v21.0/me/accounts",
            params={"fields": "id,access_token", "access_token": tok},
            timeout=10,
        )
        if r_acc.status_code == 200:
            for item in (r_acc.json() or {}).get("data") or []:
                if str(item.get("id") or "").strip() == pid and item.get("access_token"):
                    ptok = str(item["access_token"]).strip()
                    _FB_PAGE_TOKEN_CACHE[key] = ptok
                    return ptok
    except Exception:
        pass
    _FB_PAGE_TOKEN_CACHE[key] = tok
    return tok


_FB_TEEN_SAFE_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\bpembunuh\s+massal\b", "dampak besar"),
    (r"\bpembunuh\b", "zat ekstrem"),
    (r"\bmembunuh\b", "menghentikan"),
    (r"\bbunuh\b", "hentikan"),
    (r"\brumah\s+sakit\s+jiwa\b", "klinis neurologis"),
    (r"\bpabrik\s+obat\s+kanker\s+langka\b", "sumber senyawa medis langka"),
    (r"\bobat\s+kanker\b", "senyawa medis"),
    (r"\bkanker\b", "sel abnormal"),
    (r"\btembakau\b", "tanaman unik ini"),
    (r"\bberdarah\b", "merah menyala"),
    (r"\bpanas\s+meledak\b", "panas ekstrem"),
    (r"\bmeledak\b", "bereaksi cepat"),
    (r"\bledakan\b", "reaksi cepat"),
    (r"\bzat\s+radioaktif\s+berbahaya\b", "elemen energi tinggi"),
    (r"\bradioaktif\b", "energi tinggi"),
    (r"\bberacun\b", "senyawa keras"),
    (r"\bracun\b", "zat keras"),
    (r"\blumpuhkan\b", "hentikan"),
    (r"\bpenghancur\b", "perusak struktur"),
    (r"\btragis\b", "mengejutkan"),
    (r"\bmau\s+mati\b", "terasa sangat berat"),
    (r"\bgila\b", "ekstrem"),
    (r"\bterbakar\b", "terasa sangat panas"),
    (r"\brokok\b", "zat tertentu"),
    (r"\bnikotin\b", "senyawa alami"),
    (r"\bnarkoba\b", "zat kimia khusus"),
    (r"\bganja\b", "senyawa botani"),
    (r"\balkohol\b", "senyawa etanol"),
    (r"\bdipenggal\b", "dihukum berat"),
    (r"\bkorupsi\b", "tuduhan besar"),
    (r"\bnuklir\b", "energi atom"),
]

_FB_UNSAFE_TAG_TERMS = (
    "tembakau",
    "kanker",
    "racun",
    "beracun",
    "pembunuh",
    "bunuh",
    "meledak",
    "ledakan",
    "radioaktif",
    "berdarah",
    "darah",
    "narkoba",
    "rokok",
    "nikotin",
    "alkohol",
    "ganja",
    "gila",
    "tragis",
    "penghancur",
    "lumpuh",
    "rumahsakitjiwa",
    "dipenggal",
    "nuklir",
    "korupsi",
)


def sanitize_fb_teen_safe_text(text: str) -> str:
    """Perhalus kata pemicu filter usia 13+ Meta khusus teks Facebook tanpa mengubah konten YouTube atau URL."""
    import re as _re

    urls: list[str] = []

    def _stash_url(m: Any) -> str:
        urls.append(m.group(0))
        return f"__FB_URL_{len(urls) - 1}__"

    def _match_case(m: Any, repl: str) -> str:
        s = m.group(0)
        if s.isupper():
            return repl.upper()
        if s.istitle():
            return repl.title()
        if s[:1].isupper():
            return repl[0].upper() + repl[1:]
        return repl

    out = _re.sub(r"https?://\S+", _stash_url, str(text or ""))
    for pat, repl in _FB_TEEN_SAFE_REPLACEMENTS:
        out = _re.sub(pat, lambda m, r=repl: _match_case(m, r), out, flags=_re.IGNORECASE)
    for idx, u in enumerate(urls):
        out = out.replace(f"__FB_URL_{idx}__", u)
    return _re.sub(r"[ \t]{2,}", " ", out).strip()


def _build_fb_description(caption: str, hashtags: list[str] | None = None) -> str:
    import re as _re

    # Remove bare external youtube.com links from main FB feed text (link belongs in first comment for max reach)
    clean_cap = _re.sub(
        r"(?:Tonton versi lengkapnya[^\n]*:?\s*)?https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+",
        "",
        caption or "",
        flags=_re.IGNORECASE,
    )
    clean_cap = sanitize_fb_teen_safe_text(_re.sub(r"\n{3,}", "\n\n", clean_cap).strip())
    tag_tokens: list[str] = []
    for raw in hashtags or []:
        t = str(raw).strip()
        if not t:
            continue
        t = t if t.startswith("#") else f"#{''.join(t.split())}"
        tag_body = t.lstrip("#").lower()
        if any(bad in tag_body for bad in _FB_UNSAFE_TAG_TERMS):
            continue
        if t.lower() not in [x.lower() for x in tag_tokens]:
            tag_tokens.append(t)
    tags_str = " ".join(tag_tokens[:10])
    return f"{clean_cap}\n\n{tags_str}".strip() if tags_str else clean_cap


def format_fb_comment_with_youtube(
    pinned_comment: str | None,
    *,
    full_video_url: str | None = None,
    short_url: str | None = None,
) -> str:
    """Attach the full YouTube video link (preferred) or Short link onto Facebook first/pinned comment."""
    base = str(pinned_comment or "").strip()
    full_u = str(full_video_url or "").strip()
    short_u = str(short_url or "").strip()

    if full_u and full_u not in base:
        suffix = f"🎬 Tonton video lengkapnya di YouTube: {full_u}"
        return f"{base}\n\n{suffix}".strip() if base else suffix
    if not full_u and short_u and short_u not in base:
        suffix = f"▶️ Tonton juga di YouTube Shorts: {short_u}"
        return f"{base}\n\n{suffix}".strip() if base else suffix
    return base


def post_facebook_comment(fb_video_id: str, comment_text: str) -> dict[str, Any]:
    """Post a top-level engagement/CTA comment on a Facebook Page Reel or Video."""
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    raw_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    vid = (fb_video_id or "").strip()
    txt = sanitize_fb_teen_safe_text((comment_text or "").strip())[:800]
    if not (page_id and raw_token and vid and txt):
        return {"ok": False, "skipped": "missing_args_or_creds"}
    token = _resolve_fb_page_token(page_id, raw_token)
    try:
        r = requests.post(
            f"https://graph.facebook.com/v21.0/{vid}/comments",
            data={"message": txt, "access_token": token},
            timeout=25,
        )
        if r.status_code in (200, 201):
            data = r.json()
            return {"ok": True, "comment_id": data.get("id")}
        return {"ok": False, "status": r.status_code, "error": _redact_fb_token(r.text[:250], token, raw_token)}
    except Exception as exc:
        return {"ok": False, "error": _redact_fb_token(str(exc), token, raw_token)}


def publish_to_facebook_page(
    video_path: Path | None = None,
    *,
    title: str,
    description: str = "",
    hashtags: list[str] | None = None,
    is_reel: bool = True,
    publish_at_iso: str | None = None,
    first_comment: str | None = None,
    mode: PublishMode = "public",
    drive_file_id: str | None = None,
) -> dict[str, Any]:
    """Upload & publish/schedule a 9:16 Reel or 16:9 Page Video via Facebook Graph API v21.0 (binary upload)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    if mode == "dry_run":
        return {"ok": True, "status": "packaged_only", "detail": "Dry-run Facebook Page dilewati."}

    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    raw_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    if not (page_id and raw_token):
        return {
            "ok": False,
            "status": "skipped_missing_creds",
            "reason": "Isi FACEBOOK_PAGE_ID & FACEBOOK_PAGE_ACCESS_TOKEN di GitHub Secrets.",
        }
    token = _resolve_fb_page_token(page_id, raw_token)

    cleanup_tmp: Path | None = None
    local_mp4 = Path(video_path) if video_path else None
    try:
        if (local_mp4 is None or not local_mp4.exists()) and drive_file_id:
            from src.tools.gdrive_sync import download_drive_file_by_id

            tmp_dest = Path("/tmp") / f"fb_upload_{drive_file_id}.mp4"
            dl = download_drive_file_by_id(str(drive_file_id), tmp_dest)
            if dl and dl.exists():
                local_mp4 = dl
                cleanup_tmp = dl

        if local_mp4 is None or not local_mp4.exists():
            return {"ok": False, "status": "error", "error": "file_video_tidak_ditemukan"}

        file_size = local_mp4.stat().st_size
        safe_title = sanitize_fb_teen_safe_text(title or "")
        full_desc = _build_fb_description(description or safe_title, hashtags)
        if safe_title and safe_title.lower() not in full_desc.lower():
            full_desc = f"{safe_title}\n\n{full_desc}".strip()

        # Determine scheduling state (Meta requires >= 10m future; Reels max 29 days, Videos max 180 days)
        now_ts = int(datetime.now(timezone.utc).timestamp())
        sched_ts: int | None = None
        if publish_at_iso:
            try:
                dt = datetime.fromisoformat(publish_at_iso)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=ZoneInfo("Asia/Jakarta"))
                cand_ts = int(dt.astimezone(timezone.utc).timestamp())
                delta = cand_ts - now_ts
                max_window = 29 * 86400 if is_reel else 180 * 86400
                if 660 <= delta <= max_window:
                    sched_ts = cand_ts
                elif delta > max_window:
                    return {
                        "ok": False,
                        "status": "deferred_outside_window",
                        "detail": f"Jadwal {publish_at_iso} masih > {max_window // 86400} hari ke depan (batas FB).",
                    }
            except Exception:
                sched_ts = None

        if is_reel:
            start_resp = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/video_reels",
                data={"upload_phase": "start", "access_token": token},
                timeout=30,
            )
            if not start_resp.ok:
                return {"ok": False, "status": "error", "error": _redact_fb_token(start_resp.text[:300], token, raw_token)}
            start_data = start_resp.json()
            fb_vid = str(start_data.get("video_id") or "").strip()
            upload_url = str(start_data.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{fb_vid}")
            if not fb_vid:
                return {"ok": False, "status": "error", "error": _redact_fb_token(f"start gagal: {start_data}", token, raw_token)}

            with open(local_mp4, "rb") as vf:
                up_resp = requests.post(
                    upload_url,
                    headers={
                        "Authorization": f"OAuth {token}",
                        "offset": "0",
                        "file_size": str(file_size),
                        "Content-Type": "application/octet-stream",
                    },
                    data=vf,
                    timeout=300,
                )
            if not up_resp.ok:
                return {"ok": False, "status": "error", "error": _redact_fb_token(up_resp.text[:300], token, raw_token)}

            if mode != "public" and sched_ts is None:
                video_state = "DRAFT"
            elif sched_ts is not None:
                video_state = "SCHEDULED"
            else:
                video_state = "PUBLISHED"

            finish_data: dict[str, Any] = {
                "upload_phase": "finish",
                "video_id": fb_vid,
                "video_state": video_state,
                "description": full_desc[:2200],
                "title": (safe_title or "Kimiabill Sains")[:100],
                "access_token": token,
            }
            if video_state == "SCHEDULED" and sched_ts is not None:
                finish_data["scheduled_publish_time"] = str(sched_ts)

            fin_resp = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/video_reels",
                data=finish_data,
                timeout=60,
            )
            if not fin_resp.ok and video_state == "SCHEDULED":
                # Fallback to DRAFT if Page hasn't enabled scheduled Reels via API
                finish_data["video_state"] = "DRAFT"
                finish_data.pop("scheduled_publish_time", None)
                fin_resp = requests.post(
                    f"https://graph.facebook.com/v21.0/{page_id}/video_reels",
                    data=finish_data,
                    timeout=60,
                )
                video_state = "DRAFT" if fin_resp.ok else video_state
            if not fin_resp.ok:
                return {"ok": False, "status": "error", "error": _redact_fb_token(fin_resp.text[:300], token, raw_token)}

            fb_url = f"https://www.facebook.com/reel/{fb_vid}"
            cmt_ok = False
            if video_state == "PUBLISHED" and first_comment:
                time.sleep(3)
                cmt_res = post_facebook_comment(fb_vid, first_comment)
                cmt_ok = bool(cmt_res.get("ok"))

            return {
                "ok": True,
                "status": "published" if video_state == "PUBLISHED" else ("scheduled" if video_state == "SCHEDULED" else "uploaded_draft"),
                "video_state": video_state,
                "facebook_video_id": fb_vid,
                "facebook_url": fb_url,
                "comment_posted": cmt_ok,
            }

        # Standard horizontal Page Video (Long-Form 16:9)
        vid_data: dict[str, Any] = {
            "title": (safe_title or "Kimiabill Sains")[:100],
            "description": full_desc[:5000],
            "access_token": token,
        }
        if sched_ts is not None:
            vid_data["published"] = "false"
            vid_data["scheduled_publish_time"] = str(sched_ts)
            fb_state = "SCHEDULED"
        elif mode != "public":
            vid_data["published"] = "false"
            fb_state = "DRAFT"
        else:
            vid_data["published"] = "true"
            fb_state = "PUBLISHED"

        with open(local_mp4, "rb") as vf:
            v_resp = requests.post(
                f"https://graph-video.facebook.com/v21.0/{page_id}/videos",
                data=vid_data,
                files={"source": (local_mp4.name, vf, "video/mp4")},
                timeout=360,
            )
        if not v_resp.ok:
            return {"ok": False, "status": "error", "error": _redact_fb_token(v_resp.text[:300], token, raw_token)}

        fb_vid = str(v_resp.json().get("id") or "").strip()
        fb_url = f"https://www.facebook.com/{page_id}/videos/{fb_vid}" if fb_vid else ""
        cmt_ok = False
        if fb_vid and fb_state == "PUBLISHED" and first_comment:
            time.sleep(3)
            cmt_ok = bool(post_facebook_comment(fb_vid, first_comment).get("ok"))
        return {
            "ok": True,
            "status": "published" if fb_state == "PUBLISHED" else ("scheduled" if fb_state == "SCHEDULED" else "uploaded_draft"),
            "video_state": fb_state,
            "facebook_video_id": fb_vid,
            "facebook_url": fb_url,
            "comment_posted": cmt_ok,
        }
    except Exception as exc:
        return {"ok": False, "status": "error", "error": _redact_fb_token(str(exc), token, raw_token)}
    finally:
        if cleanup_tmp is not None:
            cleanup_tmp.unlink(missing_ok=True)


def sync_facebook_scheduled_backlog(
    max_per_run: int = 10,
    *,
    include_longform: bool = False,
    max_longform_per_run: int = 3,
    include_past: bool = False,
) -> dict[str, Any]:
    """Backfill/sync upcoming Drive-queued Shorts & Long-Form videos onto Facebook Page (Reels + Video)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from src.tools.related_shorts_queue import (
        load_uploaded_related_registry,
        match_probable_longform,
        save_uploaded_related_registry,
    )

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds", "uploaded": []}

    WIB = ZoneInfo("Asia/Jakarta")
    now_wib = datetime.now(WIB)
    min_sched_dt = now_wib + timedelta(minutes=11)

    def _parse_iso(val: Any) -> datetime | None:
        raw = str(val or "").strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw)
            return dt.replace(tzinfo=WIB) if dt.tzinfo is None else dt.astimezone(WIB)
        except Exception:
            return None

    reg = load_uploaded_related_registry()
    uploaded: list[dict[str, Any]] = []
    errors: list[str] = []
    dirty = False

    # Prioritize upcoming scheduled Shorts chronologically (closest future slot first)
    candidates: list[tuple[int, datetime, dict[str, Any]]] = []
    for row in reg:
        if not isinstance(row, dict) or row.get("facebook_video_id"):
            continue
        if not str(row.get("file_id") or "").strip():
            continue
        dt = _parse_iso(row.get("scheduled_publish_iso"))
        if dt is not None and dt >= min_sched_dt:
            candidates.append((0, dt, row))
        elif include_past:
            candidates.append((1, dt or now_wib, row))

    candidates.sort(key=lambda x: (x[0], x[1]))

    for _, _, row in candidates:
        if len(uploaded) >= max(1, max_per_run):
            break
        fid = str(row.get("file_id") or "").strip()
        title = str(row.get("title") or row.get("filename") or "Kimiabill Sains").strip()
        ep_code = str(row.get("episode_code") or "").strip()
        series_name = str(row.get("series") or "Sains").strip()
        lf = row.get("matched_longform") or {}
        if not lf.get("youtube_url") and ep_code:
            looked = match_probable_longform(title, series_name, episode_code=ep_code)
            if looked and looked.get("youtube_url"):
                lf = looked
                row["matched_longform"] = lf
                dirty = True

        full_yt_url = str(lf.get("youtube_url") or "").strip()
        enriched_comment = format_fb_comment_with_youtube(
            row.get("pinned_comment"),
            full_video_url=full_yt_url,
            short_url=row.get("youtube_url"),
        )
        if enriched_comment and enriched_comment != str(row.get("pinned_comment") or "").strip():
            row["pinned_comment"] = enriched_comment
            dirty = True

        lf_title = str(lf.get("title") or "").strip()
        lf_desc = build_curiosity_caption(title, lf_title or None)
        res = publish_to_facebook_page(
            None,
            title=title,
            description=lf_desc,
            hashtags=list(row.get("tags") or ["sains", "kimia", "kimiabill"]),
            is_reel=True,
            publish_at_iso=row.get("scheduled_publish_iso"),
            first_comment=enriched_comment or None,
            mode="public",
            drive_file_id=fid,
        )
        if res.get("ok"):
            row["facebook_video_id"] = res.get("facebook_video_id")
            row["facebook_url"] = res.get("facebook_url")
            row["facebook_state"] = res.get("video_state")
            row["fb_comment_posted"] = bool(res.get("comment_posted"))
            dirty = True
            uploaded.append(
                {
                    "type": "reel",
                    "title": title,
                    "scheduled_date_wib": row.get("scheduled_date_wib"),
                    "facebook_url": res.get("facebook_url"),
                    "facebook_state": res.get("video_state"),
                    "full_youtube_url": full_yt_url or row.get("youtube_url"),
                }
            )
        elif res.get("status") != "deferred_outside_window":
            err_msg = str(res.get("error") or res.get("reason") or "")
            errors.append(f"Reel '{title}': {err_msg}")
            if "OAuthException" in err_msg or "permission" in err_msg.lower() or '"code":200' in err_msg or '"code":190' in err_msg:
                break

    if dirty:
        save_uploaded_related_registry(reg[-200:])

    deferred_large_longform: list[str] = []
    has_auth_error = any("OAuthException" in e or '"code":200' in e or '"code":190' in e for e in errors)
    if include_longform and max_longform_per_run > 0 and not has_auth_error:
        from src.tools.longform_queue import load_uploaded_longform_registry, save_uploaded_longform_registry

        lf_reg = load_uploaded_longform_registry()
        lf_candidates: list[tuple[datetime, dict[str, Any]]] = []
        for lrow in lf_reg:
            if not isinstance(lrow, dict) or lrow.get("facebook_video_id"):
                continue
            if not str(lrow.get("file_id") or "").strip():
                continue
            dt = _parse_iso(lrow.get("scheduled_publish_iso"))
            if dt is not None and dt >= min_sched_dt:
                lf_candidates.append((dt, lrow))
        lf_candidates.sort(key=lambda x: x[0])

        lf_dirty = False
        lf_done = 0
        for _, lrow in lf_candidates:
            if lf_done >= max_longform_per_run:
                break
            fid = str(lrow.get("file_id") or "").strip()
            ltitle = str(lrow.get("title") or lrow.get("filename") or "Kimiabill Full Video").strip()
            lseries = str(lrow.get("series") or "Sains").strip()
            yt_watch = str(lrow.get("youtube_url") or "").strip()
            lcomment = format_fb_comment_with_youtube(
                lrow.get("pinned_comment") or f"Bagaimana pendapatmu soal episode {lseries} ini? Tulis di komentar!",
                full_video_url=yt_watch,
            )
            if lcomment and lcomment != str(lrow.get("pinned_comment") or "").strip():
                lrow["pinned_comment"] = lcomment
                lf_dirty = True

            ldesc = f"{ltitle}\n\nSeri {lseries} — versi YouTube HD tersedia di link pada komentar pertama."
            lres = publish_to_facebook_page(
                None,
                title=ltitle,
                description=ldesc,
                hashtags=list(lrow.get("tags") or ["kimiabill", lseries.replace(" ", ""), "sains"]),
                is_reel=False,
                publish_at_iso=lrow.get("scheduled_publish_iso"),
                first_comment=lcomment or None,
                mode="public",
                drive_file_id=fid,
            )
            if lres.get("ok"):
                lrow["facebook_video_id"] = lres.get("facebook_video_id")
                lrow["facebook_url"] = lres.get("facebook_url")
                lrow["facebook_state"] = lres.get("video_state")
                lrow["fb_comment_posted"] = bool(lres.get("comment_posted"))
                lf_dirty = True
                lf_done += 1
                uploaded.append(
                    {
                        "type": "video",
                        "title": ltitle,
                        "scheduled_date_wib": lrow.get("scheduled_date_wib"),
                        "facebook_url": lres.get("facebook_url"),
                        "facebook_state": lres.get("video_state"),
                        "full_youtube_url": yt_watch,
                    }
                )
            elif lres.get("error") == "file_video_tidak_ditemukan":
                deferred_large_longform.append(ltitle)
            elif lres.get("status") != "deferred_outside_window":
                lerr = str(lres.get("error") or lres.get("reason") or "")
                errors.append(f"Video '{ltitle}': {lerr}")
                if "OAuthException" in lerr or '"code":200' in lerr or '"code":190' in lerr:
                    break

        if lf_dirty:
            save_uploaded_longform_registry(lf_reg[-200:])

    if uploaded or errors:
        try:
            from src.tools.telegram_notify import send_telegram_message

            lines = [f"📘 *Sync Backlog Facebook Page Selesai:* {len(uploaded)} terupload/terjadwal"]
            for u in uploaded[:10]:
                lines.append(
                    f"• [{u['type'].upper()}] {u.get('scheduled_date_wib') or '-'} — {u['title']} ({u.get('facebook_state')})"
                )
            if deferred_large_longform:
                lines.append(f"ℹ️ {len(deferred_large_longform)} Long-Form Drive >36MB dilewati (batas transfer Apps Script).")
            if errors:
                lines.append(f"⚠️ Catatan error ({len(errors)}): {errors[0][:140]}")
            send_telegram_message("\n".join(lines))
        except Exception:
            pass

    return {
        "ok": len(errors) == 0,
        "uploaded_count": len(uploaded),
        "uploaded": uploaded,
        "deferred_large_longform": deferred_large_longform,
        "errors": errors,
    }


def publish_to_all_platforms(
    video_path: Path,
    agent7_pkg: Agent7Output,
    mode: PublishMode = "draft",
) -> list[PlatformPublishResult]:
    """Execute social publishing across all configured platforms (or unified bridge webhook)."""
    thumb = Path(agent7_pkg.thumbnail_path) if agent7_pkg.thumbnail_path else None
    bridge_url = os.environ.get("SOCIAL_BRIDGE_WEBHOOK_URL")
    bridge_key = os.environ.get("SOCIAL_BRIDGE_API_KEY")

    if bridge_url and mode != "dry_run":
        resp = requests.post(
            bridge_url,
            headers={"Authorization": f"Bearer {bridge_key or ''}", "Content-Type": "application/json"},
            json={
                "mode": mode,
                "video_path": str(video_path),
                "thumbnail_path": str(thumb) if thumb else None,
                "copies": [c.model_dump() for c in agent7_pkg.platform_copies],
            },
            timeout=120,
        )
        resp.raise_for_status()
        return [
            PlatformPublishResult(
                platform=c.platform,
                mode=mode,
                status="published" if mode == "public" else "uploaded_draft",
                detail=f"Dikirim melalui Social Bridge ({bridge_url}).",
            )
            for c in agent7_pkg.platform_copies
        ]

    results: list[PlatformPublishResult] = []
    for copy in agent7_pkg.platform_copies:
        try:
            if copy.platform == "youtube_shorts":
                results.append(_publish_youtube_shorts(video_path, thumb, copy, mode))
            elif copy.platform == "instagram_reels":
                results.append(_publish_instagram_reels(video_path, thumb, copy, mode))
            elif copy.platform == "tiktok":
                results.append(_publish_tiktok(video_path, copy, mode))
            elif copy.platform in ("facebook_reels", "facebook_video"):
                fb_res = publish_to_facebook_page(
                    video_path,
                    title=copy.title,
                    description=copy.caption,
                    hashtags=list(copy.hashtags or []),
                    is_reel=(copy.platform == "facebook_reels"),
                    first_comment=copy.pinned_comment,
                    mode=mode,
                )
                results.append(
                    PlatformPublishResult(
                        platform=copy.platform,
                        mode=mode,
                        status=fb_res.get("status", "error") if fb_res.get("status") in ("packaged_only", "uploaded_draft", "published", "skipped_missing_creds", "error") else "uploaded_draft",
                        post_id=fb_res.get("facebook_video_id"),
                        post_url=fb_res.get("facebook_url"),
                        detail=str(fb_res.get("error") or fb_res.get("reason") or fb_res.get("video_state") or "OK"),
                    )
                )
        except Exception as exc:
            results.append(
                PlatformPublishResult(
                    platform=copy.platform,
                    mode=mode,
                    status="error",
                    detail=str(exc),
                )
            )
    return results


VIRAL_FB_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data" / "viral_fb_morning.json"


_CURIOSITY_TEMPLATES = [
    "Pernah kepikiran soal ini? 🤔 Jawabannya ternyata nggak sesederhana yang kita kira...",
    "Banyak yang salah kaprah soal ini. Tonton sampai habis, ada fakta yang bikin geleng-geleng 👀",
    "Fakta sains ini kelihatannya sepele, tapi di baliknya seru banget. Kamu sudah tahu belum?",
    "Satu detail kecil yang jarang dibahas, tapi bikin kita lihat hal ini dengan cara beda 🔬",
    "Coba tebak dulu sebelum nonton: kenapa ini bisa terjadi? Jawabannya ada di video 👇",
]


def build_curiosity_caption(title: str, longform_title: str | None = None) -> str:
    """Caption FB rendah hati (tanpa pamer views) & aman filter usia 13+: judul + pemancing penasaran + CTA ringan."""
    import hashlib

    raw_title = str(title or "").strip()
    safe_title = sanitize_fb_teen_safe_text(raw_title)
    safe_lf = sanitize_fb_teen_safe_text(str(longform_title or "").strip())
    idx = int(hashlib.md5(raw_title.encode("utf-8")).hexdigest(), 16) % len(_CURIOSITY_TEMPLATES)
    parts = [safe_title, _CURIOSITY_TEMPLATES[idx]]
    if safe_lf:
        parts.append(f"Versi lengkap: \"{safe_lf}\" — link YouTube ada di komentar pertama 👇")
    else:
        parts.append("Link YouTube ada di komentar pertama 👇")
    parts.append("💬 Menurutmu gimana? Tulis di komentar, dan follow Kimiabill biar nggak ketinggalan sains seru lainnya!")
    return "\n\n".join(p for p in parts if p)


def _post_fb_video_update(
    fb_video_id: str,
    ptoken: str,
    *,
    description: str | None = None,
    title: str | None = None,
) -> tuple[bool, bool, str]:
    """Update Facebook video/Reel description and attempt updating title (fallback if title edit rejected)."""
    payload: dict[str, Any] = {"access_token": ptoken}
    if description is not None:
        payload["description"] = description
    if title:
        payload["title"] = title[:100]
    resp = requests.post(f"https://graph.facebook.com/v21.0/{fb_video_id}", data=payload, timeout=60)
    if resp.status_code == 200:
        return True, bool(title), ""
    err_first = _redact_fb_token(resp.text[:200], ptoken)
    if title and description is not None:
        resp2 = requests.post(
            f"https://graph.facebook.com/v21.0/{fb_video_id}",
            data={"description": description, "access_token": ptoken},
            timeout=60,
        )
        if resp2.status_code == 200:
            return True, False, err_first
    return False, False, err_first


def update_fb_reel_title_and_thumbnail(
    fb_video_id: str,
    *,
    new_title: str,
    preferred_thumb_id: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Edit judul & thumbnail (memilih frame aman dari thumbnails atau unggah ulang) Reel Facebook via Graph API."""
    import os

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds"}
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    raw_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    ptoken = _resolve_fb_page_token(page_id, raw_token)
    safe_title = sanitize_fb_teen_safe_text(new_title)

    ok_meta, title_updated, meta_err = _post_fb_video_update(
        fb_video_id,
        ptoken,
        description=description,
        title=safe_title,
    )

    thumb_updated = False
    thumb_err = ""
    if preferred_thumb_id:
        try:
            g = requests.get(
                f"https://graph.facebook.com/v21.0/{fb_video_id}/thumbnails",
                params={"fields": "id,uri,is_preferred", "access_token": ptoken},
                timeout=20,
            )
            thumbs = (g.json() or {}).get("data") or [] if g.ok else []
            target = next((t for t in thumbs if str(t.get("id")) == str(preferred_thumb_id)), None)
            if target and target.get("uri"):
                img_bytes = requests.get(target["uri"], timeout=20).content
                up = requests.post(
                    f"https://graph.facebook.com/v21.0/{fb_video_id}/thumbnails",
                    data={"is_preferred": "true", "access_token": ptoken},
                    files={"source": ("thumb.jpg", img_bytes, "image/jpeg")},
                    timeout=60,
                )
                if up.ok:
                    thumb_updated = True
                else:
                    thumb_err = _redact_fb_token(up.text[:250], ptoken, raw_token)
            else:
                thumb_err = f"thumbnail {preferred_thumb_id} tidak ditemukan"
        except Exception as exc:
            thumb_err = _redact_fb_token(str(exc), ptoken, raw_token)

    verified: dict[str, Any] = {}
    try:
        vr = requests.get(
            f"https://graph.facebook.com/v21.0/{fb_video_id}",
            params={"fields": "id,title,description,thumbnails{id,is_preferred}", "access_token": ptoken},
            timeout=20,
        )
        if vr.ok:
            vd = vr.json() or {}
            pref = [t.get("id") for t in ((vd.get("thumbnails") or {}).get("data") or []) if t.get("is_preferred")]
            verified = {
                "title": vd.get("title"),
                "description_first_line": str(vd.get("description") or "").splitlines()[0] if vd.get("description") else "",
                "preferred_thumbnail_ids": pref,
            }
    except Exception:
        pass

    return {
        "ok": ok_meta or thumb_updated,
        "fb_video_id": fb_video_id,
        "requested_title": safe_title,
        "title_updated": title_updated,
        "meta_error": meta_err,
        "thumb_updated": thumb_updated,
        "thumb_error": thumb_err,
        "verified": verified,
    }


def delete_fb_video(fb_video_id: str) -> dict[str, Any]:
    """Hapus video/Reel dari Facebook Page via Graph API dan tandai DELETED di registry lokal."""
    import json as _json
    import os
    from datetime import datetime
    from zoneinfo import ZoneInfo

    vid = str(fb_video_id or "").strip()
    if not vid:
        return {"ok": False, "reason": "missing_fb_video_id"}
    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds"}

    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    raw_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    ptoken = _resolve_fb_page_token(page_id, raw_token)

    try:
        resp = requests.delete(
            f"https://graph.facebook.com/v21.0/{vid}",
            params={"access_token": ptoken},
            timeout=60,
        )
        ok_del = resp.status_code == 200
        err_msg = "" if ok_del else _redact_fb_token(resp.text[:250], ptoken, raw_token)
    except Exception as exc:
        return {"ok": False, "fb_video_id": vid, "error": _redact_fb_token(str(exc), ptoken, raw_token)}

    still_exists = None
    try:
        vr = requests.get(f"https://graph.facebook.com/v21.0/{vid}", params={"fields": "id", "access_token": ptoken}, timeout=15)
        still_exists = vr.status_code == 200
    except Exception:
        pass

    now_iso = datetime.now(ZoneInfo("Asia/Jakarta")).isoformat(timespec="seconds")
    updated_registries: list[str] = []
    if ok_del or still_exists is False:
        try:
            if VIRAL_FB_REGISTRY_PATH.exists():
                vrows = _json.loads(VIRAL_FB_REGISTRY_PATH.read_text("utf-8"))
                changed = False
                for r in vrows:
                    if isinstance(r, dict) and str(r.get("facebook_video_id") or "") == vid:
                        r["deleted_fb_video_id"] = vid
                        r["facebook_video_id"] = None
                        r["facebook_url"] = None
                        r["facebook_state"] = "DELETED"
                        r["deleted_at_wib"] = now_iso
                        changed = True
                if changed:
                    VIRAL_FB_REGISTRY_PATH.write_text(_json.dumps(vrows, ensure_ascii=False, indent=2), encoding="utf-8")
                    updated_registries.append("viral_fb_morning.json")
        except Exception:
            pass
        try:
            from src.tools.related_shorts_queue import load_uploaded_related_registry, save_uploaded_related_registry

            rrows = load_uploaded_related_registry()
            changed = False
            for r in rrows:
                if isinstance(r, dict) and str(r.get("facebook_video_id") or "") == vid:
                    r["deleted_fb_video_id"] = vid
                    r["facebook_video_id"] = None
                    r["facebook_url"] = None
                    r["facebook_state"] = "DELETED"
                    r["deleted_at_wib"] = now_iso
                    changed = True
            if changed:
                save_uploaded_related_registry(rrows)
                updated_registries.append("related_shorts_uploaded.json")
        except Exception:
            pass

    return {
        "ok": ok_del,
        "fb_video_id": vid,
        "still_exists": still_exists,
        "updated_registries": updated_registries,
        "error": err_msg,
    }


def inspect_facebook_page(limit: int = 30) -> dict[str, Any]:
    """Inspeksi foto, feed post, dan video/Reel live pada Facebook Page via Graph API."""
    import os

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds"}

    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    raw_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    ptoken = _resolve_fb_page_token(page_id, raw_token)

    def _get_edge(edge: str, fields: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        params = {"fields": fields, "limit": limit, "access_token": ptoken}
        if extra:
            params.update(extra)
        try:
            r = requests.get(f"https://graph.facebook.com/v21.0/{page_id}/{edge}", params=params, timeout=30)
            if r.status_code != 200:
                return {"error": _redact_fb_token(r.text[:250], ptoken, raw_token)}
            return {"data": r.json().get("data") or []}
        except Exception as exc:
            return {"error": _redact_fb_token(str(exc), ptoken, raw_token)}

    page_info: dict[str, Any] = {}
    try:
        pr = requests.get(
            f"https://graph.facebook.com/v21.0/{page_id}",
            params={"fields": "id,name,cover,picture{url}", "access_token": ptoken},
            timeout=20,
        )
        if pr.status_code == 200:
            page_info = pr.json()
        else:
            page_info = {"error": _redact_fb_token(pr.text[:200], ptoken, raw_token)}
    except Exception as exc:
        page_info = {"error": _redact_fb_token(str(exc), ptoken, raw_token)}

    return {
        "ok": True,
        "page": page_info,
        "photos_uploaded": _get_edge("photos", "id,name,alt_text,created_time,link,images,album{id,name}", {"type": "uploaded"}),
        "photos_profile": _get_edge("photos", "id,name,created_time,link,images,album{id,name}", {"type": "profile"}),
        "feed": _get_edge("feed", "id,created_time,message,story,status_type,is_hidden,is_published,permalink_url,attachments{type,title,description,target{id,url}}"),
        "scheduled_posts": _get_edge("scheduled_posts", "id,created_time,scheduled_publish_time,message,permalink_url"),
        "videos": _get_edge("videos", "id,title,description,created_time,scheduled_publish_time,published,status,permalink_url"),
        "video_reels": _get_edge("video_reels", "id,title,description,created_time,updated_time,status,permalink_url"),
    }


def refresh_series_fb_captions() -> dict[str, Any]:
    """Seragamkan caption & judul Reel seri (related_shorts_uploaded) di Facebook agar aman filter usia 13+."""
    import os

    from src.tools.related_shorts_queue import load_uploaded_related_registry, save_uploaded_related_registry

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds"}
    rows = load_uploaded_related_registry()
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    ptoken = _resolve_fb_page_token(page_id, os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip())
    updated, titles_updated, errors = 0, 0, []
    for r in rows:
        if not isinstance(r, dict) or (r.get("fb_caption_refreshed") and r.get("fb_teen_safe_v2")) or not r.get("facebook_video_id"):
            continue
        lf = r.get("matched_longform") or {}
        safe_title = sanitize_fb_teen_safe_text(str(r.get("title") or ""))
        desc = _build_fb_description(
            build_curiosity_caption(str(r.get("title") or ""), str(lf.get("title") or "") or None),
            list(r.get("tags") or ["sains", "kimia", "kimiabill"]),
        )
        try:
            ok_upd, ok_title, err_msg = _post_fb_video_update(
                str(r["facebook_video_id"]),
                ptoken,
                description=desc,
                title=safe_title,
            )
            if ok_upd:
                r["fb_caption_refreshed"] = True
                r["fb_teen_safe_v1"] = True
                r["fb_teen_safe_v2"] = True
                updated += 1
                if ok_title:
                    titles_updated += 1
            else:
                errors.append(f"{r.get('title')}: {err_msg}")
        except Exception as exc:
            errors.append(f"{r.get('title')}: {type(exc).__name__}")
    save_uploaded_related_registry(rows)
    return {"ok": not errors, "updated": updated, "titles_updated": titles_updated, "errors": errors[:5]}


def refresh_viral_fb_captions() -> dict[str, Any]:
    """Perbarui caption & judul Reel viral di Facebook (tanpa views, pemancing penasaran, & aman filter usia 13+)."""
    import json as _json
    import os

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds"}
    try:
        rows = _json.loads(VIRAL_FB_REGISTRY_PATH.read_text("utf-8"))
    except Exception:
        return {"ok": False, "reason": "no_registry"}
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    ptoken = _resolve_fb_page_token(page_id, os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip())
    updated, titles_updated, errors = 0, 0, []
    thumb_patch: dict[str, Any] | None = None
    for r in rows:
        if not r.get("facebook_video_id"):
            continue
        fb_id = str(r["facebook_video_id"])
        safe_title = sanitize_fb_teen_safe_text(str(r.get("title") or ""))
        desc = _build_fb_description(
            build_curiosity_caption(str(r.get("title") or "")), ["sains", "kimia", "kimiabill", "faktasains"]
        )
        if fb_id == "2401065770667678" and not r.get("thumb_updated_v1"):
            thumb_patch = update_fb_reel_title_and_thumbnail(
                fb_id,
                new_title=safe_title,
                preferred_thumb_id="1531757288829147",
                description=desc,
            )
            if thumb_patch.get("thumb_updated"):
                r["thumb_updated_v1"] = True
        if r.get("caption_refreshed") and r.get("fb_teen_safe_v2"):
            continue
        try:
            ok_upd, ok_title, err_msg = _post_fb_video_update(
                fb_id,
                ptoken,
                description=desc,
                title=safe_title,
            )
            if ok_upd:
                r["caption_refreshed"] = True
                r["fb_teen_safe_v1"] = True
                r["fb_teen_safe_v2"] = True
                updated += 1
                if ok_title:
                    titles_updated += 1
            else:
                errors.append(f"{r.get('title')}: {err_msg}")
        except Exception as exc:
            errors.append(f"{r.get('title')}: {type(exc).__name__}")
    VIRAL_FB_REGISTRY_PATH.write_text(_json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": not errors, "updated": updated, "titles_updated": titles_updated, "thumb_patch_13des": thumb_patch, "errors": errors[:5]}


def _fetch_public_shorts_views(channel_url: str = "https://www.youtube.com/@kimiabill/shorts") -> list[dict[str, Any]]:
    """Ambil SEMUA Shorts channel + view count all-time dari halaman publik YouTube (yt-dlp, tanpa API key)."""
    import subprocess
    from concurrent.futures import ThreadPoolExecutor

    try:
        out = subprocess.run(
            ["yt-dlp", "--flat-playlist", "-q", "--print", "%(id)s", channel_url],
            capture_output=True, text=True, timeout=180,
        ).stdout
    except Exception:
        return []
    ids = [i.strip() for i in out.splitlines() if i.strip()]

    def _one(vid: str) -> dict[str, Any] | None:
        try:
            line = subprocess.run(
                ["yt-dlp", "-q", "--skip-download", "--print", "%(view_count)s|%(title)s",
                 f"https://www.youtube.com/shorts/{vid}"],
                capture_output=True, text=True, timeout=90,
            ).stdout.strip()
            views, _, title = line.partition("|")
            if not views.strip().isdigit():
                return None
            return {"video_id": vid, "title": title, "views": int(views or 0),
                    "youtube_url": f"https://youtube.com/shorts/{vid}"}
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=6) as ex:
        return [r for r in ex.map(_one, ids) if r]


def schedule_viral_shorts_to_facebook(
    days: int = 7,
    hour_wib: int = 7,
    start_offset_days: int = 0,
    reset: bool = False,
    min_views: int = 0,
) -> dict[str, Any]:
    """Jadwalkan Shorts YouTube terviral (views tertinggi) ke Facebook Reels, 1 per pagi jam `hour_wib` WIB."""
    import json as _json
    import os
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    import requests

    from src.tools.related_shorts_queue import (
        load_uploaded_related_registry,
        match_probable_longform,
        save_uploaded_related_registry,
    )

    if not facebook_enabled():
        return {"ok": False, "reason": "missing_facebook_creds", "scheduled": []}
    url = os.environ.get("GDRIVE_WEBHOOK_URL", "").strip()
    token = os.environ.get("GDRIVE_WEBHOOK_TOKEN", "").strip()
    if not url:
        return {"ok": False, "reason": "missing_webhook_url", "scheduled": []}
    try:
        from src.tools.weekly_growth_auditor import _normalize_webhook_url

        url = _normalize_webhook_url(url)
    except Exception:
        pass

    WIB = ZoneInfo("Asia/Jakarta")
    now = datetime.now(WIB)
    videos = _fetch_public_shorts_views()
    if len(videos) < 10:
        # yt-dlp bisa diblokir di runner CI -> pakai snapshot views terakhir (data/shorts_views_snapshot.json)
        try:
            videos = _json.loads((VIRAL_FB_REGISTRY_PATH.parent / "shorts_views_snapshot.json").read_text("utf-8"))
        except Exception:
            videos = videos or []
    if not videos:
        try:
            resp = requests.post(
                url, json={"action": "get_youtube_stats", "token": token, "max_results": 25}, timeout=60
            )
            videos = (resp.json() or {}).get("videos") or []
        except Exception as exc:
            return {"ok": False, "reason": f"stats_error: {type(exc).__name__}", "scheduled": []}

    reg = load_uploaded_related_registry()
    by_vid: dict[str, dict[str, Any]] = {
        str(r.get("youtube_video_id")): r for r in reg if isinstance(r, dict) and r.get("youtube_video_id")
    }
    try:
        hist = _json.loads((VIRAL_FB_REGISTRY_PATH.parent / "published_history.json").read_text("utf-8"))
    except Exception:
        hist = []
    hist_file: dict[str, str] = {}
    for h in hist if isinstance(hist, list) else []:
        yu = str(h.get("youtube_url") or "")
        gu = str(h.get("gdrive_folder_url") or "")
        m = re.search(r"/d/([\w-]+)", gu)
        mf = re.search(r"/folders/([\w-]+)", gu)
        if yu and m:
            hist_file[yu.rstrip("/").split("/")[-1]] = m.group(1)
        elif yu and mf:
            hist_file[yu.rstrip("/").split("/")[-1]] = "folder:" + mf.group(1)

    try:
        done = _json.loads(VIRAL_FB_REGISTRY_PATH.read_text("utf-8"))
        done = done if isinstance(done, list) else []
    except Exception:
        done = []
    cancelled = 0
    if reset and done:
        page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
        ptoken = _resolve_fb_page_token(page_id, os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip())
        keep = []
        for d in done:
            fb_id = str(d.get("facebook_video_id") or "")
            ok_del = False
            if fb_id:
                try:
                    r = requests.delete(
                        f"https://graph.facebook.com/v21.0/{fb_id}", params={"access_token": ptoken}, timeout=60
                    )
                    ok_del = r.status_code == 200
                except Exception:
                    ok_del = False
            if ok_del:
                cancelled += 1
            else:
                keep.append(d)
        done = keep
    done_ids = {str(d.get("youtube_video_id")) for d in done}
    taken_dates = {str(d.get("scheduled_date_wib")) for d in done}

    ranked = sorted(
        (v for v in videos if isinstance(v, dict) and v.get("video_id")),
        key=lambda v: int(v.get("views") or 0),
        reverse=True,
    )
    scheduled: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped: list[str] = []
    day = (now + timedelta(days=start_offset_days)).replace(hour=hour_wib, minute=0, second=0, microsecond=0)
    for v in ranked:
        if len(scheduled) >= max(1, days):
            break
        if int(v.get("views") or 0) < min_views:
            break
        vid = str(v["video_id"])
        row = by_vid.get(vid) or {}
        if vid in done_ids or row.get("facebook_video_id"):
            skipped.append(f"{vid}: sudah di Facebook")
            continue
        fid = str(row.get("file_id") or hist_file.get(vid) or "").strip()
        if not fid:
            skipped.append(f"{vid}: file Drive tidak ditemukan")
            continue
        while day <= now + timedelta(minutes=15) or day.strftime("%Y-%m-%d") in taken_dates:
            day += timedelta(days=1)
        title = str(v.get("title") or row.get("title") or "Kimiabill Sains")
        lf = row.get("matched_longform") or {}
        if not lf.get("youtube_url") and row.get("episode_code"):
            lf = match_probable_longform(title, str(row.get("series") or "Sains"), episode_code=row["episode_code"]) or {}
        yt_short = str(v.get("youtube_url") or f"https://youtube.com/shorts/{vid}")
        comment = format_fb_comment_with_youtube(
            row.get("pinned_comment") or "Suka sains seru kayak gini? Follow Kimiabill di sini & subscribe di YouTube ya! 🔬",
            full_video_url=str(lf.get("youtube_url") or ""),
            short_url=yt_short,
        )
        res = publish_to_facebook_page(
            None,
            title=title,
            description=build_curiosity_caption(title, str(lf.get("title") or "") or None),
            hashtags=list(row.get("tags") or ["sains", "kimia", "kimiabill"]),
            is_reel=True,
            publish_at_iso=day.isoformat(),
            first_comment=comment or None,
            mode="public",
            drive_file_id=fid,
        )
        if res.get("ok"):
            rec = {
                "youtube_video_id": vid,
                "title": title,
                "views": int(v.get("views") or 0),
                "scheduled_date_wib": day.strftime("%Y-%m-%d"),
                "scheduled_publish_iso": day.isoformat(),
                "facebook_video_id": res.get("facebook_video_id"),
                "facebook_url": res.get("facebook_url"),
                "facebook_state": res.get("video_state"),
                "pinned_comment": comment,
                "matched_longform": lf,
                "comment_posted": True,  # YT sudah publik; hanya komentar FB yang perlu diposting saat tayang
                "fb_comment_posted": bool(res.get("comment_posted")),
            }
            done.append(rec)
            scheduled.append(rec)
            taken_dates.add(rec["scheduled_date_wib"])
            done_ids.add(vid)
            day += timedelta(days=1)
        else:
            err = str(res.get("error") or res.get("reason") or res.get("status"))
            errors.append(f"{title}: {err}")
            if "OAuth" in err or "permission" in err.lower():
                break
    if scheduled:
        VIRAL_FB_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
        VIRAL_FB_REGISTRY_PATH.write_text(_json.dumps(done, ensure_ascii=False, indent=2), encoding="utf-8")
    if cancelled and not scheduled:
        VIRAL_FB_REGISTRY_PATH.write_text(_json.dumps(done, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": not errors, "cancelled_old": cancelled, "scheduled": scheduled, "skipped": skipped, "errors": errors}
