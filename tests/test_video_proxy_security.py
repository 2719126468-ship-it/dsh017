import unittest
from unittest.mock import patch

from flask import Flask

import app.bili_routes as bili_routes
from app.security import response_size_within_limit, safe_video_content_type


class FakeVideoResponse:
    def __init__(self, chunks=(), headers=None, status_code=200):
        self.chunks = list(chunks)
        self.headers = headers or {}
        self.status_code = status_code
        self.closed = False
        self.iterated = False
        self.requested_chunk_size = None

    def iter_content(self, chunk_size):
        self.iterated = True
        self.requested_chunk_size = chunk_size
        return iter(self.chunks)

    def close(self):
        self.closed = True


class VideoProxyHelperTests(unittest.TestCase):
    def test_only_allowlisted_video_mime_types_are_accepted(self):
        for raw, expected in (
            ("VIDEO/MP4; codecs=avc1", "video/mp4"),
            ("video/webm", "video/webm"),
            ("video/x-flv", "video/x-flv"),
            ("application/octet-stream", "application/octet-stream"),
        ):
            with self.subTest(content_type=raw):
                response = FakeVideoResponse(headers={"Content-Type": raw})
                self.assertEqual(safe_video_content_type(response), expected)

        for raw in ("text/html", "application/json", ""):
            with self.subTest(content_type=raw):
                response = FakeVideoResponse(headers={"Content-Type": raw} if raw else {})
                self.assertIsNone(safe_video_content_type(response))

    def test_declared_video_response_size_is_validated(self):
        self.assertTrue(response_size_within_limit(FakeVideoResponse(), 10))
        self.assertTrue(
            response_size_within_limit(
                FakeVideoResponse(headers={"Content-Length": "10"}), 10
            )
        )
        for raw in ("11", "-1", "unknown"):
            with self.subTest(content_length=raw):
                response = FakeVideoResponse(headers={"Content-Length": raw})
                self.assertFalse(response_size_within_limit(response, 10))


class VideoProxyRouteTests(unittest.TestCase):
    def setUp(self):
        app = Flask("video-proxy-security-tests")
        app.register_blueprint(bili_routes.bili_bp)
        self.client = app.test_client()
        self.url = "https://upos-sz-mirror.bilivideo.com/video.mp4"

    def request_proxy(self, upstream=None, headers=None):
        with patch("app.bili_routes.validate_remote_url", return_value=True), \\
             patch.object(bili_routes.client.s, "get", return_value=upstream) as get:
            response = self.client.get(
                "/api/proxy",
                query_string={"u": self.url},
                headers=headers or {},
                buffered=True,
            )
        return response, get

    def test_proxy_rejects_untrusted_url_before_network_access(self):
        with patch("app.bili_routes.validate_remote_url", return_value=False), \\
             patch.object(bili_routes.client.s, "get") as get:
            response = self.client.get(
                "/api/proxy", query_string={"u": "http://127.0.0.1/private"}
            )
        self.assertEqual(response.status_code, 400)
        get.assert_not_called()

    def test_proxy_rejects_redirects_and_upstream_errors(self):
        for status in (302, 404, 500):
            with self.subTest(status=status):
                upstream = FakeVideoResponse(
                    [b"ignored"], {"Content-Type": "video/mp4"}, status_code=status
                )
                response, get = self.request_proxy(upstream)
                self.assertEqual(response.status_code, 502)
                self.assertTrue(upstream.closed)
                self.assertFalse(upstream.iterated)
                self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_proxy_rejects_non_video_mime_and_missing_content_type(self):
        for headers in (
            {"Content-Type": "text/html"},
            {},
        ):
            with self.subTest(headers=headers):
                upstream = FakeVideoResponse([b"<html>"], headers)
                response, _ = self.request_proxy(upstream)
                self.assertEqual(response.status_code, 415)
                self.assertTrue(upstream.closed)
                self.assertFalse(upstream.iterated)

    def test_proxy_rejects_invalid_or_oversized_declared_length(self):
        for length in ("6", "invalid"):
            with self.subTest(content_length=length):
                upstream = FakeVideoResponse(
                    [b"abcdef"],
                    {"Content-Type": "video/mp4", "Content-Length": length},
                )
                with patch.object(bili_routes, "_MAX_PROXY_VIDEO_BYTES", 5):
                    response, _ = self.request_proxy(upstream)
                self.assertEqual(response.status_code, 413)
                self.assertTrue(upstream.closed)
                self.assertFalse(upstream.iterated)

    def test_unknown_length_stream_is_capped_and_closed(self):
        upstream = FakeVideoResponse(
            [b"abc", b"def", b"ghi"],
            {"Content-Type": "video/mp4"},
        )
        with patch.object(bili_routes, "_MAX_PROXY_VIDEO_BYTES", 5):
            response, get = self.request_proxy(upstream)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(), b"abcde")
        self.assertTrue(upstream.closed)
        self.assertEqual(upstream.requested_chunk_size, 64 * 1024)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertTrue(get.call_args.kwargs["stream"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_range_response_preserves_partial_content_headers(self):
        upstream = FakeVideoResponse(
            [b"part"],
            {
                "Content-Type": "video/mp4; codecs=avc1",
                "Content-Length": "4",
                "Content-Range": "bytes 0-3/10",
                "Accept-Ranges": "bytes",
            },
            status_code=206,
        )
        response, get = self.request_proxy(
            upstream, headers={"Range": "bytes=0-3"}
        )

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.get_data(), b"part")
        self.assertEqual(response.mimetype, "video/mp4")
        self.assertEqual(response.headers["Content-Range"], "bytes 0-3/10")
        self.assertEqual(response.headers["Content-Length"], "4")
        self.assertEqual(response.headers["Accept-Ranges"], "bytes")
        self.assertEqual(
            response.headers["Access-Control-Expose-Headers"],
            "Content-Length, Content-Range, Accept-Ranges",
        )
        self.assertEqual(get.call_args.kwargs["headers"]["Range"], "bytes=0-3")
        self.assertTrue(upstream.closed)


if __name__ == "__main__":
    unittest.main()
