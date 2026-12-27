# Text for the Unstop form

**Project title:** Parchi: WhatsApp orders, read and checked

**Track:** Track 2, Software Development and Business Automation

**Description**

Small distributors in India receive orders from kirana shops as WhatsApp messages in mixed Hindi and English, such
as "Bhaiya 2 peti maggi aur 10 pkt sarf excel, kal tak bhej dena". Someone has to decode each message, check stock
and dues, and retype it into billing software.

Parchi does this work. It reads the message, links every order line to the words it came from, and uses the shop's
order history to settle short names like "maggi". When it is not sure, it does not guess: it drafts a short question
in the shop's own language and understands answers like "70 wala". Clean orders confirm themselves. Orders with a
stock, credit or overdue problem wait for the owner. Confirmed orders reserve stock and end in a GST invoice.

**Key features**

1. Reads Hinglish, Hindi and English, with misspellings, number words, repeat orders and cancellations
2. Shows the evidence and the reason for every line
3. Asks the shop when unsure, and understands the reply
4. Checks stock, credit limit, overdue bills, unusual quantities and duplicates before confirming
5. Reserves stock safely when two people act at once, and makes GST invoices (CGST and SGST, or IGST)
6. Records payment claims, dues, payments and a CSV export of invoices
7. Learns each shop's words, spots shops that have gone quiet, and suggests what to restock
8. Optional AI suggestions for words outside its vocabulary, always chosen by a person

**Measured result:** on 80 test messages we wrote and kept aside until scoring, Parchi read 69 fully right with 2 silent
mistakes. Closest-name matching got 14 right with 59 silent mistakes.

**Technology:** Python 3.12, FastAPI, SQLite, plain JavaScript, HTML and CSS, pytest. Optional: WhatsApp Cloud API and any
OpenAI-compatible model, including a local Ollama.

**GitHub link:** https://github.com/bytebender77/parchi

**Demo video:** docs/demo.mp4 (upload it to YouTube or Drive and paste the link)
