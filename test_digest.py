from datetime import datetime, timedelta, timezone
import unittest

from digest import (Story, clean_link, demo_stories, parse_date, parse_feed,
                    plain_text, post_idea, render_digest, select_stories, short_summary)

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)


class DigestTests(unittest.TestCase):
    def test_plain_text_removes_markup(self):
        self.assertEqual(plain_text("<p>Hello &amp; food</p><script>ignore()</script>"), "Hello & food")

    def test_date_formats(self):
        self.assertEqual(parse_date("Fri, 01 Jan 2027 12:00:00 +0000"), NOW)
        self.assertEqual(parse_date("2027-01-01T12:00:00Z"), NOW)
        self.assertIsNone(parse_date("not a date"))

    def test_link_normalization(self):
        self.assertEqual(clean_link("https://example.org/a?utm_source=x&id=2#part"),
                         "https://example.org/a?id=2")
        self.assertEqual(clean_link("file:///example"), "")

    def test_rss_parsing(self):
        xml = b"""<rss><channel><item><title>Food news</title>
        <link>https://example.org/a</link><pubDate>Fri, 01 Jan 2027 12:00:00 +0000</pubDate>
        <description>New product.</description></item></channel></rss>"""
        stories = parse_feed(xml, "Publisher")
        self.assertEqual(len(stories), 1)
        self.assertEqual(stories[0].published, NOW)
        self.assertEqual(stories[0].summary, "New product.")

    def test_atom_parsing(self):
        xml = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Bakery update</title><link href="https://example.org/b"/>
        <updated>2027-01-01T12:00:00Z</updated><summary>New bread.</summary>
        </entry></feed>"""
        self.assertEqual(parse_feed(xml, "Publisher")[0].link, "https://example.org/b")

    def test_missing_dates_are_skipped(self):
        xml = b"<rss><channel><item><title>A</title><link>https://example.org</link></item></channel></rss>"
        self.assertEqual(parse_feed(xml, "Publisher"), [])

    def test_selection_filters_and_deduplicates(self):
        stories = demo_stories(NOW)
        stories += [stories[0], Story("Old", "Old news", "https://example.org/old",
                                      NOW - timedelta(days=20), "Old.")]
        selected = select_stories(stories, NOW)
        self.assertEqual(len(selected), 5)
        self.assertEqual(len({s.source for s in selected}), 5)
        self.assertNotIn("Old", [s.source for s in selected])

    def test_summary_is_short(self):
        story = Story("Source", "Headline", "https://example.org", NOW, " ".join(["word"] * 40))
        self.assertEqual(len(short_summary(story).split()), 22)

    def test_post_idea_matches_topic(self):
        story = Story("Source", "New packaging reduces plastic", "https://example.org", NOW, "")
        self.assertIn("packaging", post_idea(story))

    def test_render_has_five_links_and_ideas(self):
        result = render_digest(demo_stories(NOW), NOW, 14, demo=True)
        self.assertEqual(result.count("- **["), 5)
        self.assertEqual(result.count("Post idea:"), 5)
        self.assertIn("fictional", result)


if __name__ == "__main__":
    unittest.main()
