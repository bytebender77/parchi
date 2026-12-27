"""Match a few misspelt words to catalogue items, using sound as well as spelling."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache


@lru_cache(maxsize=20000)
def sound(word: str) -> str:
    """A key that is equal for words that sound alike in Hinglish: surf/sarf, maggi/meggi."""
    w = word.lower()
    w = re.sub(r"c(?=[ei])", "s", w)              # excel, eksel
    for a, b in (("chh", "C"), ("ch", "C"), ("ph", "f"), ("ksh", "x"), ("sh", "s"), ("ck", "k"), ("q", "k"), ("w", "v"), ("x", "ks"),
                 ("z", "j"), ("c", "k"), ("y", "i")):
        w = w.replace(a, b)
    w = re.sub(r"(?<=[bdgjkt])h", "", w)
    first, rest = w[:1], re.sub(r"[aeiou]", "", w[1:])
    first = "a" if first in "aeiou" else first
    return re.sub(r"(.)\1+", r"\1", first + rest)


@lru_cache(maxsize=50000)
def likeness(a: str, b: str) -> float:
    """0 to 1: how likely word a was meant to be word b."""
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 3:
        return 0.0
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    sa, sb = sound(a), sound(b)
    if sa == sb and len(sa) >= 3:
        return max(0.92, ratio)
    if sa == sb and ratio >= 0.6:
        return 0.88
    if len(a) >= 4 and b.startswith(a):
        return 0.88
    return ratio if ratio >= 0.78 else 0.0


@dataclass(frozen=True)
class Item:
    """What the reader needs to know about a product."""
    sku: str
    name: str
    category: str
    size: float | None      # grams or millilitres
    family: str | None      # "g" or "ml"
    mrp: float | None
    case: int
    words: frozenset

    @property
    def loose(self) -> bool:
        return self.size is None


class Catalogue:
    def __init__(self, items: list[Item]):
        self.items = {i.sku: i for i in items}
        seen = Counter(w for i in items for w in i.words)
        # A word shared by many items ("sabun") says less than a rare one ("lux").
        self.weight = {w: 1 + math.log(len(items) / n) for w, n in seen.items()}
        self.nearest = lru_cache(maxsize=5000)(self._nearest)
        self.explain = lru_cache(maxsize=20000)(self._explain)

    @classmethod
    def from_rows(cls, rows) -> "Catalogue":
        return cls([Item(r["sku"], r["name"], r["category"], r["size"], r["family"], r["mrp"], r["case"],
                         frozenset(r["words"].split())) for r in rows])

    def _nearest(self, word: str):
        """The closest catalogue word and how close it is."""
        return max(((w, likeness(word, w)) for w in self.weight), key=lambda p: p[1])

    def _explain(self, names: tuple[str, ...]):
        """The items that cover these words best, and how well the first covers each word."""
        totals = {i: sum(self.cover(i, w) for w in names) for i in self.items.values()}
        most = max(totals.values())
        best = [i for i, t in totals.items() if t >= most - 0.01]
        return best, [self.cover(best[0], w) for w in names]

    def knows(self, word: str, at_least: float = 0.85) -> bool:
        return self.nearest(word)[1] >= at_least

    def exact(self, word: str) -> bool:
        return word in self.weight

    def cover(self, item: Item, word: str) -> float:
        """How well this item explains this word."""
        return max((likeness(word, w) for w in item.words), default=0.0)

    def score(self, item: Item, words: tuple[str, ...]) -> float:
        """Share of the words' weight that this item explains, 0 to 1."""
        total = got = 0.0
        for word in words:
            near, how = self.nearest(word)
            weight = self.weight[near] if how else 3.0
            total += weight
            got += weight * self.cover(item, word)
        return got / total if total else 0.0

    def rank(self, words: tuple[str, ...]) -> list[tuple[Item, float]]:
        scored = [(i, self.score(i, words)) for i in self.items.values()]
        return sorted((s for s in scored if s[1] > 0), key=lambda s: (-s[1], s[0].sku))
