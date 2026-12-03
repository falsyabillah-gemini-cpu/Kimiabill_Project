import json, tempfile, unittest
from pathlib import Path
from unittest import mock
from src.tools import weekly_growth_auditor as w


class AudienceRequestTest(unittest.TestCase):
    def test_owner_requests_skipped(self):
        items = [
            {"request_id": "a", "requester_name": "@Bill_explains12", "status": "pending"},
            {"request_id": "b", "requester_name": "@viewer", "status": "pending"},
        ]
        with mock.patch.object(w, "load_audience_requests", return_value=items):
            self.assertEqual(w.get_next_pending_audience_request()["request_id"], "b")


if __name__ == "__main__":
    unittest.main()
