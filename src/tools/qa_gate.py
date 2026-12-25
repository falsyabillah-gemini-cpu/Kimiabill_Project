"""Layer 0-Token Deterministic QA Gate (Pre-Render & Post-Render).

Runs fast deterministic & FFmpeg/ffprobe checks BEFORE spending Vision LLM tokens
or 1080p HD encode time, enforcing:
- Zero forbidden placeholder strings (`Molekul A/B`, `SOLUSI:`, `TODO`, `None`, `undefined`, `placeholder`)
- Zero TikTok/IG `"follow"` CTA leaks in YouTube scripts/copy
- Strict visual mechanism enum checks (`mechanical_stress` & `redox_reaction` only when domain matches)
- Diagram label character bounds (preventing mid-word clipping)
- Exact 1080x1920 (or 480x854 proxy) resolution, 25-58s duration, audio stream consistency, and no silent gap > 0.6s
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from src.state import EpisodeState, Gate0CheckResult, contains_forbidden_placeholder

WIB = ZoneInfo("Asia/Jakarta")
_BASE_DIR = Path(__file__).resolve().parent.parent.parent

MECHANICS_DOMAIN_TERMS: tuple[str, ...] = (
    "tekuk", "lentur", "elastis", "kaku", "rigid", "polimer", "hidrogel", "crosslink",
    "regang", "tegang", "tekanan", "kokoh", "tarik", "mekanik", "bend", "flex", "polymer",
    "elastic", "stress", "strain", "strength", "fiber", "serat", "jaringan", "gel", "plastik",
)

REDOX_DOMAIN_TERMS: tuple[str, ...] = (
    "elektron", "redoks", "oksidasi", "reduksi", "karat", "korosi", "besi", "baterai",
    "elektroda", "anoda", "katoda", "muatan", "electron", "redox", "oxid", "corros",
    "rust", "battery", "electrode", "galvan", "electrochem",
)

FOLLOW_CTA_RE = re.compile(r"\bfollow\b", flags=re.IGNORECASE)
SLOW_OPENER_RE = re.compile(
    r"^\s*(?:"
    r"halo(?:\s+semua|\s+guys|\s+temen-?temen|\s+sahabat)?\b|"
    r"hai(?:\s+semua|\s+guys)?\b|"
    r"selamat\s+(?:pagi|siang|sore|malam|datang)\b|"
    r"tahukah\s+(?:kamu|kalian|anda)\b|"
    r"pernahkah\s+(?:kamu|kalian|anda)\b|"
    r"seperti\s+yang\s+kita\s+(?:tahu|ketahui)\b|"
    r"(?:mari|ayo|yuk)\s+kita\s+bahas\b|"
    r"(?:di|dalam)\s+video\s+(?:kali\s+)?ini\b|"
    r"(?:benda|ilmuwan)\s+ini\s+adalah\b"
    r")",
    flags=re.IGNORECASE,
)


def get_shorts_duration_profile(
    brand: dict[str, Any] | None = None,
    now_wib: datetime | None = None,
) -> dict[str, Any]:
    """Return active Shorts duration/word-count targets (supports time-bounded 7-day experiment)."""
    if brand is None:
        cfg_p = _BASE_DIR / "config" / "brand.yaml"
        brand = yaml.safe_load(cfg_p.read_text(encoding="utf-8")) if cfg_p.exists() else {}
    video_cfg = (brand or {}).get("video", {}) or {}
    base_dur = list(video_cfg.get("target_duration_sec") or [35, 48])
    base_words = list(video_cfg.get("target_words_shorts") or [90, 115])
    base_max = float(video_cfg.get("max_duration_sec_shorts") or 50.0)

    exp = video_cfg.get("shorts_experiment") or {}
    active = False
    start_s = str(exp.get("start_date_wib") or "").strip()
    end_s = str(exp.get("end_date_wib") or "").strip()
    if exp.get("enabled") and start_s and end_s:
        cur = now_wib or datetime.now(WIB)
        today_s = cur.strftime("%Y-%m-%d")
        active = start_s <= today_s <= end_s

    if active:
        t_dur = list(exp.get("target_duration_sec") or [18, 25])
        t_words = list(exp.get("target_words_shorts") or [45, 65])
        return {
            "is_experiment_active": True,
            "start_date_wib": start_s,
            "end_date_wib": end_s,
            "target_duration_sec": [int(t_dur[0]), int(t_dur[1])],
            "target_words_shorts": [int(t_words[0]), int(t_words[1])],
            "min_words_shorts": int(exp.get("min_words_shorts") or 38),
            "max_words_shorts": int(exp.get("max_words_shorts") or 75),
            "min_duration_sec": float(exp.get("min_duration_sec") or 16.0),
            "max_duration_sec": float(exp.get("max_duration_sec") or 28.0),
            "tts_min_safe_duration_sec": float(exp.get("tts_min_safe_duration_sec") or 17.5),
        }

    return {
        "is_experiment_active": False,
        "start_date_wib": None,
        "end_date_wib": None,
        "target_duration_sec": [int(base_dur[0]), int(base_dur[1])],
        "target_words_shorts": [int(base_words[0]), int(base_words[1])],
        "min_words_shorts": int(video_cfg.get("min_words_shorts") or 34),
        "max_words_shorts": int(video_cfg.get("max_words_shorts") or 64),
        "min_duration_sec": float(video_cfg.get("min_duration_sec_shorts") or 14.0),
        "max_duration_sec": base_max,
        "tts_min_safe_duration_sec": float(video_cfg.get("tts_min_safe_duration_sec") or 15.0),
    }


def run_pre_render_gate0_checks(state: EpisodeState, min_words: int | None = None) -> tuple[bool, list[str]]:
    """Deterministic 0-token gate inspecting script, diagrams, badges, and YouTube copy BEFORE rendering."""
    issues: list[str] = []
    if state.agent3 is None:
        return False, ["Agent 3 script missing"]

    prof = get_shorts_duration_profile()
    eff_min_words = int(min_words) if min_words is not None else int(prof["min_words_shorts"])

    ep_blob_parts = [state.agent3.title]
    total_words = 0
    for s in state.agent3.scenes:
        ep_blob_parts.append(s.narration)
        total_words += len((s.narration or "").split())
        if s.overlay_badge:
            ep_blob_parts.append(s.overlay_badge)
    ep_blob_low = " ".join(ep_blob_parts).lower()

    if total_words < eff_min_words:
        t_w = prof["target_words_shorts"]
        t_d = prof["target_duration_sec"]
        issues.append(
            f"Narration too short ({total_words} words < {eff_min_words} words minimum; falls below {prof['min_duration_sec']}s). Target {t_w[0]}-{t_w[1]} words total (~{t_d[0]}-{t_d[1]}s)."
        )

    if state.agent3.scenes:
        s1_nar = (state.agent3.scenes[0].narration or "").strip()
        if SLOW_OPENER_RE.search(s1_nar):
            issues.append(
                "scene_1 uses forbidden slow greeting/cliché opener ('Halo'/'Tahukah kamu'/'Pernahkah'). Open 0-3s directly with a concrete paradox, physical stake, or mystery!"
            )

    if FOLLOW_CTA_RE.search(state.agent3.title or "") or FOLLOW_CTA_RE.search(state.agent3.caption_social or ""):
        issues.append("Forbidden CTA word 'follow' found in YouTube title/caption (use 'Subscribe').")

    for idx, sc in enumerate(state.agent3.scenes):
        nar = (sc.narration or "").strip()
        nar_low = nar.lower()
        if FOLLOW_CTA_RE.search(nar):
            issues.append(f"{sc.scene_id}: forbidden CTA word 'follow' in narration (must use 'Subscribe' or seamless loop).")
        bad_nar_tok = contains_forbidden_placeholder(nar_low)
        bad_badge_tok = contains_forbidden_placeholder(sc.overlay_badge or "")
        if bad_nar_tok or bad_badge_tok:
            issues.append(f"{sc.scene_id}: forbidden placeholder '{bad_nar_tok or bad_badge_tok}' in narration/badge.")
        if sc.overlay_badge and len(sc.overlay_badge.strip()) > 48:
            issues.append(f"{sc.scene_id}: overlay_badge too long ({len(sc.overlay_badge)} chars > 48).")

        m = sc.mechanism
        if m is not None:
            scene_ctx = f"{ep_blob_low} {nar_low} {m.title.lower()} {m.actor_a.lower()} {m.actor_b.lower()} {m.result.lower()}"
            for field_name, val, max_len in (
                ("title", m.title, 32),
                ("actor_a", m.actor_a, 20),
                ("actor_b", m.actor_b, 20),
                ("result", m.result, 24),
            ):
                sval = (val or "").strip()
                if len(sval) > max_len:
                    issues.append(f"{sc.scene_id}.mechanism.{field_name} exceeds {max_len} chars ('{sval}')")
                low_v = sval.lower()
                if contains_forbidden_placeholder(low_v) or low_v in {"a", "b", "produk", "hasil", "todo", "none", "undefined"}:
                    issues.append(f"{sc.scene_id}.mechanism.{field_name} contains forbidden placeholder '{sval}'")

            if m.kind in ("polymer_crosslink", "mechanical_stress"):
                if not any(re.search(rf"\b{re.escape(k)}", scene_ctx) for k in MECHANICS_DOMAIN_TERMS):
                    issues.append(
                        f"{sc.scene_id}: mechanism.kind='{m.kind}' invalid for non-mechanics topic (use process_flow / concept_comparison / highlight_stat)."
                    )
            if m.kind in ("electron_transfer", "redox_reaction"):
                if not any(re.search(rf"\b{re.escape(k)}", scene_ctx) for k in REDOX_DOMAIN_TERMS):
                    issues.append(
                        f"{sc.scene_id}: mechanism.kind='{m.kind}' invalid without real redox/electron transfer (use process_flow / concept_comparison)."
                    )
            if idx > 0 and state.agent3.scenes[idx - 1].mechanism is not None and state.agent3.scenes[idx - 1].mechanism.kind == m.kind:
                issues.append(
                    f"{sc.scene_id}: mechanism.kind='{m.kind}' repeats previous scene (consecutive scenes must vary diagram type)."
                )
        elif 0 < idx < len(state.agent3.scenes) - 1:
            # Middle scenes with no mechanism object still OK if clean footage + badge, never forced placeholder
            pass

    if state.agent7 is not None:
        for cp in state.agent7.platform_copies:
            if cp.platform == "youtube_shorts":
                for fld, txt in (("title", cp.title), ("caption", cp.caption), ("pinned_comment", cp.pinned_comment or "")):
                    if FOLLOW_CTA_RE.search(txt):
                        issues.append(f"Agent 7 youtube_shorts.{fld} uses forbidden 'follow' (must use 'Subscribe').")

    return len(issues) == 0, issues


def run_gate0_checks(
    video_path: str | Path,
    expected_width: int,
    expected_height: int,
    min_duration_sec: float | None = None,
    max_duration_sec: float = 50.0,
    max_silent_gap_sec: float = 0.60,
) -> Gate0CheckResult:
    p = Path(video_path)
    issues: list[str] = []
    if min_duration_sec is None:
        min_duration_sec = float(get_shorts_duration_profile()["min_duration_sec"])

    # 1. Resolution, streams, and duration via ffprobe
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,sample_rate:format=duration",
            "-of",
            "json",
            str(p),
        ],
        text=True,
    )
    meta = json.loads(raw)
    streams = meta.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not v_streams:
        raise RuntimeError(f"No video stream in {p}")
    v0 = v_streams[0]
    width = int(v0.get("width") or 0)
    height = int(v0.get("height") or 0)
    dur = float(meta["format"]["duration"])

    if width != expected_width or height != expected_height:
        issues.append(f"Resolution mismatch: got {width}x{height}, expected {expected_width}x{expected_height}")
    if dur < min_duration_sec or dur > max_duration_sec:
        issues.append(f"Duration {dur:.1f}s outside strict Shorts target [{min_duration_sec}s, {max_duration_sec}s]")
    if not a_streams:
        issues.append("Audio stream missing")

    # 2. Audio loudness & clipping check (volumedetect)
    vol_proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(p),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    mean_match = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", vol_proc.stderr)
    max_match = re.search(r"max_volume:\s*([-\d.]+)\s*dB", vol_proc.stderr)
    mean_db = float(mean_match.group(1)) if mean_match else -99.0
    max_db = float(max_match.group(1)) if max_match else -99.0

    if mean_db < -28.0:
        issues.append(f"Audio too quiet (mean {mean_db:.1f} dB)")
    if max_db > -0.1:
        issues.append(f"Audio clipping risk (max {max_db:.1f} dB)")

    # 3. Silent gap detection (strict <= 0.6s anywhere in audio stream)
    sil_proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(p),
            "-af",
            f"silencedetect=noise=-42dB:d={max_silent_gap_sec:.2f}",
            "-vn",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    sil_gaps = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([\d.]+)", sil_proc.stderr)]
    if sil_gaps:
        max_gap = max(sil_gaps)
        issues.append(f"Dead silence gap detected ({max_gap:.2f}s > {max_silent_gap_sec:.2f}s)")

    # 4. Black frame detection
    blk_proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(p),
            "-vf",
            "blackdetect=d=0.3:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    black_total = sum(
        float(m.group(1))
        for m in re.finditer(r"black_duration:([\d.]+)", blk_proc.stderr)
    )
    black_ratio = round(black_total / dur, 4) if dur > 0 else 1.0
    if black_ratio > 0.05:
        issues.append(f"Excessive black frames detected ({black_ratio*100:.1f}% of video)")

    return Gate0CheckResult(
        passed=len(issues) == 0,
        duration_sec=round(dur, 2),
        width=width,
        height=height,
        mean_volume_db=round(mean_db, 2),
        max_volume_db=round(max_db, 2),
        black_frame_ratio=black_ratio,
        issues=issues,
    )


SERIES_SUFFIX_RE = re.compile(
    r"\|\s*(bedah\s+material|daily\s+science|sejarah\s+sains)\s*#?\d*",
    flags=re.IGNORECASE,
)
TYPO_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bterringan\b", flags=re.IGNORECASE), "Typo 'terringan' -> harusnya 'teringan'."),
    (re.compile(r"\bterbesar+\b|\bterkuat+\b", flags=re.IGNORECASE), "Typo huruf ganda pada awalan superlatif."),
    (re.compile(r"\bhehe+\b|\bwkwk+\b", flags=re.IGNORECASE), "Ada tawa teks ('hehe'/'wkwk') yang dilarang."),
    (re.compile(r"\banggapan?\s+enggak\b|\benggagement\b", flags=re.IGNORECASE), "Typo diksi ('enggagement')."),
)
OVERCLAIM_HEXAGON_RE = re.compile(
    r"(heksagon|segi\s*enam).{0,60}(satu-satunya|cuma\s+satu).{0,40}(tanpa\s+celah|celah)",
    flags=re.IGNORECASE,
)
RAW_TTS_UNIT_RE = re.compile(
    r"\b(styrofoam|knudsen|decaf|w/m[·.]?k)\b|\d+\s*°\s*[cf]\b",
    flags=re.IGNORECASE,
)
CLIFFHANGER_RE = re.compile(
    r"(tunggu\s+part\s*2|lanjut\s+di\s+part\s*2|penasaran\s+jawabannya\??\s*tonton|belum\s+selesai|simak\s+jawabannya\s+di\s+video\s+panjang)",
    flags=re.IGNORECASE,
)
LONG_CTA_RE = re.compile(
    r"(jangan\s+lupa\s+(like|komen|subscribe).{10,}|tulis\s+di\s+komentar\s+lalu\s+klik\s+subscribe)",
    flags=re.IGNORECASE,
)


def evaluate_5_gate_qc(
    *,
    content_type: str = "shorts",  # "shorts" | "longform"
    title: str = "",
    description: str = "",
    narration_text: str = "",
    tts_script: str = "",
    estimated_duration_sec: float | None = None,
    visual_cues: list[str] | None = None,
    episode_code: str = "",
    scheduled_date_wib: str = "",
    recent_schedule_records: list[dict[str, object]] | None = None,
    state: EpisodeState | None = None,
    anti_clutter_use_mascot: bool = False,
    max_duration_sec_shorts: float = 50.0,
    max_words_shorts: int = 125,
) -> dict[str, object]:
    """Run all 5 mandatory Kimiabill QC gates and return PASS/REJECT + actionable auto-revisions."""
    is_short = (content_type or "shorts").strip().lower() != "longform"
    revisions: list[str] = []

    if state is not None and state.agent3 is not None:
        title = title or state.agent3.title
        description = description or state.agent3.caption_social
        scenes = state.agent3.scenes
        narration_text = narration_text or " ".join((s.narration or "").strip() for s in scenes)
        tts_script = tts_script or " ".join((getattr(s, "tts_script", None) or s.narration or "").strip() for s in scenes)
        if visual_cues is None:
            visual_cues = [str(getattr(s, "visual_cue", None) or s.visual_query or "") for s in scenes]
    else:
        scenes = []

    nar_clean = " ".join((narration_text or "").split())
    tts_clean = " ".join((tts_script or nar_clean).split())
    words = nar_clean.split()
    word_cnt = len(words)
    est_dur = estimated_duration_sec if estimated_duration_sec is not None else round(word_cnt / 2.45, 1)

    # GATE 1 — Akurasi Sains
    g1_issues: list[str] = []
    if OVERCLAIM_HEXAGON_RE.search(nar_clean):
        g1_issues.append("GATE 1: Klaim keliru menyebut heksagon 'satu-satunya' bangun beraturan tanpa celah (segitiga & persegi juga bisa).")
    bad_ph = contains_forbidden_placeholder(f"{title} {nar_clean}")
    if bad_ph:
        g1_issues.append(f"GATE 1: Ditemukan placeholder terlarang '{bad_ph}'.")
    if state is not None:
        ok_pre, pre_issues = run_pre_render_gate0_checks(state)
        for iss in pre_issues:
            if "mechanism" in iss or "placeholder" in iss:
                g1_issues.append(f"GATE 1: {iss}")

    # GATE 2 — Sinkronisasi Visual & Layout
    g2_issues: list[str] = []
    if is_short and anti_clutter_use_mascot:
        g2_issues.append("GATE 2: Layout Shorts terlalu padat — matikan maskot ganda (anti-clutter max 1 visual utama).")
    for vc in visual_cues or []:
        if re.search(r"\b(animation|cartoon|slide|lecture|3d\s+render)\b", vc, flags=re.IGNORECASE):
            g2_issues.append(f"GATE 2: Visual cue tidak valid/generik ('{vc}'); wajib footage konkret sinkron 3-4 detik.")
    if scenes and sum(1 for s in scenes if getattr(s, "allow_remotion_visual", False)) > 1:
        g2_issues.append("GATE 2: Terlalu banyak scene simulasi penuh (>1); gunakan real footage 9:16 agar bebas visual clutter.")

    # GATE 3 — Kelancaran TTS
    g3_issues: list[str] = []
    m_raw = RAW_TTS_UNIT_RE.search(tts_clean)
    if m_raw:
        g3_issues.append(
            f"GATE 3: Istilah asing/satuan mentah '{m_raw.group(0)}' belum diadaptasi ke TTS_SCRIPT fonetik."
        )
    if re.search(r"\b(\w+)\s+\1\b", tts_clean, flags=re.IGNORECASE):
        g3_issues.append("GATE 3: Ada kata berulang yang berisiko membuat TTS gagap.")
    if re.search(r"\b(hehe+|wkwk+)\b", f"{nar_clean} {tts_clean}", flags=re.IGNORECASE):
        g3_issues.append("GATE 3: Hapus tawa teks ('hehe'/'wkwk') dari naskah.")

    # GATE 4 — Retensi & Durasi
    g4_issues: list[str] = []
    if is_short:
        if est_dur > max_duration_sec_shorts:
            g4_issues.append(
                f"GATE 4: Durasi Shorts {est_dur:.1f}d melebihi batas keras {max_duration_sec_shorts:.0f}d (ringkas ke <= {max_words_shorts} kata)."
            )
        if word_cnt > max_words_shorts:
            g4_issues.append(f"GATE 4: Naskah Shorts terlalu panjang ({word_cnt} kata > {max_words_shorts} kata maksimal).")
        first_hook_txt = (scenes[0].narration or "").strip() if scenes else nar_clean
        if SLOW_OPENER_RE.search(first_hook_txt):
            g4_issues.append("GATE 4: Pembuka 0-3d lambat/klise ('Halo'/'Tahukah kamu'/'Pernahkah') — wajib buka langsung dengan paradoks atau taruhan fisik.")
        if CLIFFHANGER_RE.search(nar_clean):
            g4_issues.append("GATE 4: Ditemukan penutup cliffhanger/menggantung — Shorts wajib tuntaskan 1 fakta.")
        tail_chunk = " ".join(words[-18:])
        if LONG_CTA_RE.search(tail_chunk):
            g4_issues.append("GATE 4: CTA penutup terlalu panjang — ganti ke payoff tuntas atau soft bridge <= 8 kata (<= 2d).")
    else:
        # Long-form must include spoken engagement question in final 10s (~final 32 words)
        tail_lf = " ".join(words[-35:])
        if "?" not in tail_lf and not re.search(r"\b(menurutmu|komentar|tim\s+mana|vote|pilih|topik\s+apa)\b", tail_lf, flags=re.IGNORECASE):
            g4_issues.append("GATE 4: Long-form wajib mengucapkan pertanyaan pemantik komentar di 10 detik terakhir naskah lisan.")

    # GATE 5 — Packaging, Typo & Jadwal
    g5_issues: list[str] = []
    max_t = 45 if is_short else 60
    t_len = len((title or "").strip())
    if t_len > max_t:
        g5_issues.append(f"GATE 5: Judul '{title}' terlalu panjang ({t_len} > {max_t} karakter).")
    if SERIES_SUFFIX_RE.search(title or ""):
        g5_issues.append("GATE 5: Judul masih memakai suffix seri ('| Bedah Material #X' / '| Daily Science #X'). Hapus dari judul!")
    for pat, msg in TYPO_PATTERNS:
        if pat.search(f"{title} {nar_clean}"):
            g5_issues.append(f"GATE 5: {msg}")
    if FOLLOW_CTA_RE.search(f"{title} {description} {nar_clean}"):
        g5_issues.append("GATE 5: Kata terlarang 'follow' ditemukan (gunakan 'Subscribe').")
    if episode_code and description:
        m_ep = re.search(r"\b((?:BM|DS|SJ)\d{2})\b", description, flags=re.IGNORECASE)
        if m_ep and m_ep.group(1).upper() != episode_code.upper():
            g5_issues.append(
                f"GATE 5: Inkonsistensi kode episode antara video ({episode_code.upper()}) dan deskripsi ({m_ep.group(1).upper()})."
            )
    if is_short and scheduled_date_wib and recent_schedule_records:
        from datetime import datetime as _dt

        try:
            target_d = _dt.fromisoformat(scheduled_date_wib[:10]).date()
            for r in recent_schedule_records:
                if not isinstance(r, dict):
                    continue
                rd_s = str(r.get("scheduled_date_wib") or "")[:10]
                if not rd_s:
                    continue
                rd = _dt.fromisoformat(rd_s).date()
                gap_days = abs((target_d - rd).days)
                r_code = str(r.get("episode_code") or "").upper()
                if episode_code and r_code == episode_code.upper() and gap_days < 2:
                    g5_issues.append(
                        f"GATE 5: Kanibalisasi jadwal — episode {episode_code} sudah terjadwal pada {rd_s} (jeda {gap_days} hari < minimal 2 hari)."
                    )
        except Exception:
            pass

    gates = {
        "gate1_science_accuracy": {"status": "REJECT" if g1_issues else "PASS", "issues": g1_issues},
        "gate2_visual_layout_sync": {"status": "REJECT" if g2_issues else "PASS", "issues": g2_issues},
        "gate3_tts_fluency": {"status": "REJECT" if g3_issues else "PASS", "issues": g3_issues},
        "gate4_retention_duration": {"status": "REJECT" if g4_issues else "PASS", "issues": g4_issues},
        "gate5_packaging_typo_schedule": {"status": "REJECT" if g5_issues else "PASS", "issues": g5_issues},
    }
    all_issues = [*g1_issues, *g2_issues, *g3_issues, *g4_issues, *g5_issues]
    for iss in all_issues:
        revisions.append(iss)
    return {
        "status": "REJECT" if all_issues else "PASS",
        "passed": len(all_issues) == 0,
        "gates": gates,
        "revisions": revisions,
    }

