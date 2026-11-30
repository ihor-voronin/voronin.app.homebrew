"""In-memory stand-in for the cards port."""


class InMemoryCardStore:
    def __init__(self) -> None:
        self.pngs: dict[tuple[str, int], bytes] = {}
        self.saves = 0

    def png(self, entry_id: str, n: int) -> bytes | None:
        return self.pngs.get((entry_id, n))

    def save(self, entry_id: str, n: int, png: bytes) -> None:
        self.saves += 1
        self.pngs[(entry_id, n)] = png

    def clear(self, entry_id: str) -> None:
        for key in [key for key in self.pngs if key[0] == entry_id]:
            del self.pngs[key]
