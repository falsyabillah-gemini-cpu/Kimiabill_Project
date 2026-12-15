"""24/7 Automated Scheduler for Kimiabill_videos (VPS / Docker).

Runs the full 6-agent pipeline automatically on a daily schedule (WIB / Asia/Jakarta)
even when your laptop is turned off.
"""
from __future__ import annotations

import json
import os
import re
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.pipeline import (
    load_configs,
    load_dotenv,
    prepare_episode_thumbnail,
    rescout_affected_scenes,
    run_agent_1_to_3,
    run_agent_4_proxy_and_gate0,
    run_agent_5_video_qa,
    run_agent_6_scout,
    run_agent_7_publish,
    run_final_hd_render,
    run_upload,
    save_state,
)

from src.tools.gdrive_sync import can_upload_to_gdrive

WIB = ZoneInfo("Asia/Jakarta")


def _extract_affected_scenes(audit, valid_scene_ids: list[str]) -> list[str]:
    """Collect affected scene IDs from audit.affected_scenes + regex scan of issues/instructions."""
    found: list[str] = []
    valid_set = set(valid_scene_ids)
    for sc in audit.affected_scenes or []:
        sc_norm = sc.strip().lower().replace(" ", "_")
        if sc_norm in valid_set and sc_norm not in found:
            found.append(sc_norm)
    blob = " ".join((audit.issues or []) + (audit.patch_instructions or []))
    for m in re.finditer(r"scene[\s_]*(\d+)", blob, flags=re.IGNORECASE):
        sc_norm = f"scene_{m.group(1)}"
        if sc_norm in valid_set and sc_norm not in found:
            found.append(sc_norm)
    return found


def _tg_status(message: str) -> None:
    """Best-effort live Telegram status update during automated production (never raises)."""
    try:
        from src.tools.telegram_notify import send_telegram_message, telegram_enabled

        if telegram_enabled():
            send_telegram_message(message)
    except Exception:
        pass


def _redact_url_secrets(msg: str) -> str:
    return re.sub(r"([?&](?:key|token)=)[^&\s'\"]+", r"\1***", msg)


