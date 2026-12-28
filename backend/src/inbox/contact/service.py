"""Contact form business rules.

Every anti-abuse check here fails *silently* — the caller always sees success. This is a
deliberate trade documented in .docs/plan/03-security.md: telling a bot which check it hit
only helps it get past the next one. The cost is that a genuine sender who trips a false
positive (a shared office IP that used up its rate-limit window, say) will not be told why
their message did not arrive. That trade only makes sense because this is a low-volume
personal contact form, not a support channel someone depends on.

Field-level problems (missing name, message too long) are the one case that stays honest —
those are FastAPI/Pydantic validation errors on the request body, raised before this
service ever runs, and a real visitor benefits from being told to fix them.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from kernel.errors import RateLimitedError
from kernel.timestamps import now_iso
from shared.generated import ContactMessage
from src.inbox.contact.app_check import verify_app_check
from src.inbox.contact.rate_limit import RateLimiter
from src.inbox.contact.repository import NewMessageRepository
from src.inbox.contact.spam import score_spam

# The schema's limits (contact-message.schema.json). Both values come from request headers, which
# can be any length; the visitor can't fix them, so they are cut rather than refused.
_MAX_IP = 45
_MAX_USER_AGENT = 500

_RETENTION = timedelta(days=730)  # 2 years — matches the schema's TTL field and the ADR


class ContactService:
    def __init__(
        self,
        repo: NewMessageRepository | None = None,
        limiter: RateLimiter | None = None,
    ) -> None:
        self._repo = repo if repo is not None else NewMessageRepository()
        self._limiter = limiter if limiter is not None else RateLimiter(self._repo.db)

    def submit(
        self,
        *,
        name: str,
        email: str,
        message: str,
        ip: str,
        user_agent: str,
        subject: str | None = None,
        honeypot: str = "",
        app_check_token: str = "",
    ) -> None:
        if honeypot:
            return  # a real visitor never fills this field; a bot's form-filler always does

        # App Check before the rate limiter: counting unverified requests would let anyone
        # exhaust the global window with a loop of curl calls and silently block every
        # real visitor for the rest of the hour.
        if not verify_app_check(app_check_token):
            return

        ip = ip[:_MAX_IP]
        try:
            self._limiter.check(scope="contact_ip", identifier=ip, limit=3, window_seconds=3600)
            self._limiter.check(
                scope="contact_global", identifier="all", limit=20, window_seconds=3600
            )
        except RateLimitedError:
            return

        now = datetime.now(UTC)
        entry = ContactMessage(
            name=name,
            email=email,
            subject=subject,
            message=message,
            ip=ip,
            userAgent=user_agent[:_MAX_USER_AGENT],
            spamScore=score_spam(message),
            read=False,
            replied=False,
            createdAt=now_iso(),  # type: ignore[arg-type]
            expiresAt=(now + _RETENTION).isoformat(),  # type: ignore[arg-type]
        )
        self._repo.create(entry)
