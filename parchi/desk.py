"""The conversation: a message comes in, an order takes shape, a reply is drafted."""
import json
from datetime import date, datetime, timedelta

from . import shop
from .db import tx
from .reader import answer, language, read
from .reader import words as W
from .reader.text import chunks, tokenize
from .shop import in_words, many, now, one, rupees

SAY = {
    "en": {
        "got": "Got your order:", "ask": "Please confirm:", "which": "{x}: which one?", "unit": "{x}: {n} peti or {n} packets?",
        "how_many": "{x}: how many?", "range": "{x}: {a} or {b}?", "size": "{x}: that pack is not available. We have:",
        "not_found": "“{x}”: we could not find this item. Which one do you mean?",
        "unusual": "{x}: {q}, is that right? It is more than you usually take. (yes / correct quantity)",
        "loose": "“{x}”: do you mean {o}? (yes / no)",
        "sure": "Order {n} confirmed:", "total": "Total {t} including GST.", "deliver": "Delivery: {d}.",
        "held": "We have your order. We will check and confirm shortly.",
        "paid": "Noted {a} payment. We will confirm once we see it in the bank.",
        "price": "{x}: {p} + GST each, peti of {c} {q} + GST", "yes_stock": "{x}: available", "no_stock": "{x}: out of stock right now",
        "due": "Your balance is {a}.", "late": "{a} of this is past its due date.", "clear": "Nothing is due from you. Thank you!",
        "trouble": "Sorry about that. We have noted it and will get back to you today.",
        "none_before": "We could not find an earlier order. Please send the list.",
        "gone": "Removed: {x}.", "too_late": "That order is already confirmed. We will check whether it can still be changed.",
        "days": ["today", "tomorrow"], "loose_item": "{x}: {p} + GST per kg",
        "nudge": "Hello {p} ji, it has been {d} days since your last order. Shall we send your usual? {items}. Reply “same order” to repeat it.",
        "remind": "Hello {p} ji, {a} is pending on your account, the oldest bill by {d} days. Please arrange the payment. Thank you.",
    },
    "hinglish": {
        "got": "Order mil gaya:", "ask": "Bas ye bata dijiye:", "which": "{x}: kaunsa wala?", "unit": "{x}: {n} peti ya {n} packet?",
        "how_many": "{x}: kitna bhejna hai?", "range": "{x}: {a} ya {b}?", "size": "{x}: ye pack nahi hai. Hamare paas:",
        "not_found": "“{x}”: ye item nahi mila. Kaunsa chahiye?",
        "unusual": "{x}: {q}, sahi hai? Aap aam taur par itna nahi lete. (haan / sahi quantity)",
        "loose": "“{x}”: matlab {o}? (haan / nahi)",
        "sure": "Order {n} pakka:", "total": "Total {t}, GST ke saath.", "deliver": "Delivery: {d}.",
        "held": "Order mil gaya. Check karke thodi der mein confirm karte hain.",
        "paid": "{a} payment note kar liya. Bank mein dikhte hi confirm karenge.",
        "price": "{x}: {p} + GST ek ka, peti ({c}) {q} + GST", "yes_stock": "{x}: hai", "no_stock": "{x}: abhi stock mein nahi hai",
        "due": "Aapka baki {a} hai.", "late": "Isme se {a} ki due date nikal chuki hai.", "clear": "Aapka kuch baki nahi hai. Dhanyavaad!",
        "trouble": "Maaf kijiye. Note kar liya hai, aaj hi dekh kar batate hain.",
        "none_before": "Pichla order nahi mila. List bhej dijiye.",
        "gone": "Hata diya: {x}.", "too_late": "Wo order confirm ho chuka hai. Badal sakte hain ya nahi, dekh kar batate hain.",
        "days": ["aaj", "kal"], "loose_item": "{x}: {p} + GST per kg",
        "nudge": "Namaste {p} ji, pichle order ko {d} din ho gaye. Wahi saman bhej dein? {items}. “Same order” likh dijiye, bhej denge.",
        "remind": "Namaste {p} ji, aapke khate mein {a} baki hai, sabse purana bill {d} din late hai. Payment kar dijiye. Dhanyavaad.",
    },
    "hi": {
        "got": "ऑर्डर मिल गया:", "ask": "बस ये बता दीजिए:", "which": "{x}: कौन सा वाला?", "unit": "{x}: {n} पेटी या {n} पैकेट?",
        "how_many": "{x}: कितना भेजना है?", "range": "{x}: {a} या {b}?", "size": "{x}: ये पैक नहीं है। हमारे पास:",
        "not_found": "“{x}”: ये आइटम नहीं मिला। कौन सा चाहिए?",
        "unusual": "{x}: {q}, सही है? आप आम तौर पर इतना नहीं लेते। (हाँ / सही मात्रा)",
        "loose": "“{x}”: मतलब {o}? (हाँ / नहीं)",
        "sure": "ऑर्डर {n} पक्का:", "total": "कुल {t}, GST के साथ।", "deliver": "डिलीवरी: {d}।",
        "held": "ऑर्डर मिल गया। चेक करके थोड़ी देर में कन्फर्म करते हैं।",
        "paid": "{a} पेमेंट नोट कर लिया। बैंक में दिखते ही कन्फर्म करेंगे।",
        "price": "{x}: {p} + GST एक का, पेटी ({c}) {q} + GST", "yes_stock": "{x}: है", "no_stock": "{x}: अभी स्टॉक में नहीं है",
        "due": "आपका बाकी {a} है।", "late": "इसमें से {a} की तारीख निकल चुकी है।", "clear": "आपका कुछ बाकी नहीं है। धन्यवाद!",
        "trouble": "माफ़ कीजिए। नोट कर लिया है, आज ही देख कर बताते हैं।",
        "none_before": "पिछला ऑर्डर नहीं मिला। लिस्ट भेज दीजिए।",
        "gone": "हटा दिया: {x}।", "too_late": "वो ऑर्डर कन्फर्म हो चुका है। बदल सकते हैं या नहीं, देख कर बताते हैं।",
        "days": ["आज", "कल"], "loose_item": "{x}: {p} + GST प्रति किलो",
        "nudge": "", "remind": "",
    },
}


