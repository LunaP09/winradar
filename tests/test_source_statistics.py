import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from research import source_statistics


class SourceStatisticsTests(unittest.TestCase):
    def test_empty_and_legacy_items_can_be_published(self):
        self.assertEqual(source_statistics([]), {})
        result = source_statistics([{"title": "Legacy", "url": "https://example.org/a"}])
        self.assertEqual(result, {"unknown": dict(active=1, review=0, direct=0, redirect=0, answers=0, verified=0)})
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_counts_all_fields_including_redirects_per_source(self):
        items = [
            {"source": "a", "redirectUrl": "https://example.org/go/1/", "needsReview": True},
            {"source": "a", "directUrl": "https://example.org/contest", "answer": "A", "originalVerified": True},
            {"source": "a", "redirectUrl": ""},
            {"source": "b", "directUrl": "https://other.example/contest", "redirectUrl": "https://example.org/go/2/"},
        ]
        self.assertEqual(source_statistics(items), {
            "a": dict(active=3, review=1, direct=1, redirect=1, answers=1, verified=1),
            "b": dict(active=1, review=0, direct=1, redirect=1, answers=0, verified=0),
        })


    def test_full_research_publishes_existing_feed_when_network_unavailable(self):
        script = Path(__file__).resolve().parents[1] / "research.py"
        item = {"id": "manual-test", "title": "Original contest", "source": "test", "url": "https://example.org/contest", "end": "2099-12-31", "redirectUrl": "https://example.org/go/1/"}
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                feed = Path("giveaways.json")
                feed.write_text(json.dumps({"items": [item]}), encoding="utf-8")
                with patch("urllib.request.urlopen", side_effect=OSError("offline")), patch("time.sleep"), patch.dict(os.environ, {"TAVILY_API_KEY": ""}), contextlib.redirect_stdout(io.StringIO()):
                    runpy.run_path(str(script), run_name="__main__")
                published = json.loads(feed.read_text(encoding="utf-8"))
                self.assertEqual(published["items"][0]["id"], item["id"])
                self.assertEqual(published["sourceStats"]["test"]["redirect"], 1)
                self.assertEqual(published["sourceStats"]["test"]["active"], 1)
                self.assertFalse(Path("giveaways.tmp").exists())
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