def is_slot_already_occupied(
    today_str: str,
    slot_evening: bool,
    *,
    exclude_episode_id: str = "",
    exclude_youtube_video_id: str = "",
) -> tuple[bool, str]:
    """Return (True, reason) if date `today_str` (YYYY-MM-DD) & slot (siang/malam) already has a video."""
    import json as _json

    try:
        from src.tools.review_manager import load_pending_review_store

        pr_state = load_pending_review_store()
        items = [pr_state.get("current")] + list(pr_state.get("history") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            if it.get("status") not in ("awaiting_review", "approved", "approved_by_ai"):
                continue
            if exclude_episode_id and str(it.get("episode_id") or "") == exclude_episode_id:
                continue
            if exclude_youtube_video_id and str(it.get("youtube_video_id") or "") == exclude_youtube_video_id:
                continue
            ref_ts = str(it.get("target_publish_iso") or it.get("created_at") or "").strip()
            if not ref_ts.startswith(today_str):
                continue
            try:
                it_evening = datetime.fromisoformat(ref_ts).hour >= 16
            except Exception:
                it_evening = slot_evening
            if it_evening == slot_evening:
                return True, f"pending_review ({it.get('episode_id')} status={it.get('status')})"
    except Exception:
        pass

    try:
        from src.tools.weekly_growth_auditor import HISTORY_PATH

        if HISTORY_PATH.exists():
            hist_items = _json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            for row in reversed(hist_items if isinstance(hist_items, list) else []):
                if not isinstance(row, dict):
                    continue
                if exclude_episode_id and str(row.get("episode_id") or "") == exclude_episode_id:
                    continue
                if exclude_youtube_video_id and exclude_youtube_video_id in str(row.get("youtube_url") or ""):
                    continue
                if row.get("publish_mode", "public") not in ("public", "scheduled"):
                    continue
                has_slot_proof = (
                    bool(row.get("youtube_url"))
                    if row.get("publish_mode", "public") != "dry_run"
                    else bool(row.get("gdrive_folder_url"))
                )
                if not has_slot_proof:
                    continue
                ref_ts = str(row.get("target_publish_iso") or row.get("scheduled_publish_iso") or row.get("published_at_wib") or "").strip()
                if not ref_ts.startswith(today_str):
                    continue
                try:
                    pub_evening = datetime.fromisoformat(ref_ts).hour >= 16
                except Exception:
                    pub_evening = slot_evening
                if pub_evening == slot_evening:
                    return True, f"published_history ({row.get('youtube_url') or row.get('episode_id')})"
    except Exception:
        pass

    if not slot_evening:
        try:
            from src.tools.related_shorts_queue import load_uploaded_related_registry

            for r in load_uploaded_related_registry():
                if not isinstance(r, dict):
                    continue
                if exclude_youtube_video_id and str(r.get("youtube_video_id") or "") == exclude_youtube_video_id:
                    continue
                if str(r.get("scheduled_date_wib") or "")[:10] == today_str:
                    return True, f"related_shorts_uploaded ({r.get('youtube_video_id') or r.get('title')})"
        except Exception:
            pass
    else:
        try:
            from src.tools.longform_queue import load_uploaded_longform_registry

            for r in load_uploaded_longform_registry():
                if not isinstance(r, dict):
                    continue
                if exclude_youtube_video_id and str(r.get("youtube_video_id") or "") == exclude_youtube_video_id:
                    continue
                if str(r.get("scheduled_date_wib") or "")[:10] == today_str:
                    return True, f"longform_uploaded ({r.get('episode_code') or r.get('youtube_video_id')})"
        except Exception:
            pass

    try:
        from src.tools.youtube_seo import _parse_wib_dt, fetch_live_youtube_schedule

        for v in fetch_live_youtube_schedule(max_results=200):
            vid = str(v.get("video_id") or "")
            if not vid or (exclude_youtube_video_id and vid == exclude_youtube_video_id):
                continue
            priv = str(v.get("privacy_status") or "").lower()
            dt = _parse_wib_dt(str(v.get("publish_at") or "")) if priv == "private" else _parse_wib_dt(str(v.get("published_at") or ""))
            if priv in ("private", "public") and dt and dt.strftime("%Y-%m-%d") == today_str and (dt.hour >= 16) == slot_evening:
                return True, f"youtube_live ({vid}: {v.get('title')})"
    except Exception:
        pass

    return False, ""


def evaluate_opsi1_slot(now_dt: datetime, target_pub: str, respect: bool) -> str:
    """Return Opsi 1 routing decision: 'longform_queue_or_skip', 'related_queue_or_dapur', or 'auto_produce'."""
    is_eve = (
        int(target_pub.split(":", 1)[0]) >= 16
        if ":" in (target_pub or "")
        else now_dt.hour >= 16
    )
    wd = now_dt.weekday()  # 0=Mon .. 6=Sun
    if respect and wd in (0, 2, 4) and is_eve:
        return "longform_queue_or_skip"
    if respect and wd in (1, 2, 3, 4, 5, 6) and not is_eve:
        return "related_queue_or_dapur"
    return "auto_produce"


def run_one_automated_episode() -> None:
    load_dotenv()
    try:
        from src.tools.telegram_notify import sync_telegram_feedback_updates

        sync_res = sync_telegram_feedback_updates()
        if sync_res.get("saved_count"):
            print(f"[telegram] Menyerap {sync_res['saved_count']} masukan baru dari Telegram untuk video ini & berikutnya!")
    except Exception as exc:
        print(f"[telegram] Peringatan cek feedback Telegram: {exc}")

    brand_cfg, agents_cfg = load_configs()
    if agents_cfg.get("runtime_mode") == "antigravity_local":
        print(
            "[scheduler] runtime_mode masih 'antigravity_local'. "
            "Ubah runtime_mode di config/agents.yaml ke 'production' dan provider ke auto / gemini_api / anthropic_api / openrouter "
            "untuk menjalankan mode otomatis 24/7."
        )
        return

    guardrails = brand_cfg.get("guardrails", {})
    max_revisions = int(guardrails.get("max_revisions", 4))
    max_topic_attempts = int(guardrails.get("max_topic_attempts", 3))
    avoid_titles: list[str] = [
        "Sunscreen Rahasia DNA yang Bikin Kehidupan Purba Selamat dari Radiasi!",
    ]
    try:
        from src.tools.topic_guard import load_rejected_topics
        from src.tools.backup_queue import load_backup_queue

        for rrow in load_rejected_topics() + load_backup_queue():
            rt = str(rrow.get("title") or rrow.get("topic_title") or "").strip()
            if rt and rt not in avoid_titles:
                avoid_titles.append(rt)
    except Exception:
        pass

    try:
        from src.tools.weekly_growth_auditor import HISTORY_PATH
        import json as _json

        now_wib = datetime.now(WIB)
        today_str = now_wib.strftime("%Y-%m-%d")
        target_pub_env = (
            os.environ.get("TARGET_PUBLISH_TIME_WIB", "").strip()
            or os.environ.get("PUBLISH_TIME_WIB", "").strip()
        )
        slot_evening = (
            int(target_pub_env.split(":", 1)[0]) >= 16
            if ":" in target_pub_env
            else now_wib.hour >= 16
        )

        if HISTORY_PATH.exists():
            hist_items = _json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            for row in hist_items[-16:]:
                t = (row.get("title") or "").strip()
                if t and t not in avoid_titles:
                    avoid_titles.append(t)

        if os.environ.get("SKIP_IF_SLOT_PUBLISHED", "").lower() == "true":
            if os.environ.get("GDRIVE_WEBHOOK_URL") or os.environ.get("YOUTUBE_REFRESH_TOKEN"):
                try:
                    from src.tools.youtube_seo import audit_and_resolve_youtube_conflicts

                    conf_res = audit_and_resolve_youtube_conflicts(fix_conflicts=True)
                    if conf_res.get("moved"):
                        print(f"[scheduler] Auto-rapikan {len(conf_res['moved'])} bentrok jadwal YouTube Studio.")
                except Exception as exc:
                    print(f"[scheduler] Peringatan cek konflik live YouTube: {exc}")
            occupied, reason = is_slot_already_occupied(today_str, slot_evening)
            if occupied:
                print(
                    f"[scheduler] Slot hari ini ({'malam' if slot_evening else 'siang'}) "
                    f"sudah terisi ({reason}) — melewati duplikasi cron."
                )
                return
    except Exception:
        pass

    opsi1_now = datetime.now(WIB)
    opsi1_pub_env = (
        os.environ.get("TARGET_PUBLISH_TIME_WIB", "").strip()
        or os.environ.get("PUBLISH_TIME_WIB", "").strip()
    )
    respect_opsi1 = os.environ.get("RESPECT_OPSI1_SCHEDULE", "").lower() == "true"

    try:
        from src.tools.youtube_seo import post_scheduled_first_comments_if_live

        posted_cmts = post_scheduled_first_comments_if_live()
        if posted_cmts:
            print(f"[scheduler] Auto-post {len(posted_cmts)} first_comment pada video yang baru tayang Public.")
    except Exception as exc:
        print(f"[scheduler] Peringatan auto-post first_comment: {exc}")

    opsi1_action = evaluate_opsi1_slot(opsi1_now, opsi1_pub_env, respect_opsi1)
    if opsi1_action == "longform_queue_or_skip":
        day_lbl = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][opsi1_now.weekday()]
        try:
            from src.tools.longform_queue import enrich_scheduled_longforms_metadata, schedule_queued_longforms

            enrich_scheduled_longforms_metadata()
            lf_res = schedule_queued_longforms(max_per_run=5)
            print(f"[scheduler] Opsi 1 ({day_lbl} 19:00 WIB Long-Form): {len(lf_res)} video Long-Form Drive dijadwalkan.")
        except Exception as exc:
            print(f"[scheduler] Peringatan cek antrean Long_Form_Ready: {exc}")
        print(
            f"[scheduler] Opsi 1 aktif ({day_lbl} 19:00 WIB): slot malam dikhususkan untuk Long-Form — "
            "Short otomatis di-skip agar tidak kanibalisasi trafik."
        )
        return
    if opsi1_action == "related_queue_or_dapur":
        try:
            from src.tools.related_shorts_queue import (
                has_scheduled_related_short_for_date,
                schedule_queued_related_shorts,
            )

            sched_res = schedule_queued_related_shorts(max_per_run=5)
            if sched_res.get("scheduled"):
                print(
                    f"[scheduler] Opsi 1 menjadwalkan {len(sched_res['scheduled'])} Short Series dari Drive ke YouTube "
                    f"(sisa antrean: {sched_res.get('remaining', 0)})."
                )
            if has_scheduled_related_short_for_date(opsi1_now.strftime("%Y-%m-%d")):
                print(
                    f"[scheduler] Opsi 1 ({opsi1_now.strftime('%Y-%m-%d')} 12:00 WIB) sudah terisi Short Series terjadwal "
                    "— melewati KIMIA DAPUR agar tidak double-post."
                )
                return
        except Exception as exc:
            print(f"[scheduler] Antrean Related_Shorts_Queue gagal/kosong ({exc}), fallback ke KIMIA DAPUR...")

    # Check if Agent 8 queued a viewer comment request to fulfill on weekday evening (REGULER) slots
    pending_req: dict | None = None
    try:
        from src.pipeline import _is_kitchen_chemistry_slot, _is_weekend_karat_mode
        from src.tools.weekly_growth_auditor import get_next_pending_audience_request

        if not _is_weekend_karat_mode() and not _is_kitchen_chemistry_slot():
            pending_req = get_next_pending_audience_request()
            if pending_req:
                print(
                    f"[scheduler] Menjalankan REQUEST PENONTON dari {pending_req.get('requester_name')}: "
                    f"{pending_req.get('topic_title')}"
                )
    except Exception:
        pending_req = None

    run_t0 = time.monotonic()
    max_recovery_rounds = max(1, int(os.environ.get("MAX_RECOVERY_ROUNDS", "1")))
    max_wall_clock_sec = float(os.environ.get("MAX_PRODUCTION_WALL_SEC", str(120 * 60)))

    last_err = "Error tidak diketahui"
    total_attempts_done = 0
    consecutive_quota_errors = 0

    for recovery_round in range(1, max_recovery_rounds + 1):
        for topic_attempt in range(1, max_topic_attempts + 1):
            if (time.monotonic() - run_t0) > max_wall_clock_sec:
                break
            total_attempts_done += 1
            try:
                from src.providers import reset_model_usage_log

                reset_model_usage_log()
            except Exception:
                pass
            now = datetime.now(WIB)
            ep_suffix = "" if (recovery_round == 1 and topic_attempt == 1) else f"_r{recovery_round}t{topic_attempt}"
            episode_id = f"ep_{now.strftime('%Y%m%d_%H%M')}{ep_suffix}"
            print(
                f"[scheduler] Memulai produksi otomatis "
                f"(ronde {recovery_round}/{max_recovery_rounds}, percobaan topik {topic_attempt}/{max_topic_attempts}): {episode_id}"
            )
            if recovery_round == 1 and topic_attempt == 1:
                try:
                    from src.pipeline import _is_kitchen_chemistry_slot, _is_weekend_karat_mode
                    from src.tools.telegram_notify import notify_production_started

                    sec_lbl = (
                        "KARAT — Riset Terkini"
                        if _is_weekend_karat_mode()
                        else ("KIMIA DAPUR" if _is_kitchen_chemistry_slot() else "REGULER")
                    )
                    sent_start = notify_production_started(
                        episode_id=episode_id,
                        section_label=sec_lbl,
                        pending_request=pending_req,
                    )
                    print(f"[telegram] Notifikasi #1 (Mulai Produksi) terkirim (ok={sent_start})")
                except Exception as exc:
                    print(f"[telegram] Peringatan gagal kirim notif mulai produksi: {exc}")

            title = "-"
            try:
                use_req = pending_req if (recovery_round == 1 and topic_attempt == 1) else None
                state = run_agent_1_to_3(
                    episode_id,
                    topic_hint=use_req.get("topic_title") if use_req else None,
                    avoid_titles=avoid_titles,
                    requested_by=use_req.get("requester_name") if use_req else None,
                    request_id=use_req.get("request_id") if use_req else None,
                    request_source_comment=use_req.get("source_comment") if use_req else None,
                    request_comment_id=use_req.get("source_comment_id") if use_req else None,
                )
                consecutive_quota_errors = 0
                title = state.agent3.title if state.agent3 else "-"
                print(f"[scheduler] Agent 1-3 selesai: {title}")
                _tg_status(
                    f"📝 [Kimiabill] Skrip siap (Ronde {recovery_round}, Percobaan #{topic_attempt}):\n"
                    f"\"{title}\"\n"
                    f"⏳ Sedang cari footage, TTS, animasi & QA render..."
                )

                state = run_agent_6_scout(episode_id)
                print(f"[scheduler] Agent 6 selesai: {len(state.agent6.assets) if state.agent6 else 0} klip real footage")

                font_ratio = 0.052
                scene_offsets: dict[str, float] = {}
                qa_passed = False
                last_audit = None
                valid_scene_ids = [s.scene_id for s in (state.agent3.scenes if state.agent3 else [])]

                for version in range(1, max_revisions + 2):
                    state, proxy_video, sheet_path = run_agent_4_proxy_and_gate0(
                        episode_id,
                        version=version,
                        subtitle_font_size_ratio=font_ratio,
                        scene_offsets=scene_offsets,
                    )
                    print(
                        f"[scheduler] Agent 4 proxy v{version} + Gate 0: "
                        f"passed={state.gate0.passed if state.gate0 else False} ({proxy_video})"
                    )

                    state, audit = run_agent_5_video_qa(episode_id, sheet_path=sheet_path, version=version)
                    last_audit = audit
                    print(
                        f"[scheduler] Agent 5 QA v{version}: passed={audit.passed}, "
                        f"score={audit.overall_score}/10 (visual={audit.visual_relevance_score}, "
                        f"sub={audit.subtitle_readability_score}, audio={audit.pacing_and_audio_score}), "
                        f"target={audit.revision_target}, issues={audit.issues}"
                    )

                    if audit.passed:
                        qa_passed = True
                        break

                    gate0_issues = list(state.gate0.issues) if state.gate0 else []
                    if any("outside strict Shorts target" in gi or "Duration" in gi for gi in gate0_issues):
                        print(f"[scheduler] Gate 0 gagal pada durasi ({gate0_issues}); menghentikan revisi visual agar tidak membuang kuota.")
                        break

                    if version <= max_revisions:
                        print(f"[scheduler] Audit ditolak -> menjalankan revisi #{version}/{max_revisions}...")
                        affected = _extract_affected_scenes(audit, valid_scene_ids)
                        need_rescout = (
                            audit.revision_target in ("asset_scout", "both")
                            or audit.visual_relevance_score < 8.0
                        )
                        if need_rescout:
                            target_scenes = affected or valid_scene_ids[1:-1] or valid_scene_ids
                            try:
                                state = rescout_affected_scenes(episode_id, target_scenes)
                                print(f"[scheduler] Agent 6 mengganti footage untuk scene: {target_scenes}")
                            except Exception as exc:
                                print(f"[scheduler] Re-scout gagal untuk {target_scenes}: {exc}")
                        if audit.revision_target in ("editor", "both") or not need_rescout:
                            for sc_id in affected or valid_scene_ids:
                                scene_offsets[sc_id] = round(scene_offsets.get(sc_id, 0.0) + 2.0, 2)
                            font_ratio = 0.050 if audit.subtitle_readability_score < 8.0 else font_ratio

                if not qa_passed:
                    last_err = f"Topik '{title}' belum lolos QA setelah {max_revisions} revisi"
                    print(f"[scheduler] {last_err}. TIDAK di-upload ke Drive/YouTube; mengganti ke topik baru...")
                    state.status = "rejected_by_qa"
                    save_state(state)
                    if title and title != "-":
                        avoid_titles.append(title)
                    _tg_status(f"⚠️ [Kimiabill] Percobaan #{total_attempts_done} gagal QA ({title}). Otomatis mengulang dengan topik baru...")
                    continue

                # QA PASSED! Generate poster thumbnail first so it is embedded cleanly at frame 0 of final 1080p MP4
                try:
                    state = prepare_episode_thumbnail(episode_id)
                except Exception as exc:
                    print(f"[scheduler] Peringatan gagal prepare cover thumbnail sebelum render final: {exc}")
                state, final_video, _ = run_final_hd_render(episode_id)
                hd_ok = bool(state.gate0 and state.gate0.passed)
                print(f"[scheduler] Render final 1080p selesai: {final_video} (Gate 0 HD passed={hd_ok})")
                if not hd_ok:
                    last_err = f"Gate 0 HD gagal pada '{title}'"
                    print(f"[scheduler] {last_err}; mencoba topik berikutnya...")
                    if title and title != "-":
                        avoid_titles.append(title)
                    _tg_status(f"⚠️ [Kimiabill] Percobaan #{total_attempts_done} gagal Gate 0 HD ({title}). Otomatis mengulang...")
                    continue

                qa_summary = (
                    f"LOLOS AUDIT QA | Skor Akhir: {last_audit.overall_score}/10 | "
                    f"Visual: {last_audit.visual_relevance_score} | Subtitle: {last_audit.subtitle_readability_score} | "
                    f"Audio: {last_audit.pacing_and_audio_score} | Revisi: {state.revision_count}x"
                    if last_audit
                    else "LOLOS AUDIT QA"
                )

                state = run_agent_7_publish(episode_id)
                print(f"[scheduler] Agent 7 selesai: {[r.model_dump() for r in (state.agent7.publish_results if state.agent7 else [])]}")

                prod_elapsed = time.monotonic() - run_t0
                pub_mode_now = os.environ.get("PUBLISH_MODE", "draft").strip().lower()

                # Wait for prime-time publish window ONLY in immediate 'public' mode.
                # In 'draft' mode (default v2), upload unlisted immediately so owner gets ≥90m manual audit lead!
                if pub_mode_now == "public":
                    target_pub = os.environ.get("TARGET_PUBLISH_TIME_WIB", "").strip()
                    if target_pub and datetime.now(WIB).weekday() in (5, 6):
                        try:
                            from src.tools.weekly_growth_auditor import load_latest_agent_directives

                            rec_hours = load_latest_agent_directives().get("recommended_weekend_hours_wib") or []
                            is_evening_slot = int(target_pub.split(":", 1)[0]) >= 16
                            picked = [h for h in rec_hours if ":" in h and (int(h.split(":", 1)[0]) >= 16) == is_evening_slot]
                            if picked:
                                target_pub = picked[0].strip()
                                print(f"[scheduler] Edisi Weekend KARAT memakai jam ter-rame hasil audit Agent 8: {target_pub} WIB")
                        except Exception:
                            pass
                    if target_pub and ":" in target_pub:
                        try:
                            th, tm = (int(x) for x in target_pub.split(":", 1))
                            now_wib = datetime.now(WIB)
                            target_dt = now_wib.replace(hour=th, minute=tm, second=0, microsecond=0)
                            # Start upload ~90s early so Drive+YouTube completes right on target HH:MM WIB
                            wait_sec = (target_dt - now_wib).total_seconds() - 90.0
                            if 0 < wait_sec <= 9000:
                                print(
                                    f"[scheduler] Video sudah siap & lolos QA! Menunggu jendela upload {target_pub} WIB "
                                    f"({int(wait_sec // 60)}m {int(wait_sec % 60)}s lagi)..."
                                )
                                _tg_status(
                                    f"⏳ [Kimiabill] Video \"{title}\" lolos QA ({last_audit.overall_score if last_audit else 9.0}/10)! "
                                    f"Menunggu jendela tayang {target_pub} WIB ({int(wait_sec // 60)} menit lagi)..."
                                )
                                time.sleep(wait_sec)
                        except Exception as exc:
                            print(f"[scheduler] Mengabaikan TARGET_PUBLISH_TIME_WIB='{target_pub}': {exc}")

                if os.environ.get("AUTO_UPLOAD_GDRIVE", "true").lower() == "true":
                    if can_upload_to_gdrive():
                        state = run_upload(
                            episode_id,
                            allow_youtube=True,
                            qa_summary=qa_summary,
                            topic_attempts_used=total_attempts_done,
                            production_seconds=prod_elapsed,
                            send_basic_telegram_summary=(pub_mode_now == "public"),
                        )
                        print(f"[scheduler] Uploaded ke Google Drive & YouTube Shorts: {state.gdrive_folder_url} | YouTube: {state.youtube_url}")
                        if pub_mode_now in ("public", "draft") and not state.youtube_url:
                            raise RuntimeError(
                                f"Video '{episode_id}' berhasil masuk Google Drive ({state.gdrive_folder_url}), "
                                f"tetapi auto-upload YouTube GAGAL (youtube_url kosong). Cek log [gdrive]/[youtube] di atas."
                            )
                        if pub_mode_now == "draft":
                            save_backup = os.environ.get("SAVE_AS_BACKUP", "false").strip().lower() == "true"
                            if save_backup:
                                from src.tools.review_manager import save_episode_as_backup

                                b_item = save_episode_as_backup(state, qa_summary=qa_summary, reason="manual_backup_run")
                                print(
                                    f"[scheduler] Video disimpan ke Bank Cadangan! episode_id={b_item.get('episode_id')} | "
                                    f"yt={b_item.get('youtube_url')}"
                                )
                            else:
                                from src.tools.review_manager import compute_target_publish_iso, send_audit_review_message

                                target_iso = compute_target_publish_iso()
                                rec = send_audit_review_message(
                                    state,
                                    Path(final_video),
                                    qa_summary=qa_summary,
                                    target_publish_iso=target_iso,
                                )
                                print(
                                    f"[scheduler] Audit Manual Telegram terkirim! episode_id={rec.episode_id} | "
                                    f"target_publish={rec.target_publish_iso} | yt={rec.youtube_url}"
                                )
                        if (
                            state.request_id
                            and state.status == "uploaded"
                            and state.youtube_url
                        ):
                            try:
                                from src.tools.weekly_growth_auditor import mark_audience_request_fulfilled

                                mark_audience_request_fulfilled(
                                    state.request_id,
                                    episode_id,
                                    youtube_url=state.youtube_url,
                                )
                                print(f"[scheduler] Request penonton '{state.request_id}' ({state.requested_by}) ditandai selesai!")
                            except Exception:
                                pass
                    else:
                        print("[scheduler] Melewati upload Google Drive (GDRIVE_WEBHOOK_URL belum diisi dan CLI 'gdrive' tidak terpasang).")
                return
            except Exception as exc:
                raw_msg = str(exc) or exc.__class__.__name__
                last_err = _redact_url_secrets(raw_msg)
                print(f"[scheduler] Percobaan #{total_attempts_done} (ronde {recovery_round}.{topic_attempt}) gagal: {last_err}")
                traceback.print_exc()
                if title and title != "-" and title not in avoid_titles:
                    avoid_titles.append(title)
                is_quota_err = ("429" in last_err or "quota" in last_err.lower() or "kuota" in last_err.lower() or "503" in last_err)
                if is_quota_err:
                    consecutive_quota_errors += 1
                    if consecutive_quota_errors >= 2:
                        break
                    _tg_status(
                        f"⏳ [Kimiabill] Percobaan #{total_attempts_done} kena limit Gemini (429). "
                        f"Menunggu 75 detik agar kuota RPM pulih sebelum mencoba ulang 1x lagi..."
                    )
                    time.sleep(75)
                else:
                    consecutive_quota_errors = 0
                    _tg_status(
                        f"⚠️ [Kimiabill] Percobaan #{total_attempts_done} gagal: {last_err[:160]}\n"
                        f"Otomatis mengulang dengan topik baru..."
                    )
                continue

        if consecutive_quota_errors >= 2:
            break

        if recovery_round < max_recovery_rounds and (time.monotonic() - run_t0) < max_wall_clock_sec:
            cooldown_s = min(180, 75 * recovery_round)
            print(f"[scheduler] Ronde pemulihan {recovery_round} habis; jeda {cooldown_s}s sebelum ronde {recovery_round + 1}...")
            _tg_status(
                f"🔄 [Kimiabill] Ronde {recovery_round}/{max_recovery_rounds} gagal ({last_err[:140]}). "
                f"Jeda {cooldown_s} detik lalu lanjut ronde {recovery_round + 1}..."
            )
            time.sleep(cooldown_s)

    # Standby Backup Fallback: jika produksi gagal, otomatis gunakan video cadangan jika tersedia!
    pub_mode_fallback = os.environ.get("PUBLISH_MODE", "draft").strip().lower()
    allow_backup = os.environ.get("ALLOW_BACKUP_FALLBACK", "true").strip().lower() != "false"
    save_backup_mode = os.environ.get("SAVE_AS_BACKUP", "false").strip().lower() == "true"
    if allow_backup and not save_backup_mode and pub_mode_fallback in ("draft", "public"):
        try:
            from src.tools.backup_queue import pop_next_backup_video
            from src.tools.review_manager import compute_target_publish_iso, promote_backup_to_slot

            b_item = pop_next_backup_video()
            if b_item:
                prom = promote_backup_to_slot(
                    b_item,
                    target_publish_iso=compute_target_publish_iso(),
                    publish_mode=pub_mode_fallback,
                    reason=f"Fallback otomatis gagal produksi ({last_err[:100]})",
                )
                print(f"[scheduler] Fallback Bank Cadangan berhasil diaktifkan: {prom}")
                return
        except Exception as bk_exc:
            print(f"[scheduler] Gagal mengaktifkan fallback bank cadangan: {bk_exc}")

    _tg_status(
        f"❌ [Kimiabill] PRODUKSI DIHENTIKAN setelah {total_attempts_done} percobaan ({max_recovery_rounds} ronde).\n"
        f"Error terakhir: {last_err[:220]}"
    )
    raise RuntimeError(
        f"Semua {total_attempts_done} percobaan produksi otomatis ({max_recovery_rounds} ronde) gagal: {last_err}"
    )