def receive(con, customer_id: int, text: str, wa_id: str | None = None, at: str | None = None) -> int | None:
    """Handle one incoming message. Returns its id, or None if WhatsApp delivered it twice."""
    at = at or now()
    with tx(con):
        if wa_id and one(con, "SELECT 1 FROM messages WHERE wa_id=?", wa_id):
            return None
        mid = con.execute("INSERT INTO messages(customer_id,direction,text,at,status,wa_id) VALUES (?,'in',?,?,'read',?)",
                          (customer_id, text, at, wa_id)).lastrowid
        cat, hist = shop.catalogue(con), shop.history(con, customer_id)
        order = one(con, """SELECT * FROM orders WHERE customer_id=? AND status IN ('asking','held','ready')
                            ORDER BY id DESC LIMIT 1""", customer_id)
        answered, rest = _take_answers(con, order, text, cat, hist) if order else (0, text)
        got = read(rest, cat, hist)
        spoke = language(text)
        if not any(t.kind == "word" for t in tokenize(text)):      # "2" says nothing about language
            before = one(con, "SELECT notes FROM messages WHERE customer_id=? AND direction='in' AND id<? ORDER BY id DESC LIMIT 1", customer_id, mid)
            spoke = json.loads(before["notes"]).get("language", spoke) if before else spoke
        notes = {"language": spoke, "payments": got.payments, "price_of": got.price_of, "stock_of": got.stock_of,
                 "balance": got.balance, "trouble": got.trouble, "answered": answered,
                 "unread": [list(u) for u in got.unread] if not answered else []}

        for amount in got.payments:
            shop.receive_payment(con, customer_id, round(amount * 100), at, mid, claimed=True)
        for words in got.trouble:
            _issue(con, customer_id, mid, words, at)

        if got.is_order:
            order = _apply(con, customer_id, order, got, mid, at, notes)
        if order and (got.is_order or answered):
            due = _due_day(got, at)
            if due:
                con.execute("UPDATE orders SET deliver_on=? WHERE id=?", (due, order["id"]))
            con.execute("UPDATE messages SET order_id=?, notes=? WHERE id=?", (order["id"], json.dumps(notes, ensure_ascii=False), mid))
            shop.settle(con, order["id"], at)
        else:
            order = None
        understood = order or got.is_order or any(notes[k] for k in ("payments", "price_of", "stock_of", "balance", "trouble"))
        if got.unread and not understood:
            _issue(con, customer_id, mid, f"Could not read: {text}", at)
        con.execute("UPDATE messages SET notes=? WHERE id=?", (json.dumps(notes, ensure_ascii=False), mid))
        reply = compose(con, customer_id, order and order["id"], notes)
        if reply:
            draft(con, customer_id, reply, order and order["id"], at)
        return mid


