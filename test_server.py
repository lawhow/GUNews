"""Unit and HTTP integration tests for Georgetown University News server."""

from __future__ import annotations

from functools import partial
from http.server import ThreadingHTTPServer
import json
import threading
import unittest
from unittest.mock import patch
import urllib.request

import server


SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>The Hoya</title>
    <item>
      <title>Georgetown Hosts Annual Lecture - The Hoya</title>
      <link>https://thehoya.com/lecture</link>
      <pubDate>Tue, 24 Nov 2026 12:00:00 +0000</pubDate>
      <category>Campus</category>
      <description><![CDATA[<p>Students gathered in Gaston Hall.</p>]]></description>
      <content:encoded><![CDATA[<p>""" + ("Georgetown " * 450).encode("utf-8") + b"""</p>]]></content:encoded>
    </item>
  </channel>
</rss>"""

SAMPLE_GNEWS_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Google News</title>
    <item>
      <title>Georgetown Researchers Publish AI Ethics Study - The Washington Post</title>
      <link>https://news.google.com/articles/123</link>
      <pubDate>Tue, 24 Nov 2026 14:00:00 +0000</pubDate>
      <description>Georgetown Researchers Publish AI Ethics Study - The Washington Post</description>
      <source url="https://www.washingtonpost.com">The Washington Post</source>
    </item>
  </channel>
</rss>"""


class TestNewsServer(unittest.TestCase):
    def test_reading_time_exact_and_estimated(self) -> None:
        long_text = "word " * 440
        mins, exact, wc = server.estimate_reading_time(long_text, "short", "Title", 3)
        self.assertTrue(exact)
        self.assertEqual(mins, 2)
        self.assertEqual(wc, 440)

        mins_est, exact_est, _ = server.estimate_reading_time("", "short snippet", "Short", 4)
        self.assertFalse(exact_est)
        self.assertEqual(mins_est, 4)

    def test_parse_rss_full_and_google_news(self) -> None:
        hoya_cfg = server.FEEDS[0]
        hoya_items = server.parse_rss_or_atom(SAMPLE_RSS, hoya_cfg)
        self.assertEqual(len(hoya_items), 1)
        self.assertEqual(hoya_items[0].source, "The Hoya")
        self.assertTrue(hoya_items[0].reading_exact)
        self.assertEqual(hoya_items[0].reading_minutes, 3)  # 450 / 220 -> ceil = 3
        self.assertEqual(hoya_items[0].reading_label, "3 min read")

        gnews_cfg = server.FEEDS[3]
        gnews_items = server.parse_rss_or_atom(SAMPLE_GNEWS_RSS, gnews_cfg)
        self.assertEqual(len(gnews_items), 1)
        self.assertEqual(gnews_items[0].source, "The Washington Post")
        self.assertEqual(gnews_items[0].title, "Georgetown Researchers Publish AI Ethics Study")
        self.assertFalse(gnews_items[0].reading_exact)
        self.assertGreaterEqual(gnews_items[0].reading_minutes, 2)

    def test_deduplicate_and_balance_limit_10(self) -> None:
        items = []
        for idx in range(15):
            feed = server.FEEDS[idx % len(server.FEEDS)]
            items.append(
                server.NewsItem(
                    id=f"item-{idx}",
                    title=f"Georgetown Story Number {idx}",
                    summary="Summary text.",
                    url=f"https://example.com/{idx}",
                    source=feed["name"],
                    feed_id=feed["id"],
                    category=feed["category"],
                    published_at="2026-11-24T12:00:00+00:00",
                    published_ts=1795521600.0 + idx,
                    reading_minutes=4,
                    reading_label="4 min read",
                    reading_exact=False,
                    word_count=50,
                )
            )
        # Add a duplicate title from another source
        items.append(
            server.NewsItem(
                id="dup-1",
                title="Georgetown Story Number 14!",
                summary="Duplicate",
                url="https://example.com/dup",
                source="Other",
                feed_id="national-press",
                category="News",
                published_at="2026-11-24T13:00:00+00:00",
                published_ts=1795529999.0,
                reading_minutes=3,
                reading_label="3 min read",
                reading_exact=False,
                word_count=20,
            )
        )

        selected = server.deduplicate_and_select(items, limit=10)
        self.assertEqual(len(selected), 10)
        distinct_feeds = {item.feed_id for item in selected}
        self.assertEqual(len(distinct_feeds), len(server.FEEDS))

    def test_http_server_endpoints(self) -> None:
        sample_items = [
            server.NewsItem(
                id=f"id-{i}",
                title=f"Headline {i}",
                summary="Summary",
                url=f"https://example.com/{i}",
                source="The Hoya",
                feed_id="the-hoya",
                category="Campus",
                published_at="2026-11-24T12:00:00+00:00",
                published_ts=1795521600.0 + i,
                reading_minutes=3,
                reading_label="3 min read",
                reading_exact=True,
                word_count=600,
            )
            for i in range(12)
        ]

        handler = partial(server.NewsRequestHandler, directory=str(server.APP_DIR))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        try:
            with patch("server.collect_news", return_value=(sample_items, [], 1795521600.0)):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/news?limit=10") as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(data["ok"])
                    self.assertEqual(data["count"], 10)
                    self.assertEqual(len(data["items"]), 10)
                    self.assertEqual(data["items"][0]["source"], "The Hoya")
                    self.assertEqual(data["items"][0]["reading_label"], "3 min read")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/index.html") as html_resp:
                self.assertEqual(html_resp.status, 200)
                html_text = html_resp.read().decode("utf-8")
                self.assertIn("The Hilltop Dispatch", html_text)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
