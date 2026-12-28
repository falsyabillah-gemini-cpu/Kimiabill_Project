"""Kimiabill 6-Agent Content Automation Orchestrator.

Supports:
- Full automatic execution when API providers (gemini_api / claude_code_cli / anthropic_api / openrouter) are enabled.
- Antigravity Local trial mode (`antigravity_local`) where Antigravity runs each agent role via strict JSON handoffs
  in `episodes/<episode_id>/handoffs/`.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Optional

import yaml

from src.memory import StudioMemory
from src.providers import call_structured_agent
from src.state import (
    Agent1Output,
    Agent2Output,
    Agent3Output,
    Agent5AuditOutput,
    Agent6Output,
    Agent7Output,
    EpisodeState,
    RenderPlan,
    TimelineSegment,
)
from src.tools.asset_scout import scout_assets_for_scenes
from src.tools.gdrive_sync import upload_episode_to_gdrive
from src.tools.mechanistic_animator import render_hybrid_science_video
from src.tools.qa_gate import run_gate0_checks
from src.tools.remotion_renderer import is_remotion_available, render_remotion_hybrid_science_video
from src.tools.social_publisher import publish_to_all_platforms
from src.tools.thumbnail_maker import generate_cover_thumbnail
from src.tools.trend_scout import build_agent1_brief
from src.tools.tts_engine import generate_episode_voiceover
from src.tools.video_renderer import render_video

BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(env_path: Optional[Path] = None) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    path = env_path or (BASE_DIR / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ and value:
            os.environ[key] = value


def load_configs() -> tuple[dict, dict]:
    brand = yaml.safe_load((BASE_DIR / "config" / "brand.yaml").read_text(encoding="utf-8"))
    agents = yaml.safe_load((BASE_DIR / "config" / "agents.yaml").read_text(encoding="utf-8"))
    return brand, agents


def episode_paths(episode_id: str) -> dict[str, Path]:
    ep_dir = BASE_DIR / "episodes" / episode_id
    handoffs = ep_dir / "handoffs"
    assets = ep_dir / "assets"
    renders = ep_dir / "renders"
    for d in (ep_dir, handoffs, assets, renders):
        d.mkdir(parents=True, exist_ok=True)
    return {
        "ep_dir": ep_dir,
        "handoffs": handoffs,
        "assets": assets,
        "renders": renders,
        "state": ep_dir / "episode_state.json",
    }


def load_or_init_state(episode_id: str) -> EpisodeState:
    p = episode_paths(episode_id)["state"]
    if p.exists():
        return EpisodeState.model_validate_json(p.read_text(encoding="utf-8"))
    return EpisodeState(episode_id=episode_id)


def save_state(state: EpisodeState) -> Path:
    p = episode_paths(state.episode_id)["state"]
    p.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    return p


def _collect_episode_references(state: EpisodeState, *, check_http: bool = True) -> list[str]:
    """Assemble HTTP-verified scientific references for YouTube description (never rendered as static video end-card)."""
    from src.tools.reference_verifier import verify_and_clean_references

    raw_refs: list[str] = []
    if state.agent3 and state.agent3.references:
        raw_refs.extend(state.agent3.references)

    if state.agent1 and state.agent2:
        winner = next((c for c in state.agent1.candidates if c.id == state.agent2.winner_id), None)
        if winner and winner.viral_source_url:
            raw_refs.append(f"Sumber Riset: {winner.viral_source_url}")

    cleaned = verify_and_clean_references(raw_refs, check_http=check_http)
    if not cleaned and state.agent3:
        cleaned = [f"Editorial Sains Kimiabill: {state.agent3.title}"]
    return cleaned[:4]


def build_render_plan(
    state: EpisodeState,
    voice_path: str,
    scene_timings: list,
    subtitles: list,
    resolution_mode: str = "proxy_480p",
    version: int = 1,
    subtitle_font_size_ratio: float = 0.052,
    bgm_gain_db: float = -24.0,
    scene_offsets: Optional[dict[str, float]] = None,
) -> RenderPlan:
    assert state.agent3 is not None and state.agent6 is not None
    brand, _ = load_configs()
    paths = episode_paths(state.episode_id)
    asset_map = {a.scene_id: a for a in state.agent6.assets}
    scene_map = {s.scene_id: s for s in state.agent3.scenes}
    offsets = scene_offsets or {}

    try:
        from src.tools.telegram_notify import get_owner_runtime_overrides

        ro = get_owner_runtime_overrides()
    except Exception:
        ro = {}

    from src.tools.asset_scout import resolve_scene_sfx_cues

    memory = StudioMemory(BASE_DIR)
    force_trans_sfx = bool(ro.get("force_sfx_every_transition", True))
    force_anim_sfx = bool(ro.get("force_sfx_every_animation", True))
    base_sfx_db = float(brand.get("audio", {}).get("sfx_gain_db", -10.5))
    sfx_gain_db = round(max(-18.0, min(-4.0, base_sfx_db + float(ro.get("sfx_gain_db_delta") or 0.0))), 2)
    eff_bgm_gain_db = round(max(-34.0, min(-14.0, float(bgm_gain_db) + float(ro.get("bgm_gain_db_delta") or 0.0))), 2)
    eff_sub_ratio = round(max(0.038, min(0.068, float(subtitle_font_size_ratio) + float(ro.get("subtitle_scale_delta") or 0.0))), 4)

    winner_disc = "kimia"
    if state.agent1 and state.agent2:
        winner = next((c for c in state.agent1.candidates if c.id == state.agent2.winner_id), None)
        if winner:
            winner_disc = winner.discipline

    segments: list[TimelineSegment] = []
    word_timings = []
    total_segs = len(scene_timings)
    remotion_planned_used = 0
    for seg_i, timing in enumerate(scene_timings):
        sc = scene_map[timing.scene_id]
        ast = asset_map[timing.scene_id]
        res_trans, res_anim = resolve_scene_sfx_cues(
            scene_idx=seg_i,
            total_scenes=total_segs,
            scene=sc,
            memory=memory,
            force_transition=force_trans_sfx,
            force_animation=force_anim_sfx,
        )
        final_trans_sfx = ast.sfx_path if (ast.sfx_path and Path(ast.sfx_path).exists()) else res_trans
        final_anim_sfx = (
            ast.animation_sfx_path
            if (getattr(ast, "animation_sfx_path", None) and Path(str(ast.animation_sfx_path)).exists())
            else res_anim
        )
        default_off = (
            round(min(1.2, max(0.0, ast.duration_sec - timing.duration_sec - 0.5)), 2)
            if seg_i == 0 and ast.duration_sec > timing.duration_sec + 1.5
            else 0.0
        )
        ast_source = str(getattr(ast, "source", "") or "")
        is_missing_footage = ast_source in ("tier3_ambient", "ai_scene") or ast_source.startswith("tier3")
        wants_microscopic_remotion = (
            bool(getattr(sc, "allow_remotion_visual", False))
            and seg_i > 0
            and seg_i < total_segs - 1
            and remotion_planned_used < 1
        )
        if wants_microscopic_remotion:
            visual_mode = "remotion_full_science"
            remotion_planned_used += 1
        elif is_missing_footage:
            visual_mode = "remotion_full_science"
        else:
            visual_mode = "footage_with_overlay"

        wt_list = list(getattr(timing, "word_timings", []) or [])
        word_timings.extend(wt_list)

        segments.append(
            TimelineSegment(
                scene_id=timing.scene_id,
                start_sec=timing.start_sec,
                end_sec=timing.end_sec,
                duration_sec=timing.duration_sec,
                footage_path=ast.footage_path,
                footage_start_offset=offsets.get(timing.scene_id, default_off),
                footage_source=ast_source,
                visual_mode=visual_mode,
                narration=sc.narration,
                overlay_badge=sc.overlay_badge,
                mechanism=sc.mechanism,
                sfx_path=final_trans_sfx,
                animation_sfx_path=final_anim_sfx,
                sfx_gain_db=sfx_gain_db,
                motion=sc.motion,
            )
        )

    if resolution_mode == "final_1080p":
        out_mp4 = paths["ep_dir"] / f"FINAL_{state.agent3.episode_slug}_1080p.mp4"
    else:
        out_mp4 = paths["renders"] / f"proxy_v{version}_480p.mp4"

    is_kitchen = _is_kitchen_chemistry_slot()
    is_karat = _is_weekend_karat_mode()
    section_tag = "KARAT" if is_karat else ("DAPUR" if is_kitchen else "REGULER")
    section_tagline = (
        "KARAT — Kabar Riset Terkini"
        if is_karat
        else ("KIMIA DAPUR • Sains Sehari-hari" if is_kitchen else "")
    )

    total_dur = segments[-1].end_sec if segments else 0.0
    use_mascot = bool(brand.get("video", {}).get("mascot", {}).get("enabled", True))
    preferred_engine = "remotion_hybrid" if is_remotion_available() else "pillow_hybrid"
    return RenderPlan(
        version=version,
        resolution_mode=resolution_mode,
        renderer_engine=preferred_engine,
        title=state.agent3.title,
        discipline=winner_disc,
        section_tag=section_tag,
        section_tagline=section_tagline,
        requested_by=state.requested_by or getattr(state.agent3, "requested_by", None),
        use_mascot=use_mascot,
        references=_collect_episode_references(state, check_http=(resolution_mode == "final_1080p")),
        voice_path=voice_path,
        total_duration_sec=round(total_dur, 3),
        segments=segments,
        subtitles=subtitles,
        word_timings=word_timings,
        output_video_path=str(out_mp4),
        subtitle_font_size_ratio=eff_sub_ratio,
        bgm_gain_db=eff_bgm_gain_db,
    )


def _is_kitchen_chemistry_slot() -> bool:
    """Return True on the daily noon lunch-break slot for relatable Kitchen Chemistry / everyday science."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if os.environ.get("FORCE_KARAT_WEEKEND", "").lower() == "true":
        return False
    if os.environ.get("FORCE_KITCHEN_CHEMISTRY", "").lower() == "true":
        return True
    target_pub = os.environ.get("TARGET_PUBLISH_TIME_WIB", "").strip()
    if ":" in target_pub:
        try:
            return int(target_pub.split(":", 1)[0]) < 16
        except ValueError:
            pass
    return datetime.now(ZoneInfo("Asia/Jakarta")).hour < 16


