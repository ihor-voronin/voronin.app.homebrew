"""Ports of the publishing context, implemented in `infrastructure`."""

from typing import Protocol


class DndTokenVerifier(Protocol):
    """dnd-sheet's short server-to-server token (Ed25519 JWT signed by dnd.voronin.app)."""

    def verify(self, token: str) -> str:
        """The player's id `sub` the token speaks for. Raises `InvalidDndToken` for any failed check and
        `DndKeysUnavailable` when dnd-sheet's keys cannot be had."""
        ...
