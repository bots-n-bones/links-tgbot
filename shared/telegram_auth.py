"""Validate Telegram Login ID tokens against Telegram's public signing keys."""

import hashlib
import hmac
import time

import jwt
from jwt import PyJWKClient

LOGIN_MAX_AGE_SECONDS = 600
_jwks_client = PyJWKClient(
    "https://oauth.telegram.org/.well-known/jwks.json", timeout=5, lifespan=300
)


def verify_telegram_id_token(token: str, client_id: str, nonce: str) -> dict:
    # Never take algorithms or a key URL from untrusted token headers.
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
        raise jwt.InvalidTokenError("Unsupported signing key")
    key = _jwks_client.get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        key.key,
        algorithms=["RS256"],
        audience=client_id,
        issuer="https://oauth.telegram.org",
        options={"require": ["iss", "aud", "sub", "exp", "iat", "nonce"]},
    )
    received_nonce = claims["nonce"]
    if not isinstance(received_nonce, str) or not hmac.compare_digest(
        received_nonce.encode(), nonce.encode()
    ):
        raise jwt.InvalidTokenError("Invalid login nonce")
    telegram_id = claims.get("id", claims["sub"])
    if (
        isinstance(telegram_id, bool)
        or not isinstance(telegram_id, (int, str))
        or not str(telegram_id).isascii()
        or not str(telegram_id).isdigit()
        or not 0 < int(telegram_id) < 2**63
    ):
        raise jwt.InvalidTokenError("Invalid Telegram user ID")
    claims["id"] = int(telegram_id)
    return claims


def verify_telegram_legacy_login(data: dict, bot_token: str) -> dict:
    """Compatibility with Telegram auth servers returning signed profile data."""
    payload = dict(data)
    received_hash = payload.pop("hash")
    age = time.time() - payload["auth_date"]
    if not bot_token or not -30 <= age <= LOGIN_MAX_AGE_SECONDS:
        raise jwt.InvalidTokenError("Expired Telegram profile")
    check = "\n".join(f"{key}={payload[key]}" for key in sorted(payload))
    expected = hmac.new(
        hashlib.sha256(bot_token.encode()).digest(), check.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise jwt.InvalidTokenError("Invalid Telegram profile signature")
    return {
        "id": payload["id"],
        "name": " ".join(filter(None, [payload.get("first_name"), payload.get("last_name")])),
        "preferred_username": payload.get("username"),
        "picture": payload.get("photo_url"),
    }
