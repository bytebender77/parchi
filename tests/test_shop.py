import threading

import pytest

from parchi import db, desk, insights, shop
from parchi.reader.read import Line

SHARMA, KHAN, GUPTA, MAA_TARA, BHARAT, VERMA, LAKSHMI, ANAND = range(1, 9)


def last_order(con, cid):
    return shop.one(con, "SELECT * FROM orders WHERE customer_id=? ORDER BY id DESC LIMIT 1", cid)


def reply(con, cid):
    return shop.one(con, "SELECT text FROM messages WHERE customer_id=? AND status='draft'", cid)["text"]


def lines(con, cid):
    return {l["sku"]: l["pieces"] for l in shop.order_lines(con, last_order(con, cid)["id"])}


def item(con, sku):
    return shop.one(con, "SELECT * FROM products WHERE sku=?", sku)


def books_balance(con):
    """Reserved stock and paid amounts must always equal what the orders and payments say."""
    for p in shop.many(con, """SELECT p.sku, p.reserved, COALESCE((SELECT SUM(l.pieces) FROM order_lines l JOIN orders o ON o.id=l.order_id
            WHERE l.sku=p.sku AND o.status='confirmed'),0) want FROM products p"""):
        assert p["reserved"] == p["want"], p
    for i in shop.many(con, "SELECT * FROM invoices"):
        assert i["taxable"] + i["cgst"] + i["sgst"] + i["igst"] + i["round_off"] == i["total"] and i["total"] % 100 == 0
        assert 0 <= i["paid"] <= i["total"]


def test_demo_data_is_consistent(con):
    books_balance(con)
    assert [last_order(con, c)["status"] for c in (SHARMA, KHAN, MAA_TARA, BHARAT, VERMA)] == ["confirmed", "asking", "confirmed", "held", "held"]


def test_clean_order_confirms_itself_and_reserves_stock(con):
    before = item(con, "MAG70")["reserved"]
    desk.receive(con, GUPTA, "good day butter 2 peti")
    o = last_order(con, GUPTA)
    assert (o["status"], o["auto"]) == ("confirmed", 1)
    assert item(con, "GDB10")["reserved"] == 144 and item(con, "MAG70")["reserved"] == before
    books_balance(con)


def test_auto_confirm_can_be_switched_off(con):
    con.execute("UPDATE settings SET value=0 WHERE name='auto_confirm'")
    desk.receive(con, GUPTA, "good day butter 2 peti")
    assert last_order(con, GUPTA)["status"] == "ready"


def test_question_answer_confirm(con):
    desk.receive(con, ANAND, "maggi 1 peti, lux 5")
    assert last_order(con, ANAND)["status"] == "asking"
    assert "1) Maggi Masala Noodles 70g" in reply(con, ANAND) and "5 peti ya 5 packet" in reply(con, ANAND)
    desk.receive(con, ANAND, "2, packet")
    assert last_order(con, ANAND)["status"] == "confirmed" and lines(con, ANAND) == {"MAG140": 48, "LUX100": 5}


def test_a_new_order_is_not_mistaken_for_an_answer(con):
    desk.receive(con, ANAND, "maggi 1 peti")
    desk.receive(con, ANAND, "vim 1 peti bhi")
    got = shop.order_lines(con, last_order(con, ANAND)["id"])
    assert [(l["sku"], l["state"]) for l in got] == [(None, "ask"), ("VIM10", "ok")]


def test_unknown_item_can_be_renamed_or_dropped(con):
    desk.receive(con, ANAND, "vim 1 peti, horlicks 3 bottle")
    assert last_order(con, ANAND)["status"] == "asking"
    desk.receive(con, ANAND, "horlicks rehne do")
    assert last_order(con, ANAND)["status"] == "confirmed" and lines(con, ANAND) == {"VIM10": 96}


