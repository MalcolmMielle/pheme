"""Tests for HTTP Signature signing and verification."""

import unittest

from app.activitypub.signing import generate_keypair, sign_request, verify_signature


class TestKeypairGeneration(unittest.TestCase):
    def test_generate_keypair_returns_pem_strings(self):
        priv, pub = generate_keypair()
        assert isinstance(priv, str)
        assert isinstance(pub, str)
        assert "BEGIN PRIVATE KEY" in priv
        assert "BEGIN PUBLIC KEY" in pub

    def test_generate_keypair_unique(self):
        priv1, pub1 = generate_keypair()
        priv2, pub2 = generate_keypair()
        assert priv1 != priv2
        assert pub1 != pub2


class TestSignAndVerify(unittest.TestCase):
    def test_sign_and_verify_roundtrip(self):
        priv, pub = generate_keypair()
        body = b'{"type":"Create","actor":"https://example.com/actor/alice"}'
        url = "https://remote.example.com/actor/bob/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
        )

        assert "Date" in headers
        assert "Digest" in headers
        assert "Signature" in headers
        assert "rsa-sha256" in headers["Signature"]
        assert "keyId=" in headers["Signature"]

        # Verify with the public key
        ok = verify_signature(
            method="POST",
            path="/actor/bob/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is True

    def test_verify_fails_with_wrong_key(self):
        priv1, _pub1 = generate_keypair()
        _priv2, pub2 = generate_keypair()
        body = b'{"type":"Create"}'
        url = "https://remote.example.com/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv1,
        )

        ok = verify_signature(
            method="POST",
            path="/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub2,
            body=body,
        )
        assert ok is False

    def test_verify_fails_with_missing_headers(self):
        _priv, pub = generate_keypair()
        ok = verify_signature(
            method="POST",
            path="/inbox",
            headers={},
            public_key_pem=pub,
        )
        assert ok is False

    def test_verify_fails_with_tampered_path(self):
        priv, pub = generate_keypair()
        body = b'{"type":"Create"}'
        url = "https://remote.example.com/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
        )

        # Verify with a different path
        ok = verify_signature(
            method="POST",
            path="/different-path",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is False

    def test_sign_includes_query_string_in_path(self):
        priv, pub = generate_keypair()
        body = b"{}"
        url = "https://remote.example.com/inbox?foo=bar"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
        )

        ok = verify_signature(
            method="POST",
            path="/inbox?foo=bar",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is True

    def test_sign_includes_non_default_port_in_host(self):
        """The signed Host header must match what the HTTP client sends.

        Servers on non-standard ports (e.g. the two-instance federation
        smoke test on 8000/8001) send `Host: host:port` — the signature
        has to cover the port too, or verification fails.
        """
        priv, pub = generate_keypair()
        body = b'{"type":"Create"}'
        url = "http://localhost:8001/actor/bob/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="http://localhost:8000/actor/alice#main-key",
            private_key_pem=priv,
        )

        ok = verify_signature(
            method="POST",
            path="/actor/bob/inbox",
            headers={
                "host": "localhost:8001",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is True

    def test_verify_fails_with_tampered_body(self):
        """The Digest must match the actual body — a swapped payload with a
        captured signature+digest must be rejected."""
        priv, pub = generate_keypair()
        body = b'{"type":"Create"}'
        url = "https://remote.example.com/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
        )

        ok = verify_signature(
            method="POST",
            path="/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=b'{"type":"Delete"}',
        )
        assert ok is False

    def test_verify_fails_with_stale_date(self):
        """A correctly signed request with an old Date is a replay — reject."""
        from datetime import datetime as real_datetime
        from datetime import timedelta, timezone as real_timezone
        from unittest import mock

        import app.activitypub.signing as signing

        priv, pub = generate_keypair()
        body = b'{"type":"Create"}'
        url = "https://remote.example.com/inbox"
        old = real_datetime.now(real_timezone.utc) - timedelta(days=2)

        class FakeDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return old if tz is None else old.astimezone(tz)

        with mock.patch.object(signing, "datetime", FakeDateTime):
            headers = sign_request(
                method="POST",
                url=url,
                body=body,
                key_id="https://example.com/actor/alice#main-key",
                private_key_pem=priv,
            )

        ok = verify_signature(
            method="POST",
            path="/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is False

    def test_sign_and_verify_with_content_type_signed(self):
        """Pixelfed-style: the signature's headers list includes content-type,
        and the verifier must build the signing string from that list."""
        priv, pub = generate_keypair()
        body = b'{"type":"Follow"}'
        url = "https://remote.example.com/actor/bob/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
            content_type="application/activity+json",
        )
        assert "content-type" in headers["Signature"]
        assert headers["Content-Type"] == "application/activity+json"

        ok = verify_signature(
            method="POST",
            path="/actor/bob/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "content-type": "application/activity+json",
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is True

    def test_verify_fails_when_signed_header_value_differs(self):
        """If a header listed in the signature's headers parameter has a
        different value at verification time, the signature must fail."""
        priv, pub = generate_keypair()
        body = b'{"type":"Follow"}'
        url = "https://remote.example.com/actor/bob/inbox"

        headers = sign_request(
            method="POST",
            url=url,
            body=body,
            key_id="https://example.com/actor/alice#main-key",
            private_key_pem=priv,
            content_type="application/activity+json",
        )
        ok = verify_signature(
            method="POST",
            path="/actor/bob/inbox",
            headers={
                "host": "remote.example.com",
                "date": headers["Date"],
                "digest": headers["Digest"],
                "content-type": "text/html",
                "signature": headers["Signature"],
            },
            public_key_pem=pub,
            body=body,
        )
        assert ok is False
