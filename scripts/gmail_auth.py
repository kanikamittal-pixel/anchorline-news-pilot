"""One-time: authorise the dedicated mailbox and print a refresh token. Sign in AS the mailbox when the browser opens.

Usage: GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... python scripts/gmail_auth.py
Uses the loopback flow with PKCE (Google "Desktop app" OAuth client). Prints GMAIL_REFRESH_TOKEN=... for your .env.
"""
import base64, hashlib, http.server, os, secrets, threading, urllib.parse, webbrowser
import httpx

SCOPE = "https://www.googleapis.com/auth/gmail.modify"
cid, secret = os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"]
verifier = secrets.token_urlsafe(64)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
state, got = secrets.token_urlsafe(16), {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        got.update({k: v[0] for k, v in q.items()})
        self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
        self.wfile.write(b"Authorised. You can close this tab.")
        threading.Thread(target=self.server.shutdown).start()
    def log_message(self, *a): pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
redirect = f"http://127.0.0.1:{srv.server_port}"
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE, "state": state,
    "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
print("Opening browser. If it does not open, visit:\n" + url); pass  # URL is opened by the operator in the right browser profile
srv.serve_forever()
assert got.get("state") == state and "code" in got, f"authorisation failed: {got}"
r = httpx.post("https://oauth2.googleapis.com/token", data={"client_id": cid, "client_secret": secret, "code": got["code"],
               "code_verifier": verifier, "redirect_uri": redirect, "grant_type": "authorization_code"})
r.raise_for_status()
print("\nAdd this to .env and to GitHub Actions secrets:\nGMAIL_REFRESH_TOKEN=" + r.json()["refresh_token"])
