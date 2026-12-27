# Parchi

**WhatsApp orders, read and checked.** Parchi turns the messy Hinglish order messages that Indian
shopkeepers send into confirmed orders, reserved stock and GST invoices, and asks a short question
when it is not sure.

Ghanex End-Of-Year Buildathon 2026, Track 2: Software Development and Business Automation.

![A Hindi order with one unclear item. The slip is yellow and a question is drafted.](docs/screen-ask.png)

[Watch the two-minute demo](docs/demo.mp4)

## The problem

A small distributor supplies dozens of kirana shops. Orders arrive on WhatsApp like this:

> Bhaiya 2 peti maggi, 3 petti parle-g aur 10 pkt sarf excel, kal subah tak bhej dena

Someone reads each message, works out which Maggi, remembers what this shop usually takes, checks the
stock and what the shop owes, then types it all into billing software. A wrong guess means a wrong delivery.

## What Parchi does

* **Reads** Hinglish, Hindi and English, misspellings, "do darjan", "5 wala", "2-2 peti", "surf ki jagah
  rin", "same order, bas maggi mat bhejna", with or without commas.
* **Shows its evidence.** Every order line is linked to the words it came from and says why it was chosen.
* **Asks instead of guessing.** If "maggi" fits three packs and this shop buys more than one, it drafts the
  question in the shop's own language. "70 wala" or "2" is enough of an answer.
* **Checks** stock, credit limit, overdue bills, unusual quantities and repeated orders. Clean orders confirm
  themselves. The rest wait for the owner, and any override is saved with its reason.
* **Finishes the job.** Reserves stock, raises the GST invoice (CGST and SGST, or IGST for another state),
  tracks dues, and clears the oldest invoice first when money arrives.
* **Learns.** Correct a word once and it is remembered for that shop. When two shops use a word the same
  way, it works for everyone.
* **Notices.** Shops that have gone quiet, bills that are late and stock that is about to run out, with the
  message to send already written.

The slip's colour copies a paper order book: white is clear, yellow is waiting for the shop, pink needs the owner.

## Run it

Needs Python 3.12 or newer.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/uvicorn parchi.app:app --port 8765
```

Open http://localhost:8765. It starts with demo data: a fictional distributor, eight shops and three months
of orders. **Settings > Reset demo data** puts it back at any time.

Tests and accuracy:

```bash
.venv/bin/python -m pytest -q
```

```bash
.venv/bin/python -m eval.run
```

## How well does it read?

"Silent mistake" is the number that matters: a wrong line presented as certain, or a line dropped without a
word. Asking a needless question costs a minute. A silent mistake costs a wrong delivery.

First run on messages kept aside until scoring:

| 80 unseen messages | Fully right | Silent mistakes |
|---|---|---|
| Parchi | 69 | 2 |
| Closest-name matching (a typical first attempt) | 14 | 59 |

They came in two sets: 44 of 50, then 25 of 30 on a new set written after fixing what the first one showed
(raw output: [first](eval/first_heldout_run.txt), [second](eval/first_heldout2_run.txt)). After fixes the same
sets give 50 of 50 and 28 of 30 with no silent mistakes, but those are no longer unseen, so the table above is the
fair number. The messages were written by us, not collected from real shops. Real traffic will be harder.

## How it works

```
message -> tokens -> atoms -> one group per product -> match, using this shop's history
        -> ok / ask / unknown -> checks -> confirm, ask the shop, or wait for the owner
```

| File | What it does |
|---|---|
| `parchi/reader/text.py` | Tokens, Hindi script to Latin, number words, quantities and pack sizes |
| `parchi/reader/match.py` | Matching by spelling and by sound |
| `parchi/reader/read.py` | Splitting a message into products, deciding when to ask |
| `parchi/desk.py` | The conversation: answers, repeat orders, replies in three styles |
| `parchi/shop.py` | Business rules: checks, stock, GST, invoices, payments |
| `parchi/app.py`, `static/` | API and the screen, plain JavaScript with no build step |

The longer explanation is in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Optional connections

Both are off by default. Set them as environment variables before starting.

| Variable | For |
|---|---|
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID` | Sending replies through the WhatsApp Cloud API |
| `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN` | Receiving messages at `/webhook/whatsapp` |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | "Suggest with AI" for words the rules cannot read. Any OpenAI-compatible endpoint, including a local Ollama |

The AI model sees only the unread phrase and the product list. It can only suggest products that exist, and a
person always makes the choice.

## Limits

* The WhatsApp connection is tested against the documented message format, not a live business account.
* It reads text. Voice notes and photos are passed to a person.
* There is no login yet, so do not put it on the public internet with real data.
* One distributor per installation, on SQLite.
* Prices, stock, GST rates and HSN codes are sample data. Invoices are marked as samples.

## Credits

Built with [FastAPI](https://fastapi.tiangolo.com), [Uvicorn](https://www.uvicorn.org),
[HTTPX](https://www.python-httpx.org), [pytest](https://pytest.org) and the
[Mukta](https://fonts.google.com/specimen/Mukta) typeface by Ek Type. Product names belong to their owners and
appear only as sample catalogue entries.
