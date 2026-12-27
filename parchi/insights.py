"""What the order history says about shops and stock."""
from datetime import date, datetime
from statistics import median

from . import shop
from .desk import SAY
from .shop import in_words, many, one, rupees


def customers(con) -> list[dict]:
    today = date.today()
    out = []
    for c in many(con, "SELECT * FROM customers ORDER BY shop"):
        days = [date.fromisoformat(r["d"]) for r in many(con, """SELECT DISTINCT substr(created_at,1,10) d FROM orders
            WHERE customer_id=? AND status IN ('confirmed','dispatched') ORDER BY d""", c["id"])]
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        every = median(gaps) if len(gaps) >= 3 else None
        since = (today - days[-1]).days if days else None
        d = shop.dues(con, c["id"])
        usual = many(con, """SELECT p.sku, p.name, COUNT(DISTINCT o.id) n, l.unit, p.case_size,
              CAST(AVG(l.pieces) AS INTEGER) avg_pieces FROM order_lines l JOIN orders o ON o.id=l.order_id
              JOIN products p ON p.sku=l.sku WHERE o.customer_id=? AND o.status IN ('confirmed','dispatched')
              GROUP BY p.sku ORDER BY n DESC, p.name LIMIT 5""", c["id"])
        row = {**c, **d, "orders": len(days), "every": every, "since": since,
               "quiet": bool(every and since > max(every * 1.8, every + 2)),
               "usual": [{"name": u["name"], "times": u["n"]} for u in usual],
               "learned": many(con, "SELECT l.phrase, p.name FROM learned l JOIN products p USING(sku) WHERE customer_id=?", c["id"])}
        say = SAY["hinglish"]
        if row["quiet"]:
            last = one(con, "SELECT id FROM orders WHERE customer_id=? AND status IN ('confirmed','dispatched') ORDER BY id DESC LIMIT 1", c["id"])
            items = ", ".join(f"{l['name']} {in_words(l['pieces'], l['case_size'], l['sku'])}" for l in shop.order_lines(con, last["id"]))
            row["nudge"] = say["nudge"].format(p=c["person"].split()[0], d=since, items=items)
        if d["overdue"]:
            row["remind"] = say["remind"].format(p=c["person"].split()[0], a=rupees(d["overdue"]), d=d["overdue_days"])
        out.append(row)
    return out


def stock(con) -> list[dict]:
    """Days of cover from the last 30 days of dispatches, soonest to run out first."""
    out = []
    for p in many(con, """SELECT p.*, COALESCE((SELECT SUM(l.pieces) FROM invoice_lines l JOIN invoices i ON i.no=l.invoice_no
            WHERE l.sku=p.sku AND i.date >= date('now','localtime','-30 days')),0) sold FROM products p"""):
        free = p["on_hand"] - p["reserved"]
        p["free"], p["cover"] = free, round(free / (p["sold"] / 30)) if p["sold"] else None
        need = p["sold"] * 21 // 30 - free                    # top up to three weeks
        p["buy_cases"] = -(-need // p["case_size"]) if p["cover"] is not None and p["cover"] < 10 and need > 0 else 0
        p["free_words"] = in_words(free, p["case_size"], p["sku"])
        out.append(p)
    return sorted(out, key=lambda p: (p["cover"] is None, p["cover"] or 0, p["name"]))


def today(con) -> dict:
    day = datetime.now().strftime("%Y-%m-%d")
    row = one(con, """SELECT COUNT(*) orders, COALESCE(SUM(auto),0) auto,
        COALESCE(SUM(status IN ('asking')),0) asking, COALESCE(SUM(status='held'),0) held
        FROM orders WHERE substr(created_at,1,10)=? AND status<>'cancelled'""", day)
    value = 0
    for o in many(con, """SELECT o.id, c.state_code FROM orders o JOIN customers c ON c.id=o.customer_id
            WHERE substr(o.created_at,1,10)=? AND o.status IN ('confirmed','dispatched')""", day):
        value += shop.bill(shop.order_lines(con, o["id"]), o["state_code"])["total"]
    return {**row, "value": value}
