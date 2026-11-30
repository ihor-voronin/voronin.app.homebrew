"""PKCE (RFC 7636), method S256: the public client's proof that it started the sign-in it finishes."""

import base64
import hashlib


def code_challenge(verifier: str) -> str:
    """base64url(SHA-256(verifier)) without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
