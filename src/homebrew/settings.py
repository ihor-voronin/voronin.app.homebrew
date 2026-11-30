"""Process settings, read once from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

#: The flow cookie key is at least this many bytes (HMAC-SHA256).
MIN_LOGIN_KEY_BYTES = 32


@dataclass(frozen=True)
class Settings:
    """Secrets (`database_url` carries the password, `login_key`) never appear in `repr` or logs."""

    database_url: str = field(repr=False)
    id_client_id: str
    #: Signs the sign-in flow cookie `homebrew_login`; never printed.
    login_key: bytes = field(repr=False)
    dnd_jwks_url: str = ""
    public_url: str = "https://homebrew.voronin.app"
    id_issuer: str = "https://id.voronin.app"
    spa_dist: Path | None = None
    secure_cookies: bool = True
    #: Umami (self-hosted analytics); the script loads only when the site id is set.
    umami_website_id: str | None = None
    umami_script_url: str = "https://stats.voronin.app/script.js"
    #: GlitchTip (Sentry-compatible, stats.voronin.app): the API's and the browser's DSNs; off without them.
    sentry_dsn: str | None = field(default=None, repr=False)
    sentry_web_dsn: str | None = field(default=None, repr=False)
    #: The git sha of the build (`HOMEBREW_RELEASE`), which groups errors by release.
    release: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Build settings from `HOMEBREW_*` variables; the database URL, the client id and the login key are
        required. `HOMEBREW_LOGIN_KEY` is hex of at least 32 random bytes: `python -c "import secrets;
        print(secrets.token_hex(32))"`."""
        spa_dist = env.get("HOMEBREW_SPA_DIST")
        return cls(
            database_url=env["HOMEBREW_DATABASE_URL"],
            id_client_id=env["HOMEBREW_ID_CLIENT_ID"],
            login_key=_login_key(env["HOMEBREW_LOGIN_KEY"]),
            dnd_jwks_url=env.get("HOMEBREW_DND_JWKS_URL", ""),
            public_url=env.get("HOMEBREW_PUBLIC_URL", cls.public_url),
            id_issuer=env.get("HOMEBREW_ID_ISSUER", cls.id_issuer),
            spa_dist=Path(spa_dist) if spa_dist else None,
            secure_cookies=env.get("HOMEBREW_SECURE_COOKIES", "true").strip().lower()
            not in {"0", "false", "no", "off"},
            umami_website_id=env.get("HOMEBREW_UMAMI_WEBSITE_ID", "").strip() or None,
            umami_script_url=env.get("HOMEBREW_UMAMI_SCRIPT_URL", "").strip() or cls.umami_script_url,
            sentry_dsn=env.get("HOMEBREW_SENTRY_DSN", "").strip() or None,
            sentry_web_dsn=env.get("HOMEBREW_SENTRY_WEB_DSN", "").strip() or None,
            release=env.get("HOMEBREW_RELEASE", "").strip() or None,
        )


def _login_key(value: str) -> bytes:
    try:
        key = bytes.fromhex(value.strip())
    except ValueError:
        raise ValueError("HOMEBREW_LOGIN_KEY must be hex (secrets.token_hex(32))") from None
    if len(key) < MIN_LOGIN_KEY_BYTES:
        raise ValueError(
            f"HOMEBREW_LOGIN_KEY must be at least {MIN_LOGIN_KEY_BYTES} bytes ({MIN_LOGIN_KEY_BYTES * 2} hex)"
        )
    return key
