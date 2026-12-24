"""Stdlib unittest suite for OBSIDIAN's deterministic core (no network)."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from obsidian import analytics, service, static_site, util, webdata
from obsidian.store import Store


def _minimal_analysis(analysis_id: str = "an_test000001") -> dict:
    return {
        "id": analysis_id,
        "created_at": "2026-12-24T10:00:00+00:00",
        "input": {"query": "@Fireship", "resolved_type": "channel", "resolved_url": "https://www.youtube.com/@Fireship"},
        "channel": {"id": "UCsBjURrPoezykLs9EqgamOA", "title": "Fireship", "handle": "@Fireship"},
        "focal": {"id": "abc12345678", "title": "A test video", "url": "https://www.youtube.com/watch?v=abc12345678", "views": 1000},
        "verdict": {
            "code": "GO",
            "headline": "GO — validated demand, buildable gap",
            "demand_score": 76,
            "opportunity_score": 91,
            "confidence_score": 92,
            "summary": "Test summary.",
            "next_actions": ["Pick a concept."],
        },
    }


class ParserTests(unittest.TestCase):
    def test_parse_count(self):
        self.assertEqual(util.parse_count("61M views"), 61_000_000)
        self.assertEqual(util.parse_count("1,234,567 views"), 1_234_567)
        self.assertEqual(util.parse_count("no views"), 0)
        self.assertIsNone(util.parse_count(None))

    def test_parse_age_days(self):
        self.assertEqual(util.parse_age_days("4d ago"), 4)
        self.assertEqual(util.parse_age_days("2 weeks ago"), 14)
        self.assertAlmostEqual(util.parse_age_days("Streamed 1 month ago"), 30.44, places=2)
        self.assertIsNone(util.parse_age_days("Dec 19, 2026"))

    def test_parse_duration(self):
        self.assertEqual(util.parse_duration_sec("1:02:03"), 3723)
        self.assertEqual(util.parse_duration_sec("23:06"), 1386)
        self.assertEqual(util.parse_duration_sec(54), 54)

    def test_format_helpers(self):
        self.assertEqual(util.format_count(1_500_000), "1.5M")
        self.assertEqual(util.format_duration(None), "—")
        self.assertEqual(util.format_age(None), "age unknown")

    def test_tokens_and_overlap(self):
        self.assertEqual(util.jaccard(set(), {"a"}), 0.0)
        self.assertEqual(util.jaccard({"a", "b"}, {"a", "b"}), 1.0)
        query = util.core_query("Fireship explains AI coding", "Fireship")
        self.assertNotIn("fireship", query.lower())

    def test_age_from_date_label(self):
        target = (util.now_utc() - timedelta(days=10)).date()
        label = target.strftime("%b %d, %Y")
        age, iso = webdata._age_from_date_label(f"Premiered {label}")
        self.assertEqual(iso, target.isoformat())
        self.assertIsNotNone(age)
        self.assertGreaterEqual(age, 9.9)
        self.assertLessEqual(age, 11.1)
        self.assertEqual(webdata._age_from_date_label("not a date"), (None, ""))


class ResolveInputTests(unittest.TestCase):
    def test_video_urls(self):
        self.assertEqual(webdata.resolve_input("https://youtu.be/dQw4w9WgXcQ")["video_id"], "dQw4w9WgXcQ")
        self.assertEqual(webdata.resolve_input("https://www.youtube.com/shorts/_ZUqEla8nko")["video_id"], "_ZUqEla8nko")
        self.assertEqual(webdata.resolve_input("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s")["video_id"], "dQw4w9WgXcQ")

    def test_channel_forms(self):
        self.assertEqual(webdata.resolve_input("@Fireship")["url"], "https://www.youtube.com/@Fireship")
        self.assertEqual(webdata.resolve_input("https://www.youtube.com/@Fireship/videos")["url"], "https://www.youtube.com/@Fireship")
        self.assertEqual(
            webdata.resolve_input("https://www.youtube.com/channel/UCsBjURrPoezykLs9EqgamOA")["url"],
            "https://www.youtube.com/channel/UCsBjURrPoezykLs9EqgamOA",
        )

    def test_unsupported(self):
        with self.assertRaises(webdata.UnsupportedInput):
            webdata.resolve_input("https://www.youtube.com/playlist?list=PL123")
        with self.assertRaises(webdata.UnsupportedInput):
            webdata.resolve_input("   ")


class FetchVideoFallbackTests(unittest.TestCase):
    def _initial(self, title: str = "Guess The Flag", count: str = "234,965,646 views") -> dict:
        return {
            "contents": {
                "twoColumnWatchNextResults": {
                    "results": {
                        "results": {
                            "contents": [
                                {
                                    "videoPrimaryInfoRenderer": {
                                        "title": {"runs": [{"text": title}]},
                                        "viewCount": {"videoViewCountRenderer": {"viewCount": {"simpleText": count}}},
                                        "dateText": {"simpleText": "Dec 19, 2026"},
                                        "relativeDateText": {"simpleText": "4d ago"},
                                    }
                                },
                                {
                                    "videoSecondaryInfoRenderer": {
                                        "owner": {
                                            "videoOwnerRenderer": {
                                                "title": {
                                                    "runs": [
                                                        {
                                                            "text": "MrBeast",
                                                            "navigationEndpoint": {
                                                                "browseEndpoint": {"browseId": "UCX6OQ3DkcsbYNE6H8uQQuVA"}
                                                            },
                                                        }
                                                    ]
                                                }
                                            }
                                        },
                                        "attributedDescription": {"content": "Can you guess the flag?"},
                                    }
                                },
                            ]
                        }
                    }
                }
            }
        }

    def test_parses_bot_gated_watch_page(self):
        html = '<link rel="canonical" href="https://www.youtube.com/shorts/_ZUqEla8nko">'
        out = webdata._video_from_initial("_ZUqEla8nko", "https://www.youtube.com/watch?v=_ZUqEla8nko", self._initial(), html)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual(out["title"], "Guess The Flag")
        self.assertEqual(out["views"], 234_965_646)
        self.assertEqual(out["channel_title"], "MrBeast")
        self.assertEqual(out["channel_id"], "UCX6OQ3DkcsbYNE6H8uQQuVA")
        self.assertEqual(out["description"], "Can you guess the flag?")
        self.assertTrue(out["is_short"])
        self.assertTrue(out["player_gated"])
        self.assertIsNotNone(out["age_days"])

    def test_returns_none_when_no_metadata(self):
        self.assertIsNone(webdata._video_from_initial("_ZUqEla8nko", "https://www.youtube.com/watch?v=_ZUqEla8nko", {}, ""))


class CompetitorAnalyticsTests(unittest.TestCase):
    def test_outlier_velocity_and_cumulative(self):
        focal = {"views": 1000, "age_days": 1}
        peers = [{"views": 1000, "age_days": 10}, {"views": 2000, "age_days": 10}]
        mult, base, basis = analytics._outlier_against_peers(focal, peers)
        self.assertEqual(basis, "velocity")
        self.assertAlmostEqual(base, 150.0)
        self.assertAlmostEqual(mult or 0, 1000 / 150, places=2)
        undated = [{"views": 500}, {"views": 1500}]
        mult2, base2, basis2 = analytics._outlier_against_peers({"views": 1000, "age_days": 5}, undated)
        self.assertEqual(basis2, "cumulative")
        self.assertEqual(base2, 1000)
        self.assertEqual(mult2, 1.0)

    def test_competitor_validation_score(self):
        traction = [{"views": 10_000}, {"views": 20_000}, {"views": 30_000}]
        score, top3, detail = analytics._competitor_validation_score(traction, traction, traction)
        self.assertEqual(top3, 20_000)
        self.assertGreater(score, 50)
        self.assertIn("3 fresh", detail)
        score_weak, top3_weak, _ = analytics._competitor_validation_score([{"views": 50}], [], [{"views": 50}])
        self.assertEqual(top3_weak, 50)
        self.assertLess(score_weak, 25)
        score_none, top3_none, _ = analytics._competitor_validation_score([], [], [])
        self.assertEqual(score_none, 22.0)
        self.assertIsNone(top3_none)

    def test_analyze_competitors_counts(self):
        focal = {"id": "focal000001", "title": "Guess The Flag", "channel_id": "UC_FOCAL"}
        channel = {"id": "UC_FOCAL", "title": "MrBeast"}
        results = [
            {"id": "v_direct_hi", "title": "Guess The Flag", "age_days": 5, "views": 5000, "channel_id": "UC_OTHER"},
            {"id": "v_direct_lo", "title": "Guess The Flag", "age_days": 9, "views": 100, "channel_id": "UC_OTHER"},
            {
                "id": "v_adjacent",
                "title": "Guess The Flag Trivia Game Challenge Round",
                "age_days": 3,
                "views": 20_000,
                "channel_id": "UC_OTHER",
            },
            {"id": "v_old_direct", "title": "Guess The Flag", "age_days": 60, "views": 50_000, "channel_id": "UC_OTHER"},
            {"id": "v_same_channel", "title": "Guess The Flag", "age_days": 2, "views": 9000, "channel_id": "UC_FOCAL"},
            {"id": "focal000001", "title": "Guess The Flag", "age_days": 1, "views": 99_000, "channel_id": "UC_OTHER"},
            {"id": "v_unrelated", "title": "Cooking Pasta Recipe", "age_days": 1, "views": 1_000_000, "channel_id": "UC_OTHER"},
        ]

        def fake_search(_query: str, _limit: int) -> list[dict]:
            return [dict(r) for r in results]

        comp = analytics.analyze_competitors(focal, channel, fake_search, limit=20)
        self.assertTrue(comp["available"])
        self.assertEqual(comp["relevant_count"], 4)
        self.assertEqual(comp["fresh_count"], 3)
        self.assertEqual(comp["fresh_traction_count"], 2)
        self.assertEqual(comp["fresh_direct_count"], 2)
        self.assertEqual(comp["fresh_direct_traction_count"], 1)
        self.assertEqual(comp["near_identical_fresh"], 2)
        self.assertEqual(comp["near_identical_fresh_traction"], 1)
        self.assertEqual(comp["junk_near_identical_fresh"], 1)
        self.assertEqual(comp["fresh_median_views"], 5000)
        self.assertEqual(comp["fresh_top3_avg_views"], 12500.0)
        self.assertNotIn("focal000001", [x["id"] for x in comp["top"]])
        self.assertNotIn("v_same_channel", [x["id"] for x in comp["top"]])

    def test_public_video_exposes_outlier_basis(self):
        public = service._public_video(
            {"id": "abc", "title": "T", "outlier_multiple": 2.0, "outlier_basis": "velocity", "baseline_value": 100.0, "baseline_unit": "views/day"}
        )
        self.assertEqual(public["outlier_basis"], "velocity")
        self.assertEqual(public["baseline_unit"], "views/day")
        self.assertTrue(public["is_focal"] is False)


class StaticSiteAndStoreTests(unittest.TestCase):
    def test_build_site_and_import_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            store = Store(tmp_path / "local.db")
            store.save_analysis(_minimal_analysis())
            site = tmp_path / "site"
            result = static_site.build_site(site, repo="owner/repo", pages_url="https://owner.github.io/repo", store=store)
            self.assertEqual(result["exported"], 1)
            self.assertTrue((site / "index.html").exists())
            self.assertTrue((site / ".nojekyll").exists())
            self.assertTrue((site / "app.js").exists())
            index = json.loads((site / "data" / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(index["analyses"]), 1)
            self.assertEqual(index["analyses"][0]["code"], "GO")
            self.assertEqual(index["repo"], "owner/repo")
            self.assertTrue(index["pages_url"].endswith("/"))
            cfg = (site / "static-config.js").read_text(encoding="utf-8")
            self.assertIn("https://owner.github.io/repo/", cfg)
            self.assertTrue((site / "data" / "a" / "an_test000001.json").exists())
            self.assertTrue((site / "data" / "r" / "an_test000001.md").exists())

            # A fresh (cloud-like) empty store hydrates from the published mirror.
            cloud_store = Store(tmp_path / "cloud.db")
            self.assertEqual(static_site.import_site_analyses(cloud_store, site), 1)
            self.assertEqual(static_site.import_site_analyses(cloud_store, site), 0)
            loaded = cloud_store.get_analysis("an_test000001")
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded["verdict"]["code"], "GO")


class CloudScanHelperTests(unittest.TestCase):
    def test_clean_query(self):
        from scripts.cloud_scan import clean_query

        self.assertEqual(clean_query("scan: @Fireship"), "@Fireship")
        self.assertEqual(clean_query("  analyze — https://youtu.be/dQw4w9WgXcQ  "), "https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(clean_query(""), "")


if __name__ == "__main__":
    unittest.main()
