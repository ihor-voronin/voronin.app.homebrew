import re
from datetime import UTC

from homebrew.shared.clock import SystemClock
from homebrew.shared.ids import new_entry_id


def test_entry_id_shape():
    ids = {new_entry_id() for _ in range(200)}

    assert len(ids) == 200
    assert all(re.fullmatch(r"hb-[a-z2-7]{10}", entry_id) for entry_id in ids)


def test_system_clock_is_utc():
    assert SystemClock().now().tzinfo is UTC
