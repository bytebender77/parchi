"""HTTP API and pages. Every rule lives in shop.py and desk.py; this file only translates."""
import csv
import html
import io
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, desk, insights, second_reader, seed, shop, whatsapp
from .db import tx
from .shop import Refused, in_words, many, one, rupees

STATIC = Path(__file__).parent.parent / "static"


@asynccontextmanager
async def start(_):
    con = db.connect()
    if not one(con, "SELECT 1 FROM products LIMIT 1"):
        seed.fill(con)
    con.close()
    yield


app = FastAPI(title="Parchi", lifespan=start)


def database():
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


@app.exception_handler(Refused)
def refused(_, e: Refused):
    return JSONResponse({"detail": str(e)}, status_code=409)


def need(row, what="record"):
    if not row:
        raise HTTPException(404, f"No such {what}")
    return row


class NewMessage(BaseModel):
    customer_id: int
    text: str = Field(min_length=1, max_length=2000)


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class LineEdit(BaseModel):
    sku: str | None = None
    qty: float | None = Field(None, gt=0, le=100000)
    unit: str | None = Field(None, pattern="^(case|piece|dozen|kg)$")


class NewLine(BaseModel):
    sku: str
    qty: float = Field(gt=0, le=100000)
    unit: str = Field(pattern="^(case|piece|dozen|kg)$")


class Note(BaseModel):
    note: str = Field("", max_length=300)


class Payment(BaseModel):
    customer_id: int
    rupees: float = Field(gt=0, le=10_000_000)


class Cases(BaseModel):
    cases: int = Field(gt=0, le=10000)


class Switch(BaseModel):
    on: bool


# ---------------------------------------------------------------- inbox

def show_order(con, order_id: int) -> dict:
    o = need(one(con, "SELECT o.*, c.shop, c.state_code, c.person FROM orders o JOIN customers c ON c.id=o.customer_id WHERE o.id=?", order_id), "order")
    lines = shop.order_lines(con, order_id)
    b = shop.bill(lines, o["state_code"])
    for l in lines:
        l["words"] = in_words(l["pieces"], l["case_size"], l["sku"]) if l["pieces"] else None
        l["amount"] = l["pieces"] * l["price"] if l["pieces"] else None
    inv = one(con, "SELECT no FROM invoices WHERE order_id=?", order_id)
    return {**o, "lines": lines, "flags": shop.check(con, order_id) if o["status"] in shop.OPEN else [],
            "bill": {k: b[k] for k in ("taxable", "cgst", "sgst", "igst", "round_off", "total")},
            "invoice": inv and inv["no"], "events": many(con, "SELECT at, who, what FROM events WHERE order_id=? ORDER BY id", order_id)}


@app.get("/api/inbox")
def inbox(con=Depends(database)):
    rows = many(con, """SELECT c.id, c.shop, c.person, c.area, m.text, m.at, m.direction, m.status AS sent,
        (SELECT COUNT(*) FROM messages d WHERE d.customer_id=c.id AND d.status='draft') AS drafts,
        (SELECT o.status FROM orders o WHERE o.customer_id=c.id AND o.status<>'cancelled' AND substr(o.created_at,1,10) >= date('now','localtime','-1 day') ORDER BY o.id DESC LIMIT 1) AS order_status,
        (SELECT COUNT(*) FROM payments p WHERE p.customer_id=c.id AND p.status='claimed')
          + (SELECT COUNT(*) FROM issues i WHERE i.customer_id=c.id AND i.open=1) AS todo
        FROM customers c LEFT JOIN messages m ON m.id = (SELECT MAX(id) FROM messages x WHERE x.customer_id=c.id AND x.direction='in')
        ORDER BY m.at IS NULL, m.at DESC, c.shop""")
    return {"threads": rows, "today": insights.today(con), "whatsapp": whatsapp.ready(), "ai": second_reader.ready(),
            "settings": {n: shop.setting(con, n) for n in ("auto_confirm", "auto_reply")}}


