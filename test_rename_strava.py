import unittest
from datetime import date
from unittest import mock

import rename_strava as rs


class TestStravaTrainingRenamer(unittest.TestCase):
    START = date(2026, 11, 20)
    END = date(2027, 3, 21)
    PREFIX = "NYC Half"

    def test_calendar_math(self):
        self.assertEqual(
            rs.compute_block_title(date(2026, 11, 20), self.START, self.END, self.PREFIX),
            "NYC Half W1D1",
        )
        self.assertEqual(
            rs.compute_block_title(date(2026, 11, 28), self.START, self.END, self.PREFIX),
            "NYC Half W2D2",
        )
        self.assertEqual(
            rs.compute_block_title(date(2027, 3, 21), self.START, self.END, self.PREFIX),
            "NYC Half W18D3",
        )

    def test_out_of_window_returns_none(self):
        self.assertIsNone(
            rs.compute_block_title(date(2026, 11, 19), self.START, self.END, self.PREFIX)
        )
        self.assertIsNone(
            rs.compute_block_title(date(2027, 3, 22), self.START, self.END, self.PREFIX)
        )

    def test_skips_custom_titles_and_non_runs(self):
        custom = {
            "id": 1,
            "name": "Central Park 10K",
            "sport_type": "Run",
            "start_date_local": "2026-11-28T09:00:00Z",
        }
        ride = {
            "id": 2,
            "name": "Morning Ride",
            "sport_type": "Ride",
            "start_date_local": "2026-11-28T09:00:00Z",
        }
        already = {
            "id": 3,
            "name": "NYC Half W2D2",
            "sport_type": "Run",
            "start_date_local": "2026-11-28T09:00:00Z",
        }
        self.assertIsNone(rs.should_rename_activity(custom, self.START, self.END, self.PREFIX))
        self.assertIsNone(rs.should_rename_activity(ride, self.START, self.END, self.PREFIX))
        self.assertIsNone(rs.should_rename_activity(already, self.START, self.END, self.PREFIX))

    def test_renames_default_run_title(self):
        act = {
            "id": 10,
            "name": "Morning Run",
            "sport_type": "Run",
            "start_date_local": "2026-11-30T21:15:00Z",
        }
        self.assertEqual(
            rs.should_rename_activity(act, self.START, self.END, self.PREFIX),
            "NYC Half W2D4",
        )

    def test_sync_flow_dry_run_and_live(self):
        acts = [
            {
                "id": 201,
                "name": "Morning Run",
                "sport_type": "Run",
                "start_date_local": "2026-11-30T07:30:00Z",
            }
        ]
        with mock.patch.object(rs, "refresh_access_token", return_value=("tok", "ref")), \
             mock.patch.object(rs, "list_recent_activities", return_value=acts), \
             mock.patch.object(rs, "update_activity_name") as mock_update, \
             mock.patch.object(rs.time, "sleep"):
            dry = rs.sync_activity_names(
                "cid", "csec", "ref", self.START, self.END, self.PREFIX, dry_run=True
            )
            self.assertEqual(dry, [(201, "Morning Run", "NYC Half W2D4")])
            mock_update.assert_not_called()

            live = rs.sync_activity_names(
                "cid", "csec", "ref", self.START, self.END, self.PREFIX, dry_run=False
            )
            self.assertEqual(live, [(201, "Morning Run", "NYC Half W2D4")])
            mock_update.assert_called_once_with("tok", 201, "NYC Half W2D4")


if __name__ == "__main__":
    unittest.main()