def _is_weekend_karat_mode() -> bool:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if os.environ.get("FORCE_KARAT_WEEKEND", "").lower() == "true":
        return True
    if _is_kitchen_chemistry_slot():
        return False
    return datetime.now(ZoneInfo("Asia/Jakarta")).weekday() in (5, 6)


def _sanitize_agent3_output(agent3: Agent3Output) -> Agent3Output:
    """Apply clean Indonesian proofreading, strip series suffixes, populate Dual-Script fields, and vary consecutive diagram templates."""
    import re as _san_re
    from src.state import MechanismVisual
    from src.tools.tts_engine import sanitize_indonesian_script, to_tts_phonetic

    clean_title = sanitize_indonesian_script(agent3.title)
    clean_title = _san_re.sub(
        r"\s*\|\s*(bedah\s+material|daily\s+science|sejarah\s+sains)\s*#?\d*.*$",
        "",
        clean_title,
        flags=_san_re.IGNORECASE,
    ).strip()
    if len(clean_title) > 45:
        clean_title = clean_title[:45].rsplit(" ", 1)[0].rstrip(" ,;:-") or clean_title[:45]
    agent3.title = clean_title
    agent3.caption_social = sanitize_indonesian_script(agent3.caption_social)
    prev_kind: Optional[str] = None
    two_actor_neutral_cycle = ("process_flow", "concept_comparison", "highlight_stat", "minimal_formula_badge")
    single_actor_cycle = ("highlight_stat", "minimal_formula_badge")
    for sc in agent3.scenes:
        sc.narration = sanitize_indonesian_script(sc.narration)
        if not getattr(sc, "tts_script", None):
            sc.tts_script = to_tts_phonetic(sc.narration)
        else:
            sc.tts_script = to_tts_phonetic(str(sc.tts_script))
        if not getattr(sc, "visual_cue", None) and sc.visual_query:
            sc.visual_cue = sc.visual_query
        if sc.overlay_badge:
            sc.overlay_badge = sanitize_indonesian_script(sc.overlay_badge)
        if sc.mechanism is not None:
            cur_kind = sc.mechanism.kind
            has_actor_b = bool((sc.mechanism.actor_b or "").strip())
            if prev_kind and cur_kind == prev_kind:
                cycle = two_actor_neutral_cycle if has_actor_b else single_actor_cycle
                for alt_kind in cycle:
                    if alt_kind != prev_kind:
                        sc.mechanism.kind = alt_kind  # type: ignore[assignment]
                        break
            if not has_actor_b and sc.mechanism.kind not in single_actor_cycle:
                sc.mechanism.kind = "minimal_formula_badge" if prev_kind != "minimal_formula_badge" else "highlight_stat"  # type: ignore[assignment]
            try:
                sc.mechanism = MechanismVisual.model_validate(sc.mechanism.model_dump())
            except Exception:
                sc.mechanism.kind = "minimal_formula_badge" if prev_kind != "minimal_formula_badge" else "highlight_stat"  # type: ignore[assignment]
                sc.mechanism = MechanismVisual.model_validate(sc.mechanism.model_dump())
            prev_kind = sc.mechanism.kind
        else:
            prev_kind = None
    return agent3


