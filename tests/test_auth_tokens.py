"""TokenVerifier: real RS256 tokens signed with a throwaway key; JWKS served in memory."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from api.deps import TokenError, TokenVerifier

ISS = "http://localhost:8180/realms/deraah"
AUD = "balady-api"


def _key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


SIGNING_KEY = _key()
OTHER_KEY = _key()


class MemoryJWKS:
    """Stands in for jwt.PyJWKClient: knows one key id."""

    def __init__(self, key: rsa.RSAPrivateKey, kid: str = "k1", fail: bool = False) -> None:
        jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
        self.key = jwt.PyJWK.from_dict({**jwk, "kid": kid, "alg": "RS256", "use": "sig"})
        self.kid = kid
        self.fail = fail

    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK:
        if self.fail:
            raise jwt.PyJWKClientConnectionError("connection refused")
        if jwt.get_unverified_header(token).get("kid") != self.kid:
            raise jwt.PyJWKClientError("Unable to find a signing key that matches")
        return self.key


def _claims(**over: object) -> dict:
    now = int(time.time())
    base = {"iss": ISS, "aud": AUD, "sub": "kc-1", "iat": now, "exp": now + 300,
            "typ": "Bearer", "email": "a@deraah.test", "email_verified": True}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def _token(key: rsa.RSAPrivateKey = SIGNING_KEY, kid: str = "k1", **over: object) -> str:
    return jwt.encode(_claims(**over), key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def verifier() -> TokenVerifier:
    return TokenVerifier(ISS, AUD, "unused", jwks_client=MemoryJWKS(SIGNING_KEY))


def test_valid_token(verifier: TokenVerifier) -> None:
    assert verifier.verify(_token())["sub"] == "kc-1"


def test_keycloak_audience_list_is_accepted(verifier: TokenVerifier) -> None:
    assert verifier.verify(_token(aud=["balady-api", "account"]))["sub"] == "kc-1"


@pytest.mark.parametrize("over", [
    {"aud": "account"},                               # token for another client
    {"iss": "http://evil.example/realms/deraah"},     # another issuer
    {"exp": int(time.time()) - 120},                  # expired (beyond leeway)
    {"sub": None},                                    # required claim missing
    {"typ": "ID"},                                    # ID token, not an access token
    {"typ": "Refresh"},
])
def test_rejected_claims(verifier: TokenVerifier, over: dict) -> None:
    with pytest.raises(TokenError) as e:
        verifier.verify(_token(**over))
    assert e.value.status == 401


def test_signature_from_another_key_is_rejected(verifier: TokenVerifier) -> None:
    with pytest.raises(TokenError):
        verifier.verify(_token(key=OTHER_KEY))


def test_unknown_key_id_is_rejected(verifier: TokenVerifier) -> None:
    with pytest.raises(TokenError):
        verifier.verify(_token(kid="other"))


def test_hs256_token_is_rejected(verifier: TokenVerifier) -> None:
    """Algorithm confusion: only RS256 is accepted, whatever the HMAC secret."""
    forged = jwt.encode(_claims(), "x" * 32, algorithm="HS256", headers={"kid": "k1"})
    with pytest.raises(TokenError):
        verifier.verify(forged)


def test_unsigned_token_is_rejected(verifier: TokenVerifier) -> None:
    forged = jwt.encode(_claims(), None, algorithm="none", headers={"kid": "k1"})
    with pytest.raises(TokenError):
        verifier.verify(forged)


def test_garbage_is_rejected(verifier: TokenVerifier) -> None:
    with pytest.raises(TokenError):
        verifier.verify("not-a-jwt")


def test_unreachable_keycloak_is_503() -> None:
    v = TokenVerifier(ISS, AUD, "unused", jwks_client=MemoryJWKS(SIGNING_KEY, fail=True))
    with pytest.raises(TokenError) as e:
        v.verify(_token())
    assert e.value.status == 503
