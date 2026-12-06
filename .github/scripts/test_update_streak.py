from datetime import date
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from update_streak import authored_days, contribution_days, fetch_push_days, render, streaks


class StreakTests(unittest.TestCase):
    def test_commit_review_or_pr_each_qualifies_and_same_day_counts_once(self):
        collection = {
            "commitContributionsByRepository": [{"contributions": {"nodes": [
                {"occurredAt": "2026-12-01T08:00:00Z", "commitCount": 2},
                {"occurredAt": "2026-12-04T08:00:00Z", "commitCount": 0},
            ]}}],
            "pullRequestContributions": {"nodes": [
                {"occurredAt": "2026-12-02T10:00:00Z"},
                {"occurredAt": "2026-12-01T12:00:00Z"},
            ]},
            "pullRequestReviewContributions": {"nodes": [
                {"occurredAt": "2026-12-03T14:00:00Z"},
            ]},
        }
        days = contribution_days(collection)
        self.assertEqual(days, {date(2026, 12, day) for day in (1, 2, 3)})
        self.assertEqual(streaks(days, date(2026, 12, 3))[0][0], 3)

    def test_today_is_open_but_completed_gap_resets_streak(self):
        days = {date(2026, 12, 1), date(2026, 12, 2)}
        self.assertEqual(streaks(days, date(2026, 12, 3))[0][0], 2)
        current, longest = streaks(days, date(2026, 12, 4))
        self.assertEqual(current, (0, None, None))
        self.assertEqual(longest[0], 2)
        days.add(date(2026, 12, 4))
        self.assertEqual(streaks(days, date(2026, 12, 4))[0][0], 1)

    def test_streak_spans_year_boundary_and_ignores_future_days(self):
        days = {date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 3)}
        self.assertEqual(streaks(days, date(2026, 1, 1))[0][0], 2)
        self.assertEqual(streaks([], date(2026, 1, 1))[1], (0, None, None))

    def test_pushing_other_authors_or_bots_does_not_count(self):
        def commit(login, timestamp):
            return {"author": {"login": login}, "commit": {"author": {"date": timestamp}}}
        commits = [
            commit("Orsofey", "2026-12-06T01:00:00+03:00"),
            commit("someone-else", "2026-12-06T10:00:00Z"),
            commit("github-actions[bot]", "2026-12-06T10:00:00Z"),
            {"author": None, "commit": {"author": {"date": "2026-12-06T10:00:00Z"}}},
        ]
        self.assertEqual(authored_days(commits, "orsofey"), {date(2026, 12, 5)})

    @patch("update_streak.api")
    def test_events_include_opened_prs_and_submitted_reviews_only(self, api):
        api.return_value = [
            {"type": "PullRequestEvent", "created_at": "2026-12-01T12:00:00Z", "payload": {"action": "opened"}},
            {"type": "PullRequestReviewEvent", "created_at": "2026-12-02T12:00:00Z", "payload": {"action": "created"}},
            {"type": "PullRequestEvent", "created_at": "2026-12-03T12:00:00Z", "payload": {"action": "closed"}},
            {"type": "IssueCommentEvent", "created_at": "2026-12-04T12:00:00Z", "payload": {"action": "created"}},
        ]
        self.assertEqual(fetch_push_days("Orsofey"), {date(2026, 12, 1), date(2026, 12, 2)})

    @patch("update_streak.api")
    def test_branch_push_uses_authored_commit_date_not_push_date(self, api):
        api.side_effect = [
            [{"type": "PushEvent", "created_at": "2026-12-06T12:00:00Z",
              "repo": {"name": "example/repo"},
              "payload": {"before": "abc", "head": "def", "ref": "refs/heads/feature"}}],
            {"total_commits": 1, "commits": [
                {"author": {"login": "Orsofey"},
                 "commit": {"author": {"date": "2026-12-05T12:00:00Z"}}},
            ]},
        ]
        self.assertEqual(fetch_push_days("Orsofey"), {date(2026, 12, 5)})

    def test_svg_is_accessible_and_escapes_username(self):
        svg = render({date(2026, 12, 6)}, date(2026, 12, 6), "A&B<name>")
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["role"], "img")
        title = root.find("{http://www.w3.org/2000/svg}title").text
        self.assertIn("A&B<name>", title)
        self.assertIn("Current Streak 1 days", title)


if __name__ == "__main__":
    unittest.main()