def main() -> None:
    load_dotenv()
    times_raw = os.environ.get("SCHEDULE_TIMES_WIB", "08:00")
    target_times = {t.strip() for t in times_raw.split(",") if t.strip()}
    last_ran_key = ""
    print(f"[scheduler] Kimiabill_videos 24/7 aktif. Jadwal harian (WIB): {sorted(target_times)}")

    while True:
        now = datetime.now(WIB)
        hhmm = now.strftime("%H:%M")
        run_key = now.strftime("%Y-%m-%d_%H:%M")
        if hhmm in target_times and run_key != last_ran_key:
            last_ran_key = run_key
            try:
                run_one_automated_episode()
            except Exception:
                traceback.print_exc()
        time.sleep(20)


def sync_all_queues_and_seo() -> dict[str, Any]:
    """Enrich existing scheduled Long-Forms, schedule pending Long-Forms & Shorts Series to YouTube, and post due first comments."""
    load_dotenv()
    from src.tools.longform_queue import enrich_scheduled_longforms_metadata, schedule_queued_longforms
    from src.tools.related_shorts_queue import schedule_queued_related_shorts
    from src.tools.youtube_seo import audit_and_resolve_youtube_conflicts, post_scheduled_first_comments_if_live

    conflict_audit = audit_and_resolve_youtube_conflicts(fix_conflicts=True)
    enriched = enrich_scheduled_longforms_metadata()
    lf_sched = schedule_queued_longforms(max_per_run=10)
    shorts_res = schedule_queued_related_shorts(max_per_run=25)
    posted_cmts = post_scheduled_first_comments_if_live()
    summary = {
        "conflict_audit": conflict_audit,
        "enriched_longforms": enriched,
        "scheduled_longforms": [
            {"episode_code": r.get("episode_code"), "title": r.get("title"), "scheduled_date_wib": r.get("scheduled_date_wib"), "youtube_url": r.get("youtube_url")}
            for r in lf_sched
        ],
        "scheduled_shorts": [
            {"episode_code": r.get("episode_code"), "title": r.get("title"), "scheduled_date_wib": r.get("scheduled_date_wib"), "youtube_url": r.get("youtube_url")}
            for r in shorts_res.get("scheduled", [])
        ],
        "shorts_remaining": shorts_res.get("remaining", 0),
        "shorts_quota_hit": shorts_res.get("quota_hit", False),
        "posted_first_comments": posted_cmts,
    }
    print(f"[sync_all_queues_and_seo] {json.dumps(summary, ensure_ascii=False)}")
    return summary


if __name__ == "__main__":
    main()
