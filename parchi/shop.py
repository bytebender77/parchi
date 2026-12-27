"""The business rules: checks, orders, stock, invoices and payments."""
import json
from datetime import date, datetime, timedelta

from .db import tx
from .reader import Catalogue, History
from .reader.read import Line, pieces_of
from .reader.text import tokenize
from .reader.words import NEGATE, NUMBERS

SELLER = {"name": "Shree Balaji Distributors", "address": "Upper Bazaar, Ranchi, Jharkhand 834001",
          "gstin": "DEMO-GSTIN-SELLER", "state_code": "20", "prefix": "SBD"}
GRACE_DAYS = 7           # days past due before new orders wait for the owner
UNUSUAL = 3              # ask when a quantity is over this many times their largest so far
OPEN = ("asking", "held", "ready")


class Refused(Exception):
    """The change is not allowed; the message says why and what to do."""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def one(con, sql, *args):
    row = con.execute(sql, args).fetchone()
    return dict(row) if row else None


def many(con, sql, *args):
    return [dict(r) for r in con.execute(sql, args)]


def rupees(paise: int) -> str:
    """12345678 -> "₹1,23,456.78", with Indian digit grouping."""
    whole, part = divmod(abs(int(paise)), 100)
    s = str(whole)
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    s = f"{head},{tail}" if head else tail
    return f"{'-' if paise < 0 else ''}₹{s}" + (f".{part:02d}" if part else "")


def catalogue(con) -> Catalogue:
    return Catalogue.from_rows([{**p, "case": p["case_size"]} for p in many(con, "SELECT * FROM products")])


def history(con, customer_id: int) -> History:
    past = con.execute("""SELECT o.id, l.sku, l.unit FROM orders o JOIN order_lines l ON l.order_id = o.id
        WHERE o.customer_id = ? AND o.status IN ('confirmed','dispatched') AND l.sku IS NOT NULL AND l.unit IS NOT NULL
        ORDER BY o.id DESC LIMIT 120""", (customer_id,)).fetchall()
    learned = {r["phrase"]: r["sku"] for r in con.execute(
        # A meaning that two different shops share is safe to use for everyone.
        """SELECT phrase, MIN(sku) sku FROM learned GROUP BY phrase
           HAVING COUNT(DISTINCT customer_id) >= 2 AND COUNT(DISTINCT sku) = 1""")}
    learned |= {r["phrase"]: r["sku"] for r in con.execute(
        "SELECT phrase, sku FROM learned WHERE customer_id = ?", (customer_id,))}
    return History([tuple(r) for r in past], learned)


def setting(con, name: str) -> bool:
    row = one(con, "SELECT value FROM settings WHERE name = ?", name)
    return bool(row["value"]) if row else name == "auto_confirm"


def log(con, order_id, who, what, at=None):
    con.execute("INSERT INTO events(order_id, at, who, what) VALUES (?,?,?,?)", (order_id, at or now(), who, what))


# ---------------------------------------------------------------- order lines

def line_from_row(row) -> Line:
    return Line(phrase=row["phrase"], spans=json.loads(row["spans"]), sku=row["sku"], qty=row["said_qty"],
                unit=row["unit"], state=row["state"], problem=row["problem"], options=json.loads(row["options"]),
                reasons=json.loads(row["reasons"]))


