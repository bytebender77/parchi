"""Turn a raw message into tokens and then into atoms (quantities, sizes, words).

Every token remembers where it sat in the original message, so the screen can
underline the exact words each order line was read from.
"""
import re
from dataclasses import dataclass, field

from . import words as W
from .match import sound

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

TOKEN = re.compile(
    r"(?P<frac>\b1/2\b)"
    r"|(?P<num>\d{1,3}(?:,\d{2,3})+(?!\d)|\d+(?:\.\d+)?)"
    r"|(?P<slash>/-)"
    r"|(?P<word>[A-Za-z]+|[\u0900-\u0963\u0970-\u097F]+)"
    r"|(?P<rs>₹)"
    r"|(?P<at>@)"
    r"|(?P<sep>[\n,;+&।|]|\.(?=\s|$))"
    r"|(?P<ask>\?)"
    r"|(?P<dash>[-–—])"
)

CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l".split()))
VOWELS = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e",
          "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
SIGNS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai",
         "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}


def transliterate(word: str) -> str:
    """Devanagari to rough Latin: "पेटी" -> "peti", "नमक" -> "namak", "पारले" -> "parle"."""
    parts = []                                   # (letters, kind) with kind C, V or schwa
    for ch in word:
        if ch in CONSONANTS:
            parts += [(CONSONANTS[ch], "C"), ("a", "schwa")]
        elif ch in SIGNS or ch == "्":           # a vowel sign or virama replaces the silent "a"
            if parts and parts[-1][1] == "schwa":
                parts.pop()
            if ch in SIGNS:
                parts.append((SIGNS[ch], "V"))
        elif ch in VOWELS:
            parts.append((VOWELS[ch], "V"))
        elif ch in "ंँ":
            parts.append(("n", "N"))
    if parts and parts[-1][1] == "schwa":        # never spoken at the end of a word
        parts.pop()
    # Nor in the middle of vowel-consonant-a-consonant-vowel: "parale" is said "parle".
    for i in range(len(parts) - 3, 1, -1):
        if (parts[i][1] == "schwa" and parts[i - 1][1] == "C" and parts[i - 2][1] in ("V", "schwa")
                and parts[i + 1][1] == "C" and parts[i + 2][1] in ("V", "schwa")):
            del parts[i]
    return "".join(p for p, _ in parts)


@dataclass(frozen=True)
class Token:
    kind: str          # num, word, sep, ask, dash, rs
    value: object      # float for num, normalised str otherwise
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    text = text.translate(DEVANAGARI_DIGITS)
    out: list[Token] = []
    for m in TOKEN.finditer(text):
        kind, raw = m.lastgroup, m.group()
        if kind == "frac":
            out.append(Token("num", 0.5, m.start(), m.end()))
        elif kind == "num":
            out.append(Token("num", float(raw.replace(",", "")), m.start(), m.end()))
        elif kind == "slash":
            out.append(Token("rs", "rs", m.start(), m.end()))
        elif kind == "word":
            w = raw.lower() if raw.isascii() else transliterate(raw)
            out.append(Token("word", w, m.start(), m.end()))
        else:
            out.append(Token(kind, raw, m.start(), m.end()))
    return _join_names(out)


# The same names by sound, for "red lebal" and रेड लेबल. Short second halves would match too much.
JOINED_SOUND = {(sound(a), sound(b)): name for (a, b), name in W.JOINED.items() if len(b) >= 4}


def _join_names(tokens: list[Token]) -> list[Token]:
    out, i = [], 0
    while i < len(tokens):
        t = tokens[i]
        j = i + 1
        if j < len(tokens) and tokens[j].kind == "dash":
            j += 1
        if t.kind == "word" and j < len(tokens) and tokens[j].kind == "word":
            pair = (t.value, tokens[j].value)
            name = W.JOINED.get(pair) or JOINED_SOUND.get((sound(pair[0]), sound(pair[1])))
            if name:
                out.append(Token("word", name, t.start, tokens[j].end))
                i = j + 1
                continue
        out.append(t)
        i += 1
    return out


@dataclass(frozen=True)
class Atom:
    """One meaningful piece of a message.

    kind: qty (value, unit) | measure (grams or ml) | price (MRP) | wala (a number that
    names a pack, "10 wala") | rank ("small"/"big") | neg | word
    """
    kind: str
    value: object
    start: int
    end: int
    unit: str | None = None
    each: bool = False                 # "2-2 peti": two of each
    other: float | None = None         # "2-3 peti": the second number of a range


@dataclass
class Chunk:
    """The part of a message between two separators."""
    tokens: list[Token] = field(default_factory=list)
    question: bool = False
    adding: bool = False

    def words(self) -> list[str]:
        return [t.value for t in self.tokens if t.kind == "word"]


def chunks(tokens: list[Token]) -> list[Chunk]:
    out, cur = [], Chunk()
    for t in tokens:
        if t.kind in ("sep", "ask") or (t.kind == "word" and t.value in W.AND_WORDS):
            cur.question = t.kind == "ask"
            if cur.tokens:
                out.append(cur)
            cur = Chunk(adding=t.kind == "word" or t.value in ("+", "&"))
        else:
            cur.tokens.append(t)
    if cur.tokens:
        out.append(cur)
    return out