def run_agent_1_to_3(
    episode_id: str,
    topic_hint: Optional[str] = None,
    avoid_titles: Optional[list[str]] = None,
    requested_by: Optional[str] = None,
    request_id: Optional[str] = None,
    request_source_comment: Optional[str] = None,
    request_comment_id: Optional[str] = None,
) -> EpisodeState:
    brand, agents_cfg = load_configs()
    memory = StudioMemory(BASE_DIR)
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if requested_by:
        state.requested_by = requested_by
        state.request_id = request_id
        state.request_source_comment = request_source_comment
        state.request_comment_id = request_comment_id
    is_kitchen = _is_kitchen_chemistry_slot() and not (requested_by and topic_hint)
    is_karat = _is_weekend_karat_mode()

    # Pre-Agent 1 (0-Token): Scan viral pure-science trends with strict published/rejected deduplication + 70/30 split
    ideation_cfg = brand["brand"].get("ideation_policy", {})
    trend_brief = build_agent1_brief(
        BASE_DIR,
        lookback_hours=ideation_cfg.get("viral_lookback_hours", 96),
        min_viral_matches=ideation_cfg.get("min_viral_matches", 2),
        weekend_paper_mode=is_karat,
        kitchen_chemistry_mode=is_kitchen,
        extra_avoid_titles=avoid_titles,
    )
    (paths["handoffs"] / "agent0_trend_brief.json").write_text(
        json.dumps(trend_brief, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    from src.tools.telegram_notify import (
        get_agent_specific_owner_directives,
        get_owner_runtime_overrides,
    )
    from src.tools.topic_guard import check_topic_duplication
    from src.tools.weekly_growth_auditor import load_latest_agent_directives

    from datetime import datetime
    from zoneinfo import ZoneInfo

    weekly_dir = load_latest_agent_directives()
    owner_ro = get_owner_runtime_overrides()
    owner_a1 = get_agent_specific_owner_directives("agent_1")
    owner_a2 = get_agent_specific_owner_directives("agent_2")
    owner_a3 = get_agent_specific_owner_directives("agent_3")
    karat_dir = weekly_dir.get("karat_weekend_directives", []) if is_karat else []
    ratio_g = trend_brief.get("topic_ratio_guidance") or {}
    preferred_bucket = ratio_g.get("preferred_next_bucket", "everyday")

    slot_map_hint: list[str] = []
    pinned_slot_topic: Optional[str] = None
    if weekly_dir.get("next_week_topic_map"):
        day_names = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        today_name = day_names[datetime.now(ZoneInfo("Asia/Jakarta")).weekday()].lower()
        target_sec = "KARAT" if is_karat else ("DAPUR" if is_kitchen else "REGULER")
        for slot in weekly_dir["next_week_topic_map"]:
            if str(slot.get("day_label", "")).lower().startswith(today_name[:4]) and str(slot.get("section", "")).upper() == target_sec:
                planned = str(slot.get("planned_topic") or "").strip()
                slot_map_hint.append(
                    f"PETA TOPIK AGENT 8 ({slot.get('day_label')} {slot.get('slot_time_wib')} {target_sec}): "
                    f"Prioritaskan ide '{planned}' ({slot.get('discipline')}) — alasan: {slot.get('rationale')}"
                )
                if slot.get("owner_pinned") and planned and not topic_hint:
                    is_dup_pin, _ = check_topic_duplication(planned, avoid_titles=avoid_titles, base_dir=BASE_DIR)
                    if not is_dup_pin:
                        pinned_slot_topic = planned
                        topic_hint = planned
                break

    a1_cfg = agents_cfg["agents"]["agent_1_ideation"]
    karat_a1_note = (
        "WEEKEND SPECIAL SECTION ACTIVE — 'KARAT (Kabar Riset Terkini)': Include strong ideas centered on "
        "RECENT PEER-REVIEWED RESEARCH PAPERS or breaking breakthroughs from the last 72 hours that connect directly "
        "to everyday human life (sleep, food, body, materials). "
        if is_karat
        else ""
    )
    kitchen_a1_note = (
        "KIMIA DAPUR MODE STRICTLY ACTIVE: ALL 3 candidates MUST be hyper-relatable everyday FOOD, DRINK, COOKING, "
        "KITCHEN, or HOME CHEMISTRY phenomena with concrete filmable real footage! Strictly forbid unrelated archaeology/space/history topics. "
        if is_kitchen
        else ""
    )
    req_a1_note = (
        f"AUDIENCE COMMENT REQUEST PRIORITY: Viewer '{requested_by}' specifically requested: '{topic_hint}' "
        f"(comment: '{request_source_comment or topic_hint}'). Put a fulfilling, accurate pure-science idea as Candidate #1! "
        if requested_by and topic_hint
        else (
            f"OWNER SCHEDULED SLOT PRIORITY: Owner specifically pinned topic '{pinned_slot_topic}' for this slot! "
            f"You MUST put '{pinned_slot_topic}' as Candidate #1 with accurate pure-science mechanism & filmable real-footage keywords! "
            if pinned_slot_topic
            else ""
        )
    )
    all_avoid = list(dict.fromkeys(
        (avoid_titles or [])
        + list(trend_brief.get("recent_published_titles") or [])
        + list(trend_brief.get("rejected_topics_blacklist") or [])
    ))

    underrep_discs = trend_brief.get("underrepresented_disciplines") or ["matematika", "fisika", "medisinal", "kimia", "biologi"]
    disc_counts_str = ", ".join(
        f"{k}={v}" for k, v in (trend_brief.get("discipline_balance_so_far") or {}).items()
    )

    from src.tools.weekly_growth_auditor import compute_shorts_baseline_and_streak, load_shorts_baseline_state

    shorts_streak = load_shorts_baseline_state() or compute_shorts_baseline_and_streak(save=False)
    streak_note = (
        f"STREAK MODE ACTIVE: '{shorts_streak.get('streak_seed_title')}' hit >=3x/5x baseline! "
        "Keep that exact format/question recipe and deliver a fresh twist (never copy-paste). "
        if shorts_streak.get("streak_active") or shorts_streak.get("hits_3x_count", 0) > 0
        else (
            "BREAKOUT PIVOT SIGNAL (median ~1K, 0 hits >=3x): sharpen the idea — DO NOT pick textbook trivia! "
            "Pick an everyday object/body sensation/tragedy EVERY viewer recognizes AND add an unexpected 'wait, what?' twist. "
            if shorts_streak.get("pivot_recommended")
            else ""
        )
    )

    state.agent1 = call_structured_agent(
        provider=a1_cfg["provider"],
        model=a1_cfg.get("model", a1_cfg["recommended_prod_model"]),
        system_prompt=(
            "You are Agent 1 (Viral Pure-Science Trend Scout) for Kimiabill. "
            "Cover strictly pure science phenomena across: kimia, fisika, matematika, medisinal, biologi. "
            f"{req_a1_note}{karat_a1_note}{kitchen_a1_note}"
            "HYBRID TERARAH — 1-SECOND CHANNEL IDENTITY (DATA-DRIVEN FROM 3,098 SHORTS + SJ08 WINNER):\n"
            "- **Daily Shorts (`REGULER`/`DAPUR`)**: Lock to ONE instantly recognizable promise — **'Rahasia & Bahaya Benda Harian / Dapur / Tubuh'** (proven top performers: 1,470 'Rahasia Dapur Panas Meledak', 1,346 'Obat Tinggalkan Sidik Jari di Usus!', 1,334 'Logam Perak Meniru Zat Radioaktif!').\n"
            "- **KARAT / Long-Form & Related Funnel**: Lock to **'Sisi Gelap, Konflik Manusia & Tragedi Sains'** (proven CTR/views winner: SJ08 'Bapak Kimia Dipenggal Karena Fitnah?'), strictly safe for YouTube/Meta guidelines.\n"
            "- DO NOT force random discipline quotas (e.g. forcing Matematika) if it weakens the 1-second identity!\n"
            f"- {streak_note}\n"
            "2-QUESTION IDEA GATE (MANDATORY BEFORE OUTPUT — TESTED ON 45 BREAKOUT CHANNELS):\n"
            "  (Q1) Does almost EVERY viewer already know this everyday object/body sensation/iconic figure?\n"
            "  (Q2) Is there a surprising angle that makes them stop and think 'WAIT, WHAT?' (NOT famous textbook trivia heard 100x)?\n"
            "  If either answer is NO, drop the idea and replace it immediately!\n"
            "ANTI-TEMPLATE ORIGINALITY RULE: A format is a recipe, NOT copy-paste. Give every Short a unique analogy, concrete twist, and distinct visual moment.\n"
            "- If `PETA TOPIK AGENT 8` is present in `weekly_growth_directives`, honor it strongly unless already covered or conflicting with Hybrid Terarah.\n"
            "TOPIC RATIO 70/30 RULE:\n"
            f"- Target global mix: **70% everyday relatable life science** (`topic_bucket: 'everyday'`) "
            f"and **30% unique pure-science/dark-history stories** (`topic_bucket: 'research'`). "
            f"Current balance suggests preferring `{preferred_bucket}` if choosing between equal candidates.\n"
            "STRICT DEDUPLICATION RULE (ZERO TOLERANCE):\n"
            "- NEVER pick or rephrase ANY topic, source_url, or core scientific concept already present in "
            "`avoid_titles`, `trend_brief.recent_published_titles`, or `trend_brief.rejected_topics_blacklist`!\n"
            "- Every candidate MUST have a punchy **3 to 6 word concrete Indonesian title** (<= 45 chars, naming real objects/sensations/human stakes) and 2-4 concrete real-footage keywords.\n"
            "PERMANENT 0-2.5s FAST-LOOP RETENTION HOOK RULE (MANDATORY FOR ALL FUTURE SHORTS):\n"
            "- `hook_3s` MUST be **<= 11 Indonesian words** opening directly with the problem, failure, betrayal/tragic irony, or shocking physical consequence.\n"
            "- NEVER start `hook_3s` with greetings ('Halo', 'Hai'), flat questions ('Kenapa ', 'Mengapa ', 'Apakah '), textbook trivia ('Tahukah kamu', 'Pernahkah', 'X adalah...'), or spoil the scientific answer inside `hook_3s`."
        ),
        user_payload={
            "brand": brand["brand"],
            "section": "KARAT — Kabar Riset Terkini" if is_karat else ("KIMIA DAPUR — Sains Sehari-hari" if is_kitchen else "REGULER"),
            "trend_brief": trend_brief,
            "shorts_baseline_and_streak": shorts_streak,
            "topic_hint": topic_hint,
            "requested_by": requested_by,
            "request_comment": request_source_comment,
            "avoid_titles": all_avoid,
            "weekly_growth_directives": owner_a1 + weekly_dir.get("agent_1_directives", []) + karat_dir + slot_map_hint,
        },
        response_model=Agent1Output,
        handoff_path=paths["handoffs"] / "agent1_ideas.json",
    )
    state.status = "ideated"
    save_state(state)

    # Filter out any duplicate or off-slot candidates deterministically BEFORE Agent 2 scores them
    import re as _k_re

    off_kitchen_re = _k_re.compile(
        r"\b(colosseum|piramida|arkeologi|lubang hitam|black hole|galaksi|fosil|dinosaurus|astronomi|komet|asteroid|sutet)\b",
        flags=_k_re.IGNORECASE,
    )
    fresh_candidates = []
    for cand in state.agent1.candidates:
        cand_blob = f"{cand.title} {cand.phenomenon} {cand.core_explanation}"
        if is_kitchen and not topic_hint and off_kitchen_re.search(cand_blob):
            print(f"[slot-guard] Menolak kandidat non-dapur '{cand.title}' pada slot KIMIA DAPUR.")
            continue
        is_dup, dup_reason = check_topic_duplication(
            cand.title,
            source_url=cand.viral_source_url,
            phenomenon=f"{cand.phenomenon} {cand.core_explanation}",
            avoid_titles=avoid_titles,
            base_dir=BASE_DIR,
        )
        if is_dup:
            print(f"[dedup] Menolak kandidat '{cand.title}': {dup_reason}")
        else:
            fresh_candidates.append(cand)
    if not fresh_candidates and not topic_hint:
        raise RuntimeError(
            "Semua kandidat Agent 1 terdeteksi duplikat/off-slot dengan published_history/rejected_topics; mencoba topik baru."
        )
    scoring_candidates = fresh_candidates if fresh_candidates else list(state.agent1.candidates)

    # Agent 2: Editorial Auditor
    a2_cfg = agents_cfg["agents"]["agent_2_editorial_auditor"]
    req_a2_note = (
        f"Viewer '{requested_by}' requested '{topic_hint}' — keep that candidate selected cleanly! "
        if requested_by and topic_hint
        else (
            f"OWNER SLOT PIN: Keep owner-requested topic '{pinned_slot_topic}' selected as winner cleanly! "
            if pinned_slot_topic
            else ""
        )
    )
    state.agent2 = call_structured_agent(
        provider=a2_cfg["provider"],
        model=a2_cfg.get("model", a2_cfg["recommended_prod_model"]),
        system_prompt=(
            "You are Agent 2 (Editorial & 90%+ Retention Hook Auditor) for Kimiabill. Score all candidates strictly on:\n"
            "(1) HYBRID TERARAH 1-SECOND IDENTITY + 2-QUESTION IDEA GATE: Daily Shorts MUST clearly read as 'Rahasia & Bahaya Benda Harian / Dapur / Tubuh' (or 'Sisi Gelap & Tragedi Sains' for KARAT/Long-Form funnel). "
            "Reject obscure textbook trivia or topics nobody recognizes — reward 'everyone knows it + WAIT, WHAT?' twists!\n"
            "(2) HIGH-RETENTION 0-2.5s PROBLEM-FIRST HOOK & ZERO-SPOILER 3-6 WORD TITLE: Demand an immediate conflict, physical stake/threat, betrayal/irony, or shocking consequence in **<= 11 spoken words** (viewed before second 2.5!) — strictly REJECT/penalize slow greetings ('Halo'/'Tahukah kamu'/'Pernahkah'), flat questions ('Kenapa '/'Mengapa '/'Apakah '), textbook definitions ('X adalah...'), spoilers in the hook, or vague teasers ('Benda Ini...').\n"
            "(3) MUTE FRAME-1 ACTION & REAL FILMABLE FOOTAGE: Frame 1 must visually scream 'what is happening?!' even with sound muted, using crisp real camera footage.\n"
            "Pick the #1 winner and give up to 4 sharp improvement notes (including the exact 0-2.5s hook line, Mute Frame-1 visual trigger, & tight loop/payoff) for Agent 3. "
            f"{req_a2_note}"
        ),
        user_payload={
            "candidates": [c.model_dump() for c in scoring_candidates],
            "topic_ratio_guidance": ratio_g,
            "shorts_baseline_and_streak": shorts_streak,
            "requested_by": requested_by,
            "topic_hint": topic_hint,
            "weekly_growth_directives": owner_a2 + weekly_dir.get("agent_2_directives", []) + karat_dir,
        },
        response_model=Agent2Output,
        handoff_path=paths["handoffs"] / "agent2_audit.json",
    )
    state.status = "audited_idea"
    save_state(state)

    # Agent 3: Script & Shot-List Reviser (honors active 7-day short retention experiment + permanent 0-3s hook rules)
    from src.tools.mechanism_bank import format_mechanism_catalog_for_agent3
    from src.tools.qa_gate import evaluate_5_gate_qc, get_shorts_duration_profile, run_pre_render_gate0_checks

    a3_cfg = agents_cfg["agents"]["agent_3_script_reviser"]
    winner = next(
        (c for c in scoring_candidates if c.id == state.agent2.winner_id),
        scoring_candidates[0],
    )
    if winner.source_mode == "idea_bank":
        memory.mark_idea_used(winner.id, episode_id)

    dur_prof = get_shorts_duration_profile(brand)
    custom_dur = owner_ro.get("target_duration_sec")
    has_custom_dur = isinstance(custom_dur, list) and len(custom_dur) == 2
    if has_custom_dur:
        lo_d = max(15, int(custom_dur[0]))
        hi_d = min(50, int(custom_dur[1]))
        lo_w = max(36, int(round(lo_d * 2.40)))
        hi_w = min(120, int(round(hi_d * 2.55)))
        min_w_gate = max(34, lo_w - 6)
        max_w_gate = min(125, hi_w + 10)
        max_d_gate = float(min(50, hi_d + 4))
    else:
        lo_d, hi_d = dur_prof["target_duration_sec"]
        lo_w, hi_w = dur_prof["target_words_shorts"]
        min_w_gate = int(dur_prof["min_words_shorts"])
        max_w_gate = int(dur_prof["max_words_shorts"])
        max_d_gate = float(dur_prof["max_duration_sec"])

    is_short_exp = (not has_custom_dur) and bool(dur_prof["is_experiment_active"])
    karat_a3_note = (
        f"THIS IS A 'KARAT — Kabar Riset Terkini' EPISODE (STILL STRICT {lo_d}-{hi_d}s TOTAL): "
        "Open scene_1 (0-3s) IMMEDIATELY with an everyday hook without greeting; weave the recent research finding & institution cleanly into scene 2-3! "
        "In `references`, put real peer-reviewed journal/institution name + year + working URL/DOI (do NOT invent URLs). "
        if is_karat
        else ""
    )
    kitchen_a3_note = (
        f"THIS IS A 'KIMIA DAPUR' EPISODE (STRICT {lo_d}-{hi_d}s TOTAL): keep every explanation grounded in relatable Indonesian food/home moments! "
        if is_kitchen
        else ""
    )
    if is_short_exp or (hi_d <= 26):
        duration_rule = (
            f"STRICTLY {lo_d}-{hi_d}s total spoken (FAST-PACED SEAMLESS LOOP: TARGET {lo_w}-{hi_w} Indonesian words total across 4 scenes, "
            f"~9-14 words per scene — COUNT WORDS BEFORE OUTPUT: MINIMUM >= {min_w_gate} words, NEVER > {max_w_gate} words!)"
        )
        flow_rules = (
            "- **[0–2.5 dtk] Hook Masalah Langsung (scene_1)**: MAKSIMAL 7–11 kata! Mulai langsung dengan **MASALAH, BAHAYA, atau KONTRADIKSI** di 4 kata pertama (mis. 'Jangan minum kopi pagi sebelum...', 'Ususmu berkontraksi paksa karena...', 'Bukan kafeinnya! Perutmu...'). DILARANG membuka dengan 'Kenapa', 'Mengapa', 'Apakah', 'Halo', 'Tahukah kamu', atau 'Pernahkah'!\n"
            "- **[2.5–13 dtk] Mekanisme Super Padat (scenes 2–3)**: Ritme cepat tanpa basa-basi (~10-14 kata per scene), 1 mekanisme inti + 1 analogi konkret yang menampar logika.\n"
            "- **[13–20 dtk] Payoff + Seamless Loop Wajib (scene_4)**: Jawab tuntas inti masalah TANPA kata penutup ('sekian', 'jangan lupa subscribe', 'terima kasih', 'itulah alasannya'). Ujung kalimat scene_4 HARUS menggantung manis & nyambung secara tata bahasa kembali ke kata pertama scene_1 agar penonton otomatis rewatch >100%!"
        )
    else:
        duration_rule = (
            f"STRICTLY {lo_d}-{hi_d}s total spoken (TARGET {lo_w}-{hi_w} Indonesian words total across 4-5 scenes, "
            f"~18-24 words per scene — COUNT WORDS BEFORE OUTPUT: MINIMUM >= {min_w_gate} words, NEVER > {max_w_gate} words!)"
        )
        flow_rules = (
            "- **[0–2.5 dtk] Hook Masalah Langsung (scene_1)**: MAKSIMAL 8–12 kata! Mulai langsung dengan **masalah / bahaya nyata / kontradiksi** + ZERO spoiler + DILARANG 'Kenapa'/'Mengapa'/'Halo'/'Tahukah kamu'/'Pernahkah'.\n"
            "- **[2.5–28 dtk] Mekanisme + 1 Analogi Kuat (scenes 2–4)**: Ritme cepat, bebas typo KBBI, jelaskan 1 mekanisme tuntas dengan 1 analogi konkret. NEVER overclaim.\n"
            "- **[28–40 dtk] Payoff Tuntas + Seamless Loop**: Jawaban tuntas & akhiri tanpa nada penutup agar menyambung kembali ke awal video."
        )

    spoken_requester = requested_by.lstrip("@") if requested_by else ""
    req_a3_note = (
        f"FULFILLS VIEWER REQUEST FROM '{requested_by}': mention {spoken_requester} ONLY in the FINAL scene as a short thank-you. NEVER greet (no 'Halo @...') and NEVER mention the requester in scene_1: scene_1 must be a pure curiosity/threat hook! "
        if requested_by
        else ""
    )

    mech_catalog = format_mechanism_catalog_for_agent3()
    animator_dirs = weekly_dir.get("agent_4_animator_directives", []) + get_agent_specific_owner_directives("agent_4")

    a3_system_prompt = (
        "You are Agent 3 (High-Retention Indonesian Science Shorts Scriptwriter & Storyboarder) for @kimiabill (YouTube Shorts).\n"
        f"STRICT DURATION, WORD COUNT & RETENTION FLOW ({duration_rule}):\n"
        "- **ANTI-POTONG MENTAH & ANTI-CLIFFHANGER**: NEVER paste raw long-form segments, slow pauses, greetings, or filler laughs ('hehe'/'wkwk'). Every Short MUST fully resolve **1 concrete science mechanism/fact** so viewers feel satisfied & hit Like — NEVER leave an unanswered cliffhanger!\n"
        f"{flow_rules}\n"
        "- **TITLE RULE**: `title` MUST be **<= 45 chars** using concrete contrast / natural Indonesian search diction, ZERO series suffix (`| Bedah Material #X` / `| Daily Science #X`).\n"
        "- **DUAL-SCRIPT & VISUAL SYNC PER SCENE**:\n"
        "  - `narration`: Clean baku Indonesian text for subtitles.\n"
        "  - `tts_script`: Phonetic voiceover text so `id-ID-ArdiNeural` never stumbles (`styrofoam`->`stirofom`, `Knudsen`->`Knud-sen`, `W/m·K`->`watt per meter kelvin`, `decaf`->`dikaf`, `°C`->`derajat Celsius`).\n"
        "  - `onscreen_text`: Standard concise scientific text/numbers/units (`0,015 W/m·K`, `1.700x Volume`) for crisp typography.\n"
        "  - `visual_cue`: Specific visual switch every 1.5–2.2 seconds 100% synced to spoken objects (no generic B-roll).\n"
        "- **Referensi**: Isi `references` untuk deskripsi YouTube (jurnal/institusi/URL valid; jangan taruh reference card statis di akhir video!).\n"
        "VISUAL QUERY, REAL-FOOTAGE & SAFE-ZONE RULES:\n"
        "- Each scene MUST have a concrete 2-3 word English `visual_query` + 2 `fallback_queries` + `negative_keywords`. FORBIDDEN words: 'animation', 'visualization', 'diagram', '3d', 'cartoon', 'illustration', 'slide', 'lecture'.\n"
        "- **FRAME-1 ACTION B-ROLL MANDATE (`scene_1`)**: `scene_1.visual_query` MUST depict **active physical movement or reaction** (e.g. `pouring hot coffee`, `boiling liquid bubbles`, `sparking metal reaction`, `person holding stomach`), NEVER passive static objects alone (`coffee beans`, `pill bottle`, `wooden desk`). Keep `scene_1.mechanism = null` so 0-3s shows clean active footage + HookTitleBanner!\n"
        "- REAL FOOTAGE >= 85%: prioritize real video clips (`allow_remotion_visual: false`) across nearly the entire Short; set `allow_remotion_visual: true` on AT MOST 1 middle scene ONLY if impossible to film microscopically, and never repeat `mechanism.kind` consecutively.\n"
        "- CLEAN FRAME & SAFE ZONE: zero top-left/top-right corner badges ('style gemini'), max 1 primary visual per frame, keep text concise so subtitles & cards stay above bottom 24% UI/comment area and left of right 14% action rail.\n"
        "- MATCH EVERY SCENE TO ITS TRUE SCIENTIFIC ENGINE from `mechanism_bank`! NEVER output placeholders ('Molekul A/B', 'Actor A', 'SOLUSI:', 'Produk'). NEVER misuse `mechanical_stress` or `redox_reaction`.\n"
        "- Assign copyright-free `sfx_cue` (`riser`, `whoosh`, `pop`, `spark`, `ding`, `chime`) on every scene.\n"
        f"{req_a3_note}{karat_a3_note}{kitchen_a3_note}"
    )

    last_a3_errors: list[str] = []
    for a3_try in range(4):
        try:
            agent3_out = call_structured_agent(
                provider=a3_cfg["provider"],
                model=a3_cfg.get("model", a3_cfg["recommended_prod_model"]),
                system_prompt=a3_system_prompt,
                user_payload={
                    "winner_idea": winner.model_dump(),
                    "audit_notes": state.agent2.improvement_notes,
                    "voice_style": brand["voice"],
                    "requested_by": requested_by,
                    "request_comment": request_source_comment,
                    "weekly_growth_directives": owner_a3 + weekly_dir.get("agent_3_directives", []) + karat_dir,
                    "animator_directives": animator_dirs,
                    "mechanism_bank": mech_catalog,
                    "schema_repair_errors": last_a3_errors,
                },
                response_model=Agent3Output,
                handoff_path=paths["handoffs"] / "agent3_script.json",
            )
            agent3_out = _sanitize_agent3_output(agent3_out)
            state.agent3 = agent3_out
            ok_pre, pre_issues = run_pre_render_gate0_checks(state, min_words=min_w_gate)
            qc5 = evaluate_5_gate_qc(
                content_type="shorts",
                state=state,
                anti_clutter_use_mascot=bool(brand.get("video", {}).get("mascot", {}).get("enabled", False)),
                max_duration_sec_shorts=max_d_gate,
                max_words_shorts=max_w_gate,
            )
            hook_nar = (agent3_out.scenes[0].narration or "").strip() if agent3_out.scenes else ""
            hook_words = len(hook_nar.split())
            hook_issues: list[str] = []
            if hook_words > 11:
                hook_issues.append(
                    f"scene_1 hook terlalu panjang ({hook_words} kata > 11 kata max untuk <=2.5s anti-swipe). Pangkas langsung ke masalah inti!"
                )
            if hook_nar.lower().startswith(("kenapa ", "mengapa ", "apakah ", "sering ", "pernah ", "tahukah ")):
                hook_issues.append(
                    "scene_1 dibuka pertanyaan datar ('Kenapa/Mengapa/Apakah/Sering/Pernah'). Mulai langsung dengan pernyataan masalah, bahaya, atau kontradiksi nyata agar lolos tes 1-detik!"
                )
            last_nar_low = (agent3_out.scenes[-1].narration or "").strip().lower() if agent3_out.scenes else ""
            if any(p in last_nar_low for p in ("subscribe", "follow", "like dan", "komen di", "jangan lupa", "sekian", "terima kasih", "sampai jumpa")):
                hook_issues.append(
                    "scene terakhir menyebut CTA outro ('subscribe/follow/terima kasih/sekian') yang merusak seamless loop & menaikkan swipe-away. Hapus CTA verbal, akhiri langsung di kalimat payoff yang menyambung mulus ke scene_1!"
                )
            if ok_pre and qc5["passed"] and not hook_issues:
                break
            last_a3_errors = list(dict.fromkeys([*pre_issues, *list(qc5.get("revisions") or []), *hook_issues]))
            print(f"[agent3] 5-Gate QC / Gate 0 menolak draft #{a3_try + 1}, retry Agent 3: {last_a3_errors}")
        except Exception as exc:
            last_a3_errors = [str(exc)[:300]]
            print(f"[agent3] Schema validation gagal #{a3_try + 1}, retry Agent 3: {last_a3_errors}")
            if a3_try >= 3:
                raise

    if state.agent3 is None:
        raise RuntimeError(f"Agent 3 failed validation after retries: {last_a3_errors}")
    ok_pre_final, pre_issues_final = run_pre_render_gate0_checks(state, min_words=min_w_gate)
    if not ok_pre_final:
        raise RuntimeError(f"Agent 3 failed Pre-Render Gate 0: {pre_issues_final}")

    if requested_by:
        import re as _re
        def _tok(t):
            return {w for w in _re.findall(r"[a-z0-9]{4,}", (t or "").lower())}
        want = _tok(topic_hint) | _tok(request_source_comment)
        got = _tok(state.agent3.title) | _tok(getattr(state.agent3, "topic", ""))
        if want and not (want & got):
            print(f"[pipeline] Topik hasil ('{state.agent3.title}') tidak cocok dengan request '{topic_hint}' -> requested_by dibatalkan.")
            state.requested_by = None
            state.request_id = None
            state.agent3.requested_by = None
        elif not state.agent3.requested_by:
            state.agent3.requested_by = requested_by
    state.status = "scripted"
    save_state(state)
    return state


def run_agent_6_scout(episode_id: str) -> EpisodeState:
    memory = StudioMemory(BASE_DIR)
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.agent3 is None:
        raise RuntimeError("Run Agent 1-3 first before scouting assets.")

    handoff_a6 = paths["handoffs"] / "agent6_assets.json"
    if handoff_a6.exists():
        state.agent6 = Agent6Output.model_validate_json(handoff_a6.read_text(encoding="utf-8"))
    else:
        tried_urls: set[str] = set()
        state.agent6 = scout_assets_for_scenes(
            scenes=state.agent3.scenes,
            assets_dir=paths["assets"],
            memory=memory,
            tried_urls_out=tried_urls,
        )
        handoff_a6.write_text(state.agent6.model_dump_json(indent=2), encoding="utf-8")
        if tried_urls:
            (paths["handoffs"] / "rejected_urls.json").write_text(
                json.dumps(sorted(tried_urls), indent=2), encoding="utf-8"
            )

    state.status = "assets_ready"
    save_state(state)
    return state


def rescout_affected_scenes(episode_id: str, affected_scenes: list[str]) -> EpisodeState:
    """Replace only the scenes flagged by Agent 5 QA with fresh, alternative real footage."""
    memory = StudioMemory(BASE_DIR)
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.agent3 is None or state.agent6 is None:
        return state

    target_ids = {s for s in affected_scenes if s}
    if not target_ids:
        return state

    rejected_file = paths["handoffs"] / "rejected_urls.json"
    prev_rejected: set[str] = set()
    if rejected_file.exists():
        try:
            prev_rejected = set(json.loads(rejected_file.read_text(encoding="utf-8")))
        except Exception:
            prev_rejected = set()

    existing_map = {a.scene_id: a for a in state.agent6.assets}
    exclude_urls = prev_rejected | {a.source_url for a in state.agent6.assets}
    tried_urls: set[str] = set(exclude_urls)

    state.agent6 = scout_assets_for_scenes(
        scenes=state.agent3.scenes,
        assets_dir=paths["assets"],
        memory=memory,
        exclude_urls=exclude_urls,
        existing_assets=existing_map,
        target_scene_ids=target_ids,
        tried_urls_out=tried_urls,
    )
    rejected_file.write_text(json.dumps(sorted(tried_urls), indent=2), encoding="utf-8")
    (paths["handoffs"] / "agent6_assets.json").write_text(
        state.agent6.model_dump_json(indent=2), encoding="utf-8"
    )
    save_state(state)
    return state


def run_agent_4_proxy_and_gate0(
    episode_id: str,
    version: int = 1,
    subtitle_font_size_ratio: float = 0.052,
    bgm_gain_db: float = -24.0,
    scene_offsets: Optional[dict[str, float]] = None,
) -> tuple[EpisodeState, str, str]:
    from src.tools.qa_gate import run_pre_render_gate0_checks
    from src.tools.tts_engine import LOCKED_DEFAULT_VOICE

    brand, _ = load_configs()
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.agent3 is None or state.agent6 is None:
        raise RuntimeError("Need Agent 3 script and Agent 6 assets before rendering.")

    ok_pre, pre_issues = run_pre_render_gate0_checks(state)
    if not ok_pre:
        raise RuntimeError(f"Gate 0 Pre-Render failed before render: {pre_issues}")

    if (
        version > 1
        and state.render_plan is not None
        and Path(state.render_plan.voice_path).exists()
        and len(state.render_plan.segments) == len(state.agent3.scenes)
    ):
        from src.tools.tts_engine import SceneVoiceResult

        voice_path = state.render_plan.voice_path
        scene_timings = [
            SceneVoiceResult(
                scene_id=seg.scene_id,
                audio_path=voice_path,
                start_sec=seg.start_sec,
                end_sec=seg.end_sec,
                duration_sec=seg.duration_sec,
                subtitles=[],
            )
            for seg in state.render_plan.segments
        ]
        subtitles = list(state.render_plan.subtitles)
        print(f"[tts] Memakai ulang audio voiceover locked {LOCKED_DEFAULT_VOICE} dari v1 untuk revisi v{version}")
    else:
        voice_cfg = dict(brand["voice"])
        try:
            import re as _re
            from src.tools.telegram_notify import get_owner_runtime_overrides

            spd_delta = int(get_owner_runtime_overrides().get("voice_speed_delta_pct") or 0)
            if spd_delta != 0:
                m_r = _re.search(r"([+-]?\d+)", str(voice_cfg.get("rate", "+0%")))
                cur_r = int(m_r.group(1)) if m_r else 0
                new_r = max(-20, min(25, cur_r + spd_delta))
                voice_cfg["rate"] = f"{new_r:+d}%"
        except Exception:
            pass
        voice_path, scene_timings, subtitles, _ = generate_episode_voiceover(
            scenes=state.agent3.scenes,
            out_dir=paths["renders"] / f"audio_v{version}",
            voice=str(voice_cfg.get("voice_name") or LOCKED_DEFAULT_VOICE),
            rate=str(voice_cfg.get("rate") or "+12%"),
            pitch=str(voice_cfg.get("pitch") or "+4Hz"),
            volume=str(voice_cfg.get("volume") or "+0%"),
            inter_scene_pause_sec=0.06,
            tail_pause_sec=0.03,
        )

    plan = build_render_plan(
        state=state,
        voice_path=voice_path,
        scene_timings=scene_timings,
        subtitles=subtitles,
        resolution_mode="proxy_480p",
        version=version,
        subtitle_font_size_ratio=subtitle_font_size_ratio,
        bgm_gain_db=bgm_gain_db,
        scene_offsets=scene_offsets,
    )
    if version > 1 and not plan.word_timings and state.render_plan and state.render_plan.word_timings:
        plan.word_timings = list(state.render_plan.word_timings)
    use_mascot = bool(brand.get("video", {}).get("mascot", {}).get("enabled", True))
    video_path, sheet_path = render_remotion_hybrid_science_video(
        plan=plan,
        work_dir=paths["renders"],
        output_mp4=Path(plan.output_video_path),
        bgm_path=state.agent6.bgm_path,
        mascots_dir=BASE_DIR / "assets" / "mascots",
        use_mascot=use_mascot,
    )
    gate0 = run_gate0_checks(video_path, expected_width=480, expected_height=854)

    state.render_plan = plan
    state.gate0 = gate0
    state.status = "rendered_proxy"
    save_state(state)
    return state, video_path, sheet_path


def run_agent_5_video_qa(
    episode_id: str,
    sheet_path: str,
    version: int = 1,
) -> tuple[EpisodeState, Agent5AuditOutput]:
    """Strict multimodal Video QA Audit inspecting keyframes + script-vs-diagram science consistency + Gate 0."""
    from src.tools.qa_gate import evaluate_5_gate_qc, get_shorts_duration_profile, run_pre_render_gate0_checks
    from src.tools.telegram_notify import get_owner_runtime_overrides

    brand, agents_cfg = load_configs()
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.agent3 is None or state.render_plan is None or state.gate0 is None:
        raise RuntimeError("Render proxy and Gate 0 before running Agent 5 QA.")

    dur_prof = get_shorts_duration_profile(brand)
    owner_ro = get_owner_runtime_overrides()
    custom_dur = owner_ro.get("target_duration_sec")
    has_custom_dur = isinstance(custom_dur, list) and len(custom_dur) == 2
    if has_custom_dur:
        lo_d = max(16, int(custom_dur[0]))
        hi_d = min(50, int(custom_dur[1]))
        min_d_a5 = float(max(15, lo_d - 2))
        max_d_a5 = float(min(52, hi_d + 4))
        min_w_a5 = max(35, int(round(lo_d * 2.45)) - 8)
        max_w_a5 = min(125, int(round(hi_d * 2.55)) + 10)
    else:
        lo_d, hi_d = dur_prof["target_duration_sec"]
        min_d_a5 = float(dur_prof["min_duration_sec"])
        max_d_a5 = float(dur_prof["max_duration_sec"])
        min_w_a5 = int(dur_prof["min_words_shorts"])
        max_w_a5 = int(dur_prof["max_words_shorts"])

    ok_pre, pre_issues = run_pre_render_gate0_checks(state, min_words=min_w_a5)
    min_qa = float(brand.get("guardrails", {}).get("min_qa_score", 8.0))
    a5_cfg = agents_cfg["agents"]["agent_5_video_qa"]

    audit = call_structured_agent(
        provider=a5_cfg["provider"],
        model=a5_cfg.get("model", a5_cfg["recommended_prod_model"]),
        system_prompt=(
            "You are Agent 5 (Strict Multimodal Video QA Auditor) for @kimiabill YouTube Shorts. "
            "Inspect the attached 4-6 keyframe contact sheet image carefully alongside Gate 0 checks, script, and diagram specs. "
            "Be RUTHLESS and objective — do NOT pass defective videos! Check EVERY item:\n"
            "0. SAFETY FIRST: Any nudity, suggestive, violent, or inappropriate frame = automatic FAIL (`revision_target: 'asset_scout'`).\n"
            "1. MUTE FRAME-1 TEST & 9:16 B-Roll Cleanliness: Pretend audio is OFF and inspect ONLY Frame 1 — is the weirdness, danger, or physical action immediately obvious BEFORE a single word is spoken? If static/boring/ambiguous on mute, FAIL (`revision_target: 'asset_scout'`, `affected_scenes: ['scene_1']`)! "
            "Frame 1 MUST fill 9:16 cleanly (NO small 16:9 box over static blur, "
            "NO university/channel bumpers like PennState or LIFE IN THE LAB, NO lecture slides, NO Arduino LCDs in biology topics, "
            "NO unrelated animals, NO watermarks/UI). Scene_1 MUST open with a ruthless <=11-word problem-first hook (ZERO slow greetings/'Tahukah kamu', ZERO flat 'Kenapa/Mengapa/Apakah' openers, zero spoilers). Flag mismatched clips with `revision_target: 'asset_scout'` & exact `affected_scenes`.\n"
            "2. Science & Mechanistic Engine Precision (Script vs Diagram JSON): Explicitly verify EVERY scene's narration matches its diagram (`mechanism.kind`, "
            "`actor_a`, `actor_b`, `result`). REJECT ANY scientific contradiction (e.g. nonpolar capsaicin reacting/dissolving in plain water, "
            "`mechanical_stress` in non-mechanics topics, `redox_reaction` without redox), generic placeholder (`Molekul A`, `Molekul B`, `SOLUSI:`, `REAKSI`), or lazy generic diagram when a clear mechanistic engine (`receptor_binding`, `phase_transition`, `osmosis_membrane`, `protein_cleavage`, etc.) applies.\n"
            "3. Zero Text Clipping & Contrast: Confirm 0% clipped/truncated labels (`diasi U`, `npone`, `...`), sharp subtitles in safe zone, "
            "and mascots never blocking subtitles or diagram text.\n"
            f"4. Shorts Pacing ({min_d_a5:.0f}-{max_d_a5:.0f}s valid; ideal {lo_d}-{hi_d}s), SFX/VO Sync & Interactive YouTube Closing: Confirm duration within [{min_d_a5:.0f}s, {max_d_a5:.0f}s] (ANY video in that range PASSES duration — DO NOT reject an {lo_d}-{hi_d}s video for being brief if narration & visuals are complete!), Gate 0 silent gaps <=0.6s, NO static reference end-card "
            "or 'Thank you for watching', and NO TikTok/IG 'follow' CTA (must be seamless loop or interactive comment-prompt + YouTube 'Subscribe').\n"
            f"Set `passed: true` ONLY if Gate 0 passed AND pre_render_gate0_ok AND overall_score >= {min_qa} AND ZERO defects above exist."
        ),
        user_payload={
            "version_audited": version,
            "min_qa_score": min_qa,
            "pre_render_gate0_ok": ok_pre,
            "pre_render_gate0_issues": pre_issues,
            "gate0": state.gate0.model_dump(),
            "title": state.agent3.title,
            "weekly_growth_directives": (
                __import__("src.tools.telegram_notify", fromlist=["get_agent_specific_owner_directives"])
                .get_agent_specific_owner_directives("agent_5")
                + __import__("src.tools.weekly_growth_auditor", fromlist=["load_latest_agent_directives"])
                .load_latest_agent_directives()
                .get("agent_5_directives", [])
            ),
            "scenes": [
                {
                    "scene_id": s.scene_id,
                    "narration": s.narration,
                    "visual_query": s.visual_query,
                    "overlay_badge": s.overlay_badge,
                    "mechanism": s.mechanism.model_dump() if s.mechanism else None,
                }
                for s in state.agent3.scenes
            ],
        },
        response_model=Agent5AuditOutput,
        handoff_path=paths["handoffs"] / f"agent5_audit_v{version}.json",
        image_paths=[Path(sheet_path)],
    )

    qc5 = evaluate_5_gate_qc(
        content_type="shorts",
        state=state,
        estimated_duration_sec=state.gate0.duration_sec if state.gate0 else None,
        anti_clutter_use_mascot=bool(brand.get("video", {}).get("mascot", {}).get("enabled", False)),
        max_duration_sec_shorts=max_d_a5,
        max_words_shorts=max_w_a5,
    )
    if not ok_pre or not qc5["passed"] or not state.gate0.passed or audit.overall_score < min_qa:
        audit.passed = False
        combined_revs = [*pre_issues[:2], *list(qc5.get("revisions") or [])[:2], *(audit.issues or [])]
        audit.issues = list(dict.fromkeys(combined_revs))[:4]

    state.agent5_history.append(audit)
    state.revision_count = max(0, version - 1)
    if audit.passed:
        state.status = "qa_passed"
    save_state(state)
    return state, audit


def run_final_hd_render(episode_id: str) -> tuple[EpisodeState, str, str]:
    brand, _ = load_configs()
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.render_plan is None or state.agent3 is None or state.agent6 is None:
        raise RuntimeError("Render proxy and pass QA before final HD render.")

    final_plan = state.render_plan.model_copy(deep=True)
    final_plan.resolution_mode = "final_1080p"
    final_plan.references = _collect_episode_references(state, check_http=True)
    if state.agent7 and state.agent7.thumbnail_path and Path(state.agent7.thumbnail_path).exists():
        final_plan.cover_thumbnail_path = state.agent7.thumbnail_path
    final_plan.output_video_path = str(
        paths["ep_dir"] / f"FINAL_{state.agent3.episode_slug}_1080p.mp4"
    )
    use_mascot = bool(brand.get("video", {}).get("mascot", {}).get("enabled", True))
    video_path, sheet_path = render_remotion_hybrid_science_video(
        plan=final_plan,
        work_dir=paths["renders"],
        output_mp4=Path(final_plan.output_video_path),
        bgm_path=state.agent6.bgm_path,
        mascots_dir=BASE_DIR / "assets" / "mascots",
        use_mascot=use_mascot,
    )
    gate0_hd = run_gate0_checks(video_path, expected_width=1080, expected_height=1920)
    state.render_plan = final_plan
    state.gate0 = gate0_hd
    state.final_video_path = video_path
    state.status = "rendered_final"
    save_state(state)

    memory = StudioMemory(BASE_DIR)
    last_score = state.agent5_history[-1].overall_score if state.agent5_history else None
    winner_cand = (
        next((c for c in state.agent1.candidates if c.id == state.agent2.winner_id), None)
        if state.agent1 and state.agent2
        else None
    )
    winner_phenom = winner_cand.phenomenon if winner_cand else state.agent3.title
    winner_disc = winner_cand.discipline if winner_cand else "kimia"
    memory.record_episode(
        episode_id=episode_id,
        slug=state.agent3.episode_slug,
        title=state.agent3.title,
        phenomenon=winner_phenom,
        status=state.status,
        discipline=winner_disc,
        final_score=last_score,
    )
    return state, video_path, sheet_path


def run_upload(
    episode_id: str,
    allow_youtube: bool = True,
    qa_summary: str = "",
    topic_attempts_used: int = 1,
    production_seconds: Optional[float] = None,
    send_basic_telegram_summary: bool = False,
) -> EpisodeState:
    from src.tools.topic_guard import extract_topic_keywords

    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    url = upload_episode_to_gdrive(
        paths["ep_dir"],
        episode_name=episode_id,
        allow_youtube=allow_youtube,
        qa_summary=qa_summary,
        send_basic_telegram=send_basic_telegram_summary,
    )
    state.gdrive_folder_url = url
    yt_meta = paths["handoffs"] / "youtube_upload.json"
    if yt_meta.exists():
        try:
            state.youtube_url = json.loads(yt_meta.read_text(encoding="utf-8")).get("youtube_url")
        except Exception:
            pass
    if allow_youtube:
        state.status = "uploaded"
    save_state(state)

    pub_mode = os.environ.get("PUBLISH_MODE", "draft").strip().lower()
    # Only record to published_history immediately when already published publicly;
    # unlisted drafts awaiting manual/AI audit are recorded upon approval!
    if allow_youtube and state.agent3 and pub_mode == "public":
        from src.tools.weekly_growth_auditor import record_published_episode

        winner = (
            next((c for c in state.agent1.candidates if c.id == state.agent2.winner_id), None)
            if state.agent1 and state.agent2
            else None
        )
        mechanisms_used = [
            {
                "scene_id": s.scene_id,
                "kind": s.mechanism.kind,
                "title": s.mechanism.title,
                "actor_a": s.mechanism.actor_a,
                "actor_b": s.mechanism.actor_b,
                "result": s.mechanism.result,
                "preset_id": s.mechanism.preset_id,
            }
            for s in state.agent3.scenes
            if s.mechanism is not None
        ]
        record_published_episode(
            episode_id=episode_id,
            title=state.agent3.title,
            discipline=state.render_plan.discipline if state.render_plan else "kimia",
            section=state.render_plan.section_tag if state.render_plan else "REGULER",
            youtube_url=state.youtube_url,
            gdrive_folder_url=state.gdrive_folder_url,
            qa_score=state.agent5_history[-1].overall_score if state.agent5_history else None,
            duration_sec=state.render_plan.total_duration_sec if state.render_plan else None,
            hook_line=state.agent3.scenes[0].narration if state.agent3.scenes else "",
            revisions_used=state.revision_count,
            topic_attempts_used=topic_attempts_used,
            production_seconds=production_seconds,
            mechanisms_used=mechanisms_used,
            topic_slug=state.agent3.episode_slug,
            source_url=winner.viral_source_url if winner else None,
            keywords=extract_topic_keywords(
                f"{state.agent3.title} {winner.phenomenon if winner else ''}"
            ),
            topic_bucket=winner.topic_bucket if winner else "everyday",
            publish_mode="public",
        )

    memory = StudioMemory(BASE_DIR)
    last_score = state.agent5_history[-1].overall_score if state.agent5_history else None
    if state.agent3:
        memory.record_episode(
            episode_id=episode_id,
            slug=state.agent3.episode_slug,
            title=state.agent3.title,
            phenomenon=state.agent3.title,
            status="uploaded",
            final_score=last_score,
            gdrive_url=url,
        )
    return state


def prepare_episode_thumbnail(episode_id: str) -> EpisodeState:
    """Run Agent 7 copy generation (if needed) and generate 9:16 cover thumbnail BEFORE final 1080p render."""
    from src.tools.tts_engine import sanitize_indonesian_script

    brand, agents_cfg = load_configs()
    paths = episode_paths(episode_id)
    state = load_or_init_state(episode_id)
    if state.agent3 is None:
        raise RuntimeError("Need Agent 3 script before preparing Agent 7 thumbnail.")

    if state.agent7 is None:
        a7_cfg = agents_cfg["agents"]["agent_7_publisher"]
        req_a7_note = (
            f"IMPORTANT — VIEWER REQUEST SHOUTOUT: This episode fulfills a comment request from '{state.requested_by}' "
            f"(comment: '{state.request_source_comment or ''}'). Mention '{state.requested_by}' clearly inside BOTH `caption` AND `pinned_comment` "
            f"thanking them casually, then ask 1 super easy personal-experience or binary question tied to this topic so viewers want to reply!"
            if state.requested_by
            else (
                "ORGANIC CONVERSATION PINNED COMMENT RULE: Write ONE casual, human-sounding Indonesian question (<= 110 chars) asking viewers' real personal experience "
                "or light relatable debate ('Kamu pernah ngalamin gini nggak?' / 'Tim A atau Tim B?') directly tied to THIS video. "
                "DO NOT append robotic ad tails like 'Subscribe & tag/bagikan ke teman yang perlu tahu!'. "
                "FORBIDDEN WORD: NEVER use 'follow' anywhere in YouTube title, caption, or pinned_comment (always use 'Subscribe' if mentioned)."
            )
        )
        from src.tools.telegram_notify import get_agent_specific_owner_directives

        owner_a7 = get_agent_specific_owner_directives("agent_7")
        state.agent7 = call_structured_agent(
            provider=a7_cfg["provider"],
            model=a7_cfg.get("model", a7_cfg["recommended_prod_model"]),
            system_prompt=(
                "You are Agent 7 (High-CTR Shorts Packaging & Social Media Publisher) for @kimiabill (YouTube Shorts). "
                "Create viral, non-spoiler thumbnail copy AND platform-tailored Indonesian title, punchy caption, "
                "hashtags, and a high-engagement conversation-starting `pinned_comment`, strictly respecting `owner_directives`.\n"
                "YOUTUBE RULE: NEVER use the word 'follow' anywhere; always use 'Subscribe'.\n"
                "PLATFORM TITLE RULE: `platform_copies[].title` MUST be **<= 45 chars** using concrete visual contrast or natural Indonesian search diction (e.g. '99% Udara Kebal Api 1.000°C!'), ZERO series suffix (`| Bedah Material #X` / `| Daily Science #X`), ZERO typo.\n"
                "COVER THUMBNAIL COPY RULE: `thumbnail_badge` 1-2 words (<=16 chars), `thumbnail_headline_top` 1-3 words (<=15 chars), "
                "`thumbnail_headline_main` 2-3 curiosity words (<=14 chars).\n"
                f"{req_a7_note}"
            ),
            user_payload={
                "brand": brand["brand"],
                "script": state.agent3.model_dump(),
                "requested_by": state.requested_by,
                "request_source_comment": state.request_source_comment,
                "owner_directives": owner_a7,
                "platforms": brand.get("publishing", {}).get(
                    "platforms", ["youtube_shorts", "tiktok", "instagram_reels"]
                ),
            },
            response_model=Agent7Output,
            handoff_path=paths["handoffs"] / "agent7_package.json",
        )
        import re as _a7_re
        from src.tools.youtube_seo import append_shorts_title_hashtags

        disc_cur = state.render_plan.discipline if state.render_plan else "kimia"
        sec_cur = state.render_plan.section_tag if state.render_plan else "REGULER"
        for cp in state.agent7.platform_copies:
            t_clean = sanitize_indonesian_script(cp.title)
            t_clean = _a7_re.sub(
                r"\s*\|\s*(bedah\s+material|daily\s+science|sejarah\s+sains)\s*#?\d*.*$",
                "",
                t_clean,
                flags=_a7_re.IGNORECASE,
            ).strip()
            if len(t_clean) > 45:
                t_clean = t_clean[:45].rsplit(" ", 1)[0].rstrip(" ,;:-") or t_clean[:45]
            if str(getattr(cp, "platform", "") or "").lower() == "youtube_shorts":
                t_clean = append_shorts_title_hashtags(t_clean, discipline=disc_cur, section=sec_cur)
            cp.title = t_clean
            cp.caption = sanitize_indonesian_script(cp.caption)
            if cp.pinned_comment:
                cp.pinned_comment = sanitize_indonesian_script(cp.pinned_comment)

    pkg = state.agent7
    thumb_path = paths["ep_dir"] / f"THUMBNAIL_{state.agent3.episode_slug}_9x16.jpg"
    if not pkg.thumbnail_path or not Path(pkg.thumbnail_path).exists():
        if state.render_plan and state.render_plan.segments:
            bg_clip = Path(state.render_plan.segments[0].footage_path)
            bg_ts = state.render_plan.segments[0].footage_start_offset + 1.4
        elif state.agent6 and state.agent6.assets:
            bg_clip = Path(state.agent6.assets[0].footage_path)
            bg_ts = 1.6
        else:
            raise RuntimeError("Need footage clip to generate cover thumbnail.")
        use_mascot = brand.get("video", {}).get("mascot", {}).get("enabled", True)
        generate_cover_thumbnail(
            bg_video_path=bg_clip,
            bg_timestamp_sec=bg_ts,
            headline_top=pkg.thumbnail_headline_top,
            headline_main=pkg.thumbnail_headline_main,
            badge_text=pkg.thumbnail_badge,
            out_jpg=thumb_path,
            mascots_dir=BASE_DIR / "assets" / "mascots",
            use_mascot=use_mascot,
        )
        pkg.thumbnail_path = str(thumb_path)

    (paths["handoffs"] / "agent7_package.json").write_text(
        pkg.model_dump_json(indent=2), encoding="utf-8"
    )
    save_state(state)
    return state


def run_agent_7_publish(
    episode_id: str,
    mode: Optional[str] = None,
    video_override: Optional[str] = None,
) -> EpisodeState:
    import os

    brand, _ = load_configs()
    paths = episode_paths(episode_id)
    state = prepare_episode_thumbnail(episode_id)
    assert state.agent3 is not None and state.agent7 is not None
    pkg = state.agent7

    publish_mode = mode or os.environ.get(
        "PUBLISH_MODE",
        brand.get("publishing", {}).get("default_mode", "draft"),
    )

    # Choose best final video (prefer Duo Mascot v2 if available)
    if video_override:
        final_video = Path(video_override)
    elif state.final_video_path and Path(state.final_video_path).exists():
        final_video = Path(state.final_video_path)
    else:
        candidates = sorted(paths["ep_dir"].glob("FINAL_*DUO_MASCOT*.mp4")) or sorted(
            paths["ep_dir"].glob("FINAL_*.mp4")
        )
        if not candidates:
            raise RuntimeError(f"No FINAL_*.mp4 found in {paths['ep_dir']}")
        final_video = candidates[-1]

    # Publish or package across platforms
    pkg.publish_results = publish_to_all_platforms(
        video_path=final_video,
        agent7_pkg=pkg,
        mode=publish_mode,  # type: ignore[arg-type]
    )
    (paths["handoffs"] / "agent7_package.json").write_text(
        pkg.model_dump_json(indent=2), encoding="utf-8"
    )
    state.agent7 = pkg
    if any(r.status in ("published", "uploaded_draft") for r in pkg.publish_results):
        state.status = "published"
    save_state(state)
    return state


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Kimiabill 7-Agent Automation Studio")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("scout-trends")

    for name in ("ideate", "scout", "render-proxy", "render-final", "upload", "publish"):
        p = sub.add_parser(name)
        p.add_argument("--episode-id", required=True)
        if name == "ideate":
            p.add_argument("--topic-hint", default=None)
        if name == "render-proxy":
            p.add_argument("--version", type=int, default=1)
            p.add_argument("--bgm-gain-db", type=float, default=-24.0)
            p.add_argument("--font-ratio", type=float, default=0.052)
        if name == "publish":
            p.add_argument("--mode", choices=["dry_run", "draft", "public"], default=None)
            p.add_argument("--video", default=None)

    args = parser.parse_args()
    if args.cmd == "scout-trends":
        brief = build_agent1_brief(BASE_DIR)
        print(json.dumps(brief, ensure_ascii=False, indent=2))
    elif args.cmd == "ideate":
        st = run_agent_1_to_3(args.episode_id, topic_hint=args.topic_hint)
        print(json.dumps({"status": st.status, "title": st.agent3.title if st.agent3 else None}, indent=2))
    elif args.cmd == "scout":
        st = run_agent_6_scout(args.episode_id)
        print(json.dumps({"status": st.status, "assets": len(st.agent6.assets) if st.agent6 else 0}, indent=2))
    elif args.cmd == "render-proxy":
        st, vpath, spath = run_agent_4_proxy_and_gate0(
            args.episode_id,
            version=args.version,
            subtitle_font_size_ratio=args.font_ratio,
            bgm_gain_db=args.bgm_gain_db,
        )
        print(json.dumps({"video": vpath, "contact_sheet": spath, "gate0": st.gate0.model_dump() if st.gate0 else None}, indent=2))
    elif args.cmd == "render-final":
        st, vpath, spath = run_final_hd_render(args.episode_id)
        print(json.dumps({"final_video": vpath, "contact_sheet": spath, "gate0": st.gate0.model_dump() if st.gate0 else None}, indent=2))
    elif args.cmd == "upload":
        st = run_upload(args.episode_id)
        print(json.dumps({"status": st.status, "gdrive_url": st.gdrive_folder_url}, indent=2))
    elif args.cmd == "publish":
        st = run_agent_7_publish(args.episode_id, mode=args.mode, video_override=args.video)
        print(json.dumps(st.agent7.model_dump() if st.agent7 else {}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
