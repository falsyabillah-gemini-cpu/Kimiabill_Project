import json
import tempfile
import unittest
from datetime import datetime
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
        self.assertIn("Sejarah Sains #1", match["title"])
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
        self.assertFalse(m_bm02["is_public"])

        m_bm03 = rq.match_probable_longform("Nitinol", "Bedah Material", episode_code="BM03")
        self.assertIsNotNone(m_bm03)
        self.assertEqual(m_bm03["youtube_url"], "https://www.youtube.com/watch?v=VQn7OiNbgjs")
        self.assertEqual(m_bm03["scheduled_publish_iso"], "2026-12-09T19:00:00+07:00")

        m_bm05 = rq.match_probable_longform("Vantablack", "Bedah Material", episode_code="BM05")
        self.assertIsNotNone(m_bm05)
        self.assertEqual(m_bm05["youtube_url"], "https://www.youtube.com/watch?v=TdOBcNYyrAU")

        m_bm99 = rq.match_probable_longform("Material Fiktif Baru", "Bedah Material", episode_code="BM99")
        self.assertIsNone(m_bm99)

        items = [
            {"file_id": "bm99", "filename": "BM99__Part1__Material_Fiktif.mp4"},
            {"file_id": "bm02", "filename": "BM02__Part1__Kaca_Rupert.mp4"},
            {"file_id": "sj01", "filename": "SJ01__Part1__Timbal.mp4"},
            {"file_id": "bm01", "filename": "BM01__Part1__Aerogel.mp4"},
        ]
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


if __name__ == "__main__":
    unittest.main()
