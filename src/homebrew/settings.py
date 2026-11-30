"""Process settings, read once from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    id_client_id: str
    dnd_jwks_url: str = ""
    public_url: str = "https://homebrew.voronin.app"
    id_issuer: str = "https://id.voronin.app"
    spa_dist: Path | None = None
    secure_cookies: bool = True

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Build settings from `HOMEBREW_*` variables; the database URL and the client id are required."""
        spa_dist = env.get("HOMEBREW_SPA_DIST")
        return cls(
            database_url=env["HOMEBREW_DATABASE_URL"],
            id_client_id=env["HOMEBREW_ID_CLIENT_ID"],
            dnd_jwks_url=env.get("HOMEBREW_DND_JWKS_URL", ""),
            public_url=env.get("HOMEBREW_PUBLIC_URL", cls.public_url),
            id_issuer=env.get("HOMEBREW_ID_ISSUER", cls.id_issuer),
            spa_dist=Path(spa_dist) if spa_dist else None,
            secure_cookies=env.get("HOMEBREW_SECURE_COOKIES", "true").strip().lower()
            not in {"0", "false", "no", "off"},
        )
