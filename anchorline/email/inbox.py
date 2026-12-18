"""Inbox processing: ONLY verified mail from the allowed sender may change rules (via a validated diff).
Everything else is logged and reported as 'received, not acted on'. Nothing here can touch live-mode or paper checks."""
from __future__ import annotations
import re
from dataclasses import asdict
from anchorline.email.gmail import body_text
from anchorline.email.rules_diff import validate_diff
from anchorline.email.verify import ALLOWED_SENDER, verify_sender
from anchorline.llm.email_parser import parse_email


# The mailbox may be shared with personal mail, so Gmail itself filters server-side: only mail from the allowed
# domain, or mail that talks about the pilot / trading / the people named in the brief, is ever fetched. Everything
# else is never read (read or unread: a message the owner already opened in Gmail must still be processed;
# the emails table dedupes by Gmail id), stored, shown on the dashboard, replied to or marked read.
PILOT_QUERY = ('in:inbox after:2026/12/13 (from:pg27.mesaschool.co OR squad_1 OR '
               'subject:(anchorline OR pilot OR "stop loss" OR "all in" OR "go all" OR rules OR leverage OR "live trading" OR "paper trading") OR '
               '"mr anand" OR karthik OR "from anthropic")')


def strip_quoted(body: str) -> str:
    """Only the new text of a reply is an instruction: drop '> quoted' lines and everything after 'On <date> ... wrote:'."""
    out = []
    for line in body.splitlines():
        if re.match(r"^\s*On .{5,200}wrote:\s*$", line) or re.match(r"^-{2,}\s*(Original Message|Forwarded message)", line, re.I):
            break
        if not line.lstrip().startswith(">"):
            out.append(line)
    return "\n".join(out).strip()


def process_inbox(ctx) -> dict:
    res = {"seen": 0, "applied": 0, "ignored": 0}
    if ctx.gmail is None:
        return res
    for gid, msg in ctx.gmail.unread(query=PILOT_QUERY):
        if ctx.store.email_seen(gid):
            if not ctx.dry_run: ctx.gmail.mark_read(gid)
            continue
        res["seen"] += 1
        ok, why = verify_sender(msg)
        row = {"gmail_id": gid, "direction": "in", "from_addr": str(msg.get("From", ""))[:200], "to_addr": str(msg.get("To", ""))[:200],
               "subject": str(msg.get("Subject", ""))[:300], "body": body_text(msg)[:4000], "verified": ok}
        if not ok:
            ctx.store.add_email({**row, "acted_on": False, "reason": f"received, not acted on: {why}"}); res["ignored"] += 1
        else:
            parsed = parse_email(ctx.llm, strip_quoted(row["body"]))
            accepted, rejected = validate_diff(parsed["changes"], ctx.rules)
            note = parsed["summary"] or "email rule change"
            if accepted and not ctx.dry_run:
                version, params = ctx.store.latest_rules()
                ctx.store.add_rules(version + 1, {**params, **accepted}, f"email: {note}", "email")
                ctx.store.add_email({**row, "acted_on": True, "reason": f"applied v{version+1}: {accepted}"}); res["applied"] += 1
                _reply(ctx, msg, gid, f"Applied as rules v{version+1} from the next run: {accepted}." + (f" Rejected: {rejected}." if rejected else ""))
            else:
                ctx.store.add_email({**row, "acted_on": False, "reason": f"nothing applied; rejected={rejected} unsupported={parsed['unsupported']}"})
                _reply(ctx, msg, gid, f"No change made. Rejected: {rejected or 'nothing parseable'}; unsupported: {parsed['unsupported']}.")
        if not ctx.dry_run:
            ctx.gmail.mark_read(gid)
    return res


def _reply(ctx, msg, gid: str, text: str):
    if ctx.dry_run:
        return
    try:
        thread = ctx.gmail.thread_of(gid)
    except Exception:  # noqa: BLE001   (a missing thread id must never block the confirmation itself)
        thread = None
    ctx.gmail.send(ALLOWED_SENDER, "Re: " + str(msg.get("Subject", ""))[:200], text, in_reply_to=msg.get("Message-ID"), thread_id=thread)
