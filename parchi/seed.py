"""Demo data: a fictional distributor, eight shops, three months of orders, one busy morning.

Everything goes through the same code as live orders, so invoices, stock and dues agree.
Phone numbers start with 0 after the country code, so they cannot belong to anyone.
"""
import random
from datetime import datetime, timedelta

from . import catalogue, desk, shop
from .db import TABLES, tx
from .reader.read import Line

SHOPS = [  # shop, person, area, state, limit in rupees, terms in days
    ("Sharma Kirana Store", "Ramesh Sharma", "Kanke Road", "20", 80000, 15),
    ("Khan Daily Needs", "Imran Khan", "Doranda", "20", 70000, 15),
    ("Gupta General Store", "Sunita Gupta", "Lalpur", "20", 60000, 15),
    ("Maa Tara Bhandar", "Subhash Mahato", "Purulia", "19", 90000, 21),
    ("New Bharat Provision", "Joseph Tirkey", "Harmu", "20", 25000, 15),
    ("Verma Mart", "Anil Verma", "Hinoo", "20", 75000, 15),
    ("Lakshmi Stores", "Lakshmi Devi", "Ratu Road", "20", 50000, 15),
    ("Anand Tea and Snacks", "Anand Oraon", "Morabadi", "20", 25000, 7),
]

# What each shop buys: (sku, quantity, unit), and how many days between orders.
BASKETS = {
    1: (7, [("MAG70", 2, "case"), ("PAR5", 3, "case"), ("SUR1K", 10, "piece"), ("TSA1K", 2, "case"), ("LUX100", 2, "dozen")]),
    2: (8, [("MAG70", 1, "case"), ("MAG140", 1, "case"), ("RED250", 10, "piece"), ("SUGL", 1, "case"), ("VIM10", 1, "case")]),
    3: (6, [("GDB10", 2, "case"), ("PAR5", 2, "case"), ("KUR10", 1, "case"), ("LAY10", 1, "case"), ("COL100", 1, "dozen")]),
    4: (10, [("FMO1", 2, "case"), ("SUGL", 2, "case"), ("SUR500", 1, "case"), ("RIN10", 1, "case"), ("PAR10", 2, "case")]),
    5: (9, [("AAT5", 3, "case"), ("FSO1", 2, "case"), ("TTP250", 10, "piece"), ("TSA1K", 1, "case")]),
    6: (8, [("WHL1K", 2, "case"), ("LIF100", 1, "case"), ("PCO100", 1, "dozen"), ("CLP1", 1, "case"), ("GHD1K", 1, "case")]),
    7: (6, [("PAR5", 1, "case"), ("MAG70", 1, "case"), ("EVH100", 1, "dozen"), ("HAL200", 10, "piece")]),
}

MORNING = [  # minutes ago, shop, message
    (182, 4, "Pichli baar wala order hi bhej do, bas surf mat bhejna"),
    (151, 3, "Namaste bhaiya, 5000 gpay kar diya hai. Kurkure ka rate kya hai?"),
    (118, 6, "same order bhej do kal tak"),
    (96, 5, "aata 5kg 6 peti, soya tel 3 peti aur chini 2 bori"),
    (64, 7, "kal ke maal me 2 packet haldiram phata hua nikla"),
    (37, 2, "मैगी 2 पेटी, रेड लेबल 10 पैकेट और विम 1 पेटी भेज दो"),
    (12, 1, "Bhaiya 2 peti maggi, 3 petti parle-g aur 10 pkt sarf excel, kal subah tak bhej dena"),
]


def fill(con):
    rng = random.Random(7)
    today = datetime.now().replace(second=0, microsecond=0)
    with tx(con):
        for t in TABLES:
            con.execute(f"DELETE FROM {t}")
        con.executemany("INSERT INTO settings VALUES (?,?)", [("auto_confirm", 1), ("auto_reply", 0)])
        for n, (name, person, area, state, limit, terms) in enumerate(SHOPS, 1):
            con.execute("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?)",
                        (n, name, person, f"91000000000{n}", area, state, f"DEMO-GSTIN-{n:02d}", limit * 100, terms))
        for r in catalogue.rows():
            con.execute("INSERT INTO products(sku,name,category,size,family,mrp,price,gst,hsn,case_size,words,on_hand) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (r["sku"], r["name"], r["category"], r["size"], r["family"], r["mrp"], round(r["price"] * 100),
                         r["gst"], r["hsn"], r["case"], r["words"], 10_000_000))

        visits = []
        for cid, (every, basket) in BASKETS.items():
            day = 84 - rng.randint(0, 4)
            stop = 17 if cid == 7 else 4             # Lakshmi Stores has gone quiet
            while day >= stop:
                visits.append((day, cid, basket))
                day -= every + rng.choice((-1, 0, 0, 1))
        for day, cid, basket in sorted(visits, key=lambda v: (-v[0], v[1])):
            at = (today - timedelta(days=day)).replace(hour=10 + cid % 6, minute=rng.randint(0, 59)).strftime("%Y-%m-%d %H:%M:%S")
            oid = con.execute("INSERT INTO orders(customer_id,status,created_at) VALUES (?,'ready',?)", (cid, at)).lastrowid
            for sku, qty, unit in basket if rng.random() < .55 else basket[:-1]:
                more = rng.choice((0, 0, 0, 1)) if unit == "case" else 0
                shop.save_line(con, oid, Line("", [], sku, qty + more, unit), qty_checked=1)
            # Past orders skip today's credit checks: they were settled at the time.
            con.execute("UPDATE orders SET status='confirmed', confirmed_at=? WHERE id=?", (at, oid))
            for l in shop.order_lines(con, oid):
                con.execute("UPDATE products SET reserved=reserved+? WHERE sku=?", (l["pieces"], l["sku"]))
            shop.dispatch(con, oid, at=at)

        # Shops pay what fell due before a cut-off; Verma Mart is far behind.
        for cid in BASKETS:
            behind = {6: 34, 5: 12}.get(cid, 9)
            for i in many_invoices(con, cid):
                paid_on = datetime.fromisoformat(i["date"]) + timedelta(days=rng.randint(6, 14))
                if (today - datetime.fromisoformat(i["date"])).days > behind:
                    shop.receive_payment(con, cid, i["total"], min(paid_on, today).strftime("%Y-%m-%d 17:00:00"))
        for r in catalogue.rows():
            con.execute("UPDATE products SET on_hand=? WHERE sku=?", (r["stock"], r["sku"]))
        for minutes, cid, text in MORNING:
            desk.receive(con, cid, text, at=(today - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S"))


def many_invoices(con, cid):
    return shop.many(con, "SELECT * FROM invoices WHERE customer_id=? ORDER BY date, no", cid)