def _issue(con, customer_id, mid, text, at):
    con.execute("INSERT INTO issues(customer_id,message_id,text,at) VALUES (?,?,?,?)", (customer_id, mid, text, at))


def _due_day(got, at: str) -> str | None:
    day = datetime.fromisoformat(at).date()
    if got.weekday is not None:
        return (day + timedelta(days=(got.weekday - day.weekday()) % 7 or 7)).isoformat()
    return (day + timedelta(days=got.deliver_in)).isoformat() if got.deliver_in is not None else None


def _take_answers(con, order, text, cat, hist) -> tuple[int, str]:
    """Use the message to settle open questions. Returns how many, and the message with the
    used parts blanked out so the rest can still be read as an order."""
    flags = {f["line_id"]: f for f in shop.check(con, order["id"]) if f["needs"] == "shop"}
    asked = [r for r in con.execute("SELECT * FROM order_lines WHERE order_id=? ORDER BY id", (order["id"],)) if r["id"] in flags]
    if not asked:
        return 0, text
    if any(t.kind == "word" and t.value in W.BALANCE_WORDS | W.PRICE_WORDS | W.PAY_WORDS for t in tokenize(text)):
        return 0, text
    parts = [(c.tokens[0].start, c.tokens[-1].end) for c in chunks(tokenize(text))]
    tries = [(0, len(text))] + parts if len(asked) == 1 else parts
    done, used = 0, []
    for row in asked:
        line = shop.line_from_row(row)
        for start, end in tries:
            if (start, end) in used:
                continue
            piece = text[start:end]
            words = {t.value for t in tokenize(piece) if t.kind == "word"}
            if words & W.NEGATE and row["state"] != "ok" and _about(line, piece, len(asked), cat):
                con.execute("DELETE FROM order_lines WHERE id=?", (row["id"],))   # "horlicks rehne do"
                used.append((start, end))
                done += 1
                break
            if line.state == "ok":                       # an unusual quantity, waiting for a yes
                ok = _yes_or_new_quantity(line, piece, cat, hist)
            else:
                ok = answer(line, piece, cat, hist)
            if ok:
                shop.save_line(con, order["id"], line, line_id=row["id"], qty_checked=int(row["state"] == "ok" or row["qty_checked"]))
                used.append((start, end))
                done += 1
                break
    rest = text
    for start, end in used:
        rest = rest[:start] + " " * (end - start) + rest[end:]
    return done, rest


def _about(line, piece: str, open_questions: int, cat) -> bool:
    """Is this "no" about this line? Either it repeats the line's words, or nothing else is open."""
    from .reader.text import atoms
    found = atoms(tokenize(piece), cat.exact)
    names = {a.value for a in found if a.kind == "word"}
    mine = {t.value for t in tokenize(line.phrase) if t.kind == "word"}
    if any(a.kind != "word" and a.kind != "neg" for a in found):
        return False                                     # "nahi, 70 wala" is an answer
    return bool(names & mine) or (not names and open_questions == 1)


def _yes_or_new_quantity(line, text, cat, hist) -> bool:
    words = {t.value for t in tokenize(text) if t.kind == "word"}
    trial = shop.Line(line.phrase, line.spans, line.sku, line.qty, line.unit, "ask", "how_many", reasons=line.reasons)
    if answer(trial, text, cat, hist):
        line.qty, line.unit, line.state, line.problem, line.options = trial.qty, trial.unit, trial.state, trial.problem, trial.options
        return True
    if words & W.YES and not words & W.NEGATE:
        line.reasons.append(f"They confirmed the quantity: “{text.strip()}”")
        return True
    return False


