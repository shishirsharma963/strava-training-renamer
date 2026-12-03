#!/usr/bin/env python3
"""One-time helper to obtain a Strava refresh token with activity:write scope."""

from __future__ import annotations

import argparse
import getpass
import http.server
import json
import os
import secrets
import sys
import urllib.parse
import urllib.request

REDIRECT_URI = "http://localhost:8765/callback"
SCOPES = "activity:read_all,activity:write"
TOKEN_URL = "https://www.strava.com/oauth/token"


def exchange_code(client_id: str, client_secret: str, code: str) -> dict:
    payload = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Obtain a Strava OAuth refresh token.")
    parser.add_argument(
        "--token-only",
        action="store_true",
        help="Print only the refresh token to stdout (prompts go to stderr).",
    )
    args = parser.parse_args()
    out = sys.stderr if args.token_only else sys.stdout

    client_id = os.getenv("STRAVA_CLIENT_ID", "").strip()
    if not client_id:
        print("Strava Client ID: ", end="", file=out, flush=True)
        client_id = input().strip()

    client_secret = os.getenv("STRAVA_CLIENT_SECRET", "").strip()
    if not client_secret:
        client_secret = getpass.getpass("Strava Client Secret (hidden): ").strip()

    state = secrets.token_urlsafe(16)
    auth_url = (
        "https://www.strava.com/oauth/authorize?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "approval_prompt": "force",
                "scope": SCOPES,
                "state": state,
            }
        )
    )
    print("\n1. Open this URL in your browser and click Authorize:\n", file=out)
    print(f"   {auth_url}\n", file=out)
    print("2. Waiting for callback on http://localhost:8765/callback ...", file=out)

    captured: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            got_state = params.get("state", [""])[0]
            if "code" in params and secrets.compare_digest(got_state, state):
                captured["code"] = params["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<h2>Strava authorized! You can close this tab and return to your terminal.</h2>"
                )
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Invalid or missing OAuth state/code.")

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

    server = http.server.HTTPServer(("127.0.0.1", 8765), Handler)
    server.handle_request()
    server.server_close()

    code = captured.get("code")
    if not code:
        print("Failed to capture authorization code.", file=sys.stderr)
        return 1

    token_data = exchange_code(client_id, client_secret, code)
    refresh_token = token_data.get("refresh_token", "")
    if not refresh_token:
        print("No refresh_token returned by Strava.", file=sys.stderr)
        return 1

    if args.token_only:
        print(refresh_token)
    else:
        print("\nSuccess! Save this value as GitHub Secret STRAVA_REFRESH_TOKEN:\n")
        print(f"  STRAVA_REFRESH_TOKEN={refresh_token}")
        print(f"  Granted scopes: {SCOPES}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
