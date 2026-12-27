"""Score the reader, and two simpler methods, on the labelled messages.

    python -m eval.run            both sets
    python -m eval.run --show     also print every message that was not fully right
"""
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from parchi.catalogue import rows
from parchi.reader import Catalogue, History, Line, Reading, read
from parchi.reader.read import pieces_of

HERE = Path(__file__).parent
CAT = Catalogue.from_rows(rows())
USUALS = {"MAG70": "case", "PAR5": "case", "SUR1K": "piece", "TSA1K": "case", "LUX100": "dozen", "VIM10": "case"}
REGULAR = History([(n, sku, unit) for n in range(5, 0, -1) for sku, unit in USUALS.items()])


def simple(text: str, *_):
    """What a first attempt looks like: cut at separators, take the number, pick the closest name."""
    out = Reading()
    for part in re.split(r"[\n,;+.]| aur | and |\\n", text.lower()):
        num = re.search(r"\d+", part)
        name = re.sub(r"\d+|\b(peti|petti|packet|pkt|carton|box|bhej|do|bhaiya|darjan|kg)\b", " ", part).strip()
        if not num or not name:
            continue
        item = max(CAT.items.values(), key=lambda i: SequenceMatcher(None, name, i.name.lower()).ratio())
        unit = "case" if re.search(r"pet+i|carton|box|bori", part) else "dozen" if "darjan" in part else "piece"
        out.lines.append(Line(part, [], item.sku, float(num.group()), unit))
    return out


METHODS = {
    "Parchi": lambda t, shop: read(t, CAT, REGULAR if shop == "regular" else History()),
    "Parchi without order history": lambda t, shop: read(t, CAT, History()),
    "Simple closest-name matching": simple,
}


def load(name):
    for raw in (HERE / f"{name}.txt").read_text().splitlines():
        if raw.strip():
            shop, text, want = (p.strip() for p in raw.split(" | "))
            yield shop, text.replace("\\n", "\n"), want.split()


def judge(want: list[str], got: Reading) -> dict:
    """right: everything as expected. silent: a wrong line presented as certain, or a line
    dropped without a word. Anything else was asked about, which costs time but not money."""
    exact = [w for w in want if re.match(r"^[A-Z0-9]+:\d+$", w)]
    sure = [f"{l.sku}:{pieces_of(l, CAT.items[l.sku]):g}" for l in got.lines if l.state == "ok"]
    asked = sum(l.state == "ask" for l in got.lines)
    unknown = sum(l.state == "unknown" for l in got.lines)
    good = [w for w in exact if w in sure]
    wrong = [s for s in sure if s not in exact]
    lost = max(0, len(exact) - len(good) - len(wrong) - asked - unknown)
    side = [("repeat" in want) == got.repeat, ("rate" in want) == bool(got.price_of),
            ("balance" in want) == got.balance, ("trouble" in want) == bool(got.trouble),
            [float(w[4:]) for w in want if w.startswith("pay=")] == got.payments]
    gone = [w[1:] for w in want if w.startswith("-")]
    side.append(len(gone) == len(got.removed) and all(any(g in skus for skus, _ in got.removed) for g in gone))
    questions, missing = want.count("?"), want.count("x")
    right = (len(good) == len(exact) and not wrong and asked == questions and unknown == missing and all(side))
    return {"right": right, "silent": bool(wrong or lost), "lines": len(exact), "good": len(good)}


def score(method, name, show=False):
    total = {"n": 0, "right": 0, "silent": 0, "lines": 0, "good": 0}
    for shop, text, want in load(name):
        got = method(text, shop)
        j = judge(want, got)
        total["n"] += 1
        for k in j:
            total[k] += j[k]
        if show and not j["right"]:
            print(f"  {'SILENT ' if j['silent'] else 'asked  '} {text!r}\n      want {' '.join(want)}")
            print("      got ", "; ".join(f"{l.state}/{l.problem} {l.sku} {l.qty} {l.unit} «{l.phrase}»" for l in got.lines),
                  {k: v for k, v in vars(got).items() if v and k not in ("lines", "deliver_in", "yes")})
    return total


if __name__ == "__main__":
    for name in ("dev", "heldout", "heldout2"):
        print(f"\n{name}: {sum(1 for _ in load(name))} messages")
        for label, method in METHODS.items():
            t = score(method, name, "--show" in sys.argv and label == "Parchi")
            print(f"  {label:32} fully right {t['right']:>2}/{t['n']}   lines right {t['good']:>2}/{t['lines']}"
                  f"   silent mistakes {t['silent']:>2}")
