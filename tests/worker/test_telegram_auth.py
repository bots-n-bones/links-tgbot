import time

import jwt
import pytest

from shared import telegram_auth
from tests.telegram_login_helpers import PUBLIC_JWK, signed_token


@pytest.fixture(autouse=True)
def signing_key(monkeypatch):
    monkeypatch.setattr(
        telegram_auth._jwks_client, "get_signing_key_from_jwt", lambda _: PUBLIC_JWK
    )


def test_valid_telegram_token():
    claims = telegram_auth.verify_telegram_id_token(signed_token(), "999999", "test-nonce")
    assert claims["id"] == 555555


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "other-bot"},
        {"iss": "https://attacker.invalid"},
        {"exp": int(time.time()) - 100},
        {"iat": int(time.time()) + 100},
        {"nonce": "other-browser"},
        {"id": -1},
        {"id": True},
        {"id": 1.2},
        {"id": "not-a-number"},
        {"id": 2**63},
        {"nonce": None},
        {"sub": None},
    ],
)
def test_invalid_claims_rejected(overrides):
    with pytest.raises(jwt.InvalidTokenError):
        telegram_auth.verify_telegram_id_token(signed_token(**overrides), "999999", "test-nonce")


def test_tampered_signature_rejected():
    token = signed_token()
    header, body, signature = token.split(".")
    # Alter the first signature byte, not unused base64 padding bits.
    signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(jwt.InvalidTokenError):
        telegram_auth.verify_telegram_id_token(
            f"{header}.{body}.{signature}", "999999", "test-nonce"
        )


def test_hmac_token_rejected():
    token = jwt.encode({"id": 555555}, "x" * 32, algorithm="HS256", headers={"kid": "test"})
    with pytest.raises(jwt.InvalidTokenError):
        telegram_auth.verify_telegram_id_token(token, "999999", "test-nonce")


def test_missing_nonce_rejected():
    claims = jwt.decode(signed_token(), options={"verify_signature": False})
    del claims["nonce"]
    from tests.telegram_login_helpers import PRIVATE_KEY

    token = jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"})
    with pytest.raises(jwt.InvalidTokenError):
        telegram_auth.verify_telegram_id_token(token, "999999", "test-nonce")


def test_subject_used_when_id_claim_is_absent():
    from tests.telegram_login_helpers import PRIVATE_KEY

    claims = jwt.decode(signed_token(), options={"verify_signature": False})
    del claims["id"]
    token = jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"})
    verified = telegram_auth.verify_telegram_id_token(token, "999999", "test-nonce")
    assert verified["id"] == int(claims["sub"])


def test_non_numeric_subject_without_id_is_rejected():
    from tests.telegram_login_helpers import PRIVATE_KEY

    claims = jwt.decode(signed_token(sub="not-a-telegram-id"), options={"verify_signature": False})
    del claims["id"]
    token = jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"})
    with pytest.raises(jwt.InvalidTokenError):
        telegram_auth.verify_telegram_id_token(token, "999999", "test-nonce")
