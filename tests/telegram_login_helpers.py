"""Offline Telegram signing keys shared by authentication and dashboard tests."""

import json
import re
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_JWK = jwt.PyJWK.from_dict(
    {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(PRIVATE_KEY.public_key())), "kid": "test"}
)


def signed_token(nonce="test-nonce", **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://oauth.telegram.org",
        "aud": "999999",
        "sub": "555555",
        "id": 555555,
        "iat": now,
        "exp": now + 300,
        "nonce": nonce,
        "name": "Ada",
        "preferred_username": "ada_lovelace",
    }
    claims.update(overrides)
    return jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"})


def login_config(client):
    page = client.get("/login")
    match = re.search(
        r'<script id="telegram-login-config" type="application/json">(.*?)</script>', page.text
    )
    assert match, "Login configuration missing"
    return json.loads(match.group(1))


def login(client, **claims):
    config = login_config(client)
    return client.post(
        "/login/callback", json={"id_token": signed_token(config["nonce"], **claims)}
    )