def read_number(tokens: list[Token], i: int):
    """Read a number starting at i. Returns (value, next index) or None.

    Handles digits, number words, and "dhai sau" / "do hazar".
    """
    t = tokens[i]
    if t.kind == "num":
        value, i = t.value, i + 1
    elif t.kind == "word" and t.value == "sadhe" and i + 1 < len(tokens):
        nxt = read_number(tokens, i + 1)
        return (nxt[0] + 0.5, nxt[1]) if nxt else None
    elif t.kind == "word" and t.value in W.NUMBERS:
        before = tokens[i - 1].value if i else None
        if t.value == "do" and before in W.VERB_STEMS:
            return None
        value, i = W.NUMBERS[t.value], i + 1
    elif t.kind == "word" and t.value in W.MULTIPLIERS:
        return W.MULTIPLIERS[t.value], i + 1
    else:
        return None
    while i < len(tokens) and tokens[i].kind == "word" and tokens[i].value in W.MULTIPLIERS:
        value, i = value * W.MULTIPLIERS[tokens[i].value], i + 1
        if i < len(tokens) and tokens[i].kind == "word" and tokens[i].value in W.NUMBERS \
                and tokens[i].value != "do":
            value, i = value + W.NUMBERS[tokens[i].value], i + 1
    return value, i


def atoms(tokens: list[Token], known=lambda w: False) -> list[Atom]:
    """Group tokens into atoms. `known(word)` says whether a word is in the catalogue,
    so a catalogue name is never thrown away as filler."""
    out: list[Atom] = []
    i = 0

    def word_at(k, table):
        return k < len(tokens) and tokens[k].kind == "word" and tokens[k].value in table

    while i < len(tokens):
        t = tokens[i]
        number = read_number(tokens, i)
        if number:
            value, j = number
            start, each, other = t.start, False, None
            if j + 1 < len(tokens) and tokens[j].kind == "dash":
                second = read_number(tokens, j + 1)
                if second:
                    each, other = second[0] == value, (second[0] if second[0] != value else None)
                    j = second[1]
            end = tokens[j - 1].end
            # Numbers that count nothing: "3 baje", "2 log", "shop no 12", "@ 750", a phone number.
            if (word_at(j, W.NOT_COUNTED) or (i and (tokens[i - 1].kind == "at" or tokens[i - 1].value in W.PRICE_WORDS)) or value >= 1_000_000
                    or (i and tokens[i - 1].value in ("no", "number", "nambar"))):
                i = j + word_at(j, W.NOT_COUNTED)
                continue
            # "rs 5" but not the 2 in "10rs 2 ctn", where "rs" already belongs to the 10.
            rupee_before = (i and (tokens[i - 1].kind == "rs" or tokens[i - 1].value in W.RUPEE)
                            and not (out and out[-1].kind == "price" and out[-1].end == tokens[i - 1].end))
            if rupee_before or (j < len(tokens) and (tokens[j].kind == "rs" or word_at(j, W.RUPEE))):
                if not rupee_before:
                    end, j = tokens[j].end, j + 1
                out.append(Atom("price", value, start, end))
            elif word_at(j, W.MEASURES):
                factor, family = W.MEASURES[tokens[j].value]
                out.append(Atom("measure", value * factor, start, tokens[j].end, family))
                j += 1
            elif word_at(j, W.UNITS):
                out.append(Atom("qty", value, start, tokens[j].end, W.UNITS[tokens[j].value], each, other))
                j += 1
            elif word_at(j, W.WALA):
                out.append(Atom("wala", value, start, tokens[j].end))
                j += 1
            else:
                out.append(Atom("qty", value, start, end, None, each, other))
            i = j
            continue
        i += 1
        if t.kind != "word":
            continue
        w = t.value
        if w in W.UNITS and not known(w):
            # "maggi ki peti": a unit with no number means one. If the number came
            # just before with a word between ("2 bade packet"), attach to it instead.
            if out and out[-1].kind == "rank" and len(out) > 1 and out[-2].kind == "qty" and not out[-2].unit:
                q = out[-2]
                out[-2] = Atom("qty", q.value, q.start, q.end, W.UNITS[w], q.each, q.other)
            else:
                out.append(Atom("qty", 1, t.start, t.end, W.UNITS[w]))
        elif w in W.SMALL:
            out.append(Atom("rank", "small", t.start, t.end))
        elif w in W.BIG:
            out.append(Atom("rank", "big", t.start, t.end))
        elif w in W.NEGATE:
            out.append(Atom("neg", w, t.start, t.end))
        elif known(w) or not (w in W.FILLER or w in W.WALA or w in W.RUPEE or w in W.MEASURES
                              or w in W.YES or w in W.ADDING or w in W.PRICE_WORDS):
            out.append(Atom("word", w, t.start, t.end))
    return out


def language(text: str) -> str:
    """hi (Devanagari), hinglish (Hindi in Latin letters) or en. Used to answer in kind."""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    found = [t.value for t in tokenize(text) if t.kind == "word"]
    hindi = W.FILLER_HI - W.FILLER_EN | W.WALA | W.SMALL | W.BIG | {"aur", "peti", "nahi", "kal", "aaj", "haan"}
    return "hinglish" if any(w in hindi for w in found) or not found else "en"
