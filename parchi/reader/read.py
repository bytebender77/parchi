"""Read an order message.

The one rule that shapes this file: never guess in silence. Each line ends up either
"ok" with the reasons written down, or "ask" / "unknown" with the exact problem named.
Words that could not be read are returned too, in `unread`.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from . import words as W
from .match import Catalogue, Item
from .text import Atom, Chunk, atoms, chunks, read_number, tokenize

GOOD, POOR, TIE = 0.80, 0.55, 0.05


@dataclass
class Line:
    phrase: str
    spans: list                              # [(start, end)] in the original message
    sku: str | None = None
    qty: float | None = None                 # as the customer said it
    unit: str | None = None                  # case, piece, dozen or kg
    state: str = "ok"                        # ok, ask, unknown
    problem: str | None = None               # which, unit, how_many, range, size, not_found
    options: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    adding: bool = False
    names: tuple = ()                        # the product words, for "... aur 140 wala bhi"
    each: bool = False                       # said as "2-2 peti"
    qty_span: list = field(default_factory=list)

    def ask(self, problem: str, options=(), reason: str = ""):
        self.state = "unknown" if problem == "not_found" else "ask"
        self.problem, self.options = problem, list(options)
        if reason:
            self.reasons.append(reason)
        return self


@dataclass
class Reading:
    lines: list = field(default_factory=list)
    removed: list = field(default_factory=list)      # [(skus, phrase)]
    repeat: bool = False
    payments: list = field(default_factory=list)     # rupees the customer says they paid
    price_of: list = field(default_factory=list)     # [skus] they asked the rate of
    stock_of: list = field(default_factory=list)
    balance: bool = False
    trouble: list = field(default_factory=list)      # phrases about damage, returns, missing goods
    deliver_in: int | None = None                    # days from today
    weekday: int | None = None
    unread: list = field(default_factory=list)       # [(text, start, end)]
    yes: bool = False

    @property
    def is_order(self) -> bool:
        return bool(self.lines or self.repeat or self.removed)


class History:
    """What this customer usually buys. `past` is a list of (order id, sku, unit), newest
    first; `learned` maps phrases to skus."""

    def __init__(self, past=(), learned=None):
        self.past, self.learned = list(past), dict(learned or {})
        self.orders = defaultdict(set)
        for order, sku, _ in self.past:
            self.orders[sku].add(order)

    def favourite(self, options: list[str]) -> tuple[str, int, int] | None:
        """The one option they nearly always buy: (sku, times, out of), or None."""
        counts = {s: len(self.orders[s]) for s in options if self.orders.get(s)}
        total = sum(counts.values())
        if not total:
            return None
        sku = max(counts, key=counts.get)
        return (sku, counts[sku], total) if counts[sku] >= 2 and counts[sku] / total >= 0.8 else None

    def usual_unit(self, sku: str) -> tuple[str, int] | None:
        units = Counter(u for _, s, u in self.past if s == sku)
        if len(units) == 1:
            (unit, n), = units.items()
            return (unit, n) if n >= 2 else None
        return None


# ---------------------------------------------------------------- whole message

def read(text: str, cat: Catalogue, history: History | None = None) -> Reading:
    history = history or History()
    out = Reading()
    tokens = tokenize(text)
    out.repeat = _wants_repeat(tokens)
    out.yes = any(t.kind == "word" and t.value in W.YES for t in tokens)
    adding = False
    for chunk in chunks(tokens):
        adding = adding or chunk.adding
        if _take_trouble(chunk, out, text):
            continue
        chunk = _take_day(chunk, out, cat)
        chunk = _take_payment(chunk, out, cat)
        pieces = atoms(chunk.tokens, cat.exact)
        if _take_question(chunk, pieces, out, cat):
            continue
        for a, b in zip(chunk.tokens, chunk.tokens[1:]):
            if b.kind == "num" and (a.kind == "at" or a.value in W.PRICE_WORDS):
                # They named their own price. Never bill the list price without a person seeing this.
                out.unread.append((text[a.start:b.end], a.start, b.end))
        for group in split_groups(_apply_instead(chunk, pieces), cat):
            _read_group(group, text, cat, history, out)
    _share_each(out)
    if tokens and any(t.kind == "word" and t.value in ("bhi", "extra", "add") for t in tokens):
        adding = True
    for line in out.lines:
        line.adding = adding
    return out


def _wants_repeat(tokens) -> bool:
    ws = [t.value for t in tokens if t.kind == "word"]
    return any(pair in W.REPEAT for pair in zip(ws, ws[1:]))


def _take_day(chunk: Chunk, out: Reading, cat) -> Chunk:
    kept = []
    for t in chunk.tokens:
        if t.kind == "word" and not cat.exact(t.value):
            if t.value in W.DAY_WORDS:
                if out.deliver_in is None:
                    out.deliver_in = W.DAY_WORDS[t.value]
                continue
            if t.value in W.WEEKDAYS:
                out.weekday = W.WEEKDAYS[t.value]
                continue
        kept.append(t)
    return replace(chunk, tokens=kept)


def _take_trouble(chunk: Chunk, out: Reading, text: str) -> bool:
    ws = set(chunk.words())
    not_arrived = ws & W.ARRIVED and ws & {"nahi", "nahin", "nhi", "nai", "not", "kam"}
    if not (ws & W.TROUBLE_WORDS or not_arrived):
        return False
    out.trouble.append(text[chunk.tokens[0].start:chunk.tokens[-1].end])
    return True


def _take_payment(chunk: Chunk, out: Reading, cat) -> Chunk:
    """Pull "5000 gpay kar diya" out of the chunk and leave the rest."""
    ts = chunk.tokens
    ws = chunk.words()
    pay = [i for i, t in enumerate(ts) if t.kind == "word" and t.value in W.PAY_WORDS]
    past = any(w in W.PAST_VERBS for w in ws)
    names_item = any(cat.knows(w) for w in ws if w not in W.FILLER and w not in W.PAY_WORDS)
    amounts = []
    i = 0
    while i < len(ts):
        num = read_number(ts, i)
        if not num:
            i += 1
            continue
        value, j = num
        nxt = ts[j].value if j < len(ts) and ts[j].kind == "word" else None
        if value >= 100 and nxt not in W.UNITS and nxt not in W.MEASURES and nxt not in W.WALA:
            amounts.append((i, j, value))
        i = j
    if not pay and not (past and amounts and not names_item):
        return chunk
    if amounts and (past or pay):
        anchor = pay[0] if pay else amounts[0][0]
        i, j, value = min(amounts, key=lambda a: abs(a[0] - anchor))
        # "will pay" is a promise, not a payment.
        if not set(ws) & {"dunga", "denge", "karunga", "krunga", "dungi", "karenge"}:
            out.payments.append(value)
        ts = ts[:i] + ts[j:]
    kept = [t for t in ts if not (t.kind == "word" and (t.value in W.PAY_WORDS or t.value in W.PAST_VERBS))]
    return replace(chunk, tokens=kept)


def _take_question(chunk: Chunk, pieces: list[Atom], out: Reading, cat) -> bool:
    """Rates, stock and balance. A stock question with a quantity is really an order."""
    ws = set(chunk.words())
    names = tuple(a.value for a in pieces if a.kind == "word" and a.value not in
                  W.PRICE_WORDS | W.STOCK_WORDS | W.BALANCE_WORDS)
    counted = any(a.kind == "qty" and a.unit for a in pieces) and any(
        read_number(chunk.tokens, i) for i in range(len(chunk.tokens)))
    if ws & W.BALANCE_WORDS and not counted:
        out.balance = True
        return True
    asks_price = ws & W.PRICE_WORDS or ({"kitne", "ka"} <= ws and not counted)
    asks_stock = ws & W.STOCK_WORDS or (chunk.question and "hai" in ws)
    if asks_price and counted and not (chunk.question or ws & W.ASKING):
        return False                                 # "vim 2 peti rate 700 laga dena" is an order
    if names and (asks_price or (asks_stock and not counted)):
        found = _candidates(names, [a for a in pieces if a.kind != "word"], cat)
        (out.price_of if asks_price else out.stock_of).append([i.sku for i in found])
        return True
    return False


def _apply_instead(chunk: Chunk, pieces: list[Atom]) -> list[Atom]:
    """"maggi 2 ki jagah 3 peti" keeps the 3; "surf ki jagah rin 2 peti" drops surf."""
    at = next((t for t in chunk.tokens if t.kind == "word" and t.value in W.INSTEAD), None)
    if not at:
        return pieces
    pieces = [a for a in pieces if a.value not in W.INSTEAD]
    left = [a for a in pieces if a.end <= at.start]
    right = [a for a in pieces if a.start >= at.end]
    if any(a.kind == "word" for a in right):
        return left + [Atom("neg", "jagah", at.start, at.end)] + right
    return [a for a in left if a.kind != "qty"] + right


def _share_each(out: Reading):
    """"maggi, surf aur rin 2-2 peti": the last quantity belongs to all of them."""
    for i, line in enumerate(out.lines):
        if not line.each:
            continue
        for earlier in reversed(out.lines[:i]):
            if earlier.qty is not None:
                break
            earlier.qty, earlier.unit = line.qty, line.unit
            earlier.spans += line.qty_span
            if earlier.problem == "how_many":
                earlier.state, earlier.problem = "ok", None
                earlier.reasons = [r for r in earlier.reasons if "quantity" not in r]
            earlier.reasons.append(f"“{line.qty:g}-{line.qty:g}” means {line.qty:g} of each")


# ---------------------------------------------------------------- splitting

def split_groups(pieces: list[Atom], cat: Catalogue) -> list[list[Atom]]:
    """Cut a run of atoms into one group per product.

    People do not type separators: "2 peti maggi 5 surf 3 rin", "maggi 2 peti rin 3".
    Every way of cutting the run is scored and the best total wins (dynamic programming
    over cut points), so neither "number first" nor "name first" is assumed.
    """
    n = len(pieces)
    best = [(0.0, 0)] + [(-1e9, 0)] * n
    for end in range(1, n + 1):
        for start in range(max(0, end - 9), end):
            total = best[start][0] + _group_value(tuple(pieces[start:end]), cat)
            if total > best[end][0] + 1e-9:
                best[end] = (total, start)
    cuts, end = [], n
    while end > 0:
        start = best[end][1]
        cuts.append(pieces[start:end])
        end = start
    return cuts[::-1]


def _group_value(group: tuple[Atom, ...], cat: Catalogue) -> float:
    names = [a.value for a in group if a.kind == "word"]
    counts = [a for a in group if a.kind == "qty"]
    negs = sum(a.kind == "neg" for a in group)
    if not names:
        # "parachute chota 2 darjan bada 1 darjan": the second pack needs no name.
        packs = any(a.kind in ("rank", "measure", "wala", "price") for a in group)
        return 0.0 if packs and len(counts) == 1 and not negs else -1.5
    best, covers = cat.explain(tuple(names))
    top = best[0]
    value = sum(2 * c - 1 for c in covers) - 0.3
    spare = len(counts) - 1
    if spare > 0:                                     # "maggi 70 2 peti": is 70 the pack?
        spare -= sum(any(_names_pack(i, a.value) for i in best) for a in counts if a.unit is None)
    if counts or negs or (top.loose and any(a.kind == "measure" for a in group)):
        value += 0.6
    return value - max(0, spare) - max(0, negs + bool(counts) - 1) - max(0, negs - 1)


def _names_pack(item: Item, number: float) -> bool:
    """Is this number how people name the pack: 70 for 70g, 5 for the Rs 5 pack?"""
    if item.size is None:
        return False
    return number in (item.mrp, item.size) or (item.size >= 1000 and number == item.size / 1000)


# ---------------------------------------------------------------- one product

def _candidates(names, hints, cat: Catalogue) -> list[Item]:
    """Items that explain the words equally well, narrowed by any size or price given."""
    ranked = cat.rank(tuple(names))
    if not ranked or ranked[0][1] < POOR:
        return []
    found = [i for i, s in ranked if s >= ranked[0][1] - TIE]
    for a in hints:
        fit = _fits(found, a)
        found = fit or found
    return found


def _fits(items: list[Item], a: Atom) -> list[Item]:
    if a.kind == "measure":
        return [i for i in items if i.family == a.unit and i.size == a.value]
    if a.kind == "price":
        return [i for i in items if i.mrp == a.value]
    if a.kind == "wala":
        return [i for i in items if i.mrp == a.value] or [i for i in items if _names_pack(i, a.value)]
    if a.kind == "rank":
        sized = sorted((i for i in items if i.size), key=lambda i: i.size)
        # "Small" only means something between sizes of the same product.
        if len({i.words for i in sized}) == 1 and len(sized) > 1:
            return [sized[0] if a.value == "small" else sized[-1]]
    return []


def _read_group(group: list[Atom], text: str, cat: Catalogue, history: History, out: Reading):
    names = tuple(a.value for a in group if a.kind == "word")
    spans = [(a.start, a.end) for a in group]
    phrase = text[spans[0][0]:spans[-1][1]]
    counts = [a for a in group if a.kind == "qty"]
    hints = [a for a in group if a.kind in ("measure", "price", "wala", "rank")]
    negated = any(a.kind == "neg" for a in group)

    if not names and hints and counts and out.lines and out.lines[-1].names:
        names = out.lines[-1].names                  # another pack of the item just named
    if not names:
        # A lone quantity after a name with none ("maggi, 2 peti") belongs to that name.
        if counts and out.lines and out.lines[-1].problem == "how_many":
            last = out.lines[-1]
            last.state, last.problem, last.reasons = "ok", None, []
            last.spans += spans
            _set_quantity(last, counts[-1], cat.items[last.sku], history)
        elif counts and negated and out.lines and out.lines[-1].sku and out.lines[-1].qty is not None:
            last = out.lines[-1]                     # "2 peti maggi nahi 3 peti"
            last.spans += spans
            last.reasons.append(f"They corrected {last.qty:g} to {counts[-1].value:g}")
            unit, last.state, last.problem, last.options = last.unit, "ok", None, []
            fixed = counts[-1] if counts[-1].unit else replace(counts[-1], unit=unit)
            _set_quantity(last, fixed, cat.items[last.sku], history)
        elif counts or hints:
            out.unread.append((phrase, spans[0][0], spans[-1][1]))
        return

    ranked = cat.rank(names)
    score = ranked[0][1] if ranked else 0.0
    key = " ".join(names)
    taught = history.learned.get(key)
    if taught not in cat.items:
        taught = None

    if score < POOR and not taught:
        if negated or not (counts or hints):
            out.unread.append((phrase, spans[0][0], spans[-1][1]))
        else:
            line = Line(phrase, spans).ask("not_found", reason="Nothing in the catalogue sounds like this")
            if counts:
                line.qty, line.unit = counts[-1].value, counts[-1].unit
            out.lines.append(line)
        return

    if not counts and not hints and not taught and max(cat.nearest(w)[1] for w in names) < 0.85:
        out.unread.append((phrase, spans[0][0], spans[-1][1]))
        return                                       # one vague word is chatter, not an order

    line = Line(phrase, spans, names=names)
    found = [cat.items[taught]] if taught else [i for i, s in ranked if s >= score - TIE]

    # With two bare numbers, one may be the pack: "maggi 70 2 peti".
    if len(counts) > 1:
        for a in [c for c in counts if c.unit is None]:
            if len(counts) > 1 and any(_names_pack(i, a.value) for i in found):
                counts.remove(a)
                hints.append(replace(a, kind="wala"))

    # A weight is a pack size, unless the item is sold loose by the kilo.
    loose = next((h for h in hints if h.kind == "measure" and all(i.loose for i in found)), None)
    if loose:
        hints.remove(loose)

    missing = bulk = None
    for a in hints:
        fit = _fits(found, a)
        if fit:
            found = fit
        elif a.kind == "measure" and not counts and _packs_in(found, a):
            bulk = a                                 # "tel 10 litre": ten 1 litre bottles
        elif a.kind in ("measure", "price", "wala"):
            missing = text[a.start:a.end]

    conflict = group[0].kind == "neg" and bool(counts)    # "2 peti maggi nahi 3 peti rin"
    if negated and not conflict:
        out.removed.append(([i.sku for i in found], phrase))
        return

    out.lines.append(line)
    if conflict:
        line.ask("how_many", reason="Both a quantity and a “no”")
        line.sku = found[0].sku if len(found) == 1 else None
        if not line.sku:
            line.ask("which", [i.sku for i in found])
        return
    if missing:
        line.sku = found[0].sku if len(found) == 1 else None
        _note_quantity(line, counts, loose)
        line.ask("size", [i.sku for i in found], f"There is no {missing} pack of this")
        return
    if len(found) > 1:
        fav = history.favourite([i.sku for i in found])
        if not fav:
            _note_quantity(line, counts, loose)
            # What they have bought before comes first, then by pack size.
            found.sort(key=lambda i: (-len(history.orders.get(i.sku, ())), i.size or 0))
            line.ask("which", [i.sku for i in found], f"{len(found)} items fit “{key}”")
            return
        sku, times, total = fav
        line.reasons.append(f"Their usual: bought in {times} of {total} orders with this item")
        found = [cat.items[sku]]
    item = found[0]
    line.sku = item.sku
    if taught:
        line.reasons.append(f"You taught Parchi that “{key}” means this")
    elif score < GOOD:
        _note_quantity(line, counts, loose)
        line.ask("which", [item.sku], f"“{key}” is only a loose match")
        return
    elif any(cat.cover(item, w) < 1 for w in names):
        line.reasons.append(f"“{key}” matched by sound")
    if loose:
        line.qty, line.unit = loose.value / 1000, "kg"
        return
    if len(counts) > 1:
        line.ask("how_many", reason="More than one quantity given")
        return
    if bulk:
        line.qty, line.unit = bulk.value / item.size, "piece"
        line.reasons.append(f"{text[bulk.start:bulk.end]} makes {line.qty:g} packs")
        if line.qty != int(line.qty):
            line.ask("how_many", reason="That does not come to a whole number of pieces")
        return
    if not counts:
        line.ask("how_many", reason="No quantity given")
        return
    _set_quantity(line, counts[-1], item, history)


def _packs_in(items: list[Item], a: Atom) -> bool:
    return any(i.family == a.unit and i.size and a.value > i.size for i in items)


def _note_quantity(line: Line, counts, loose):
    if loose:
        line.qty, line.unit = loose.value / 1000, "kg"
    elif counts:
        line.qty, line.unit = counts[-1].value, counts[-1].unit
        line.each, line.qty_span = counts[-1].each, [(counts[-1].start, counts[-1].end)]


def _set_quantity(line: Line, a: Atom, item: Item, history: History):
    line.qty, line.unit = a.value, a.unit
    line.each, line.qty_span = a.each, [(a.start, a.end)]
    if a.other is not None:
        line.ask("range", [a.value, a.other], "They gave a range")
        return
    if a.value <= 0 or (pieces_of(line, item) or 1) != int(pieces_of(line, item) or 1):
        line.ask("how_many", reason="That does not come to a whole number of pieces")
        return
    if a.unit is None:
        usual = history.usual_unit(item.sku)
        if usual:
            line.unit = usual[0]
            line.reasons.append(f"No unit given; they always order this by the {usual[0]}")
        else:
            line.ask("unit", ["case", "piece"], "No unit given")


def pieces_of(line: Line, item: Item) -> float | None:
    """The quantity in stock-keeping pieces."""
    if line.qty is None or line.unit is None:
        return None
    return line.qty * {"case": item.case, "piece": 1, "dozen": 12, "kg": 1}[line.unit]


# ---------------------------------------------------------------- answers to our questions

def answer(line: Line, text: str, cat: Catalogue, history: History | None = None) -> bool:
    """Try to settle one open question from the customer's next message ("70 wala",
    "2", "peti"). Changes the line and returns True only if the answer is unambiguous."""
    pieces = atoms(tokenize(text), cat.exact)
    names = tuple(a.value for a in pieces if a.kind == "word")
    counts = [a for a in pieces if a.kind == "qty"]
    options = [cat.items[s] for s in line.options if s in cat.items]
    about = options or ([cat.items[line.sku]] if line.sku in cat.items else [])

    if names:
        fits = _candidates(names, [], cat)
        if not {i.sku for i in fits} & {i.sku for i in about}:
            return False                             # they are talking about something else

    if line.problem == "not_found":
        fits = _candidates(names, [a for a in pieces if a.kind not in ("word", "qty")], cat) if names else []
        if len(fits) != 1:
            return False
        options = fits                               # they named it another way

    if line.problem in ("which", "size", "not_found"):
        left = options
        if names:
            top = max(cat.score(i, names) for i in left)
            left = [i for i in left if cat.score(i, names) >= top - 0.01]
        for a in pieces:
            if a.kind in ("measure", "price", "wala", "rank"):
                fit = _fits(left, a)
                if not fit:
                    return False
                left = fit
        if len(left) != 1:
            for a in [c for c in counts if c.unit is None]:
                fit = [i for i in left if _names_pack(i, a.value)]
                if len(fit) == 1:                    # "70"
                    left, counts = fit, [c for c in counts if c is not a]
                elif not fit and not names and 1 <= a.value <= len(options) and a.value == int(a.value):
                    left, counts = [options[int(a.value) - 1]], [c for c in counts if c is not a]
                break
        if len(left) == 1 and len(options) == 1 and not (names or counts or pieces):
            if not any(t.kind == "word" and t.value in W.YES for t in tokenize(text)):
                return False                         # one option needs a clear yes
        if len(left) != 1:
            return False
        item = left[0]
        line.sku, line.state, line.problem, line.options = item.sku, "ok", None, []
        line.reasons.append(f"They answered “{text.strip()}”")
        if counts:
            _set_quantity(line, counts[-1], item, history or History())
        elif line.qty is None:
            line.ask("how_many", reason="No quantity given")
        elif line.unit is None:
            _set_quantity(line, Atom("qty", line.qty, 0, 0), item, history or History())
        return True

    if line.problem in ("unit", "how_many", "range") and counts:
        a = counts[-1]
        if line.problem == "unit":
            if a.unit is None:
                return False
            # Bare "peti" reads as "1 peti", but here it only names the unit.
            said_number = any(read_number(tokenize(text), i) for i in range(len(tokenize(text))))
            a = replace(a, value=a.value if said_number else line.qty)
        elif a.unit is None and line.unit:
            a = replace(a, unit=line.unit)
        line.state, line.problem, line.options = "ok", None, []
        line.reasons.append(f"They answered “{text.strip()}”")
        _set_quantity(line, a, about[0], history or History())
        return True
    return False
