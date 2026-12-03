import unittest

from update_shorts import (
    BEGIN, CHANNEL_URL, END, render_cards, select_shorts, update_readme,
)


def short(video_id, title="A Short"):
    return {"id": video_id, "url": f"https://www.youtube.com/shorts/{video_id}", "title": title}


class ShortsTests(unittest.TestCase):
    def feed(self, entries):
        return {"webpage_url": CHANNEL_URL, "entries": entries}

    def test_excludes_full_length_video_even_with_short_duration(self):
        regular = {"id": "abcdefghijk", "url": "https://www.youtube.com/watch?v=abcdefghijk", "title": "Regular video", "duration": 30}
        selected = select_shorts(self.feed([regular, short("12345678901")]))
        self.assertEqual([entry["id"] for entry in selected], ["12345678901"])

    def test_keeps_latest_three_unique_shorts_in_source_order(self):
        entries = [short(f"{number:011}") for number in range(5)]
        selected = select_shorts(self.feed([None, entries[0], entries[0], *entries[1:]]))
        self.assertEqual([entry["id"] for entry in selected], ["00000000000", "00000000001", "00000000002"])

    def test_rejects_wrong_tab_and_empty_results(self):
        for feed in [None, {"webpage_url": CHANNEL_URL.replace("/shorts", "/videos"), "entries": [short("12345678901")]}, self.feed([])]:
            with self.subTest(feed=feed), self.assertRaises(ValueError):
                select_shorts(feed)

    def test_allows_fewer_than_three(self):
        self.assertEqual(len(select_shorts(self.feed([short("12345678901")]))), 1)

    def test_card_titles_are_escaped_and_output_is_limited(self):
        cards = render_cards([short(f"{number:011}", '<tag> & "quotes" [brackets]') for number in range(5)])
        self.assertEqual(cards.count('<a href="https://www.youtube.com/shorts/'), 3)
        self.assertIn('&lt;tag&gt; &amp; &quot;quotes&quot; [brackets]', cards)
        self.assertNotIn("<tag>", cards)

    def test_replaces_only_video_section_and_is_idempotent(self):
        original = f"Profile\n{BEGIN}\nOld videos\n{END}\nContacts\n"
        cards = render_cards([short("12345678901")])
        updated = update_readme(original, cards)
        self.assertTrue(updated.startswith(f"Profile\n{BEGIN}\n"))
        self.assertTrue(updated.endswith(f"\n{END}\nContacts\n"))
        self.assertNotIn("Old videos", updated)
        self.assertEqual(update_readme(updated, cards), updated)

    def test_rejects_missing_duplicate_or_reversed_markers(self):
        for readme in ["No markers", BEGIN + BEGIN + END, END + BEGIN]:
            with self.subTest(readme=readme), self.assertRaises(ValueError):
                update_readme(readme, "cards")


if __name__ == "__main__":
    unittest.main()
