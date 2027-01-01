"""Access tokens are verified locally against Supabase's published signing keys.

The network is faked: ``httpx.Client`` inside ``utils.jwt`` answers the JWKS
address with our test keys and the user endpoint with a fixed user, and records
every URL it was asked for. Supabase signs with ES256 (EC keys); RSA keys must
work too.
"""

from __future__ import annotations

import time
import threading
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from fastapi.testclient import TestClient

import utils.jwt as jwt_module
from main import app

SUPABASE = "http://supabase.test"
JWKS_URL = f"{SUPABASE}/auth/v1/.well-known/jwks.json"
USER_URL = f"{SUPABASE}/auth/v1/user"

EC_KEY = ec.generate_private_key(ec.SECP256R1())
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_EC_KEY = ec.generate_private_key(ec.SECP256R1())


def _jwk(private_key, kid: str, alg: str) -> dict:
    algorithm = jwt.algorithms.ECAlgorithm if alg == "ES256" else jwt.algorithms.RSAAlgorithm
    key = algorithm.to_jwk(private_key.public_key(), as_dict=True)
    return {**key, "kid": kid, "alg": alg, "use": "sig"}


JWKS = {"keys": [_jwk(EC_KEY, "ec-1", "ES256"), _jwk(RSA_KEY, "rsa-1", "RS256")]}


def token(sub="u-1", *, key=EC_KEY, kid="ec-1", alg="ES256", expires_in=3600, **claims) -> str:
    payload = {"sub": sub, "exp": int(time.time()) + expires_in, "aud": "authenticated", **claims}
    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload, key, algorithm=alg, headers=headers)


class FakeNetwork:
    def __init__(self):
        self.calls: list[str] = []
        self.jwks_status = 200
        self.user_status: int | None = 200  # None: the connection fails
        self.user_id = "u-from-supabase"

    def client(self, *args, **kwargs):
        network = self

        class _Client:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def get(self, url, headers=None):
                network.calls.append(url)
                if url == JWKS_URL:
                    return _Response(network.jwks_status, JWKS)
                if url == USER_URL:
                    if network.user_status is None:
                        raise ConnectionError("no route to host")
                    return _Response(network.user_status, {"id": network.user_id})
                return _Response(404, {})

        return _Client()


class _Response:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture
def network(monkeypatch):
    fake = FakeNetwork()
    monkeypatch.setattr(jwt_module.httpx, "Client", fake.client)
    monkeypatch.setattr(jwt_module, "_supabase_url", lambda: SUPABASE)
    jwt_module.reset_caches()
    yield fake
    jwt_module.reset_caches()


def test_an_es256_token_is_verified_without_asking_supabase(network):
    assert jwt_module.extract_user_id(token("u-1")) == "u-1"
    assert network.calls == [JWKS_URL]


def test_keys_are_fetched_once_for_many_tokens(network):
    for sub in ("u-1", "u-2", "u-3"):
        assert jwt_module.extract_user_id(token(sub)) == sub
    assert network.calls == [JWKS_URL]


def test_an_rs256_token_is_verified_too(network):
    assert jwt_module.extract_user_id(token("u-rsa", key=RSA_KEY, kid="rsa-1", alg="RS256")) == "u-rsa"
    assert USER_URL not in network.calls


def test_a_forged_signature_is_rejected_without_asking_supabase(network):
    with pytest.raises(jwt_module.JWTError):
        jwt_module.extract_user_id(token("u-evil", key=OTHER_EC_KEY))
    assert USER_URL not in network.calls


def test_an_expired_token_is_rejected_without_asking_supabase(network):
    with pytest.raises(jwt_module.JWTError):
        jwt_module.extract_user_id(token("u-1", expires_in=-60))
    assert USER_URL not in network.calls