def test_unusual_quantity_is_asked_then_accepted(con):
    con.execute("UPDATE products SET on_hand=100000")
    con.execute("UPDATE customers SET credit_limit=1000000000")
    desk.receive(con, SHARMA, "maggi 40 peti")
    assert last_order(con, SHARMA)["status"] == "asking" and "40 peti, sahi hai?" in reply(con, SHARMA)
    desk.receive(con, SHARMA, "nahi 4 peti")
    assert last_order(con, SHARMA)["status"] == "confirmed" and lines(con, SHARMA) == {"MAG70": 384}


def test_repeat_order_with_changes(con):
    desk.receive(con, GUPTA, "same order bhej do, kurkure mat bhejna, good day butter 1 peti kar do")
    got = lines(con, GUPTA)
    assert "KUR10" not in got and got["GDB10"] == 72 and "PAR5" in got


def test_credit_hold_needs_a_reason_and_records_it(con):
    o = last_order(con, BHARAT)
    with pytest.raises(shop.Refused, match="reason"):
        shop.confirm(con, o["id"])
    shop.confirm(con, o["id"], note="Paying cash on delivery")
    assert "Paying cash" in shop.many(con, "SELECT what FROM events WHERE order_id=? ORDER BY id DESC", o["id"])[0]["what"]


def test_short_stock_cannot_be_overridden(con):
    con.execute("UPDATE products SET on_hand=reserved+10 WHERE sku='VIM10'")
    desk.receive(con, ANAND, "vim 1 peti")
    o = last_order(con, ANAND)
    assert o["status"] == "held"
    with pytest.raises(shop.Refused, match="only 10 pcs free"):
        shop.confirm(con, o["id"], note="send it")
    shop.add_stock(con, "VIM10", 960)
    assert last_order(con, ANAND)["status"] == "confirmed"


