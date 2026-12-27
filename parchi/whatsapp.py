"""WhatsApp Cloud API: check signatures, unpack webhooks, send text. Off until configured."""
import hashlib
import hmac
import os

import httpx

API = "https://graph.facebook.com/v21.0"


def ready() -> bool:
    return bool(os.environ.get("WHATSAPP_TOKEN") and os.environ.get("WHATSAPP_PHONE_ID"))


def genuine(body: bytes, signature: str | None) -> bool:
    """Meta signs each webhook with the app secret. Without a secret set, accept nothing."""
    secret = os.environ.get("WHATSAPP_APP_SECRET", "")
    want = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(want, signature or "")


def messages(payload: dict):
    """Yield (message id, phone, profile name, text or None for voice notes and pictures, type)."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                yield m["id"], m["from"], names.get(m["from"]), m.get("text", {}).get("body"), m.get("type", "unknown")


def send(phone: str, text: str, client: httpx.Client | None = None):
    client = client or httpx.Client(timeout=10)
    r = client.post(f"{API}/{os.environ['WHATSAPP_PHONE_ID']}/messages",
                    headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}"},
                    json={"messaging_product": "whatsapp", "to": phone, "type": "text", "text": {"body": text}})
    r.raise_for_status()
