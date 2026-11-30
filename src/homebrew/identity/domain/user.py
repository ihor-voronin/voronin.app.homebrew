"""Who signs in: a homebrew user is an id.voronin.app account, known by its `sub`."""

from dataclasses import dataclass

#: The name of an account that told id none of `name`, `given_name`, `family_name`, `preferred_username`.
DEFAULT_NAME = "Гравець"


@dataclass(frozen=True)
class User:
    sub: str
    name: str
    picture: str | None = None


@dataclass(frozen=True)
class IdProfile:
    """The verified id_token of a sign-in. `merged_subs`: accounts id merged into this one (their homebrew data
    becomes this account's); `sid`: id's session, ended later by back-channel logout."""

    sub: str
    name: str
    picture: str | None
    sid: str | None
    merged_subs: tuple[str, ...] = ()

    @property
    def user(self) -> User:
        return User(self.sub, self.name, self.picture)
