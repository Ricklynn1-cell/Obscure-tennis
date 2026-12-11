import datetime as dt
import unittest
from scripts.build_live_feed import normalize_event

NOW = dt.datetime(2026, 12, 11, 3, 0, tzinfo=dt.timezone.utc)

def event(state, date="2026-12-11T04:00:00Z", home_score=None, away_score=None, detail=""):
    return {
        "id": "test-1", "date": date,
        "competitions": [{
            "competitors": [
                {"homeAway": "home", "score": home_score, "team": {"displayName": "Home FC"}},
                {"homeAway": "away", "score": away_score, "team": {"displayName": "Away FC"}},
            ],
            "status": {"type": {"state": state, "shortDetail": detail}, "period": 1}
        }]
    }

class NormalizeEventTests(unittest.TestCase):
    def test_upcoming_is_not_live(self):
        row = normalize_event(event("pre"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "pre")
        self.assertFalse(row["verifiedLive"])
        self.assertEqual(row["clock"], "")

    def test_live_requires_score_and_clock(self):
        row = normalize_event(event("in", home_score="1", away_score="0", detail="63:12"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "in")
        self.assertTrue(row["verifiedLive"])
        self.assertEqual(row["clock"], "63:12")

    def test_live_without_score_is_unverified(self):
        row = normalize_event(event("in", detail="63:12"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "in_unverified")
        self.assertFalse(row["verifiedLive"])

    def test_live_without_clock_is_unverified(self):
        row = normalize_event(event("in", home_score="1", away_score="0"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "in_unverified")
        self.assertFalse(row["verifiedLive"])

    def test_finished_is_not_live(self):
        row = normalize_event(event("post", date="2026-12-10T20:00:00Z", home_score="2", away_score="1"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "post")
        self.assertFalse(row["verifiedLive"])

    def test_past_kickoff_pre_status_is_not_live(self):
        row = normalize_event(event("pre", date="2026-12-10T20:00:00Z"), "soccer", "Premier League", NOW)
        self.assertEqual(row["state"], "unknown")
        self.assertFalse(row["verifiedLive"])

if __name__ == "__main__":
    unittest.main()
