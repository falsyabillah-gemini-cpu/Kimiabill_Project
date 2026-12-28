import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from src.scheduler import evaluate_opsi1_slot
from src.tools import longform_queue as lq
from src.tools import related_shorts_queue as rq

WIB = ZoneInfo("Asia/Jakarta")


class TestOpsi1AndRelatedQueue(unittest.TestCase):
    def test_evaluate_opsi1_slot_weekly_routing_2_shorts_per_ep(self) -> None:
        # 2026-12-07 is Monday (weekday=0)
        mon_noon = datetime(2026, 12, 7, 10, 0, tzinfo=WIB)
        mon_eve = datetime(2026, 12, 7, 17, 0, tzinfo=WIB)
        tue_noon = datetime(2026, 12, 8, 10, 0, tzinfo=WIB)
        tue_eve = datetime(2026, 12, 8, 17, 0, tzinfo=WIB)
        wed_noon = datetime(2026, 12, 9, 10, 0, tzinfo=WIB)
        wed_eve = datetime(2026, 12, 9, 17, 0, tzinfo=WIB)
        thu_noon = datetime(2026, 12, 10, 10, 0, tzinfo=WIB)
        fri_noon = datetime(2026, 12, 11, 10, 0, tzinfo=WIB)
        fri_eve = datetime(2026, 12, 11, 17, 0, tzinfo=WIB)
        sat_noon = datetime(2026, 12, 12, 10, 0, tzinfo=WIB)
        sun_noon = datetime(2026, 12, 13, 10, 0, tzinfo=WIB)
        sun_eve = datetime(2026, 12, 13, 17, 0, tzinfo=WIB)

        # Scheduled runs obey 2-Shorts-per-LongForm + Mon/Wed/Fri Long-Form schedule
        self.assertEqual(evaluate_opsi1_slot(mon_noon, "12:00", True), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(mon_eve, "19:00", True), "longform_queue_or_skip")
        self.assertEqual(evaluate_opsi1_slot(wed_eve, "19:00", True), "longform_queue_or_skip")
        self.assertEqual(evaluate_opsi1_slot(fri_eve, "19:00", True), "longform_queue_or_skip")

        for dt in (tue_noon, wed_noon, thu_noon, fri_noon, sat_noon, sun_noon):
            self.assertEqual(evaluate_opsi1_slot(dt, "12:00", True), "related_queue_or_dapur")

        self.assertEqual(evaluate_opsi1_slot(tue_eve, "19:00", True), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(sun_eve, "19:00", True), "auto_produce")

        # Manual override (respect=False) always produces
        self.assertEqual(evaluate_opsi1_slot(mon_eve, "19:00", False), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(tue_noon, "12:00", False), "auto_produce")

    def test_parse_related_short_filename_and_match_longform(self) -> None:
        p1 = rq.parse_related_short_filename("01__Daily_Science__Jangan_Siram_Air_ke_Minyak_Panas.mp4")
        self.assertEqual(p1["series"], "Daily Science")
        self.assertIn("Minyak Panas", p1["topic_hint"])

        p2 = rq.parse_related_short_filename("SJ01_Part1_Orang_Paling_Berbahaya.mp4")
        self.assertEqual(p2["series"], "Sejarah Sains")
        self.assertEqual(p2["episode_code"], "SJ01")

        match = rq.match_probable_longform("Orang Berbahaya", "Sejarah Sains", episode_code="SJ01")
        self.assertIsNotNone(match)
        self.assertNotIn("Sejarah Sains #1", match["title"])
        self.assertEqual(match["youtube_url"], "https://www.youtube.com/watch?v=ivjyxFA9a5M")

    def test_longform_parsing_and_next_open_slot_assignment(self) -> None:
        m_ds = lq.parse_longform_filename("DS07_Kenapa_Kulkas_Bau.mp4")
        self.assertEqual(m_ds["series"], "Daily Science")
        self.assertEqual(m_ds["episode_code"], "DS07")
        self.assertEqual(m_ds["target_weekday"], 0)

        m_bm = lq.parse_longform_filename("BM03_Grafena_Super_Kuat.mp4")
        self.assertEqual(m_bm["series"], "Bedah Material")
        self.assertEqual(m_bm["target_weekday"], 2)

        m_sj = lq.parse_longform_filename("SJ06_Misteri_Marie_Curie.mp4")
        self.assertEqual(m_sj["series"], "Sejarah Sains")
        self.assertEqual(m_sj["target_weekday"], 4)

        now = datetime(2026, 12, 6, 20, 0, tzinfo=WIB)  # Sunday evening
        taken = {"2026-12-07"}  # First Monday Dec 7 already taken
        slot_ds = lq.compute_next_open_longform_slot(0, taken, now_wib=now)
        self.assertEqual(slot_ds.strftime("%Y-%m-%d %H:%M"), "2026-12-14 19:00")
        slot_bm = lq.compute_next_open_longform_slot(2, taken, now_wib=now)
        self.assertEqual(slot_bm.strftime("%Y-%m-%d %H:%M"), "2026-12-09 19:00")
        slot_sj = lq.compute_next_open_longform_slot(4, taken, now_wib=now)
        self.assertEqual(slot_sj.strftime("%Y-%m-%d %H:%M"), "2026-12-11 19:00")

    def test_list_pending_related_shorts_skips_uploaded_and_sorts(self) -> None:
        mock_clips = [
            {"file_id": "f2", "filename": "02_bedah_material_aerogel.mp4", "modified_time": "2026-12-06T10:00:00Z"},
            {"file_id": "f1", "filename": "01_daily_science_minyak.mp4", "modified_time": "2026-12-06T09:00:00Z"},
            {"file_id": "f0", "filename": "00_done_clip.mp4", "modified_time": "2026-12-05T09:00:00Z"},
        ]
        with tempfile.TemporaryDirectory() as td:
            reg = Path(td) / "related_shorts_uploaded.json"
            reg.write_text(json.dumps([{"file_id": "f0"}]), encoding="utf-8")
            fake_resp = mock.MagicMock(status_code=200)
            fake_resp.json.return_value = {"ok": True, "clips": mock_clips}
            with (
                mock.patch.object(rq, "UPLOADED_REGISTRY_PATH", reg),
                mock.patch.dict("os.environ", {"GDRIVE_WEBHOOK_URL": "https://script.google.com/macros/s/test/exec"}, clear=False),
                mock.patch("src.tools.related_shorts_queue.requests.post", return_value=fake_resp),
            ):
                pending = rq.list_pending_related_shorts()
        self.assertEqual([c["file_id"] for c in pending], ["f1", "f2"])

    def test_match_longform_seeded_registry_and_rank_pending_related_shorts(self) -> None:
        m_bm01 = rq.match_probable_longform("Pori Nano Aerogel", "Bedah Material", episode_code="BM01")
        self.assertIsNotNone(m_bm01)
        self.assertEqual(m_bm01["youtube_url"], "https://www.youtube.com/watch?v=WyVXFe7p85Q")
        self.assertTrue(m_bm01["is_public"])

        m_bm02 = rq.match_probable_longform("Kaca Pangeran Rupert", "Bedah Material", episode_code="BM02")
        self.assertIsNotNone(m_bm02)
        self.assertEqual(m_bm02["youtube_url"], "https://www.youtube.com/watch?v=dmyQFPxDGAQ")
        self.assertIsInstance(m_bm02["is_public"], bool)

        m_bm03 = rq.match_probable_longform("Nitinol", "Bedah Material", episode_code="BM03")
        self.assertIsNotNone(m_bm03)
        self.assertEqual(m_bm03["youtube_url"], "https://www.youtube.com/watch?v=VQn7OiNbgjs")
        self.assertTrue(str(m_bm03["scheduled_publish_iso"]).startswith("2026-12-09T19:00"))

        m_bm05 = rq.match_probable_longform("Vantablack", "Bedah Material", episode_code="BM05")
        self.assertIsNotNone(m_bm05)
        self.assertEqual(m_bm05["youtube_url"], "https://www.youtube.com/watch?v=TdOBcNYyrAU")

        m_bm99 = rq.match_probable_longform("Material Fiktif Baru", "Bedah Material", episode_code="BM99")
        self.assertIsNone(m_bm99)

        with tempfile.TemporaryDirectory() as td:
            lf_fix = Path(td) / "longform_uploaded.json"
            lf_fix.write_text(
                json.dumps(
                    [
                        {"episode_code": "BM01", "series": "Bedah Material", "title": "Aerogel", "youtube_video_id": "WyVXFe7p85Q", "youtube_url": "https://www.youtube.com/watch?v=WyVXFe7p85Q", "is_public": True},
                        {"episode_code": "SJ01", "series": "Sejarah Sains", "title": "Timbal", "youtube_video_id": "ivjyxFA9a5M", "youtube_url": "https://www.youtube.com/watch?v=ivjyxFA9a5M", "is_public": True},
                        {"episode_code": "BM02", "series": "Bedah Material", "title": "Kaca Rupert", "youtube_video_id": "dmyQFPxDGAQ", "youtube_url": "https://www.youtube.com/watch?v=dmyQFPxDGAQ", "is_public": False},
                    ]
                ),
                encoding="utf-8",
            )
            items = [
                {"file_id": "bm99", "filename": "BM99__Part1__Zat_Xyz_Fiktif.mp4"},
                {"file_id": "bm02", "filename": "BM02__Part1__Kaca_Rupert.mp4"},
                {"file_id": "sj01", "filename": "SJ01__Part1__Timbal.mp4"},
                {"file_id": "bm01", "filename": "BM01__Part1__Aerogel.mp4"},
            ]
            with mock.patch("src.tools.longform_queue.LONGFORM_UPLOADED_PATH", lf_fix):
                # preferred_series=Sejarah Sains puts SJ01 (public) before BM01 (public), then BM02 (private), then BM99 (no LF)
                ranked = rq.rank_pending_related_shorts(items, preferred_series="Sejarah Sains")
                self.assertEqual([c["file_id"] for c in ranked], ["sj01", "bm01", "bm02", "bm99"])

                # preferred_series=Daily Science (none in queue) keeps public tier before private before un-uploaded
                ranked_ds = rq.rank_pending_related_shorts(items, preferred_series="Daily Science")
                self.assertEqual([c["file_id"] for c in ranked_ds], ["bm01", "sj01", "bm02", "bm99"])

    def test_short_slot_scheduling_and_seo_builder(self) -> None:
        from src.tools.youtube_seo import build_high_conversion_description, build_seo_tags

        now = datetime(2026, 12, 7, 23, 30, tzinfo=WIB)  # Monday night
        taken = {"2026-12-08"}  # Tuesday Dec 8 taken
        slot = rq.compute_next_open_short_slot(taken, now_wib=now)
        self.assertEqual(slot.strftime("%Y-%m-%d %H:%M"), "2026-12-09 12:00")

        # min_publish_dt of BM04 (Wed Dec 16 19:00) forces Short to Thu Dec 17 12:00+
        bm04_pub = datetime(2026, 12, 16, 19, 0, tzinfo=WIB)
        slot_bm04 = rq.compute_next_open_short_slot(set(), min_publish_dt=bm04_pub, now_wib=now)
        self.assertEqual(slot_bm04.strftime("%Y-%m-%d %H:%M"), "2026-12-17 12:00")

        # Monday Dec 14 must always be skipped for Related Shorts (reserved for KIMIA DAPUR)
        taken_week = {"2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"}
        slot_tue = rq.compute_next_open_short_slot(taken_week, now_wib=now)
        self.assertEqual(slot_tue.strftime("%Y-%m-%d %H:%M"), "2026-12-15 12:00")

        tags = build_seo_tags(
            topic_hint="Perubahan Kristal Martensit ke Austenit Nitinol",
            series="Bedah Material",
            episode_code="BM03",
            is_short=True,
        )
        self.assertGreaterEqual(len(tags), 8)
        self.assertLessEqual(len(tags), 15)
        self.assertIn("nitinol", [t.lower() for t in tags])
        self.assertLessEqual(len(",".join(tags)), 460)

        desc = build_high_conversion_description(
            core_description="Logam ini bisa ingat bentuk aslinya!",
            topic_hint="Nitinol",
            series="Bedah Material",
            episode_code="BM03",
            is_short=True,
            longform_match={"title": "Rahasia Logam Nitinol", "youtube_url": "https://www.youtube.com/watch?v=VQn7OiNbgjs"},
        )
        self.assertIn("https://www.youtube.com/watch?v=VQn7OiNbgjs", desc)
        self.assertIn("Video Terkait", desc)

    def test_phase2_5_gate_qc_anti_cannibalization_and_phonetics(self) -> None:
        from src.tools.qa_gate import evaluate_5_gate_qc
        from src.tools.tts_engine import load_pronunciation_dict, to_tts_phonetic

        load_pronunciation_dict.cache_clear()
        phon = to_tts_phonetic("Material terringan ini mengalahkan styrofoam lewat efek Knudsen 0,015 W/m·K dan 1.000°C!")
        self.assertIn("teringan", phon.lower())
        self.assertIn("stirofom", phon.lower())
        self.assertIn("knud-sen", phon.lower())
        self.assertIn("watt per meter kelvin", phon.lower())
        self.assertIn("derajat celsius", phon.lower())

        # Anti-cannibalization: same episode scheduled Dec 8 -> next open slot skips Dec 9, lands >= Dec 10
        now = datetime(2026, 12, 7, 23, 30, tzinfo=WIB)
        slot_gap = rq.compute_next_open_short_slot(
            {"2026-12-08"},
            now_wib=now,
            same_episode_dates={"2026-12-08"},
            min_same_topic_gap_days=2,
        )
        self.assertEqual(slot_gap.strftime("%Y-%m-%d"), "2026-12-10")

        # Valid 5-Gate PASS on Shorts 1 from audit_recovery_plan.md
        s1_tts = (
            "Jangan pernah menyiram air ke wajan minyak yang terbakar, karena apinya langsung meledak raksasa! "
            "Penyebabnya bukan reaksi kimia aneh, melainkan massa jenis air lebih berat dari minyak goreng. "
            "Saat air masuk, tetesannya langsung tenggelam ke dasar wajan yang suhunya seratus delapan puluh derajat Celsius. "
            "Padahal titik didih air cuma seratus derajat Celsius. Akibatnya terjadi flesh bo-iling, air menguap mendadak "
            "dan mengembang seribu tujuh ratus kali lipat! Bayangkan satu kelereng tiba-tiba mengembang memenuhi satu kamar tidur. "
            "Ledakan uap itu melempar ribuan butiran minyak menjadi kabut halus yang menyambar oksigen dan menciptakan bola api raksasa! "
            "Jadi selalu matikan api dengan tutup logam rapat. Cara aman padamkan wajan ada di Video Terkait."
        )
        qc_ok = evaluate_5_gate_qc(
            content_type="shorts",
            title="Siram Air ke Minyak? Meledak 1.700x!",
            description="Seri Daily Science (DS01). Tonton versi lengkap: https://www.youtube.com/watch?v=v6z-nXiOVpM",
            narration_text=s1_tts,
            tts_script=s1_tts,
            estimated_duration_sec=41.0,
            visual_cues=["pan fire oil explosion", "water density oil layer", "steam boiling droplets"],
            episode_code="DS01",
            scheduled_date_wib="2026-12-10",
            recent_schedule_records=[{"episode_code": "DS01", "scheduled_date_wib": "2026-12-07"}],
        )
        self.assertEqual(qc_ok["status"], "PASS", msg=qc_ok)

        # Reject bad draft hitting all 5 gates
        qc_bad = evaluate_5_gate_qc(
            content_type="shorts",
            title="Material Terringan Banget | Bedah Material #99",
            description="Kode BM02 beda dengan judul",
            narration_text="Heksagon adalah satu-satunya bangun beraturan tanpa celah hehe! Tunggu part 2 jawabannya!",
            tts_script="Styrofoam styrofoam punya konduktivitas W/m·K.",
            estimated_duration_sec=56.0,
            visual_cues=["3d animation slide"],
            episode_code="BM01",
            scheduled_date_wib="2026-12-09",
            recent_schedule_records=[{"episode_code": "BM01", "scheduled_date_wib": "2026-12-08"}],
            anti_clutter_use_mascot=True,
        )
        self.assertEqual(qc_bad["status"], "REJECT")
        for gk in qc_bad["gates"]:
            self.assertEqual(qc_bad["gates"][gk]["status"], "REJECT", msg=f"Expected {gk} to REJECT: {qc_bad}")

        # Long-Form requires spoken engagement question in last 10s
        qc_lf_bad = evaluate_5_gate_qc(
            content_type="longform",
            title="99% Udara Kebal Api 1.000°C, Kok Tak Jadi Jaket?",
            narration_text="Aerogel sangat ringan karena tersusun atas pori nano silika yang menjebak udara.",
        )
        self.assertEqual(qc_lf_bad["status"], "REJECT")
        self.assertEqual(qc_lf_bad["gates"]["gate4_retention_duration"]["status"], "REJECT")

    def test_rebalance_scheduled_related_shorts_fixes_consecutive_episodes(self) -> None:
        # Force an un-spaced stacked fixture on Dec 10-30 so test stays deterministic even after live DB grows
        live_rows = json.loads((rq.BASE_DIR / "data" / "related_shorts_uploaded.json").read_text(encoding="utf-8"))[:20]
        lf_rows = json.loads((rq.BASE_DIR / "data" / "longform_uploaded.json").read_text(encoding="utf-8"))
        # Snapshot legacy SJ03-SJ05 & future >= Dec 10 episodes as unpublished on simulated Dec 9 date
        for r in lf_rows:
            if str(r.get("episode_code") or "").upper() in {"SJ03", "SJ04", "SJ05"}:
                r.pop("scheduled_publish_iso", None)
                r["scheduled_date_wib"] = "2026-12-01"
                r["is_public"] = False
            elif str(r.get("scheduled_date_wib") or "") >= "2026-12-10":
                r["is_public"] = False
        stacked_dates = [
            "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13",
            "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18",
            "2026-12-19", "2026-12-20", "2026-12-22", "2026-12-23",
            "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27",
            "2026-12-29", "2026-12-30",
        ]
        future_stacked = sorted(live_rows[2:], key=lambda r: (str(r.get("episode_code") or ""), str(r.get("filename") or "")))
        for r, d_str in zip(future_stacked, stacked_dates):
            r["scheduled_date_wib"] = d_str
            r["scheduled_publish_iso"] = f"{d_str}T12:00:00+07:00"
        fixture_rows = live_rows[:2] + future_stacked

        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "related_shorts_uploaded.json"
            lf_path = Path(td) / "longform_uploaded.json"
            reg_path.write_text(json.dumps(fixture_rows, ensure_ascii=False, indent=2), encoding="utf-8")
            lf_path.write_text(json.dumps(lf_rows, ensure_ascii=False, indent=2), encoding="utf-8")
            updated_calls: list[tuple[str, str, str | None]] = []

            def _fake_update(vid: str, *, privacy_status: str, publish_at_iso: str | None = None, first_comment: str | None = None):
                updated_calls.append((vid, privacy_status, publish_at_iso))
                return {"ok": True, "video_id": vid}

            now = datetime(2026, 12, 9, 23, 50, tzinfo=WIB)
            with (
                mock.patch.object(rq, "UPLOADED_REGISTRY_PATH", reg_path),
                mock.patch("src.tools.longform_queue.LONGFORM_UPLOADED_PATH", lf_path),
                mock.patch("src.tools.gdrive_sync.update_youtube_publish_status", side_effect=_fake_update),
                mock.patch("src.tools.telegram_notify.telegram_enabled", return_value=False),
            ):
                out = rq.rebalance_scheduled_related_shorts(dry_run=False, now_wib=now)
                out_idem = rq.rebalance_scheduled_related_shorts(dry_run=False, now_wib=now)

            self.assertTrue(out["ok"], msg=out)
            self.assertEqual(out["total_future"], 18)
            self.assertGreaterEqual(out["moved_count"], 14)
            self.assertEqual(out_idem["moved_count"], 0)
            self.assertTrue(all(priv == "private" and iso and "+07:00" in iso for _, priv, iso in updated_calls))

            saved = json.loads(reg_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved), len(live_rows))
            # Dec 8-9 locked intact
            self.assertEqual(saved[0]["youtube_video_id"], "770idMu_yjQ")
            self.assertEqual(saved[1]["youtube_video_id"], "sfP8kGn3TIw")

            # Every episode's Part 1 & Part 2 must have >= 4 days gap, every Short >= Long-Form publish date,
            # and adjacent same-series days must be at theoretical minimum (<= 1 when 10 SJ vs 8 BM across 18 slots)
            ep_dates: dict[str, list[datetime]] = {}
            lf_by_code = {str(r.get("episode_code") or "").upper(): r for r in lf_rows if isinstance(r, dict)}
            future = saved[2:]
            adj_same_series = 0
            for idx, r in enumerate(future):
                dt = datetime.fromisoformat(r["scheduled_publish_iso"])
                self.assertNotEqual(dt.weekday(), 0)
                self.assertEqual(dt.hour, 12)
                code = r["episode_code"]
                ep_dates.setdefault(code, []).append(dt)
                lf = lf_by_code.get(code)
                if lf and lf.get("scheduled_publish_iso"):
                    lf_dt = datetime.fromisoformat(lf["scheduled_publish_iso"])
                    self.assertGreater(dt, lf_dt, msg=f"{r['filename']} scheduled before Long-Form {code}")
                if idx > 0:
                    prev_dt = datetime.fromisoformat(future[idx - 1]["scheduled_publish_iso"])
                    if (dt.date() - prev_dt.date()).days == 1 and r["series"] == future[idx - 1]["series"]:
                        adj_same_series += 1
            self.assertLessEqual(adj_same_series, 1)

            for code, dts in ep_dates.items():
                if len(dts) == 2:
                    gap = abs((dts[1].date() - dts[0].date()).days)
                    self.assertGreaterEqual(gap, 4, msg=f"{code} gap too small: {gap} days ({dts})")

    def test_visual_upgrade_safe_zone_ken_burns_and_no_corner_badges(self) -> None:
        from src.state import SubtitleChunk
        from src.tools.asset_scout import _build_dynamic_photo_ken_burns_vf
        from src.tools.video_renderer import _write_ass_subtitles

        with tempfile.TemporaryDirectory() as td:
            ass_path = Path(td) / "test.ass"
            _write_ass_subtitles([SubtitleChunk(start=0.0, end=2.0, text="Contoh subtitle aman")], ass_path, 1080, 1920)
            ass_txt = ass_path.read_text(encoding="utf-8")
            # Default style line carries MarginL >= 70, MarginR >= 150, MarginV >= 460 (24%)
            self.assertIn(",2,70,151,461,1", ass_txt)

        # All 4 Ken Burns photo motion presets should be distinct and active (1440:2560 upscale)
        vfs = {_build_dynamic_photo_ken_burns_vf(seed, 120) for seed in ("a", "b", "c", "d")}
        self.assertEqual(len(vfs), 4)
        self.assertTrue(all("1440:2560" in vf and "zoompan=" in vf for vf in vfs))

        # Remotion HUD & Captions strict safe zone & zero corner badge check
        brand_hud = (rq.BASE_DIR / "remotion" / "src" / "components" / "BrandHud.tsx").read_text(encoding="utf-8")
        captions_tsx = (rq.BASE_DIR / "remotion" / "src" / "components" / "KaraokeCaptions.tsx").read_text(encoding="utf-8")
        self.assertIn("return null;", brand_hud)
        self.assertIn("bottom: 460", captions_tsx)
        self.assertIn("right: 148", captions_tsx)

        # Data-driven pipeline upgrades: dynamic duration profile + non-robotic pinned comment rules
        pipe_txt = (rq.BASE_DIR / "src" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("get_shorts_duration_profile", pipe_txt)
        self.assertNotIn("followed briefly by: 'Subscribe & tag/bagikan", pipe_txt)

    def test_facebook_page_reels_and_video_publishing_and_redaction(self) -> None:
        from src.tools import social_publisher as sp

        # Missing credentials -> safely disabled & skipped
        with mock.patch.dict("os.environ", {"FACEBOOK_PAGE_ID": "", "FACEBOOK_PAGE_ACCESS_TOKEN": ""}, clear=False):
            self.assertFalse(sp.facebook_enabled())
            res_skip = sp.publish_to_facebook_page(None, title="Test")
            self.assertFalse(res_skip["ok"])
            self.assertEqual(res_skip.get("status"), "skipped_missing_creds")

        # Reels 3-phase binary upload + SCHEDULED state + YouTube URL stripping + first_comment
        with tempfile.TemporaryDirectory() as td:
            mp4_path = Path(td) / "short.mp4"
            mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 128)
            post_calls: list[tuple[str, dict]] = []

            def _fake_post(url, **kwargs):
                post_calls.append((url, kwargs))
                r = mock.MagicMock(status_code=200, text='{"ok": true}')
                if url.endswith("/video_reels") and (kwargs.get("data") or {}).get("upload_phase") == "start":
                    r.json.return_value = {"video_id": "fb_reel_123", "upload_url": "https://rupload.facebook.com/video-upload/v21.0/fb_reel_123"}
                elif "rupload.facebook.com" in url:
                    r.json.return_value = {"success": True}
                elif url.endswith("/video_reels") and (kwargs.get("data") or {}).get("upload_phase") == "finish":
                    r.json.return_value = {"success": True}
                elif url.endswith("/fb_reel_123/comments"):
                    r.json.return_value = {"id": "fb_reel_123_cmt_1"}
                else:
                    r.json.return_value = {"id": "fb_vid_999"}
                return r

            future_iso = datetime.fromtimestamp(datetime.now(WIB).timestamp() + 7200, tz=WIB).isoformat(timespec="seconds")
            sp._FB_PAGE_TOKEN_CACHE.clear()

            def _fake_get(url, **kwargs):
                r = mock.MagicMock(status_code=200)
                if url.endswith("/9988776655"):
                    r.json.return_value = {"access_token": "EXCHANGED_PAGE_TOK"}
                else:
                    r.json.return_value = {"data": []}
                return r

            with (
                mock.patch.dict(
                    "os.environ",
                    {"FACEBOOK_PAGE_ID": "9988776655", "FACEBOOK_PAGE_ACCESS_TOKEN": "SUPER_SECRET_FB_TOK"},
                    clear=False,
                ),
                mock.patch("src.tools.social_publisher.requests.get", side_effect=_fake_get),
                mock.patch("src.tools.social_publisher.requests.post", side_effect=_fake_post),
            ):
                self.assertTrue(sp.facebook_enabled())
                out_reel = sp.publish_to_facebook_page(
                    mp4_path,
                    title="Kenapa Es Mengapung?",
                    description="Ikatan hidrogen bikin es unik! Tonton lengkap: https://www.youtube.com/watch?v=abc12345678\nShort: https://youtu.be/xyz987",
                    hashtags=["kimia", "sains"],
                    is_reel=True,
                    publish_at_iso=future_iso,
                    first_comment="Menurutmu gimana? https://www.youtube.com/watch?v=abc12345678",
                )
                self.assertTrue(out_reel["ok"], msg=out_reel)
                self.assertEqual(out_reel["facebook_video_id"], "fb_reel_123")
                self.assertEqual(out_reel["facebook_url"], "https://www.facebook.com/reel/fb_reel_123")
                self.assertEqual(out_reel["video_state"], "SCHEDULED")
                self.assertFalse(out_reel["comment_posted"])  # Scheduled reels defer comment until live

                rupload_calls = [c for c in post_calls if "rupload.facebook.com" in c[0]]
                self.assertEqual(len(rupload_calls), 1)
                self.assertEqual(rupload_calls[0][1]["headers"]["Authorization"], "OAuth EXCHANGED_PAGE_TOK")

                finish_calls = [c for c in post_calls if c[0].endswith("/video_reels") and (c[1].get("data") or {}).get("upload_phase") == "finish"]
                self.assertEqual(len(finish_calls), 1)
                fin_data = finish_calls[0][1]["data"]
                self.assertEqual(fin_data["video_state"], "SCHEDULED")
                self.assertNotIn("youtube.com", fin_data["description"])
                self.assertNotIn("youtu.be", fin_data["description"])

                # Immediate PUBLISHED Reel posts first_comment right away
                post_calls.clear()
                out_reel_now = sp.publish_to_facebook_page(
                    mp4_path,
                    title="Reels Langsung Tayang",
                    description="Deskripsi bersih.",
                    is_reel=True,
                    publish_at_iso=None,
                    first_comment="Menurutmu gimana?",
                )
                self.assertTrue(out_reel_now["ok"], msg=out_reel_now)
                self.assertEqual(out_reel_now["video_state"], "PUBLISHED")
                self.assertTrue(out_reel_now["comment_posted"])
                self.assertTrue(any(c[0].endswith("/fb_reel_123/comments") for c in post_calls))

                # Regular Page Video (is_reel=False)
                post_calls.clear()
                out_vid = sp.publish_to_facebook_page(
                    mp4_path,
                    title="Materi Aerogel Lengkap",
                    description="Bedah tuntas aerogel.",
                    is_reel=False,
                    publish_at_iso=future_iso,
                )
                self.assertTrue(out_vid["ok"], msg=out_vid)
                self.assertEqual(out_vid["facebook_video_id"], "fb_vid_999")
                self.assertTrue(any("graph-video.facebook.com/v21.0/9988776655/videos" in c[0] for c in post_calls))

                # Token redaction on error
                def _fail_post(url, **kwargs):
                    r = mock.MagicMock(status_code=400, text="Bad token SUPER_SECRET_FB_TOK here")
                    r.json.return_value = {"error": {"message": "Invalid SUPER_SECRET_FB_TOK"}}
                    return r

                with mock.patch("src.tools.social_publisher.requests.post", side_effect=_fail_post):
                    out_err = sp.publish_to_facebook_page(mp4_path, title="Test Error")
                    self.assertFalse(out_err["ok"])
                    self.assertNotIn("SUPER_SECRET_FB_TOK", str(out_err.get("error") or ""))

    def test_review_manager_approve_publishes_facebook_reel(self) -> None:
        from src.state import PendingReviewRecord
        from src.tools import review_manager as rm

        with tempfile.TemporaryDirectory() as td:
            pr_path = Path(td) / "pending_review.json"
            rec = PendingReviewRecord(
                episode_id="ep_fb_test_01",
                topic_title="Tes Kimia FB",
                topic_slug="tes-kimia-fb",
                status="awaiting_review",
                youtube_video_id="yt_vid_111",
                youtube_url="https://youtube.com/shorts/yt_vid_111",
                drive_video_file_id="drive_fid_222",
                drive_url="https://drive.google.com/file/d/drive_fid_222/view",
                pinned_comment="Pernah ngalamin hal serupa?",
            )
            pr_path.write_text(json.dumps({"current": rec.model_dump(), "history": []}), encoding="utf-8")

            sent_msgs: list[str] = []
            fb_calls: list[dict] = []

            def _fake_fb(video_path, **kwargs):
                fb_calls.append({"video_path": video_path, **kwargs})
                return {
                    "ok": True,
                    "status": "published",
                    "facebook_video_id": "fb_reel_approve_1",
                    "facebook_url": "https://www.facebook.com/reel/fb_reel_approve_1",
                    "video_state": "PUBLISHED",
                    "comment_posted": True,
                }

            with (
                mock.patch.object(rm, "PENDING_REVIEW_PATH", pr_path),
                mock.patch.object(rm, "BASE_DIR", Path(td)),
                mock.patch.object(rm, "update_youtube_publish_status", return_value={"ok": True, "privacy_status": "public"}),
                mock.patch.object(rm, "post_youtube_comment", return_value={"ok": True}),
                mock.patch.object(rm, "send_telegram_message", side_effect=lambda msg, **kw: sent_msgs.append(msg)),
                mock.patch("src.tools.social_publisher.facebook_enabled", return_value=True),
                mock.patch("src.tools.social_publisher.publish_to_facebook_page", side_effect=_fake_fb),
                mock.patch("src.scheduler.is_slot_already_occupied", return_value=(False, "")),
            ):
                res = rm.handle_telegram_approve("ep_fb_test_01", by_ai=True)

            self.assertTrue(res["ok"])
            self.assertEqual(len(fb_calls), 1)
            self.assertTrue(fb_calls[0]["is_reel"])
            self.assertEqual(fb_calls[0]["drive_file_id"], "drive_fid_222")
            self.assertIn("https://youtube.com/shorts/yt_vid_111", fb_calls[0]["first_comment"])
            self.assertTrue(res["facebook"]["ok"])
            self.assertTrue(any("Facebook Reels: https://www.facebook.com/reel/fb_reel_approve_1" in m for m in sent_msgs))

            saved_pr = json.loads(pr_path.read_text(encoding="utf-8"))
            all_recs = [saved_pr.get("current")] + list(saved_pr.get("history") or [])
            matched = [r for r in all_recs if isinstance(r, dict) and r.get("episode_id") == "ep_fb_test_01"]
            self.assertEqual(matched[0]["facebook_video_id"], "fb_reel_approve_1")

    def test_sync_facebook_scheduled_backlog_prefers_upcoming_and_full_youtube_link(self) -> None:
        from datetime import timedelta
        from src.tools import social_publisher as sp

        now_wib = datetime.now(WIB)
        past_iso = (now_wib - timedelta(days=2)).isoformat(timespec="seconds")
        fut1_iso = (now_wib + timedelta(hours=12)).isoformat(timespec="seconds")
        fut2_iso = (now_wib + timedelta(days=2)).isoformat(timespec="seconds")

        rel_rows = [
            {
                "file_id": "fid_past",
                "filename": "BM01_Past.mp4",
                "title": "Past Short",
                "series": "Bedah Material",
                "episode_code": "BM01",
                "youtube_url": "https://youtube.com/shorts/past1",
                "matched_longform": {"title": "BM01 Full", "youtube_url": "https://www.youtube.com/watch?v=WyVXFe7p85Q"},
                "pinned_comment": "Komentar lama",
                "scheduled_date_wib": past_iso[:10],
                "scheduled_publish_iso": past_iso,
            },
            {
                "file_id": "fid_fut2",
                "filename": "SJ03_Future2.mp4",
                "title": "Future 2 Short",
                "series": "Sejarah Sains",
                "episode_code": "SJ03",
                "youtube_url": "https://youtube.com/shorts/fut2",
                "matched_longform": {"title": "SJ03 Full", "youtube_url": "https://www.youtube.com/watch?v=pWhdSVGDUYY"},
                "pinned_comment": "Komentar fut2",
                "scheduled_date_wib": fut2_iso[:10],
                "scheduled_publish_iso": fut2_iso,
            },
            {
                "file_id": "fid_fut1",
                "filename": "BM06_Future1.mp4",
                "title": "Future 1 Short",
                "series": "Bedah Material",
                "episode_code": "BM06",
                "youtube_url": "https://youtube.com/shorts/fut1",
                "matched_longform": None,  # Will be resolved dynamically via match_probable_longform -> ZLM6SufjocI
                "pinned_comment": "Komentar fut1",
                "scheduled_date_wib": fut1_iso[:10],
                "scheduled_publish_iso": fut1_iso,
            },
        ]
        lf_rows = [
            {
                "file_id": "fid_lf_fut",
                "filename": "BM06_Full.mp4",
                "title": "BM06 Longform",
                "series": "Bedah Material",
                "episode_code": "BM06",
                "youtube_url": "https://www.youtube.com/watch?v=ZLM6SufjocI",
                "scheduled_date_wib": fut2_iso[:10],
                "scheduled_publish_iso": fut2_iso,
            }
        ]

        with tempfile.TemporaryDirectory() as td:
            rel_path = Path(td) / "related_shorts_uploaded.json"
            lf_path = Path(td) / "longform_uploaded.json"
            rel_path.write_text(json.dumps(rel_rows, ensure_ascii=False), encoding="utf-8")
            lf_path.write_text(json.dumps(lf_rows, ensure_ascii=False), encoding="utf-8")

            pub_calls: list[dict] = []

            def _fake_pub(video_path, **kwargs):
                pub_calls.append(kwargs)
                return {
                    "ok": True,
                    "status": "scheduled",
                    "video_state": "SCHEDULED",
                    "facebook_video_id": f"fb_{kwargs['drive_file_id']}",
                    "facebook_url": f"https://www.facebook.com/reel/fb_{kwargs['drive_file_id']}",
                    "comment_posted": False,
                }

            with (
                mock.patch("src.tools.related_shorts_queue.UPLOADED_REGISTRY_PATH", rel_path),
                mock.patch("src.tools.longform_queue.LONGFORM_UPLOADED_PATH", lf_path),
                mock.patch("src.tools.social_publisher.facebook_enabled", return_value=True),
                mock.patch("src.tools.social_publisher.publish_to_facebook_page", side_effect=_fake_pub),
                mock.patch("src.tools.telegram_notify.send_telegram_message"),
            ):
                out = sp.sync_facebook_scheduled_backlog(max_per_run=5, include_longform=True, max_longform_per_run=2)

            self.assertTrue(out["ok"], msg=out)
            # Past short skipped; upcoming shorts chronological (fid_fut1 then fid_fut2) + longform (fid_lf_fut)
            called_fids = [c["drive_file_id"] for c in pub_calls]
            self.assertEqual(called_fids, ["fid_fut1", "fid_fut2", "fid_lf_fut"])
            # BM06 short resolved full YouTube URL ZLM6SufjocI into first_comment & registry pinned_comment
            self.assertIn("https://www.youtube.com/watch?v=ZLM6SufjocI", pub_calls[0]["first_comment"])
            self.assertIn("https://www.youtube.com/watch?v=pWhdSVGDUYY", pub_calls[1]["first_comment"])
            self.assertFalse(pub_calls[2]["is_reel"])
            self.assertIn("https://www.youtube.com/watch?v=ZLM6SufjocI", pub_calls[2]["first_comment"])

            saved_rel = json.loads(rel_path.read_text(encoding="utf-8"))
            self.assertIsNone(saved_rel[0].get("facebook_video_id"))
            self.assertIn("https://www.youtube.com/watch?v=ZLM6SufjocI", saved_rel[2]["pinned_comment"])

    def test_facebook_teen_safe_caption_and_hashtag_sanitizer(self) -> None:
        from src.tools import social_publisher as sp

        cap = sp.build_curiosity_caption(
            "Tanaman Tembakau Jadi Pabrik Obat Kanker Langka!",
            "Penyelamat Dunia Sekaligus Pembunuh Massal",
        )
        self.assertNotIn("tembakau", cap.lower())
        self.assertNotIn("kanker", cap.lower())
        self.assertNotIn("pembunuh", cap.lower())
        self.assertIn("komentar pertama", cap.lower())

        desc = sp._build_fb_description(
            "Rahasia Dapur Panas Meledak & Plastik Racun",
            ["kimiabill", "racun", "meledak", "sains", "tembakau"],
        )
        self.assertNotIn("meledak", desc.lower())
        self.assertNotIn("racun", desc.lower())
        self.assertNotIn("#racun", desc.lower())
        self.assertNotIn("#tembakau", desc.lower())
        self.assertIn("#kimiabill", desc.lower())
        self.assertIn("#sains", desc.lower())

        url_kept = sp.sanitize_fb_teen_safe_text(
            "Pembunuh Massal — cek https://www.youtube.com/watch?v=racun123456"
        )
        self.assertIn("https://www.youtube.com/watch?v=racun123456", url_kept)
        self.assertNotIn("pembunuh massal", url_kept.lower())

    def test_slot_occupancy_guard_and_ai_approve_collision_diversion(self) -> None:
        from src import scheduler as sched
        from src.state import PendingReviewRecord
        from src.tools import longform_queue as lfq
        from src.tools import related_shorts_queue as rsq
        from src.tools import review_manager as rm
        from src.tools import weekly_growth_auditor as wga

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            pr_path = td_p / "pending_review.json"
            hist_path = td_p / "published_history.json"
            rel_path = td_p / "related_shorts_uploaded.json"
            lf_path = td_p / "longform_uploaded.json"
            bak_path = td_p / "backup_queue.json"

            pr_path.write_text(json.dumps({"current": None, "history": []}), encoding="utf-8")
            hist_path.write_text(
                json.dumps([
                    {
                        "episode_id": "ep_sched_1",
                        "publish_mode": "scheduled",
                        "published_at_wib": "2026-12-14T18:00:00+07:00",
                        "target_publish_iso": "2026-12-15T19:00:00+07:00",
                        "youtube_url": "https://youtube.com/shorts/abc123",
                    }
                ]),
                encoding="utf-8",
            )
            rel_path.write_text(
                json.dumps([{"youtube_video_id": "rs_noon_1", "scheduled_date_wib": "2026-12-16"}]),
                encoding="utf-8",
            )
            lf_path.write_text(
                json.dumps([{"episode_code": "BM04", "youtube_video_id": "lf_eve_1", "scheduled_date_wib": "2026-12-16"}]),
                encoding="utf-8",
            )

            with (
                mock.patch.object(rm, "PENDING_REVIEW_PATH", pr_path),
                mock.patch.object(wga, "HISTORY_PATH", hist_path),
                mock.patch.object(rsq, "UPLOADED_REGISTRY_PATH", rel_path),
                mock.patch.object(lfq, "LONGFORM_UPLOADED_PATH", lf_path),
                mock.patch("src.tools.youtube_seo.fetch_live_youtube_schedule", return_value=[]),
            ):
                # Scheduled history item blocks 2026-12-15 evening slot
                occ, reason = sched.is_slot_already_occupied("2026-12-15", True)
                self.assertTrue(occ, msg=reason)
                # Related short blocks 2026-12-16 noon slot
                occ_noon, _ = sched.is_slot_already_occupied("2026-12-16", False)
                self.assertTrue(occ_noon)
                # Longform blocks 2026-12-16 evening slot
                occ_eve, _ = sched.is_slot_already_occupied("2026-12-16", True)
                self.assertTrue(occ_eve)
                # Open day returns False
                occ_open, _ = sched.is_slot_already_occupied("2026-12-20", True)
                self.assertFalse(occ_open)

                # AI blind approve on already-occupied 2026-12-16 noon slot diverts to backup instead of double-posting
                rec = PendingReviewRecord(
                    episode_id="ep_collide_01",
                    topic_title="Topik Bentrok Siang",
                    topic_slug="topik-bentrok-siang",
                    status="awaiting_review",
                    youtube_video_id="yt_collide_01",
                    youtube_url="https://youtube.com/shorts/yt_collide_01",
                    target_publish_iso="2026-12-16T12:00:00+07:00",
                )
                pr_path.write_text(json.dumps({"current": rec.model_dump(), "history": []}), encoding="utf-8")

                with (
                    mock.patch("src.tools.backup_queue._queue_path", return_value=bak_path),
                    mock.patch.object(rm, "send_telegram_message"),
                    mock.patch.object(rm, "clear_audit_buttons_on_telegram"),
                    mock.patch.object(rm, "update_youtube_publish_status") as upd_mock,
                ):
                    res = rm.handle_telegram_approve("ep_collide_01", by_ai=True)

                self.assertTrue(res.get("collision_diverted"), msg=res)
                upd_mock.assert_not_called()
                bak_items = json.loads(bak_path.read_text(encoding="utf-8"))
                self.assertEqual(bak_items[0]["episode_id"], "ep_collide_01")

    def test_audit_and_resolve_youtube_conflicts_moves_colliding_legacy_longform(self) -> None:
        from src.tools import youtube_seo as ys

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            data_dir = td_p / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            lf_path = data_dir / "longform_uploaded.json"
            rs_path = data_dir / "related_shorts_uploaded.json"
            vf_path = data_dir / "viral_fb_morning.json"

            lf_rows = [
                {
                    "episode_code": "DS04",
                    "title": "DS04 Lama",
                    "youtube_video_id": "EcxYe5JycaY",
                    "is_public": False,
                    "scheduled_date_wib": "2026-12-01",
                    "status": "existing_on_youtube",
                },
                {
                    "episode_code": "DS08",
                    "title": "DS08 Baru",
                    "youtube_video_id": "qvMC22c_NuU",
                    "scheduled_date_wib": "2026-12-21",
                    "scheduled_publish_iso": "2026-12-21T19:00:00+07:00",
                },
            ]
            lf_path.write_text(json.dumps(lf_rows, ensure_ascii=False), encoding="utf-8")
            rs_path.write_text("[]", encoding="utf-8")
            vf_path.write_text("[]", encoding="utf-8")

            live_mock = [
                {
                    "video_id": "EcxYe5JycaY",
                    "title": "DS04 Lama",
                    "privacy_status": "private",
                    "publish_at": "2026-12-21T12:30:00Z",  # 2026-12-21 19:30 WIB (hidden collision!)
                    "published_at": "2026-12-01T05:00:00Z",
                    "duration_sec": 310,
                },
                {
                    "video_id": "qvMC22c_NuU",
                    "title": "DS08 Baru",
                    "privacy_status": "private",
                    "publish_at": "2026-12-21T12:00:00Z",  # 2026-12-21 19:00 WIB
                    "published_at": "2026-12-10T05:00:00Z",
                    "duration_sec": 320,
                },
            ]

            moved_calls: list[dict] = []

            def _fake_upd(vid, **kw):
                moved_calls.append({"vid": vid, **kw})
                return {"ok": True, "video_id": vid, **kw}

            fake_now = datetime(2026, 12, 15, 9, 0, 0, tzinfo=WIB)
            with (
                mock.patch.object(ys, "BASE_DIR", td_p),
                mock.patch.object(ys, "fetch_live_youtube_schedule", return_value=live_mock),
                mock.patch("src.tools.gdrive_sync.update_youtube_publish_status", side_effect=_fake_upd),
                mock.patch.object(ys, "datetime") as dt_mock,
            ):
                dt_mock.now.return_value = fake_now
                dt_mock.fromisoformat.side_effect = datetime.fromisoformat
                dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
                out = ys.audit_and_resolve_youtube_conflicts(fix_conflicts=True)

            self.assertTrue(out["ok"], msg=out)
            self.assertIn("2026-12-21", out["longform_conflicts"])
            self.assertEqual(len(moved_calls), 1)
            # DS04 moved cleanly off 2026-12-21 to next open Monday 2026-12-28 19:00 WIB
            self.assertEqual(moved_calls[0]["vid"], "EcxYe5JycaY")
            self.assertEqual(moved_calls[0]["publish_at_iso"], "2026-12-28T19:00:00+07:00")
            saved_lf = json.loads(lf_path.read_text(encoding="utf-8"))
            self.assertEqual(saved_lf[0]["scheduled_date_wib"], "2026-12-28")

    def test_audit_unschedules_zero_duration_longform_duplicate(self) -> None:
        from src.tools import youtube_seo as ys

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            data_dir = td_p / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            lf_path = data_dir / "longform_uploaded.json"
            lf_path.write_text(
                json.dumps(
                    [
                        {
                            "episode_code": "SJ08",
                            "title": "Bapak Kimia Dipenggal Karena Fitnah?",
                            "youtube_video_id": "yQ0aLA-_kxE",
                            "scheduled_date_wib": "2026-12-25",
                            "scheduled_publish_iso": "2026-12-25T19:00:00+07:00",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (data_dir / "related_shorts_uploaded.json").write_text("[]", encoding="utf-8")
            (data_dir / "viral_fb_morning.json").write_text("[]", encoding="utf-8")

            live_mock = [
                {
                    "video_id": "yQ0aLA-_kxE",
                    "title": "Bapak Kimia Dipenggal Karena Fitnah?",
                    "privacy_status": "private",
                    "publish_at": "2026-12-25T12:00:00Z",
                    "published_at": "2026-12-15T05:44:00Z",
                    "duration_sec": 300,
                },
                {
                    "video_id": "-Lj5awy6Gjw",
                    "title": "Bapak Kimia Dipenggal Karena Fitnah?",
                    "privacy_status": "private",
                    "publish_at": "2026-12-25T12:00:00Z",
                    "published_at": "2026-12-15T05:36:00Z",
                    "duration_sec": 0,
                },
            ]
            upd_calls: list[dict] = []

            def _fake_upd(vid, **kw):
                upd_calls.append({"vid": vid, **kw})
                return {"ok": True, "video_id": vid, **kw}

            fake_now = datetime(2026, 12, 15, 13, 0, 0, tzinfo=WIB)
            with (
                mock.patch.object(ys, "BASE_DIR", td_p),
                mock.patch.object(ys, "fetch_live_youtube_schedule", return_value=live_mock),
                mock.patch("src.tools.gdrive_sync.update_youtube_publish_status", side_effect=_fake_upd),
                mock.patch.object(ys, "datetime") as dt_mock,
            ):
                dt_mock.now.return_value = fake_now
                dt_mock.fromisoformat.side_effect = datetime.fromisoformat
                dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
                out = ys.audit_and_resolve_youtube_conflicts(fix_conflicts=True)

            self.assertTrue(out["ok"], msg=out)
            self.assertIn("2026-12-25", out["longform_conflicts"])
            self.assertEqual([c["vid"] for c in upd_calls], ["-Lj5awy6Gjw", "-Lj5awy6Gjw"])
            self.assertEqual(upd_calls[0]["privacy_status"], "unlisted")
            self.assertEqual(upd_calls[1]["privacy_status"], "private")

    def test_schedule_queued_longforms_adopts_existing_live_upload(self) -> None:
        from src.tools import longform_queue as lq
        from src.tools import youtube_seo as ys

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            data_dir = td_p / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            lf_path = data_dir / "longform_uploaded.json"
            lf_path.write_text("[]", encoding="utf-8")

            live_mock = [
                {
                    "video_id": "7SDSdXhJN0o",
                    "title": "Cairan Lembek Ini Kebal Dihantam Palu!",
                    "privacy_status": "private",
                    "publish_at": "2027-01-06T12:00:00Z",  # 19:00 WIB
                    "published_at": "2026-12-15T05:16:00Z",
                    "duration_sec": 240,
                }
            ]
            fake_now = datetime(2026, 12, 15, 13, 0, 0, tzinfo=WIB)
            with (
                mock.patch.object(lq, "BASE_DIR", td_p),
                mock.patch.object(lq, "LONGFORM_UPLOADED_PATH", lf_path),
                mock.patch.dict("os.environ", {"GDRIVE_WEBHOOK_URL": "https://example.com/hook"}, clear=False),
                mock.patch.object(
                    lq,
                    "list_pending_longforms",
                    return_value=[{"file_id": "fid_bm07", "filename": "BM07__Cairan_Lembek_Ini_Mengeras_Seketika_Saat_Dihantam_Palu.mp4"}],
                ),
                mock.patch.object(lq, "collect_taken_longform_dates", return_value=set()),
                mock.patch.object(
                    lq,
                    "_package_longform_copy",
                    return_value={
                        "title": "Cairan Lembek Ini Kebal Dihantam Palu!",
                        "description": "desc",
                        "tags": ["sains"],
                        "pinned_comment": "komen?",
                    },
                ),
                mock.patch.object(ys, "fetch_live_youtube_schedule", return_value=live_mock),
                mock.patch.object(ys, "ensure_series_playlist_and_add", return_value={"ok": True}) as pl_mock,
                mock.patch("src.tools.gdrive_sync._post_webhook") as hook_mock,
                mock.patch("src.tools.social_publisher.facebook_enabled", return_value=False),
                mock.patch("src.tools.telegram_notify.telegram_enabled", return_value=False),
                mock.patch.object(lq, "datetime") as dt_mock,
            ):
                dt_mock.now.return_value = fake_now
                dt_mock.fromisoformat.side_effect = datetime.fromisoformat
                dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
                res = lq.schedule_queued_longforms(max_per_run=3)

            self.assertEqual(len(res), 1)
            self.assertEqual(res[0]["youtube_video_id"], "7SDSdXhJN0o")
            self.assertEqual(res[0]["scheduled_date_wib"], "2027-01-06")
            hook_mock.assert_not_called()
            pl_mock.assert_called_once_with("7SDSdXhJN0o", "Bedah Material")

    def test_shorts_duration_experiment_window_and_permanent_hook_guard(self) -> None:
        from src.state import Agent3Output, EpisodeState, SceneSpec
        from src.tools.qa_gate import (
            evaluate_5_gate_qc,
            get_shorts_duration_profile,
            run_pre_render_gate0_checks,
        )

        # Permanent fast-paced seamless-loop default (15-22s, 38-56 words, +12% voice rate)
        prof_in = get_shorts_duration_profile(now_wib=datetime(2026, 12, 25, 11, 0, tzinfo=WIB))
        self.assertFalse(prof_in["is_experiment_active"])
        self.assertEqual(prof_in["target_duration_sec"], [15, 22])
        self.assertEqual(prof_in["min_duration_sec"], 14.0)
        self.assertEqual(prof_in["tts_min_safe_duration_sec"], 15.0)
        self.assertEqual(prof_in["min_words_shorts"], 34)
        self.assertEqual(prof_in["max_words_shorts"], 64)

        brand_hud = (rq.BASE_DIR / "remotion" / "src" / "components" / "BrandHud.tsx").read_text(encoding="utf-8")
        self.assertIn("opacity: fadeOut,", brand_hud)
        self.assertIn("if (!requestedBy) return null;", brand_hud)

        pipe_src = (rq.BASE_DIR / "src" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("if hook_words > 11:", pipe_src)
        self.assertIn('hook_nar.lower().startswith(("kenapa ", "mengapa ", "apakah ", "sering ", "pernah ", "tahukah "))', pipe_src)
        self.assertIn('"subscribe", "follow"', pipe_src)
        self.assertIn("inter_scene_pause_sec=0.06", pipe_src)
        self.assertIn("tail_pause_sec=0.03", pipe_src)

        # ~19s (51 words) crisp Short with strong 0-2.5s hook PASSES fast-loop mode
        short_ep = EpisodeState(
            episode_id="ep_short_exp",
            agent3=Agent3Output(
                episode_slug="garam-kopi-pahit",
                topic_title="Garam Ubah Kopi Pahit Jadi Lembut",
                title="Taburi Garam ke Kopi Pahit?!",
                caption_social="Ion natrium memblokir reseptor pahit di lidah.",
                hashtags=["#kimiabill", "#sains"],
                target_duration_sec=21.0,
                scenes=[
                    SceneSpec(
                        scene_id="scene_1",
                        purpose="hook",
                        duration_sec=3.0,
                        narration="Jangan buang kopimu yang kelewat pahit, cukup taburi sejumput garam!",
                        visual_query="salt pinch black coffee",
                    ),
                    SceneSpec(
                        scene_id="scene_2",
                        purpose="mechanism",
                        duration_sec=6.0,
                        narration="Ion natrium dari garam langsung menempel lebih cepat pada reseptor rasa pahit lidah.",
                        visual_query="espresso mug steam closeup",
                    ),
                    SceneSpec(
                        scene_id="scene_3",
                        purpose="mechanism",
                        duration_sec=6.0,
                        narration="Akibatnya sinyal pahit terblokir sementara tanpa mengubah aroma asli kopi hitam.",
                        visual_query="coffee swirl slow motion",
                    ),
                    SceneSpec(
                        scene_id="scene_4",
                        purpose="takeaway",
                        duration_sec=6.0,
                        narration="Rasa manis alami kopi pun langsung menonjol tanpa tambahan gula berlebih.",
                        visual_query="pouring black coffee cup",
                    ),
                ],
            ),
        )
        ok_pre, pre_issues = run_pre_render_gate0_checks(short_ep, min_words=prof_in["min_words_shorts"])
        self.assertTrue(ok_pre, msg=pre_issues)
        qc_exp = evaluate_5_gate_qc(
            content_type="shorts",
            state=short_ep,
            estimated_duration_sec=21.0,
            max_duration_sec_shorts=prof_in["max_duration_sec"],
            max_words_shorts=prof_in["max_words_shorts"],
        )
        self.assertEqual(qc_exp["status"], "PASS", msg=qc_exp)

        # Permanent hook rule rejects slow cliché openings ("Tahukah kamu..." / "Halo...")
        bad_hook = short_ep.model_copy(deep=True)
        bad_hook.agent3.scenes[0].narration = "Tahukah kamu kenapa garam bisa mengurangi rasa pahit pada secangkir kopi hitam?"
        ok_bad, bad_issues = run_pre_render_gate0_checks(bad_hook, min_words=prof_in["min_words_shorts"])
        self.assertFalse(ok_bad)
        self.assertTrue(any("slow greeting" in x.lower() for x in bad_issues), msg=bad_issues)
        qc_bad_hook = evaluate_5_gate_qc(content_type="shorts", state=bad_hook, estimated_duration_sec=21.0)
        self.assertEqual(qc_bad_hook["status"], "REJECT")
        self.assertEqual(qc_bad_hook["gates"]["gate4_retention_duration"]["status"], "REJECT")

    def test_email_notifications_disabled_telegram_only(self) -> None:
        from src import providers as prov
        from src.state import Agent8WeeklyAuditOutput
        from src.tools import weekly_growth_auditor as wga

        for wf_name in ("daily_kimiabill.yml", "weekly_audit_kimiabill.yml"):
            wf_txt = (rq.BASE_DIR / ".github" / "workflows" / wf_name).read_text(encoding="utf-8")
            self.assertNotIn("vars.NOTIFY_EMAIL_ALSO || 'true'", wf_txt)
            self.assertIn("vars.NOTIFY_EMAIL_ALSO || 'false'", wf_txt)

        tg_msgs: list[str] = []
        with (
            mock.patch.dict("os.environ", {"GDRIVE_WEBHOOK_URL": "https://example.com/hook", "NOTIFY_EMAIL_ALSO": ""}, clear=False),
            mock.patch.object(prov, "_HYDROGEN_ALERT_SENT", False),
            mock.patch("src.tools.telegram_notify.telegram_enabled", return_value=True),
            mock.patch("src.tools.telegram_notify.send_telegram_message", side_effect=lambda t: tg_msgs.append(t) or True),
            mock.patch.object(prov.requests, "post") as post_mock,
        ):
            prov._notify_hydrogen_alert(402, "billing required")
        self.assertEqual(len(tg_msgs), 1)
        post_mock.assert_not_called()

        with tempfile.TemporaryDirectory() as td:
            md_p = Path(td) / "audit.md"
            csv_p = Path(td) / "master.csv"
            md_p.write_text("# Audit", encoding="utf-8")
            csv_p.write_text("col\n1\n", encoding="utf-8")
            audit_obj = Agent8WeeklyAuditOutput(
                week_ending="2026-12-17",
                summary="Ringkasan uji",
                top_performing_patterns=["a", "b", "c"],
                bottlenecks_and_weaknesses=["x", "y", "z"],
                topic_performance_highlights=["p", "q", "r"],
                workflow_efficiency_audit="ok",
                token_optimization_plan=["t1", "t2", "t3"],
                agent_1_directives=["d1", "d2"],
                agent_2_directives=["d1", "d2"],
                agent_3_directives=["d1", "d2"],
                agent_4_animator_directives=["d1", "d2"],
                agent_5_directives=["d1", "d2"],
                agent_6_directives=["d1", "d2"],
                agent_7_directives=["d1", "d2"],
                next_week_experiments=["e1", "e2"],
            )
            fake_resp = mock.MagicMock()
            fake_resp.json.return_value = {"ok": True, "file_url": "https://drive/1", "folder_url": "https://drive/f"}
            tg_audit_msgs: list[str] = []
            with (
                mock.patch.dict("os.environ", {"GDRIVE_WEBHOOK_URL": "https://example.com/hook", "NOTIFY_EMAIL_ALSO": ""}, clear=False),
                mock.patch.object(wga, "FLOW_PROMPTS_LATEST_PATH", Path(td) / "none.txt"),
                mock.patch("src.tools.telegram_notify.telegram_enabled", return_value=True),
                mock.patch("src.tools.telegram_notify.send_telegram_message", side_effect=lambda t: tg_audit_msgs.append(t) or True),
                mock.patch("src.tools.telegram_notify.send_telegram_document", return_value=True),
                mock.patch.object(wga.requests, "post", return_value=fake_resp) as wga_post,
            ):
                wga._deliver_audit_to_drive_and_email(
                    audit=audit_obj,
                    report_md="# Audit",
                    report_path=md_p,
                    csv_path=csv_p,
                )
        self.assertEqual(len(tg_audit_msgs), 1)
        sent_actions = [c.kwargs.get("json", {}).get("action") for c in wga_post.call_args_list]
        self.assertNotIn("send_custom_email", sent_actions)
        self.assertNotIn("notify_email", sent_actions)

    def test_pyscenedetect_selects_longest_cut_free_segment(self) -> None:
        from src.tools.asset_scout import detect_clean_broll_segment

        with tempfile.TemporaryDirectory() as td:
            multi_shot = Path(td) / "two_shot.mp4"
            # Shot 1: 1.5s bright red -> hard cut -> Shot 2: 4.5s deep blue
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=red:s=640x360:d=1.5:r=30",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=640x360:d=4.5:r=30",
                    "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map",
                    "[v]",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(multi_shot),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            start_at, slice_dur, meta = detect_clean_broll_segment(multi_shot, 6.0, source="pexels")
            self.assertTrue(meta["scene_detect_used"])
            self.assertGreaterEqual(meta["scene_cuts_detected"], 1)
            self.assertGreaterEqual(start_at, 1.3)
            self.assertGreaterEqual(slice_dur, 3.5)

    def test_faster_whisper_caption_engine_ass_karaoke_and_workflow_flag(self) -> None:
        import sys
        import types
        from src.tools import caption_engine as ce

        with tempfile.TemporaryDirectory() as td:
            src_mp4 = Path(td) / "raw_short.mp4"
            out_mp4 = Path(td) / "captioned_short.mp4"
            ass_path = Path(td) / "karaoke.ass"
            srt_path = Path(td) / "karaoke.srt"

            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#0d1b2a:s=1080x1920:d=2.4:r=30",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=2.4",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    str(src_mp4),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            # Verify mocked faster_whisper.WhisperModel parsing without network weight download
            fake_word_1 = types.SimpleNamespace(word=" Kenapa", start=0.1, end=0.55)
            fake_word_2 = types.SimpleNamespace(word=" besi", start=0.58, end=1.05)
            fake_word_3 = types.SimpleNamespace(word=" berkarat?", start=1.10, end=1.85)
            fake_seg = types.SimpleNamespace(words=[fake_word_1, fake_word_2, fake_word_3])

            class _FakeModel:
                def __init__(self, *args, **kwargs):
                    pass

                def transcribe(self, *args, **kwargs):
                    return iter([fake_seg]), None

            fake_fw = types.SimpleNamespace(WhisperModel=_FakeModel)
            with mock.patch.dict(sys.modules, {"faster_whisper": fake_fw}):
                words = ce.transcribe_word_timings(src_mp4, language="id", model_size="base")
            self.assertEqual([w["word"] for w in words], ["Kenapa", "besi", "berkarat?"])

            ce.build_karaoke_ass(words, ass_path)
            ass_txt = ass_path.read_text(encoding="utf-8")
            self.assertIn("PlayResX: 1080", ass_txt)
            self.assertIn("PlayResY: 1920", ass_txt)
            self.assertIn(",2,64,148,470,1", ass_txt)
            self.assertIn(r"\kf", ass_txt)

            ce.extract_srt(words, srt_path)
            self.assertIn("Kenapa besi berkarat?", srt_path.read_text(encoding="utf-8"))

            burn_res = ce.burn_karaoke_captions(src_mp4, out_mp4, words=words)
            self.assertTrue(burn_res["ok"], msg=burn_res)
            self.assertTrue(out_mp4.exists())
            self.assertGreater(out_mp4.stat().st_size, 4096)

            with mock.patch.dict("os.environ", {"AUTO_BURN_RELATED_SHORTS_CAPTIONS": ""}, clear=False):
                self.assertFalse(rq._auto_captions_enabled())
            with mock.patch.dict("os.environ", {"AUTO_BURN_RELATED_SHORTS_CAPTIONS": "true"}, clear=False):
                self.assertTrue(rq._auto_captions_enabled())

            wf_txt = (rq.BASE_DIR / ".github" / "workflows" / "daily_kimiabill.yml").read_text(encoding="utf-8")
            self.assertIn("burn_captions_on_shorts:", wf_txt)
            self.assertIn("AUTO_BURN_RELATED_SHORTS_CAPTIONS:", wf_txt)

    def test_remotion_lottie_assets_and_safe_hook_wiring(self) -> None:
        remotion_dir = rq.BASE_DIR / "remotion"
        pkg = json.loads((remotion_dir / "package.json").read_text(encoding="utf-8"))
        self.assertIn("@remotion/lottie", pkg.get("dependencies", {}))
        self.assertIn("lottie-web", pkg.get("dependencies", {}))

        lock_txt = (remotion_dir / "package-lock.json").read_text(encoding="utf-8")
        self.assertIn("@remotion/lottie", lock_txt)

        for name in ("hookPulse.json", "scienceOrbit.json", "subscribeTap.json"):
            data = json.loads((remotion_dir / "src" / "lottie" / name).read_text(encoding="utf-8"))
            self.assertGreater(data["fr"], 0)
            self.assertGreater(data["w"], 0)
            self.assertGreater(data["h"], 0)
            self.assertGreater(data["op"], 0)
            self.assertTrue(data["layers"])

        brand_hud = (remotion_dir / "src" / "components" / "BrandHud.tsx").read_text(encoding="utf-8")
        scene_canvas = (remotion_dir / "src" / "components" / "SceneCanvas.tsx").read_text(encoding="utf-8")
        mech_tsx = (remotion_dir / "src" / "components" / "ScientificMechanisms.tsx").read_text(encoding="utf-8")
        pipe_txt = (rq.BASE_DIR / "src" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("return null;", brand_hud)
        self.assertIn("titleFontSize", brand_hud)
        self.assertIn("@remotion/lottie", brand_hud)
        self.assertIn("hookPulseData", brand_hud)
        self.assertIn("subscribeTapData", brand_hud)
        self.assertIn("{isFirst && (", scene_canvas)
        self.assertNotIn("{isFirst && !segment.mechanism", scene_canvas)
        self.assertIn("sceneFadeIn", scene_canvas)
        self.assertNotIn("microBeatPunch", scene_canvas)
        self.assertIn("@remotion/lottie", mech_tsx)
        self.assertIn("scienceOrbitData", mech_tsx)
        self.assertIn("_glowStrong", mech_tsx)
        self.assertIn("flexWrap: \"wrap\"", mech_tsx)
        self.assertIn("shakeEnv = 0", mech_tsx)
        self.assertIn("hasMechanismOverlay", scene_canvas)
        self.assertIn("brightness(0.42)", scene_canvas)
        self.assertIn("FRAME-1 ACTION B-ROLL MANDATE", pipe_txt)

    def test_tested_for_creators_hybrid_terarah_and_streak_upgrades(self) -> None:
        from src.tools.weekly_growth_auditor import _format_monetization_section, compute_shorts_baseline_and_streak
        from src.tools.youtube_seo import append_shorts_title_hashtags

        # 1) Baseline median, pivot flag & 5x streak trigger
        flat_vids = [{"title": f"Short {i}", "views": 1000 + i * 10} for i in range(25)]
        st_flat = compute_shorts_baseline_and_streak(videos=flat_vids, save=False)
        self.assertEqual(st_flat["sample_count"], 25)
        self.assertTrue(st_flat["pivot_recommended"])
        self.assertFalse(st_flat["streak_active"])

        spark_vids = flat_vids + [{"title": "Viral Dapur Meledak", "views": 6500}]
        st_spark = compute_shorts_baseline_and_streak(videos=spark_vids, save=False)
        self.assertTrue(st_spark["streak_active"])
        self.assertEqual(st_spark["streak_slots_remaining"], 5)
        self.assertEqual(st_spark["streak_seed_title"], "Viral Dapur Meledak")

        # 2) Feb 1, 2027 YPP targets
        ypp_lines = "\n".join(_format_monetization_section({"subscribers": 86, "total_views": 59192}))
        self.assertIn("8.000 jam tayang", ypp_lines)
        self.assertIn("20.000.000", ypp_lines)
        self.assertIn("Long-Form TIDAK punya syarat 10 juta", ypp_lines)

        # 3) +5% Shorts title hashtag edge
        t_dapur = append_shorts_title_hashtags("Minyak Panas Meledak!", discipline="kimia", section="DAPUR")
        self.assertIn("#sains", t_dapur)
        self.assertIn("#kimiadapur", t_dapur)
        self.assertLessEqual(len(t_dapur), 95)

        # 4) Pipeline Hybrid Terarah + Mute Frame-1 Gate + 2-Question Idea Gate
        pipe_txt = (Path(__file__).resolve().parent.parent / "src" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("HYBRID TERARAH", pipe_txt)
        self.assertIn("2-QUESTION IDEA GATE", pipe_txt)
        self.assertIn("MUTE FRAME-1 TEST", pipe_txt)
        self.assertIn("append_shorts_title_hashtags", pipe_txt)

    def test_velocity_6h_48h_filter_broll_cache_and_related_reminder(self) -> None:
        import src.tools.asset_scout as asc
        import src.tools.weekly_growth_auditor as wga
        from src.tools.youtube_seo import build_related_video_reminder_line

        # 1) <48h / 0-view bias filter in _build_topic_landscape
        now = datetime.now(WIB)
        old_iso = (now - timedelta(days=5)).isoformat()
        fresh_iso = (now - timedelta(hours=4)).isoformat()
        rows = [
            {"title": "Top Video 1", "views": 1500, "likes": 20, "published_at_wib": old_iso, "discipline": "kimia"},
            {"title": "Top Video 2", "views": 1400, "likes": 18, "published_at_wib": old_iso, "discipline": "kimia"},
            {"title": "Top Video 3", "views": 1300, "likes": 15, "published_at_wib": old_iso, "discipline": "kimia"},
            {"title": "Top Video 4", "views": 1200, "likes": 12, "published_at_wib": old_iso, "discipline": "kimia"},
            {"title": "Top Video 5", "views": 1100, "likes": 10, "published_at_wib": old_iso, "discipline": "kimia"},
            {"title": "Mature Low Video", "views": 180, "likes": 2, "published_at_wib": old_iso, "discipline": "fisika"},
            {"title": "Brand New Zero Views", "views": 0, "likes": 0, "published_at_wib": fresh_iso, "discipline": "kimia"},
            {"title": "Brand New 4h Video", "views": 50, "likes": 1, "published_at_wib": fresh_iso, "discipline": "kimia"},
        ]
        tl = wga._build_topic_landscape([], rows)
        bottom_titles = [b["title"] for b in tl["bottom_videos"]]
        self.assertIn("Mature Low Video", bottom_titles)
        self.assertNotIn("Brand New Zero Views", bottom_titles)
        self.assertNotIn("Brand New 4h Video", bottom_titles)

        # 2) 6-hour velocity breakout triggers Streak Mode & sends deduplicated Telegram alert
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            hist_p = td_p / "published_history.json"
            base_p = td_p / "shorts_baseline_state.json"
            vel_p = td_p / "velocity_alerts_sent.json"
            pub_6h = (now - timedelta(hours=6)).isoformat()
            hist_p.write_text(
                json.dumps([
                    {"episode_id": "ep_fast", "title": "Minyak Meledak 1700x", "youtube_url": "https://youtube.com/shorts/abcdefghijk", "published_at_wib": pub_6h},
                    {"episode_id": "ep_slow", "title": "Klub Lambat", "youtube_url": "https://youtube.com/shorts/zzzzzzzzzzz", "published_at_wib": pub_6h},
                ]),
                encoding="utf-8",
            )
            base_p.write_text(json.dumps({"median_views": 1000.0, "streak_active": False}), encoding="utf-8")

            def _fake_stats(url: str) -> dict:
                return {"views": 4200} if "abcdefghijk" in url else {"views": 180}

            with (
                mock.patch.object(wga, "HISTORY_PATH", hist_p),
                mock.patch.object(wga, "SHORTS_BASELINE_PATH", base_p),
                mock.patch.object(wga, "VELOCITY_STATE_PATH", vel_p),
                mock.patch.object(wga, "_fetch_public_video_stats", side_effect=_fake_stats),
                mock.patch("src.tools.telegram_notify.telegram_enabled", return_value=True),
                mock.patch("src.tools.telegram_notify.send_telegram_message") as m_tg,
            ):
                res = wga.check_6h_shorts_velocity(now_wib=now, notify_telegram=True)
                self.assertEqual(res["checked"], 2)
                self.assertEqual(len(res["breakouts"]), 1)
                self.assertEqual(res["breakouts"][0]["band"], "breakout_6h")
                m_tg.assert_called_once()
                saved_base = json.loads(base_p.read_text(encoding="utf-8"))
                self.assertTrue(saved_base["streak_active"])
                self.assertEqual(saved_base["streak_slots_remaining"], 5)

        # 3) B-roll quality cache roundtrip
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "broll_quality_cache.json"
            with mock.patch.object(asc, "_BROLL_QUALITY_CACHE_PATH", c_path):
                asc._record_broll_quality(rejected_url="https://bad.example/clip1.mp4")
                asc._record_broll_quality(approved_entry={"download_url": "https://good.example/clip2.mp4", "title": "Lab Boiling"})
                loaded = asc._load_broll_quality_cache()
                self.assertIn("https://bad.example/clip1.mp4", loaded["rejected_urls"])
                self.assertEqual(len(loaded["approved_clips"]), 1)

        # 4) Related Video reminder helper
        rem = build_related_video_reminder_line({"title": "Bapak Kimia Dipenggal Karena Fitnah?", "youtube_url": "https://www.youtube.com/watch?v=yQ0aLA-_kxE"})
        self.assertIn("Related Video", rem)
        self.assertIn("yQ0aLA-_kxE", rem)

    def test_longform_ctr_machine_and_fullbleed_thumbnails(self) -> None:
        from PIL import Image
        from src.tools import longform_queue as lq
        from src.tools.thumbnail_maker import generate_cover_thumbnail, generate_longform_thumbnail_16x9

        plan_p = lq.BASE_DIR / "data" / "longform_ctr_upgrade_plan.json"
        plan = json.loads(plan_p.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(plan), 13)
        for row in plan:
            self.assertLessEqual(len(row["new_title"]), 55, msg=row)
            self.assertNotIn("|", row["new_title"], msg=row)
            self.assertTrue(row.get("thumb_line1"), msg=row)

        with tempfile.TemporaryDirectory() as td:
            src_img = Path(td) / "hero.jpg"
            Image.new("RGB", (1280, 720), (20, 65, 130)).save(src_img)
            out_lf = Path(td) / "lf_thumb.jpg"
            generate_longform_thumbnail_16x9(src_img, "BOM NUKLIR", "BAWAH STADION?", out_lf, tag_text="CHICAGO 1942")
            with Image.open(out_lf) as im:
                self.assertEqual(im.size, (1280, 720))

            vid = Path(td) / "clip.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#1b3a5c:s=1080x1920:d=1.2:r=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid),
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            out_sh = Path(td) / "sh_cover.jpg"
            generate_cover_thumbnail(vid, 0.4, "BUKAN KAFEIN", "USUS KONTRAKSI!", "SAINS TUBUH", out_sh)
            with Image.open(out_sh) as im:
                self.assertEqual(im.size, (1080, 1920))

        lq_src = (lq.BASE_DIR / "src" / "tools" / "longform_queue.py").read_text(encoding="utf-8")
        self.assertIn("thumbnail_file_id", lq_src)
        self.assertIn("apply_longform_ctr_upgrades", lq_src)
        gs_src = (lq.BASE_DIR / "deploy" / "gdrive_apps_script.gs").read_text(encoding="utf-8")
        self.assertIn('action === "update_youtube_metadata"', gs_src)
        ys_src = (lq.BASE_DIR / "src" / "tools" / "youtube_seo.py").read_text(encoding="utf-8")
        self.assertIn('snip["title"] = title.strip()[:100]', ys_src)

    def test_shorts_quality_overhaul_prosody_microbeat_and_gate0(self) -> None:
        from src.tools import tts_engine as te

        # Hook scene gets punchier energy; rescue rate '-10%' stays strictly untouched
        self.assertEqual(te._scene_dynamic_prosody(0, 4, "+4%", "+4Hz"), ("+8%", "+5Hz"))
        self.assertEqual(te._scene_dynamic_prosody(1, 4, "+4%", "+4Hz"), ("+4%", "+4Hz"))
        self.assertEqual(te._scene_dynamic_prosody(3, 4, "+4%", "+4Hz"), ("+5%", "+3Hz"))
        self.assertEqual(te._scene_dynamic_prosody(0, 4, "-10%", "+4Hz"), ("-10%", "+4Hz"))

        scene_canvas = (rq.BASE_DIR / "remotion" / "src" / "components" / "SceneCanvas.tsx").read_text(encoding="utf-8")
        self.assertIn("sceneFadeIn", scene_canvas)
        self.assertNotIn("microBeatPunch", scene_canvas)
        self.assertIn("segment.overlay_badge", scene_canvas)

        scout_txt = (rq.BASE_DIR / "src" / "tools" / "asset_scout.py").read_text(encoding="utf-8")
        self.assertIn('ASSET_HOOK_MIN_RELEVANCE", "8.0"', scout_txt)
        self.assertIn("FOR SHOT 1 (0-3s Hook)", scout_txt)

        pipe_txt = (rq.BASE_DIR / "src" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn("run_pre_render_gate0_checks(state, min_words=min_w_gate)", pipe_txt)

        with mock.patch.dict("os.environ", {"AUTO_BURN_RELATED_SHORTS_CAPTIONS": "auto"}, clear=False):
            self.assertEqual(rq._auto_captions_mode(), "auto")
            self.assertTrue(rq._auto_captions_enabled())


if __name__ == "__main__":
    unittest.main()