def _apply(con, customer_id, order, got, mid, at, notes):
    """Turn a reading into order lines, on the open order if there is one."""
    fresh = order is None
    if fresh:
        oid = con.execute("INSERT INTO orders(customer_id,status,created_at) VALUES (?,'ready',?)", (customer_id, at)).lastrowid
        order = one(con, "SELECT * FROM orders WHERE id=?", oid)
        shop.log(con, oid, "Parchi", "Read from a WhatsApp message", at)
    oid = order["id"]

    if got.repeat:
        last = one(con, """SELECT id FROM orders WHERE customer_id=? AND status IN ('confirmed','dispatched') AND id<>?
                           ORDER BY id DESC LIMIT 1""", customer_id, oid)
        if last:
            for r in con.execute("SELECT * FROM order_lines WHERE order_id=? ORDER BY id", (last["id"],)).fetchall():
                line = shop.line_from_row(r)
                line.phrase, line.spans, line.reasons = "", [], [f"Copied from order {last['id']}"]
                shop.save_line(con, oid, line, mid)
        else:
            notes["none_before"] = True

    names = {p["sku"]: p["name"] for p in many(con, "SELECT sku, name FROM products")}
    for skus, _ in got.removed:
        marks = ",".join("?" * len(skus))
        hit = many(con, f"SELECT id, sku FROM order_lines WHERE order_id=? AND sku IN ({marks})", oid, *skus)
        for r in hit:
            con.execute("DELETE FROM order_lines WHERE id=?", (r["id"],))
            notes.setdefault("gone", []).append(names[r["sku"]])
        if not hit and not got.repeat:
            sent = one(con, f"""SELECT o.id FROM orders o JOIN order_lines l ON l.order_id=o.id WHERE o.customer_id=?
                AND o.status='confirmed' AND l.sku IN ({marks}) ORDER BY o.id DESC LIMIT 1""", customer_id, *skus)
            if sent:
                _issue(con, customer_id, mid, f"Wants to change confirmed order {sent['id']}", at)
                notes["too_late"] = True

    for line in got.lines:
        same = line.sku and line.state == "ok" and one(
            con, "SELECT * FROM order_lines WHERE order_id=? AND sku=? AND state='ok'", oid, line.sku)
        if same and line.adding and not got.repeat and same["unit"] == line.unit:
            line.reasons.append(f"Added to the {same['said_qty']:g} already asked for")
            line.qty += same["said_qty"]
        if same:
            shop.save_line(con, oid, line, line_id=same["id"])
            con.execute("UPDATE order_lines SET phrase=?, spans=?, message_id=? WHERE id=?",
                        (line.phrase, json.dumps(line.spans), mid, same["id"]))
        else:
            shop.save_line(con, oid, line, mid)

    if fresh and not one(con, "SELECT 1 FROM order_lines WHERE order_id=?", oid):
        con.execute("DELETE FROM events WHERE order_id=?", (oid,))
        con.execute("DELETE FROM orders WHERE id=?", (oid,))      # nothing came of it
        return None
    return order


# ---------------------------------------------------------------- replies

def compose(con, customer_id: int, order_id: int | None, notes: dict) -> str:
    """The reply, in the customer's own language, built only from facts in the database."""
    say = SAY[notes.get("language", "hinglish")]
    products = {p["sku"]: p for p in many(con, "SELECT * FROM products")}
    out = []
    for amount in notes.get("payments", []):
        out.append(say["paid"].format(a=rupees(round(amount * 100))))
    for skus in notes.get("price_of", []):
        for p in (products[s] for s in skus[:4]):
            key = "loose_item" if p["size"] is None else "price"
            out.append(say[key].format(x=p["name"], p=rupees(p["price"]), c=p["case_size"], q=rupees(p["price"] * p["case_size"])))
    for skus in notes.get("stock_of", []):
        for p in (products[s] for s in skus[:4]):
            out.append(say["yes_stock" if p["on_hand"] > p["reserved"] else "no_stock"].format(x=p["name"]))
    if notes.get("balance"):
        d = shop.dues(con, customer_id)
        out.append(say["due"].format(a=rupees(d["outstanding"])) if d["outstanding"] > 0 else say["clear"])
        if d["overdue"]:
            out.append(say["late"].format(a=rupees(d["overdue"])))
    if notes.get("trouble"):
        out.append(say["trouble"])
    if notes.get("none_before"):
        out.append(say["none_before"])
    if notes.get("gone") and not order_id:
        out.append(say["gone"].format(x=", ".join(notes["gone"])))
    if notes.get("too_late"):
        out.append(say["too_late"])
    if order_id:
        out.append(order_text(con, order_id, say))
    return "\n".join(o for o in out if o)


