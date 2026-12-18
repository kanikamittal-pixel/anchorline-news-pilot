"""Gmail API transport via OAuth2 refresh token (no app password). Reads unread mail, sends, marks read.

Scope: gmail.modify. The refresh token is created once by scripts/gmail_auth.py and stored in env.
"""
from __future__ import annotations
import base64
import email
from email import policy
from email.message import EmailMessage, Message
import httpx

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://gmail.googleapis.com/gmail/v1/users/me"


class Gmail:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, http: httpx.Client | None = None):
        if not (client_id and client_secret and refresh_token):
            raise ValueError("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GMAIL_REFRESH_TOKEN are required")
        self.cid, self.secret, self.rt = client_id, client_secret, refresh_token
        self.http, self._tok = http or httpx.Client(timeout=30), None

    def _token(self) -> str:
        if not self._tok:
            r = self.http.post(TOKEN_URL, data={"client_id": self.cid, "client_secret": self.secret,
                                                "refresh_token": self.rt, "grant_type": "refresh_token"})
            r.raise_for_status(); self._tok = r.json()["access_token"]
        return self._tok

    def _req(self, method: str, path: str, **kw):
        r = self.http.request(method, f"{API}/{path}", headers={"Authorization": f"Bearer {self._token()}"}, **kw)
        r.raise_for_status(); return r.json() if r.content else {}

    def unread(self, limit: int = 25, query: str = "in:inbox is:unread") -> list[tuple[str, Message]]:
        """[(gmail_id, parsed message)] for unread inbox mail matching `query`, headers intact (incl. Authentication-Results)."""
        ids = self._req("GET", "messages", params={"q": query, "maxResults": limit}).get("messages", [])
        out = []
        for m in ids:
            raw = self._req("GET", f"messages/{m['id']}", params={"format": "raw"})["raw"]
            out.append((m["id"], email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)), policy=policy.default)))
        return out

    def mark_read(self, gmail_id: str):
        self._req("POST", f"messages/{gmail_id}/modify", json={"removeLabelIds": ["UNREAD"]})

    def send(self, to: str, subject: str, text: str, html: str | None = None, in_reply_to: str | None = None, thread_id: str | None = None) -> str:
        m = EmailMessage(); m["To"], m["Subject"] = to, subject
        if in_reply_to:
            m["In-Reply-To"] = m["References"] = in_reply_to
        m.set_content(text)
        if html:
            m.add_alternative(html, subtype="html")
        raw = base64.urlsafe_b64encode(m.as_bytes()).decode()
        body = {"raw": raw, **({"threadId": thread_id} if thread_id else {})}      # threadId keeps a reply in the original conversation
        return self._req("POST", "messages/send", json=body)["id"]

    def thread_of(self, gmail_id: str) -> str | None:
        return self._req("GET", f"messages/{gmail_id}", params={"format": "minimal"}).get("threadId")


def body_text(msg: Message) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    return (part.get_content() if part else "")[:20000]