def save_line(con, order_id, line: Line, message_id=None, line_id=None, qty_checked=0):
    pieces = None
    if line.sku:
        size = one(con, "SELECT case_size FROM products WHERE sku = ?", line.sku)["case_size"]
        if line.qty is not None and line.unit is not None:
            n = line.qty * {"case": size, "piece": 1, "dozen": 12, "kg": 1}[line.unit]
            pieces = int(n) if n == int(n) else None
    values = (line.sku, line.qty, line.unit, pieces, line.state, line.problem, json.dumps(line.options),
              json.dumps(line.reasons, ensure_ascii=False), qty_checked)
    if line_id:
        con.execute("""UPDATE order_lines SET sku=?, said_qty=?, unit=?, pieces=?, state=?, problem=?, options=?,
                       reasons=?, qty_checked=? WHERE id=?""", (*values, line_id))
        return line_id
    return con.execute("""INSERT INTO order_lines(sku, said_qty, unit, pieces, state, problem, options, reasons,
        qty_checked, order_id, phrase, spans, message_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (*values, order_id, line.phrase, json.dumps(line.spans), message_id)).lastrowid


def order_lines(con, order_id):
    rows = many(con, """SELECT l.*, p.name, p.price, p.gst, p.hsn, p.case_size, p.category,
        p.on_hand - p.reserved AS free FROM order_lines l LEFT JOIN products p ON p.sku = l.sku
        WHERE l.order_id = ? ORDER BY l.id""", order_id)
    for r in rows:
        for k in ("options", "reasons", "spans"):
            r[k] = json.loads(r[k])
    return rows


# ---------------------------------------------------------------- money

def bill(lines, state_code: str) -> dict:
    """GST totals. Same state: half CGST, half SGST. Another state: IGST."""
    taxable = tax = 0
    rows = []
    for l in lines:
        if not l["sku"] or not l["pieces"]:
            continue
        t = l["pieces"] * l["price"]
        x = (t * l["gst"] + 50) // 100
        taxable, tax = taxable + t, tax + x
        rows.append({**l, "taxable": t, "tax": x})
    local = state_code == SELLER["state_code"]
    cgst = tax // 2 if local else 0
    sgst = tax - cgst if local else 0
    exact = taxable + tax
    total = (exact + 50) // 100 * 100          # invoices are rounded to the rupee
    return {"lines": rows, "taxable": taxable, "cgst": cgst, "sgst": sgst, "igst": 0 if local else tax,
            "round_off": total - exact, "total": total}


def dues(con, customer_id, today: str | None = None) -> dict:
    today = today or date.today().isoformat()
    billed = one(con, "SELECT COALESCE(SUM(total),0) s FROM invoices WHERE customer_id=?", customer_id)["s"]
    got = one(con, "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE customer_id=? AND status='received'", customer_id)["s"]
    late = one(con, """SELECT COALESCE(SUM(total-paid),0) s, MIN(due) d FROM invoices
        WHERE customer_id=? AND paid < total AND due < ?""", customer_id, today)
    days = (date.fromisoformat(today) - date.fromisoformat(late["d"])).days if late["d"] else 0
    return {"outstanding": billed - got, "overdue": late["s"], "overdue_days": days}


# ---------------------------------------------------------------- checks

def check(con, order_id: int) -> list[dict]:
    """Everything standing between this order and confirmation.

    needs: "shop" means the customer must answer, "owner" means a decision in the office.
    """
    order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
    customer = one(con, "SELECT * FROM customers WHERE id=?", order["customer_id"])
    lines = order_lines(con, order_id)
    flags = []

    def flag(kind, needs, text, line=None, **more):
        flags.append({"kind": kind, "needs": needs, "text": text, "line_id": line and line["id"], **more})

    if not lines:
        flag("empty", "owner", "Nothing left on this order")
    for m in many(con, "SELECT notes FROM messages WHERE order_id=? AND direction='in'", order_id):
        for words, *_ in json.loads(m["notes"]).get("unread", []):
            # Small talk is harmless. An unread number or "no" could change the order.
            if any(t.kind == "num" or t.value in NEGATE or t.value in NUMBERS for t in tokenize(words)):
                flag("unread", "owner", f"Not sure what “{words}” means here")
    wanted: dict[str, int] = {}
    for l in lines:
        if l["state"] != "ok":
            flag("question", "shop", l["reasons"][-1] if l["reasons"] else "Needs an answer", l)
            continue
        wanted[l["sku"]] = wanted.get(l["sku"], 0) + l["pieces"]
        if not l["qty_checked"]:
            past = one(con, """SELECT COUNT(*) n, MAX(l.pieces) most FROM order_lines l JOIN orders o ON o.id=l.order_id
                WHERE o.customer_id=? AND l.sku=? AND o.status IN ('confirmed','dispatched') AND o.id<>?""",
                customer["id"], l["sku"], order_id)
            if past["n"] >= 3 and l["pieces"] > UNUSUAL * past["most"]:
                flag("unusual", "shop", f"{l['name']}: {in_words(l['pieces'], l['case_size'], l['sku'])} is far above their "
                     f"largest so far, {in_words(past['most'], l['case_size'], l['sku'])}", l)
    for l in lines:
        if l["state"] == "ok" and wanted.get(l["sku"], 0) > l["free"]:
            wanted[l["sku"]] = 0               # report a product once
            flag("stock", "owner", f"{l['name']}: only {in_words(l['free'], l['case_size'], l['sku'])} free", l, free=l["free"],
                 swaps=[s["sku"] for s in many(con, """SELECT sku FROM products WHERE category=? AND sku<>?
                     AND on_hand-reserved >= ? ORDER BY ABS(price-?) LIMIT 2""",
                     l["category"], l["sku"], l["pieces"], l["price"])])

    total = bill(lines, customer["state_code"])["total"]
    owed = dues(con, customer["id"])
    waiting = 0
    for o in many(con, "SELECT id FROM orders WHERE customer_id=? AND status='confirmed' AND id<>?", customer["id"], order_id):
        waiting += bill(order_lines(con, o["id"]), customer["state_code"])["total"]
    if total and owed["outstanding"] + waiting + total > customer["credit_limit"]:
        flag("credit", "owner", f"Would owe {rupees(owed['outstanding'] + waiting + total)} against a limit of "
             f"{rupees(customer['credit_limit'])}")
    if owed["overdue_days"] > GRACE_DAYS:
        flag("overdue", "owner", f"{rupees(owed['overdue'])} is overdue, the oldest by {owed['overdue_days']} days")
    if wanted:
        mine = sorted((l["sku"] or "", l["pieces"] or 0) for l in lines)
        since = (datetime.fromisoformat(order["created_at"]) - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        for o in many(con, """SELECT id FROM orders WHERE customer_id=? AND id<>? AND status IN ('confirmed','dispatched')
                AND created_at BETWEEN ? AND ?""", customer["id"], order_id, since, order["created_at"]):
            if sorted((l["sku"] or "", l["pieces"] or 0) for l in order_lines(con, o["id"])) == mine:
                flag("duplicate", "owner", f"Same items as order {o['id']} from the last 24 hours")
                break
    return flags


def in_words(pieces: int, case: int, sku: str = "") -> str:
    """960 with 96 a case -> "10 peti"."""
    unit, loose = ("bori", "kg") if sku == "SUGL" else ("peti", "pcs")
    cases, rest = divmod(pieces or 0, case)
    if cases and rest:
        return f"{cases} {unit} + {rest} {loose}"
    return f"{cases} {unit}" if cases else f"{rest} {loose}"


def settle(con, order_id: int, at=None) -> str:
    """Work out where an open order stands, and confirm it if nothing is in the way."""
    order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
    if order["status"] not in OPEN:
        return order["status"]
    flags = check(con, order_id)
    needs = {f["needs"] for f in flags}
    status = "asking" if "shop" in needs else "held" if needs else "ready"
    con.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
    if status == "ready" and setting(con, "auto_confirm"):
        confirm(con, order_id, who="Parchi", at=at)
        con.execute("UPDATE orders SET auto=1 WHERE id=?", (order_id,))
        status = "confirmed"
    return status


# ---------------------------------------------------------------- order lifecycle

def confirm(con, order_id: int, who="Owner", note: str = "", at=None):
    """Confirm and reserve stock, all or nothing."""
    with tx(con):
        order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
        if not order or order["status"] not in OPEN:
            raise Refused("This order is not waiting to be confirmed")
        flags = check(con, order_id)
        for f in flags:
            if f["needs"] == "shop" or f["kind"] in ("stock", "empty"):
                raise Refused(f["text"])
        if flags and not note.strip():
            raise Refused("Write a short reason to confirm this order: " + "; ".join(f["text"] for f in flags))
        for l in order_lines(con, order_id):
            took = con.execute("UPDATE products SET reserved = reserved + ? WHERE sku=? AND on_hand - reserved >= ?",
                               (l["pieces"], l["sku"], l["pieces"])).rowcount
            if not took:
                raise Refused(f"{l['name']} just ran short")
        con.execute("UPDATE orders SET status='confirmed', confirmed_at=? WHERE id=?", (at or now(), order_id))
        why = f"Confirmed despite: {'; '.join(f['text'] for f in flags)}. Reason: {note.strip()}" if flags else \
            "Confirmed, every check passed" if who == "Parchi" else "Confirmed"
        log(con, order_id, who, why, at)


def cancel(con, order_id: int, who="Owner", why="Cancelled"):
    with tx(con):
        order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
        if not order or order["status"] not in (*OPEN, "confirmed"):
            raise Refused("Only an order that has not left can be cancelled")
        if order["status"] == "confirmed":
            for l in order_lines(con, order_id):
                con.execute("UPDATE products SET reserved = reserved - ? WHERE sku=?", (l["pieces"], l["sku"]))
        con.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
        log(con, order_id, who, why)


def dispatch(con, order_id: int, who="Owner", at=None) -> str:
    """Send the goods: take them out of stock and raise the GST invoice in the same change."""
    with tx(con):
        order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
        if not order or order["status"] != "confirmed":
            raise Refused("Confirm the order first")
        customer = one(con, "SELECT * FROM customers WHERE id=?", order["customer_id"])
        at = at or now()
        day = date.fromisoformat(at[:10])
        b = bill(order_lines(con, order_id), customer["state_code"])
        for l in b["lines"]:
            con.execute("UPDATE products SET reserved = reserved - ?, on_hand = on_hand - ? WHERE sku=?",
                        (l["pieces"], l["pieces"], l["sku"]))
        year = day.year if day.month >= 4 else day.year - 1        # Indian financial year
        series = f"{SELLER['prefix']}/{year % 100}-{(year + 1) % 100}/"
        n = one(con, "SELECT COUNT(*) n FROM invoices WHERE no LIKE ?", series + "%")["n"] + 1
        no = f"{series}{n:04d}"
        con.execute("INSERT INTO invoices(no,order_id,customer_id,date,due,taxable,cgst,sgst,igst,round_off,total) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (no, order_id, customer["id"], day.isoformat(), (day + timedelta(days=customer["terms_days"])).isoformat(),
                     b["taxable"], b["cgst"], b["sgst"], b["igst"], b["round_off"], b["total"]))
        con.executemany("INSERT INTO invoice_lines VALUES (?,?,?,?,?,?,?,?,?)",
                        [(no, l["sku"], l["name"], l["hsn"], l["pieces"], l["price"], l["gst"], l["taxable"], l["tax"]) for l in b["lines"]])
        con.execute("UPDATE orders SET status='dispatched', dispatched_at=? WHERE id=?", (at, order_id))
        log(con, order_id, who, f"Dispatched with invoice {no}", at)
        _spread_payments(con, customer["id"])                       # use any advance
        return no


def receive_payment(con, customer_id: int, amount: int, at=None, message_id=None, claimed=False) -> int:
    if amount <= 0:
        raise Refused("The amount must be more than zero")
    with tx(con):
        pid = con.execute("INSERT INTO payments(customer_id,amount,at,status,message_id) VALUES (?,?,?,?,?)",
                          (customer_id, amount, at or now(), "claimed" if claimed else "received", message_id)).lastrowid
        _spread_payments(con, customer_id)
        _recheck(con, customer_id)
        return pid


def decide_payment(con, payment_id: int, received: bool):
    """A customer saying "paid" changes nothing until someone sees the money."""
    with tx(con):
        p = one(con, "SELECT * FROM payments WHERE id=? AND status='claimed'", payment_id)
        if not p:
            raise Refused("This payment was already dealt with")
        con.execute("UPDATE payments SET status=? WHERE id=?", ("received" if received else "rejected", payment_id))
        _spread_payments(con, p["customer_id"])
        _recheck(con, p["customer_id"])


def _recheck(con, customer_id):
    """Money arrived: orders held only for credit may now go through."""
    for o in many(con, "SELECT id FROM orders WHERE customer_id=? AND status='held'", customer_id):
        settle(con, o["id"])


def _spread_payments(con, customer_id):
    """Clear the oldest invoices first. Recomputed from scratch, so it can never drift."""
    left = one(con, "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE customer_id=? AND status='received'", customer_id)["s"]
    for i in many(con, "SELECT no, total FROM invoices WHERE customer_id=? ORDER BY date, no", customer_id):
        used = min(left, i["total"])
        con.execute("UPDATE invoices SET paid=? WHERE no=?", (used, i["no"]))
        left -= used


# ---------------------------------------------------------------- editing an open order

def _open_order(con, order_id):
    order = one(con, "SELECT * FROM orders WHERE id=?", order_id)
    if not order or order["status"] not in OPEN:
        raise Refused("This order is already confirmed and can no longer be edited")
    return order


def edit_line(con, order_id: int, line_id: int, sku=None, qty=None, unit=None):
    """A person corrects a line. If they chose something Parchi had not even considered,
    that shop's words are remembered for next time."""
    with tx(con):
        order = _open_order(con, order_id)
        row = one(con, "SELECT * FROM order_lines WHERE id=? AND order_id=?", line_id, order_id)
        if not row:
            raise Refused("That line is no longer on the order")
        line = line_from_row(row)
        if sku and (sku != line.sku or line.state != "ok"):
            if not one(con, "SELECT 1 FROM products WHERE sku=?", sku):
                raise Refused("No such product")
            considered = sku in line.options and len(line.options) > 1
            if not considered and line.phrase:
                words = spoken_name(con, line.phrase)
                if words:
                    con.execute("INSERT OR REPLACE INTO learned VALUES (?,?,?)", (order["customer_id"], words, sku))
                    line.reasons.append(f"Learned: “{words}” means this for this shop")
            line.sku = sku
        if qty is not None:
            line.qty = qty
        if unit:
            line.unit = unit
        item = catalogue(con).items.get(line.sku)
        line.state, line.problem, line.options = "ok", None, []
        n = pieces_of(line, item) if item else None
        if not item:
            line.ask("not_found", reason="Pick the product")
        elif n is None:
            line.ask("unit" if line.qty else "how_many", ["case", "piece"] if line.qty else [], "Quantity still missing")
        elif n <= 0 or n != int(n):
            raise Refused("The quantity must come to a whole number of pieces")
        line.reasons.append("Set by you")
        save_line(con, order_id, line, line_id=line_id, qty_checked=1)
        log(con, order_id, "Owner", f"Changed “{line.phrase or line.sku}”")
        return settle(con, order_id)


def spoken_name(con, phrase: str) -> str:
    """The product words in a phrase, in the form the reader looks them up."""
    from .reader.text import atoms, tokenize
    cat = catalogue(con)
    return " ".join(a.value for a in atoms(tokenize(phrase), cat.exact) if a.kind == "word")


def add_line(con, order_id: int, sku: str, qty: float, unit: str):
    with tx(con):
        _open_order(con, order_id)
        if not one(con, "SELECT 1 FROM products WHERE sku=?", sku):
            raise Refused("No such product")
        if qty <= 0:
            raise Refused("The quantity must be more than zero")
        save_line(con, order_id, Line("", [], sku, qty, unit, reasons=["Added by you"]), qty_checked=1)
        log(con, order_id, "Owner", f"Added {sku}")
        return settle(con, order_id)


def drop_line(con, order_id: int, line_id: int):
    with tx(con):
        _open_order(con, order_id)
        con.execute("DELETE FROM order_lines WHERE id=? AND order_id=?", (line_id, order_id))
        log(con, order_id, "Owner", "Removed a line")
        return settle(con, order_id)


def add_stock(con, sku: str, pieces: int):
    if pieces <= 0:
        raise Refused("The quantity must be more than zero")
    with tx(con):
        if not con.execute("UPDATE products SET on_hand = on_hand + ? WHERE sku=?", (pieces, sku)).rowcount:
            raise Refused("No such product")
        # Orders that were only waiting for stock may now go through.
        for o in many(con, "SELECT DISTINCT o.id FROM orders o JOIN order_lines l ON l.order_id=o.id WHERE o.status='held' AND l.sku=?", sku):
            settle(con, o["id"])
