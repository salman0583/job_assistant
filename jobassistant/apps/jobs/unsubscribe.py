"""
One-click unsubscribe, the way every legitimate mailing system does it: a
signed, expiring token embedded in the email footer link. No login required
to unsubscribe (the whole point is it should be one click), but the token is
cryptographically tied to that one user and can't be forged or reused for
someone else's account.
"""
from django.conf import settings
from django.core import signing
from django.urls import reverse

SIGNING_SALT = "job-assistant-unsubscribe"
TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24 * 30  # 30 days


def generate_unsubscribe_token(user) -> str:
    return signing.dumps({"user_id": user.id}, salt=SIGNING_SALT)


def build_unsubscribe_url(user) -> str:
    token = generate_unsubscribe_token(user)
    return settings.SITE_URL.rstrip("/") + reverse("unsubscribe", kwargs={"token": token})


def verify_unsubscribe_token(token: str):
    """Returns the user_id if valid, or raises signing.BadSignature / SignatureExpired."""
    data = signing.loads(token, salt=SIGNING_SALT, max_age=TOKEN_MAX_AGE_SECONDS)
    return data["user_id"]
