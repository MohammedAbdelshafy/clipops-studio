#!/usr/bin/env python3
"""Stdlib HTTP smoke test for the ClipOps studio (no Playwright needed).

Boots DeskServer on an ephemeral loopback port with a temp project root and
exercises the real session/CSRF flow: index, app.js, session, projects,
health + instruction-plan tools, and a rejected cross-site request.
This complements (does not replace) tools/test_studio_browser.py, which
needs Playwright + Chromium for real rendering/media checks.

Run: python3 tools/smoke_studio_http.py   (exit 0 = pass)
"""
from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pilot  # noqa: E402
from studio import DeskServer  # noqa: E402


def _request(port, method, path, *, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, dict(resp.getheaders()), data


def run_smoke():
    checks = []
    with tempfile.TemporaryDirectory(prefix="clipops-smoke-") as tmp:
        server = DeskServer(0, Path(tmp), pilot)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, headers, body = _request(port, "GET", "/")
            assert status == 200 and b"ClipOps" in body, status
            cookie = headers["Set-Cookie"].split(";")[0]
            checks.append("GET / serves studio + session cookie")

            status, _, body = _request(port, "GET", "/app.js")
            assert status == 200 and b"instruction-plan" in body, status
            checks.append("GET /app.js includes instruction-plan tool")

            auth = {"Cookie": cookie}
            status, _, body = _request(port, "GET", "/api/session",
                                       headers=auth)
            session = json.loads(body)
            assert status == 200 and session["csrf"], status
            checks.append("GET /api/session returns CSRF token")

            status, _, body = _request(port, "GET", "/api/projects",
                                       headers=auth)
            assert status == 200 and json.loads(body) == [], status
            checks.append("GET /api/projects empty on fresh root")

            post = {**auth, "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                    "X-ClipOps-CSRF": session["csrf"]}
            status, _, body = _request(
                port, "POST", "/api/tools/instruction-plan",
                body=json.dumps({"instruction":
                                 "Find the strongest 10 moments, 30-60 "
                                 "second vertical clips, Arabic captions, "
                                 "export approved clips"}).encode(),
                headers=post)
            plan = json.loads(body)
            assert status == 200, (status, body[:200])
            ops = [o["op"] for o in plan["result"]["operations"]]
            assert ops == ["discover_clips", "duration_range",
                           "aspect_ratio", "captions", "export"], ops
            checks.append("POST instruction-plan returns structured ops")

            status, _, _ = _request(
                port, "GET", "/api/projects",
                headers={**auth, "Sec-Fetch-Site": "cross-site"})
            assert status == 403, status
            checks.append("cross-site request rejected (403)")

            status, _, _ = _request(port, "GET", "/api/projects")
            assert status == 403, status
            checks.append("unauthenticated API request rejected (403)")
        finally:
            server.shutdown()
            server.server_close()
    return checks


def main():
    checks = run_smoke()
    for check in checks:
        print(f"PASS {check}")
    print(f"SMOKE OK ({len(checks)} checks, stdlib HTTP; "
          "real-browser rendering not covered)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