@app.get("/api/threads/{customer_id}")
def thread(customer_id: int, order: int | None = None, con=Depends(database)):
    c = need(one(con, "SELECT * FROM customers WHERE id=?", customer_id), "customer")
    msgs = many(con, "SELECT * FROM (SELECT * FROM messages WHERE customer_id=? ORDER BY id DESC LIMIT 60) ORDER BY id", customer_id)
    for m in msgs:
        m["notes"] = json.loads(m["notes"])
        m["spans"] = [{"line": r["id"], "state": r["state"], "at": json.loads(r["spans"])} for r in
                      many(con, "SELECT id, state, spans FROM order_lines WHERE message_id=?", m["id"])]
    ids = many(con, "SELECT id FROM orders WHERE customer_id=? AND id=?", customer_id, order) if order else \
        many(con, "SELECT id FROM orders WHERE customer_id=? AND status<>'cancelled' ORDER BY id DESC LIMIT 1", customer_id)
    return {"customer": {**c, **shop.dues(con, customer_id)}, "messages": msgs,
            "order": show_order(con, ids[0]["id"]) if ids else None,
            "claims": many(con, "SELECT * FROM payments WHERE customer_id=? AND status='claimed'", customer_id),
            "issues": many(con, "SELECT * FROM issues WHERE customer_id=? AND open=1", customer_id)}


def after_message(con, customer_id: int):
    """With auto-reply on, send the draft straight away."""
    if shop.setting(con, "auto_reply"):
        d = one(con, "SELECT id, text FROM messages WHERE customer_id=? AND status='draft'", customer_id)
        if d:
            deliver(con, d["id"], d["text"])


def deliver(con, message_id: int, text: str):
    m = need(one(con, "SELECT m.*, c.phone FROM messages m JOIN customers c ON c.id=m.customer_id WHERE m.id=? AND m.status IN ('draft','failed')", message_id), "waiting reply")
    status = "sent"
    if whatsapp.ready():
        try:
            whatsapp.send(m["phone"], text)
        except httpx.HTTPError:
            status = "failed"
    con.execute("UPDATE messages SET text=?, status=?, at=? WHERE id=?", (text, status, shop.now(), message_id))
    return status


@app.post("/api/messages")
def new_message(body: NewMessage, con=Depends(database)):
    need(one(con, "SELECT 1 FROM customers WHERE id=?", body.customer_id), "customer")
    desk.receive(con, body.customer_id, body.text)
    after_message(con, body.customer_id)
    return thread(body.customer_id, con=con)


@app.post("/api/replies/{message_id}/send")
def send_reply(message_id: int, body: Text, con=Depends(database)):
    return {"status": deliver(con, message_id, body.text)}


@app.post("/api/customers/{customer_id}/write")
def write(customer_id: int, body: Text, con=Depends(database)):
    """Put a nudge or a reminder in the chat as a draft."""
    need(one(con, "SELECT 1 FROM customers WHERE id=?", customer_id), "customer")
    with tx(con):
        desk.draft(con, customer_id, body.text)
    return {"ok": True}


@app.post("/api/issues/{issue_id}/close")
def close_issue(issue_id: int, con=Depends(database)):
    con.execute("UPDATE issues SET open=0 WHERE id=?", (issue_id,))
    return {"ok": True}


# ---------------------------------------------------------------- orders

@app.get("/api/orders")
def orders(con=Depends(database)):
    rows = many(con, """SELECT o.id, o.status, o.created_at, o.deliver_on, o.auto, c.shop, c.id AS customer_id, c.state_code, i.no AS invoice, i.total, i.paid
        FROM orders o JOIN customers c ON c.id=o.customer_id LEFT JOIN invoices i ON i.order_id=o.id ORDER BY o.id DESC LIMIT 100""")
    for r in rows:
        if r["total"] is None:
            r["total"] = shop.bill(shop.order_lines(con, r["id"]), r["state_code"])["total"]
    return rows


@app.get("/api/orders/{order_id}")
def order(order_id: int, con=Depends(database)):
    return show_order(con, order_id)


def changed(con, order_id: int):
    with tx(con):
        desk.redraft(con, order_id)
    return show_order(con, order_id)


@app.patch("/api/orders/{order_id}/lines/{line_id}")
def edit_line(order_id: int, line_id: int, body: LineEdit, con=Depends(database)):
    shop.edit_line(con, order_id, line_id, body.sku, body.qty, body.unit)
    return changed(con, order_id)


@app.delete("/api/orders/{order_id}/lines/{line_id}")
def drop_line(order_id: int, line_id: int, con=Depends(database)):
    shop.drop_line(con, order_id, line_id)
    return changed(con, order_id)


