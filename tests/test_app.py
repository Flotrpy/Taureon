import unittest

import os
import tempfile
from unittest import mock

from app import app, build_download_cmd, clean_url, jobs, prune_jobs


class BuildDownloadCmdTests(unittest.TestCase):
    def test_audio_extracts_mp3(self):
        cmd = build_download_cmd("out.%(ext)s", "https://x/v", "audio", None)
        self.assertIn("-x", cmd)
        self.assertEqual(cmd[cmd.index("--audio-format") + 1], "mp3")
        self.assertEqual(cmd[-1], "https://x/v")

    def test_video_with_format_id(self):
        cmd = build_download_cmd("out.%(ext)s", "https://x/v", "video", "137")
        self.assertEqual(cmd[cmd.index("-f") + 1], "137+bestaudio/best")
        self.assertIn("--merge-output-format", cmd)

    def test_video_default_best(self):
        cmd = build_download_cmd("out.%(ext)s", "https://x/v", "video", None)
        self.assertEqual(cmd[cmd.index("-f") + 1], "bestvideo+bestaudio/best")

    def test_never_downloads_playlists(self):
        cmd = build_download_cmd("out.%(ext)s", "https://x/v", "video", None)
        self.assertIn("--no-playlist", cmd)


class CleanUrlTests(unittest.TestCase):
    def test_accepts_http_and_https(self):
        self.assertEqual(clean_url(" https://youtu.be/abc "), "https://youtu.be/abc")
        self.assertEqual(clean_url("http://example.com/v?x=1&y=2"), "http://example.com/v?x=1&y=2")

    def test_rejects_option_like_and_non_http_values(self):
        for bad in (
            "--exec=touch /tmp/pwned",
            "-o /etc/cron.d/x",
            "--config-locations=/tmp/x",
            "file:///etc/passwd",
            "ftp://example.com/v",
            "javascript:alert(1)",
            "example.com/video",
            "https://",
            "",
            "   ",
            None,
            42,
            ["https://x.com"],
        ):
            self.assertIsNone(clean_url(bad), bad)

    def test_rejects_whitespace_control_chars_and_huge_values(self):
        self.assertIsNone(clean_url("https://example.com/a b"))
        self.assertIsNone(clean_url("https://example.com/\nfoo"))
        self.assertIsNone(clean_url("https://example.com/" + "a" * 3000))


class OptionInjectionTests(unittest.TestCase):
    def test_url_comes_after_a_double_dash(self):
        cmd = build_download_cmd("out.%(ext)s", "https://x/v", "video", None)
        self.assertEqual(cmd[-2:], ["--", "https://x/v"])

    def test_endpoints_never_start_yt_dlp_for_option_like_urls(self):
        client = app.test_client()
        with mock.patch("app.subprocess") as sub, mock.patch("app.threading") as thr:
            for path in ("/api/info", "/api/playlist", "/api/download"):
                res = client.post(path, json={"url": "--exec=touch /tmp/pwned"})
                self.assertEqual(res.status_code, 400, path)
            sub.run.assert_not_called()
            sub.Popen.assert_not_called()
            thr.Thread.assert_not_called()

    def test_info_passes_url_after_double_dash(self):
        client = app.test_client()
        done = mock.Mock(returncode=0, stdout='{"title": "t", "formats": []}', stderr="")
        with mock.patch("app.subprocess.run", return_value=done) as run:
            res = client.post("/api/info", json={"url": "https://x.com/v"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(run.call_args.args[0][-2:], ["--", "https://x.com/v"])

    def test_bad_bodies_are_400_not_500(self):
        client = app.test_client()
        for body in ("not json", "[1, 2]", "null"):
            res = client.post("/api/info", data=body, content_type="application/json")
            self.assertEqual(res.status_code, 400, body)
        res = client.post("/api/info", json={"url": 5})
        self.assertEqual(res.status_code, 400)

    def test_download_rejects_odd_format_ids(self):
        client = app.test_client()
        with mock.patch("app.threading"):
            res = client.post(
                "/api/download", json={"url": "https://x.com/v", "format_id": "--exec=x"}
            )
            self.assertEqual(res.status_code, 400)
            ok = client.post(
                "/api/download", json={"url": "https://x.com/v", "format_id": "hls-1080p"}
            )
            self.assertEqual(ok.status_code, 200)
        jobs.clear()


class PruneJobsTests(unittest.TestCase):
    def tearDown(self):
        jobs.clear()

    def test_old_finished_jobs_and_files_are_removed(self):
        fd, path = tempfile.mkstemp()
        os.close(fd)
        jobs["old"] = {"status": "done", "file": path, "created": 100.0}
        jobs["fresh"] = {"status": "done", "created": 10_000.0}
        jobs["busy"] = {"status": "downloading", "created": 100.0}
        prune_jobs(now=10_000.0 + 10)
        self.assertNotIn("old", jobs)
        self.assertFalse(os.path.exists(path))
        self.assertIn("fresh", jobs)
        self.assertIn("busy", jobs)  # never dropped while downloading


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_health(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})

    def test_info_requires_url(self):
        res = self.client.post("/api/info", json={"url": "  "})
        self.assertEqual(res.status_code, 400)

    def test_download_requires_url(self):
        res = self.client.post("/api/download", json={})
        self.assertEqual(res.status_code, 400)

    def test_unknown_job_is_404(self):
        self.assertEqual(self.client.get("/api/status/nope").status_code, 404)
        self.assertEqual(self.client.get("/api/file/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()