def test_the_algorithm_comes_from_the_key_not_the_token(network):
    # An HS256 token claiming the EC key's kid must not be checked with HS256.
    forged = jwt.encode({"sub": "u-evil", "exp": int(time.time()) + 3600}, "guessable-secret", algorithm="HS256", headers={"kid": "ec-1"})
    with pytest.raises(jwt_module.JWTError):
        jwt_module.extract_user_id(forged)
    assert USER_URL not in network.calls


def test_a_token_without_a_key_id_is_checked_by_supabase(network):
    legacy = jwt.encode({"sub": "u-legacy", "exp": int(time.time()) + 3600}, "project-secret", algorithm="HS256")
    assert jwt_module.extract_user_id(legacy) == "u-from-supabase"
    assert network.calls == [USER_URL]


def test_when_keys_cannot_be_fetched_supabase_checks_and_the_failure_is_remembered(network):
    network.jwks_status = 500
    assert jwt_module.extract_user_id(token("u-1")) == "u-from-supabase"
    assert jwt_module.extract_user_id(token("u-2")) == "u-from-supabase"
    assert network.calls.count(JWKS_URL) == 1
    assert network.calls.count(USER_URL) == 2


@pytest.mark.parametrize("path", ["/profile/me", "/attendance/me"])
@pytest.mark.parametrize(("user_status", "expected"), [(None, 503), (502, 503), (429, 503), (401, 401), (403, 401)])
def test_an_outage_is_503_and_only_a_refused_token_is_401(network, path, user_status, expected):
    network.jwks_status = 500
    network.user_status = user_status
    response = TestClient(app).get(path, headers={"Authorization": f"Bearer {token('u-1')}"})
    assert response.status_code == expected


def test_an_unknown_key_id_refetches_the_keys_once(network):
    jwt_module.extract_user_id(token("u-1"))
    rotated = token("u-2", kid="ec-new")
    assert jwt_module.extract_user_id(rotated) == "u-from-supabase"
    assert jwt_module.extract_user_id(token("u-3", kid="ec-other")) == "u-from-supabase"
    assert network.calls.count(JWKS_URL) == 2


def test_a_cached_token_is_not_accepted_after_it_expires(network):
    short = token("u-1", expires_in=1)
    assert jwt_module.extract_user_id(short) == "u-1"
    time.sleep(1.2)
    with pytest.raises(jwt_module.JWTError):
        jwt_module.extract_user_id(short)


def test_the_token_cache_is_bounded(network, monkeypatch):
    monkeypatch.setattr(jwt_module, "_USER_ID_CACHE_MAX", 3)
    for i in range(6):
        jwt_module.extract_user_id(token(f"u-{i}"))
    assert len(jwt_module._USER_ID_CACHE) <= 3

def test_jwks_fetch_does_not_hold_shared_lock(network, monkeypatch):
    fetch_started = threading.Event()
    allow_fetch_to_finish = threading.Event()
    results = []
    errors = []

    class BlockingClient:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, headers=None):
            fetch_started.set()

            if not allow_fetch_to_finish.wait(timeout=5):
                raise TimeoutError("Test did not release the JWKS fetch")

            return _Response(200, JWKS)

    monkeypatch.setattr(
        jwt_module.httpx,
        "Client",
        lambda *args, **kwargs: BlockingClient(),
    )

    def fetch_key():
        try:
            results.append(jwt_module._key_for("ec-1"))
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=fetch_key)
    worker.start()

    try:
        assert fetch_started.wait(timeout=2), "JWKS fetch did not start"

        # Another thread must be able to acquire the shared lock
        # while the HTTP request is still waiting.
        acquired = jwt_module._lock.acquire(timeout=1)
        assert acquired, "JWKS fetch is holding the shared lock"

        if acquired:
            jwt_module._lock.release()

    finally:
        allow_fetch_to_finish.set()
        worker.join(timeout=5)

    assert not worker.is_alive(), "JWKS fetch thread did not finish"
    assert not errors
    assert len(results) == 1
    assert results[0].algorithm_name == "ES256"