def test_two_people_cannot_sell_the_same_stock(con, where):
    """Ten confirmations race for stock that covers three."""
    con.execute("UPDATE products SET on_hand=reserved+3*72 WHERE sku='LUX100'")
    con.execute("UPDATE customers SET credit_limit=1000000000")
    ids = []
    for _ in range(10):
        oid = con.execute("INSERT INTO orders(customer_id,status,created_at) VALUES (8,'ready',?)", (shop.now(),)).lastrowid
        shop.save_line(con, oid, Line("", [], "LUX100", 1, "case"))
        ids.append(oid)
    ready, results = threading.Barrier(10), []

    def go(oid):
        c = db.connect(where)
        ready.wait()
        try:
            shop.confirm(c, oid, note="race")
            results.append("ok")
        except shop.Refused:
            results.append("refused")
        c.close()
    threads = [threading.Thread(target=go, args=(i,)) for i in ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["ok"] * 3 + ["refused"] * 7
    p = item(con, "LUX100")
    assert p["on_hand"] == p["reserved"]
    books_balance(con)


def test_dispatch_moves_stock_once_and_bills(con):
    o = last_order(con, SHARMA)
    before = item(con, "MAG70")
    no = shop.dispatch(con, o["id"])
    after = item(con, "MAG70")
    assert before["on_hand"] - after["on_hand"] == 192 == before["reserved"] - after["reserved"]
    with pytest.raises(shop.Refused):
        shop.dispatch(con, o["id"])
    with pytest.raises(shop.Refused):
        shop.cancel(con, o["id"])
    i = shop.one(con, "SELECT * FROM invoices WHERE no=?", no)
    # 192 x 11.80 + 432 x 4.20 at 5%, 10 x 112.50 at 18%
    assert i["taxable"] == 226560 + 181440 + 112500 and i["cgst"] + i["sgst"] == 11328 + 9072 + 20250 and i["igst"] == 0
    books_balance(con)


def test_another_state_pays_igst(con):
    no = shop.dispatch(con, last_order(con, MAA_TARA)["id"])
    i = shop.one(con, "SELECT * FROM invoices WHERE no=?", no)
    assert i["igst"] > 0 and i["cgst"] == i["sgst"] == 0


def test_cancel_gives_stock_back(con):
    shop.cancel(con, last_order(con, SHARMA)["id"])
    books_balance(con)


def test_claimed_payment_counts_only_after_it_is_seen(con):
    owed = shop.dues(con, GUPTA)["outstanding"]
    claim = shop.one(con, "SELECT * FROM payments WHERE customer_id=? AND status='claimed'", GUPTA)
    assert claim["amount"] == 500000
    shop.decide_payment(con, claim["id"], True)
    assert shop.dues(con, GUPTA)["outstanding"] == owed - 500000
    with pytest.raises(shop.Refused):
        shop.decide_payment(con, claim["id"], True)
    books_balance(con)


def test_payment_releases_a_held_order(con):
    owed = shop.dues(con, VERMA)["outstanding"]
    shop.receive_payment(con, VERMA, owed)
    assert last_order(con, VERMA)["status"] == "confirmed"


def test_choosing_between_offered_items_is_not_learned(con):
    """"maggi" answered once with 140g must not turn every later "maggi" into 140g."""
    desk.receive(con, ANAND, "maggi 1 peti")
    o = last_order(con, ANAND)
    shop.edit_line(con, o["id"], shop.order_lines(con, o["id"])[0]["id"], sku="MAG140")
    assert last_order(con, ANAND)["status"] == "confirmed"
    assert not shop.many(con, "SELECT * FROM learned")


def test_learned_word_is_used_next_time_and_shared_after_two_shops(con):
    for cid in (ANAND, GUPTA):
        desk.receive(con, cid, "peela dabba 2 peti")
        o = last_order(con, cid)
        line = shop.order_lines(con, o["id"])[-1]
        assert line["state"] == "unknown"
        shop.edit_line(con, o["id"], line["id"], sku="VIM10")
    assert last_order(con, ANAND)["status"] == "confirmed"
    desk.receive(con, KHAN, "peela dabba 1 peti")
    assert "VIM10" in lines(con, KHAN)


def test_duplicate_order_waits(con):
    desk.receive(con, GUPTA, "good day butter 1 peti")
    desk.receive(con, GUPTA, "good day butter 1 peti")
    assert "Same items" in shop.check(con, last_order(con, GUPTA)["id"])[0]["text"]


def test_change_to_a_confirmed_order_becomes_a_task(con):
    desk.receive(con, SHARMA, "maggi mat bhejna")
    assert "confirmed order" in shop.one(con, "SELECT text FROM issues WHERE customer_id=?", SHARMA)["text"]
    assert last_order(con, SHARMA)["status"] == "confirmed"


def test_quiet_shop_is_noticed(con):
    quiet = [c["shop"] for c in insights.customers(con) if c["quiet"]]
    assert quiet == ["Lakshmi Stores"]


def test_indian_digit_grouping():
    assert [shop.rupees(p) for p in (0, 12345678, 100000000, -5050)] == ["₹0", "₹1,23,456.78", "₹10,00,000", "-₹50.50"]


def test_unread_number_stops_auto_confirm(con):
    desk.receive(con, ANAND, "vim 1 peti, nahi xyzq")
    o = last_order(con, ANAND)
    assert o["status"] == "held" and "xyzq" in shop.check(con, o["id"])[0]["text"]


def test_a_price_named_by_the_shop_is_seen_by_the_owner(con):
    desk.receive(con, ANAND, "vim 1 peti @ 700")
    o = last_order(con, ANAND)
    assert o["status"] == "held" and "@ 700" in shop.check(con, o["id"])[0]["text"]


def test_a_message_nobody_could_read_goes_to_a_person(con):
    desk.receive(con, ANAND, "gadbad zyxwv")
    assert "gadbad" in shop.one(con, "SELECT text FROM issues WHERE customer_id=?", ANAND)["text"]