@app.post("/api/orders/{order_id}/lines")
def add_line(order_id: int, body: NewLine, con=Depends(database)):
    shop.add_line(con, order_id, body.sku, body.qty, body.unit)
    return changed(con, order_id)


@app.post("/api/orders/{order_id}/lines/{line_id}/suggest")
def suggest(order_id: int, line_id: int, con=Depends(database)):
    """Ask the optional language model about a phrase the rules could not read."""
    if not second_reader.ready():
        raise HTTPException(409, "No language model is set up")
    l = need(one(con, "SELECT phrase FROM order_lines WHERE id=? AND order_id=?", line_id, order_id), "line")
    products = many(con, "SELECT sku, name, category FROM products")
    try:
        return {"skus": second_reader.suggest(l["phrase"], products)}
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(502, "The language model did not answer. You can still pick the product yourself.")


@app.post("/api/orders/{order_id}/confirm")
def confirm(order_id: int, body: Note, con=Depends(database)):
    shop.confirm(con, order_id, note=body.note)
    return changed(con, order_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: int, body: Note, con=Depends(database)):
    shop.cancel(con, order_id, why=f"Cancelled. {body.note}".strip())
    with tx(con):
        con.execute("DELETE FROM messages WHERE order_id=? AND status='draft'", (order_id,))
    return show_order(con, order_id)


@app.post("/api/orders/{order_id}/dispatch")
def dispatch(order_id: int, con=Depends(database)):
    shop.dispatch(con, order_id)
    return show_order(con, order_id)


# ---------------------------------------------------------------- stock, customers, money

def redraft_released(con, change):
    """Run a change, then update the reply on every order it released."""
    held = {r["id"] for r in many(con, "SELECT id FROM orders WHERE status='held'")}
    change()
    with tx(con):
        for r in many(con, "SELECT id FROM orders WHERE status='confirmed'"):
            if r["id"] in held:
                desk.redraft(con, r["id"])


@app.get("/api/products")
def products(con=Depends(database)):
    return insights.stock(con)


@app.post("/api/products/{sku}/receive")
def receive_stock(sku: str, body: Cases, con=Depends(database)):
    p = need(one(con, "SELECT case_size FROM products WHERE sku=?", sku), "product")
    redraft_released(con, lambda: shop.add_stock(con, sku, body.cases * p["case_size"]))
    return {"ok": True}


@app.get("/api/customers")
def customers(con=Depends(database)):
    return insights.customers(con)


@app.post("/api/payments")
def payment(body: Payment, con=Depends(database)):
    need(one(con, "SELECT 1 FROM customers WHERE id=?", body.customer_id), "customer")
    redraft_released(con, lambda: shop.receive_payment(con, body.customer_id, round(body.rupees * 100)))
    return {"ok": True}


@app.post("/api/payments/{payment_id}/{decision}")
def decide_payment(payment_id: int, decision: str, con=Depends(database)):
    if decision not in ("received", "rejected"):
        raise HTTPException(404)
    redraft_released(con, lambda: shop.decide_payment(con, payment_id, decision == "received"))
    return {"ok": True}


@app.post("/api/settings/{name}")
def set_setting(name: str, body: Switch, con=Depends(database)):
    if name not in ("auto_confirm", "auto_reply"):
        raise HTTPException(404)
    con.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (name, int(body.on)))
    return {"ok": True}


@app.post("/api/demo/reset")
def reset(con=Depends(database)):
    seed.fill(con)
    return {"ok": True}


