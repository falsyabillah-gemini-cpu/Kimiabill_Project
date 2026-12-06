import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from src.scheduler import evaluate_opsi1_slot
from src.tools import related_shorts_queue as rq

WIB = ZoneInfo("Asia/Jakarta")


class TestOpsi1AndRelatedQueue(unittest.TestCase):
    def test_evaluate_opsi1_slot_weekly_routing(self) -> None:
        # 2026-12-07 is Monday (weekday=0)
        mon_noon = datetime(2026, 12, 7, 10, 0, tzinfo=WIB)
        mon_eve = datetime(2026, 12, 7, 17, 0, tzinfo=WIB)
        tue_noon = datetime(2026, 12, 8, 10, 0, tzinfo=WIB)
        tue_eve = datetime(2026, 12, 8, 17, 0, tzinfo=WIB)
        wed_eve = datetime(2026, 12, 9, 17, 0, tzinfo=WIB)
        thu_noon = datetime(2026, 12, 10, 10, 0, tzinfo=WIB)
        fri_eve = datetime(2026, 12, 11, 17, 0, tzinfo=WIB)
        sat_noon = datetime(2026, 12, 12, 10, 0, tzinfo=WIB)
        sun_noon = datetime(2026, 12, 13, 10, 0, tzinfo=WIB)
        sun_eve = datetime(2026, 12, 13, 17, 0, tzinfo=WIB)

        # Scheduled runs obey Opsi 1
        self.assertEqual(evaluate_opsi1_slot(mon_noon, "12:00", True), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(mon_eve, "19:00", True), "skip_for_longform")
        self.assertEqual(evaluate_opsi1_slot(wed_eve, "19:00", True), "skip_for_longform")
        self.assertEqual(evaluate_opsi1_slot(fri_eve, "19:00", True), "skip_for_longform")

        self.assertEqual(evaluate_opsi1_slot(tue_noon, "12:00", True), "related_queue_or_dapur")
        self.assertEqual(evaluate_opsi1_slot(thu_noon, "12:00", True), "related_queue_or_dapur")
        self.assertEqual(evaluate_opsi1_slot(sat_noon, "12:00", True), "related_queue_or_dapur")

        self.assertEqual(evaluate_opsi1_slot(tue_eve, "19:00", True), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(sun_noon, "12:00", True), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(sun_eve, "19:00", True), "auto_produce")

        # Manual override (respect=False) always produces
        self.assertEqual(evaluate_opsi1_slot(mon_eve, "19:00", False), "auto_produce")
        self.assertEqual(evaluate_opsi1_slot(tue_noon, "12:00", False), "auto_produce")

    def test_parse_related_short_filename_and_match_longform(self) -> None:
        p1 = rq.parse_related_short_filename("01__Daily_Science__Jangan_Siram_Air_ke_Minyak_Panas.mp4")
        self.assertEqual(p1["series"], "Daily Science")
        self.assertIn("Minyak Panas", p1["topic_hint"])

        p2 = rq.parse_related_short_filename("2026-12-10_Bedah_Material_Aerogel_Teaser.mp4")
        self.assertEqual(p2["series"], "Bedah Material")
        self.assertIn("Aerogel", p2["topic_hint"])

        match = rq.match_probable_longform("Minyak Panas Wajan", "Daily Science")
        self.assertIsNotNone(match)
        self.assertIn("Minyak Panas", match["title"])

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


if __name__ == "__main__":
    unittest.main()
