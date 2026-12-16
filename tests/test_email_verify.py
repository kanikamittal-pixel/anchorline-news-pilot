import base64
from email import message_from_string
import httpx
import pytest
from anchorline.email.gmail import Gmail
from anchorline.email.verify import verify_sender

GOOD_AR = "Authentication-Results: mx.google.com; dkim=pass header.i=@pg27.mesaschool.co header.s=sel; spf=pass smtp.mailfrom=squad_1@pg27.mesaschool.co; dmarc=pass header.from=pg27.mesaschool.co"


def mk(frm="Karthik <squad_1@pg27.mesaschool.co>", ar=GOOD_AR, extra=""):
    return message_from_string(f"{ar}\n{extra}From: {frm}\nSubject: hi\n\nraise threshold".strip("\n") if ar else f"{extra}From: {frm}\nSubject: hi\n\nx")


def test_accepts_allowed_sender_with_dkim_and_spf():
    assert verify_sender(mk()) == (True, "verified")


@pytest.mark.parametrize("frm", ["mranand@pg27.mesaschool.co", "Mr Anand <anand@anthropic.com>",
                                 "squad_1@pg27.mesaschool.co.evil.com", "squad_1@pg27.mesaschool.com"])
def test_rejects_other_senders_even_if_auth_passes(frm):
    assert not verify_sender(mk(frm))[0]


def test_display_name_spoof_rejected():
    assert not verify_sender(mk("squad_1@pg27.mesaschool.co <attacker@evil.com>"))[0]


def test_spf_fail_rejected():
    assert verify_sender(mk(ar=GOOD_AR.replace("spf=pass", "spf=fail")))[1] == "SPF did not pass"


def test_dkim_fail_or_none_rejected():
    assert not verify_sender(mk(ar=GOOD_AR.replace("dkim=pass", "dkim=fail")))[0]
    assert not verify_sender(mk(ar=GOOD_AR.replace("dkim=pass header.i=@pg27.mesaschool.co", "dkim=none")))[0]


def test_third_party_dkim_signature_does_not_vouch_for_spoofed_from():
    ar = GOOD_AR.replace("header.i=@pg27.mesaschool.co", "header.i=@evil.com")
    assert verify_sender(mk(ar=ar))[1] == "DKIM did not pass for the sender's domain"


def test_no_auth_results_rejected():
    assert not verify_sender(mk(ar=None))[0]


def test_injected_auth_results_from_untrusted_server_ignored():
    forged = GOOD_AR.replace("mx.google.com", "evil.example")
    assert not verify_sender(mk(ar=forged))[0]


def test_forged_header_below_ours_cannot_override():
    # our server's (failing) result is on top; the sender's forged "pass" sits beneath it and must be ignored
    top = GOOD_AR.replace("spf=pass", "spf=fail")
    m = mk(ar=top, extra=GOOD_AR.replace("mx.google.com", "evil.example") + "\n")
    assert not verify_sender(m)[0]


def test_duplicate_from_headers_rejected():
    m = mk(extra="From: attacker@evil.com\n")
    assert not verify_sender(m)[0]


def test_gmail_refresh_read_send_mark():
    calls = []
    raw = base64.urlsafe_b64encode(f"{GOOD_AR}\nFrom: squad_1@pg27.mesaschool.co\nSubject: s\n\nbody".encode()).decode().rstrip("=")
    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path))
        p = req.url.path
        if p == "/token": return httpx.Response(200, json={"access_token": "tok"})
        assert req.headers["authorization"] == "Bearer tok"
        if p.endswith("/messages") and req.method == "GET": return httpx.Response(200, json={"messages": [{"id": "m1"}]})
        if p.endswith("/messages/m1"): return httpx.Response(200, json={"raw": raw})
        if p.endswith("/modify"): return httpx.Response(200, json={})
        if p.endswith("/messages/send"): return httpx.Response(200, json={"id": "sent1"})
    g = Gmail("c", "s", "r", http=httpx.Client(transport=httpx.MockTransport(handler)))
    (gid, msg), = g.unread()
    assert gid == "m1" and verify_sender(msg)[0]
    g.mark_read("m1"); assert g.send("a@b.com", "subj", "txt") == "sent1"
    assert calls.count(("POST", "/token")) == 1          # token cached across calls


def test_gmail_requires_credentials():
    with pytest.raises(ValueError):
        Gmail("", "", "")
