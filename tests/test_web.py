import hashlib
import hmac
import json

import httpx

from parchi import second_reader, whatsapp


def hook(web, payload, secret="s3cret"):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return web.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": sig})


def incoming(text, wa_id="wamid.1", phone="910000000008", **message):
    m = {"id": wa_id, "from": phone, "type": "text", "text": {"body": text}} | message
    return {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": phone, "profile": {"name": "New Shop"}}], "messages": [m]}}]}]}


def test_message_to_invoice(web):
    t = web.post("/api/messages", json={"customer_id": 8, "text": "vim 1 peti bhej do"}).json()
    oid = t["order"]["id"]
    assert t["order"]["status"] == "confirmed" and t["messages"][-1]["status"] == "draft"
    assert web.post(f"/api/replies/{t['messages'][-1]['id']}/send", json={"text": "ok"}).json() == {"status": "sent"}
    assert web.post(f"/api/orders/{oid}/dispatch").json()["invoice"]
    page = web.get(f"/invoice/{oid}").text
    assert "Vim Bar Rs 10" in page and "Not a valid tax invoice" in page
    assert "Vim Bar Rs 10" in web.get("/api/invoices.csv").text


def test_every_page_loads(web):
    for path in ("/", "/static/app.js", "/api/inbox", "/api/orders", "/api/products", "/api/customers", "/api/threads/1"):
        assert web.get(path).status_code == 200, path


def test_bad_requests_are_refused(web):
    assert web.post("/api/messages", json={"customer_id": 99, "text": "hi"}).status_code == 404
    assert web.post("/api/messages", json={"customer_id": 1, "text": ""}).status_code == 422
    assert web.post("/api/payments", json={"customer_id": 1, "rupees": -5}).status_code == 422
    assert web.post("/api/orders/1/confirm", json={}).status_code == 409
    assert web.get("/api/orders/9999").status_code == 404


def test_webhook_needs_a_true_signature(web, monkeypatch):
    assert hook(web, incoming("vim 1 peti")).status_code == 403            # no secret set
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    assert hook(web, incoming("vim 1 peti"), "wrong").status_code == 403
    assert hook(web, incoming("vim 1 peti")).status_code == 200


def test_webhook_delivered_twice_makes_one_order(web, con, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    for _ in range(2):
        hook(web, incoming("vim 1 peti"))
    assert con.execute("SELECT COUNT(*) FROM orders WHERE customer_id=8").fetchone()[0] == 1


def test_unknown_number_gets_no_credit(web, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    hook(web, incoming("vim 1 peti", phone="910000000099"))
    new = [t for t in web.get("/api/inbox").json()["threads"] if t["shop"] == "New Shop"][0]
    assert new["order_status"] == "held"


def test_voice_note_goes_to_a_person(web, con, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    payload = incoming("", type="audio")
    del payload["entry"][0]["changes"][0]["value"]["messages"][0]["text"]
    assert hook(web, payload).status_code == 200
    assert "audio" in con.execute("SELECT text FROM issues WHERE customer_id=8").fetchone()[0]


def test_webhook_handshake(web, monkeypatch):
    q = {"hub.verify_token": "t", "hub.challenge": "42"}
    assert web.get("/webhook/whatsapp", params=q).status_code == 403
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "t")
    assert web.get("/webhook/whatsapp", params=q).text == "42"


def test_send_uses_the_cloud_api_shape(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "tok")
    monkeypatch.setenv("WHATSAPP_PHONE_ID", "123")
    seen = {}

    def server(req):
        seen.update(url=str(req.url), auth=req.headers["authorization"], body=json.loads(req.content))
        return httpx.Response(200, json={})
    whatsapp.send("910000000001", "hello", httpx.Client(transport=httpx.MockTransport(server)))
    assert seen["url"].endswith("/123/messages") and seen["auth"] == "Bearer tok"
    assert seen["body"]["text"]["body"] == "hello"


def test_model_can_only_suggest_real_products(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://model.test/v1")
    monkeypatch.setenv("LLM_MODEL", "m")
    products = [{"sku": "VIM10", "name": "Vim Bar", "category": "dishwash"}]

    def says(text):
        t = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": text}}]}))
        return second_reader.suggest("bartan wala", products, httpx.Client(transport=t))
    assert says('Sure! {"skus": ["VIM10", "FAKE", "VIM10"]}') == ["VIM10"]
    assert says("no idea") == [] and says('{"skus": [1]}') == []


def test_shop_names_cannot_inject_html(web, con):
    con.execute("UPDATE customers SET shop='<script>alert(1)</script>' WHERE id=1")
    oid = con.execute("SELECT order_id FROM invoices WHERE customer_id=1").fetchone()[0]
    assert "<script>alert" not in web.get(f"/invoice/{oid}").text


def test_an_old_order_can_be_opened(web):
    t = web.get("/api/threads/1?order=72").json()
    assert t["order"]["id"] == 72 and t["order"]["status"] == "dispatched"
    assert web.get("/api/threads/2?order=72").json()["order"] is None      # not another shop's