@app.get("/api/invoices.csv")
def invoices_csv(con=Depends(database)):
    """One row per invoice line, for a GST return or an import into accounting software."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["invoice", "date", "customer", "gstin", "state", "hsn", "item", "pieces", "rate", "taxable", "gst_percent", "gst", "invoice_total"])
    for r in con.execute("""SELECT i.no, i.date, c.shop, c.gstin, c.state_code, l.hsn, l.name, l.pieces, l.price/100.0, l.taxable/100.0, l.gst, l.tax/100.0, i.total/100.0
            FROM invoices i JOIN invoice_lines l ON l.invoice_no=i.no JOIN customers c ON c.id=i.customer_id ORDER BY i.no"""):
        # Text that starts like a formula is quoted so a spreadsheet will not run it.
        w.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for v in r])
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=invoices.csv"})


@app.get("/invoice/{order_id}", response_class=HTMLResponse)
def invoice(order_id: int, con=Depends(database)):
    i = need(one(con, "SELECT i.*, c.shop, c.person, c.area, c.gstin, c.state_code FROM invoices i JOIN customers c ON c.id=i.customer_id WHERE i.order_id=?", order_id), "invoice")
    e = lambda v: html.escape(str(v))
    rows = "".join(f"<tr><td>{n}</td><td>{e(l['name'])}</td><td>{l['hsn']}</td><td class=n>{l['pieces']}</td><td class=n>{rupees(l['price'])}</td>"
                   f"<td class=n>{rupees(l['taxable'])}</td><td class=n>{l['gst']}%</td><td class=n>{rupees(l['tax'])}</td></tr>"
                   for n, l in enumerate(many(con, "SELECT * FROM invoice_lines WHERE invoice_no=?", i["no"]), 1))
    taxes = f"<tr><td>IGST</td><td class=n>{rupees(i['igst'])}</td></tr>" if i["igst"] else \
        f"<tr><td>CGST</td><td class=n>{rupees(i['cgst'])}</td></tr><tr><td>SGST</td><td class=n>{rupees(i['sgst'])}</td></tr>"
    s = shop.SELLER
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Invoice {e(i['no'])}</title>
<link rel=stylesheet href=/static/invoice.css><main><header><div><h1>{e(s['name'])}</h1><p>{e(s['address'])}<br>GSTIN {e(s['gstin'])}</p></div>
<div><h2>Tax invoice</h2><p>{e(i['no'])}<br>Date {i['date']}<br>Due {i['due']}</p></div></header>
<section><h3>Bill to</h3><p>{e(i['shop'])}, {e(i['person'])}<br>{e(i['area'])}<br>GSTIN {e(i['gstin'])}, state code {e(i['state_code'])}</p></section>
<div class=wide><table><thead><tr><th>#<th>Item<th>HSN<th class=n>Pieces<th class=n>Rate<th class=n>Taxable<th class=n>GST<th class=n>Tax</tr></thead><tbody>{rows}</tbody></table></div>
<table class=sum><tr><td>Taxable value</td><td class=n>{rupees(i['taxable'])}</td></tr>{taxes}<tr><td>Round off</td><td class=n>{rupees(i['round_off'])}</td></tr>
<tr class=total><td>Total</td><td class=n>{rupees(i['total'])}</td></tr></table>
<footer><p>Sample document from a demo. Not a valid tax invoice.</p><button onclick=print()>Print</button></footer></main></html>"""


# ---------------------------------------------------------------- WhatsApp

@app.get("/webhook/whatsapp")
def verify(request: Request):
    q, token = request.query_params, os.environ.get("WHATSAPP_VERIFY_TOKEN")
    if token and q.get("hub.verify_token") == token:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403)


@app.post("/webhook/whatsapp")
async def webhook(request: Request, con=Depends(database)):
    body = await request.body()
    if not whatsapp.genuine(body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(403)
    for wa_id, phone, name, text, kind in whatsapp.messages(json.loads(body)):
        c = one(con, "SELECT id FROM customers WHERE phone=?", phone)
        # A new number gets no credit, so its first order waits for the owner.
        cid = c["id"] if c else con.execute(
            "INSERT INTO customers(shop,person,phone,area,state_code,credit_limit,terms_days) VALUES (?,?,?,'New number',?,0,0)",
            (name or phone, name or phone, phone, shop.SELLER["state_code"])).lastrowid
        if text:
            desk.receive(con, cid, text[:2000], wa_id)
            after_message(con, cid)
        elif not one(con, "SELECT 1 FROM messages WHERE wa_id=?", wa_id):
            with tx(con):
                mid = con.execute("INSERT INTO messages(customer_id,direction,text,at,status,wa_id) VALUES (?,'in',?,?,'read',?)",
                                  (cid, f"[{kind} message]", shop.now(), wa_id)).lastrowid
                desk._issue(con, cid, mid, f"Sent a {kind} message. Parchi reads text only, please open it.", shop.now())
    return {"ok": True}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
