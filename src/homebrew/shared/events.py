"""Domain events and the in-process synchronous bus. Events never leave the process."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class DomainEvent:
    occurred_at: datetime = field(default_factory=_now, kw_only=True)


@dataclass(frozen=True)
class EntryCreated(DomainEvent):
    entry_id: str
    author_sub: str
    category: str


@dataclass(frozen=True)
class DraftEdited(DomainEvent):
    entry_id: str
    draft_rev: int


@dataclass(frozen=True)
class VersionPublished(DomainEvent):
    entry_id: str
    n: int
    author_sub: str


@dataclass(frozen=True)
class SharingChanged(DomainEvent):
    entry_id: str
    visibility: str
    show_author: bool


@dataclass(frozen=True)
class EntryForked(DomainEvent):
    from_id: str
    to_id: str


@dataclass(frozen=True)
class EntrySourceChanged(DomainEvent):
    """An open material's provenance changed (a re-import): what its cards credit may differ."""

    entry_id: str


@dataclass(frozen=True)
class EntryArchived(DomainEvent):
    entry_id: str


@dataclass(frozen=True)
class EntrySaved(DomainEvent):
    sub: str
    entry_id: str


@dataclass(frozen=True)
class EntryUnsaved(DomainEvent):
    sub: str
    entry_id: str


@dataclass(frozen=True)
class AccountsMerged(DomainEvent):
    """id merged the account `from_sub` into `to_sub`: each context moves its rows of `from_sub` to `to_sub`.
    Published while both users exist; identity deletes the old user after every handler has returned."""

    from_sub: str
    to_sub: str


class EventBus:
    """Calls the handlers subscribed to the exact type of a published event, in subscription order."""

    def __init__(self) -> None:
        self._handlers: dict[type[DomainEvent], list[Callable[[Any], object]]] = defaultdict(list)

    def subscribe[E: DomainEvent](self, event_type: type[E], handler: Callable[[E], object]) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: DomainEvent) -> None:
        for handler in list(self._handlers.get(type(event), ())):
            handler(event)
