"""Inbound sender verification: act ONLY on mail From the allowed address with DKIM and SPF both passing.

Trust only the Authentication-Results header added by OUR receiving server (Gmail's authserv-id),
never one a sender could have injected lower in the header chain. DKIM must be signed by the
From domain, so a third party's valid signature cannot vouch for a spoofed From.
"""
from __future__ import annotations
import re
from email.message import Message
from email.utils import parseaddr

ALLOWED_SENDER = "squad_1@pg27.mesaschool.co"
TRUSTED_AUTHSERV = ("mx.google.com",)


def _our_auth_results(msg: Message) -> str | None:
    for h in msg.get_all("Authentication-Results") or []:      # topmost first = added last = by our server
        first = h.strip().split(";", 1)[0].strip().lower()
        if first in TRUSTED_AUTHSERV:
            return h
    return None


def verify_sender(msg: Message, allowed: str = ALLOWED_SENDER) -> tuple[bool, str]:
    addrs = msg.get_all("From") or []
    if len(addrs) != 1:
        return False, "missing or multiple From headers"
    addr = parseaddr(addrs[0])[1].strip().lower()
    if addr != allowed.lower():
        return False, f"sender {addr or '?'} is not the allowed sender"
    ar = _our_auth_results(msg)
    if not ar:
        return False, "no Authentication-Results from receiving server"
    low = ar.lower()
    domain = allowed.split("@", 1)[1].lower()
    dkim_ok = any(re.search(rf"header\.(?:d|i)=@?(?:[\w.-]*\.)?{re.escape(domain)}\b", seg)
                  for seg in re.split(r";\s*", low) if re.match(r"\s*dkim=pass\b", seg))
    spf_ok = bool(re.search(r"(?:^|;)\s*spf=pass\b", low))
    if not dkim_ok:
        return False, "DKIM did not pass for the sender's domain"
    if not spf_ok:
        return False, "SPF did not pass"
    return True, "verified"
