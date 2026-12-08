#!/usr/bin/env python3
"""
One-time Google Drive authorization for receipt archival (REQ-204).

Prints the GDRIVE_REFRESH_TOKEN to put in .env, for an office Google account
(free 15 GB). The token only grants the "drive.file" scope: Liquidio can see and
manage the files it creates, nothing else in the account.

Before running:
  1. Google Cloud Console -> create a project -> enable the "Google Drive API".
  2. OAuth consent screen (Google Auth Platform) -> External. Then set Publishing status to
     "In production": while the app is in "Testing", Google expires refresh tokens after 7 days
     and receipt archiving would stop. drive.file is a non-sensitive scope, so no Google review
     is needed (the sign-in page may say the app is unverified; continue with the office account).
  3. Credentials -> Create credentials -> OAuth client ID -> "Desktop app".
  4. Put GDRIVE_CLIENT_ID and GDRIVE_CLIENT_SECRET in .env (or pass --client-id / --client-secret).

Run:  .venv/bin/python scripts/gdrive_authorize.py
Then set STORAGE_MODE=drive and the printed GDRIVE_REFRESH_TOKEN in .env, and restart the server.
"""
import argparse
import base64
import hashlib
import http.server
import os
import secrets
import sys
import urllib.parse
import webbrowser

import httpx

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/drive.file"


def main():
    from backend.app.core.config import settings

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client-id", default=settings.GDRIVE_CLIENT_ID)
    ap.add_argument("--client-secret", default=settings.GDRIVE_CLIENT_SECRET)
    args = ap.parse_args()
    if not args.client_id or not args.client_secret:
        sys.exit("Set GDRIVE_CLIENT_ID and GDRIVE_CLIENT_SECRET in .env or pass --client-id/--client-secret.")

    state = secrets.token_urlsafe(16)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = query.get("code", [None])[0]
            result["state"] = query.get("state", [None])[0]
            result["error"] = query.get("error", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Liquidio: authorization received. You can close this tab and return to the terminal.")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": args.client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    print("Opening the Google sign-in page. If it does not open, visit:\n\n" + url + "\n")
    webbrowser.open(url)
    server.handle_request()
    server.server_close()

    if result.get("error"):
        sys.exit(f"Authorization refused: {result['error']}")
    if result.get("state") != state or not result.get("code"):
        sys.exit("Authorization failed: missing code or state mismatch.")

    resp = httpx.post(TOKEN_URL, data={
        "code": result["code"],
        "client_id": args.client_id,
        "client_secret": args.client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }, timeout=30)
    if resp.status_code != 200:
        sys.exit(f"Token exchange failed ({resp.status_code}): {resp.text[:300]}")
    refresh = resp.json().get("refresh_token")
    if not refresh:
        sys.exit("Google returned no refresh token; remove Liquidio's access at myaccount.google.com/permissions and retry.")

    print("Add these lines to .env, then restart the server:\n")
    print("STORAGE_MODE=drive")
    print(f"GDRIVE_REFRESH_TOKEN={refresh}")


if __name__ == "__main__":
    main()