def order_text(con, order_id: int, say: dict) -> str:
    order = one(con, "SELECT o.*, c.state_code FROM orders o JOIN customers c ON c.id=o.customer_id WHERE o.id=?", order_id)
    lines = shop.order_lines(con, order_id)
    listed = [f"• {l['name']}: {in_words(l['pieces'], l['case_size'], l['sku'])}" for l in lines if l["state"] == "ok"]
    if order["status"] in ("confirmed", "dispatched"):
        total = shop.bill(lines, order["state_code"])["total"]
        out = [say["sure"].format(n=order_id), *listed, say["total"].format(t=rupees(total))]
        if order["deliver_on"]:
            gap = (date.fromisoformat(order["deliver_on"]) - datetime.fromisoformat(order["created_at"]).date()).days
            out.append(say["deliver"].format(d=say["days"][gap] if 0 <= gap < 2 else f"{date.fromisoformat(order['deliver_on']):%d/%m}"))
        return "\n".join(out)
    if order["status"] != "asking":
        return "\n".join([say["held"], *listed]) if listed else ""
    flags = [f for f in shop.check(con, order_id) if f["needs"] == "shop"]
    by_id = {l["id"]: l for l in lines}
    names = {p["sku"]: p["name"] for p in many(con, "SELECT sku, name FROM products")}
    questions = []
    asked_unusual = {f["line_id"] for f in flags if f["kind"] == "unusual"}
    for f in flags:
        questions.append(question(by_id[f["line_id"]], f["kind"], say, names))
    listed = [f"• {l['name']}: {in_words(l['pieces'], l['case_size'], l['sku'])}" for l in lines
              if l["state"] == "ok" and l["id"] not in asked_unusual]
    return "\n".join(([say["got"], *listed] if listed else []) + [say["ask"], *questions])


def question(l: dict, kind: str, say: dict, names: dict) -> str:
    said = l["phrase"].strip() or l["name"] or ""
    if kind == "unusual":
        return say["unusual"].format(x=l["name"], q=in_words(l["pieces"], l["case_size"], l["sku"]))
    p = l["problem"]
    if p == "which" and len(l["options"]) == 1:
        return say["loose"].format(x=said, o=names[l["options"][0]])
    if p in ("which", "size"):
        choices = [f"   {n}) {names[s]}" for n, s in enumerate(l["options"][:6], 1)]
        return "\n".join([say[p].format(x=said), *choices])
    if p == "range":
        return say["range"].format(x=l["name"], a=f"{l['options'][0]:g}", b=f"{l['options'][1]:g}")
    if p == "unit":
        return say["unit"].format(x=l["name"], n=f"{l['said_qty']:g}")
    return say[p].format(x=l["name"] or said)


def draft(con, customer_id: int, text: str, order_id=None, at=None):
    """Keep at most one unsent reply per customer; a newer one replaces it."""
    con.execute("DELETE FROM messages WHERE customer_id=? AND direction='out' AND status='draft'", (customer_id,))
    con.execute("INSERT INTO messages(customer_id,direction,text,at,status,order_id) VALUES (?,'out',?,?,'draft',?)",
                (customer_id, text, at or now(), order_id))


def redraft(con, order_id: int):
    """The order changed in the office, so the waiting reply must say so."""
    order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
    if order["status"] in ("cancelled", "dispatched"):
        return
    last = one(con, "SELECT notes FROM messages WHERE customer_id=? AND direction='in' ORDER BY id DESC LIMIT 1", order["customer_id"])
    lang = json.loads(last["notes"]).get("language", "hinglish") if last else "hinglish"
    text = order_text(con, order_id, SAY[lang])
    if text:
        draft(con, order["customer_id"], text, order_id)
