from homebrew.shared.events import DraftEdited, EntryArchived, EventBus


def test_bus_calls_subscribers_in_order():
    bus = EventBus()
    calls: list[str] = []
    bus.subscribe(EntryArchived, lambda event: calls.append(f"first:{event.entry_id}"))
    bus.subscribe(EntryArchived, lambda event: calls.append(f"second:{event.entry_id}"))

    bus.publish(EntryArchived(entry_id="hb-aaaaaaaaaa"))

    assert calls == ["first:hb-aaaaaaaaaa", "second:hb-aaaaaaaaaa"]


def test_bus_ignores_other_event_types():
    bus = EventBus()
    calls: list[object] = []
    bus.subscribe(DraftEdited, calls.append)

    bus.publish(EntryArchived(entry_id="hb-aaaaaaaaaa"))

    assert calls == []
