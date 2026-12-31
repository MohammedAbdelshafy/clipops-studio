"""Regression tests for ClipOps' local, read-only social intelligence loop."""
import csv
import json
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path

import clipops_social_intel as intel


class SocialIntelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tz = timezone(timedelta(hours=2))
        self.now = datetime(2026, 12, 31, 15, 0, tzinfo=self.tz)

    def row(self, **overrides):
        row = {
            "platform": "tiktok",
            "account": "creator-a",
            "post_id": "video-1",
            "published_at": "2026-12-30T10:00:00+02:00",
            "snapshot_at": "2026-12-31T10:00:00+02:00",
            "views": 1000,
            "likes": 100,
            "comments": 20,
            "shares": 30,
            "saves": 50,
            "followers": 2000,
            "duration_seconds": 40,
            "average_watch_seconds": 20,
            "completion_rate": 60,
            "post_url": "https://www.tiktok.com/@creator/video/video-1",
            "caption": "A useful short video",
        }
        row.update(overrides)
        return row

    def normalise(self, row=None, filename="export.json"):
        return intel.normalize_row(row or self.row(), filename, self.tz)

    def test_metricool_tiktok_columns_normalise_to_rates_and_durations(self):
        result = self.normalise({
            "TKPO02": "2026-12-30T10:00:00+02:00",
            "TKPO03": "https://www.tiktok.com/@creator/video/123",
            "TKPO05": "Measured opening hook",
            "TKPO06": "00:00:45",
            "TKPO07": "1000",
            "TKPO08": "200",
            "TKPO09": "20",
            "TKPO10": "30",
            "TKPO13": "65",
            "TKPO15": "22.5",
            "TKPO23": "50",
        }, "metricool-tiktok.json")
        self.assertEqual(result["platform"], "tiktok")
        self.assertEqual(result["views"], 1000)
        self.assertEqual(result["duration_seconds"], 45)
        self.assertEqual(result["average_watch_seconds"], 22.5)
        self.assertEqual(result["completion_rate"], 0.65)
        self.assertEqual(result["engagement_rate"], 0.30)
        self.assertEqual(result["share_rate"], 0.03)
        self.assertEqual(result["save_rate"], 0.05)
        self.assertEqual(result["post_url"], "https://www.tiktok.com/@creator/video/123")

    def test_youtube_and_bluesky_metricool_field_prefixes_are_recognised(self):
        youtube = self.normalise({
            "YTVV02": "2026-12-30T10:00:00+02:00",
            "YTVV04": "yt-1",
            "YTVV05": "https://www.youtube.com/watch?v=yt-1",
            "YTVV06": 800,
            "YTVV08": 10,
            "YTVV09": 70,
            "YTVV11": 8,
            "YTVV17": "YouTube title",
        })
        bluesky = self.normalise({
            "BKPO02": "2026-12-30T10:00:00+02:00",
            "BKPO04": "bsky-1",
            "BKPO06": "https://bsky.app/profile/a/post/bsky-1",
            "BKPO08": 12,
            "BKPO09": 3,
            "BKPO10": 4,
            "BKPO03": "Bluesky post",
        })
        self.assertEqual(youtube["platform"], "youtube")
        self.assertEqual(bluesky["platform"], "bluesky")
        self.assertEqual(youtube["views"], 800)
        self.assertEqual(bluesky["shares"], 4)

    def test_malformed_or_missing_metrics_are_unknown_not_zero(self):
        result = self.normalise(self.row(likes="unknown", comments=None, shares=None, saves=None))
        self.assertIsNone(result["likes"])
        self.assertIsNone(result["shares"])
        self.assertIsNone(result["saves"])
        self.assertIsNone(result["engagement_rate"])
        self.assertIsNone(result["save_rate"])

    def test_unsafe_or_non_https_post_links_are_removed(self):
        for link in ("javascript:alert(1)", "data:text/html,hello", "file:///etc/passwd",
                     "https://user:pass@example.com/post", "https://"):
            with self.subTest(link=link):
                result = self.normalise(self.row(post_url=link))
                self.assertEqual(result["post_url"], "")

    def test_snapshots_are_deduplicated_without_double_counting_and_have_deltas(self):
        first = self.normalise(self.row(views=100, snapshot_at="2026-12-30T10:00:00+02:00"))
        second = self.normalise(self.row(views=155, snapshot_at="2026-12-30T11:30:00+02:00"))
        report = intel.build_report([first, second], [], self.now, [], [])
        self.assertEqual(report["posts"], 1)
        self.assertEqual(report["snapshots"], 2)
        self.assertEqual(report["platform_summaries"][0]["total_views"], 155)
        self.assertEqual(report["snapshot_deltas"][0]["views_delta"], 55)
        self.assertEqual(report["snapshot_deltas"][0]["interval_hours"], 1.5)

    def test_platforms_are_not_ranked_against_each_other(self):
        tiktok = self.normalise(self.row(platform="tiktok", views=100_000))
        youtube = self.normalise(self.row(platform="youtube", views=500))
        report = intel.build_report([tiktok, youtube], [], self.now, [], [])
        self.assertEqual({item["platform"] for item in report["platform_summaries"]},
                         {"tiktok", "youtube"})
        self.assertEqual(len(report["platform_summaries"]), 2)
        self.assertTrue(all(item["sample_quality"] == "small_sample"
                            for item in report["platform_summaries"]))

    def test_small_samples_never_trigger_editorial_outlier_claims(self):
        rows = [self.normalise(self.row(post_id=f"video-{i}", views=100 * (i + 1)))
                for i in range(4)]
        report = intel.build_report(rows, [], self.now, [], [])
        self.assertTrue(all(item["signal"] == "insufficient-sample"
                            for item in report["recommendations"]))

    def test_five_post_sample_can_surface_a_share_rate_test(self):
        rows = []
        for i in range(5):
            shares = 500 if i == 4 else 10
            rows.append(self.normalise(self.row(
                post_id=f"video-{i}", views=1000, shares=shares,
                snapshot_at=f"2026-12-{20+i:02d}T10:00:00+02:00",
            )))
        report = intel.build_report(rows, [], self.now, [], [])
        self.assertTrue(any(item["signal"] == "share-rate-outlier"
                            for item in report["recommendations"]))

    def test_engagement_only_posts_render_and_unknown_view_snapshots_do_not_subtract(self):
        first = self.normalise(self.row(
            platform="bluesky", views=None, likes=12, comments=3, shares=2,
            snapshot_at="2026-12-30T10:00:00+02:00",
        ))
        second = self.normalise(self.row(
            platform="bluesky", views=None, likes=18, comments=4, shares=3,
            snapshot_at="2026-12-31T10:00:00+02:00",
        ))
        report = intel.build_report([first, second], [], self.now, [], [])
        self.assertEqual(report["posts"], 1)
        self.assertEqual(report["platform_summaries"][0]["total_views"], None)
        self.assertIsNone(report["snapshot_deltas"][0]["views_delta"])
        markdown = intel.render_markdown(report)
        html_page = intel.render_html(report)
        self.assertIn("views unavailable", markdown)
        self.assertIn("views unavailable", html_page)
        self.assertNotIn("Traceback", markdown)

    def test_completion_rate_and_watch_ratio_use_separate_baselines(self):
        rows = []
        for i in range(5):
            rows.append(self.normalise(self.row(
                post_id=f"completion-{i}", views=1000, completion_rate=50,
                average_watch_seconds=None,
                snapshot_at=f"2026-12-{20+i:02d}T10:00:00+02:00",
            )))
        for i in range(5):
            rows.append(self.normalise(self.row(
                post_id=f"watch-{i}", views=1000, completion_rate=None,
                duration_seconds=40, average_watch_seconds=36,
                snapshot_at=f"2026-12-{20+i:02d}T11:00:00+02:00",
            )))
        report = intel.build_report(rows, [], self.now, [], [])
        summary = report["platform_summaries"][0]
        self.assertEqual(summary["median_completion_rate"], 0.5)
        self.assertEqual(summary["median_watch_ratio"], 0.9)
        self.assertFalse(any(
            item["signal"] in {"completion-rate-outlier", "average-watch-ratio-outlier"}
            for item in report["recommendations"]
        ))

    def test_html_escapes_untrusted_caption_and_omits_bad_links(self):
        row = self.normalise(self.row(
            caption='<img src=x onerror="alert(1)">',
            post_url="javascript:alert(1)",
        ))
        report = intel.build_report([row], [], self.now, [], [])
        page = intel.render_html(report)
        self.assertIn("&lt;img", page)
        self.assertNotIn('<img src=x', page)
        self.assertNotIn("javascript:", page)
        self.assertIn("default-src", page)

    def test_daily_import_writes_private_reports_and_deduplicates_on_repeat(self):
        base = self.root / ".clipops-social-intel"
        inbox = base / "inbox"
        inbox.mkdir(parents=True)
        csv_path = inbox / "tiktok.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.row().keys()))
            writer.writeheader()
            writer.writerow(self.row())
            writer.writerow(self.row())  # duplicate post/snapshot
        json_path = inbox / "youtube.json"
        json_path.write_text(json.dumps({"posts": [{
            "platform": "youtube", "account": "channel-a", "post_id": "yt-2",
            "published_at": "2026-12-29T10:00:00+02:00", "views": 400,
            "post_url": "https://www.youtube.com/watch?v=yt-2",
        }]}), encoding="utf-8")

        first = intel.run_daily(self.root, now=self.now, fetch_public_feeds=False)
        second = intel.run_daily(self.root, now=self.now, fetch_public_feeds=False)
        self.assertEqual(first["post_count"], 2)
        self.assertEqual(first["platform_count"], 2)
        self.assertEqual(first["changed_input_files"], 2)
        self.assertEqual(second["changed_input_files"], 0)
        self.assertTrue(Path(first["index"]).is_file())
        self.assertTrue(Path(first["json"]).is_file())
        self.assertTrue(Path(first["markdown"]).is_file())
        self.assertFalse(first["external_posting"])
        report = json.loads(Path(first["json"]).read_text(encoding="utf-8"))
        self.assertEqual(report["posts"], 2)
        self.assertEqual(report["published_or_scheduled_posts"], 0)

    def test_import_file_limit_is_checked_before_hashing_or_reading(self):
        inbox = self.root / ".clipops-social-intel" / "inbox"
        inbox.mkdir(parents=True)
        (inbox / "too-large.csv").write_bytes(b"x" * 32)
        with patch.object(intel, "MAX_FILE_BYTES", 8):
            result = intel.run_daily(self.root, now=self.now, fetch_public_feeds=False)
        report = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
        self.assertEqual(report["input_files"], 0)
        self.assertTrue(any("10 MB" in item or "8" in item for item in result["warnings"]))

    def test_symlinked_private_root_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        link = self.root / "linked-root"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is not permitted on this machine")
        with self.assertRaises(ValueError):
            intel.run_daily(link, now=self.now, fetch_public_feeds=False)


if __name__ == "__main__":
    unittest.main()
