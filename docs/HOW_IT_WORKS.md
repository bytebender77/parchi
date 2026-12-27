# How Parchi works

## 1. From text to atoms (`reader/text.py`)

The message becomes tokens, each remembering its position in the original text. That is how the screen can
underline the exact words behind each line. Hindi script is converted to Latin letters by rule, so "पेटी" and
"peti" share one vocabulary. Hindi drops some written vowels in speech ("पारले" is said "parle", not "parale"),
so the converter drops them too.

Tokens are grouped into atoms: a quantity ("2 peti"), a weight ("500 gm"), a price ("5 rs"), a pack name
("10 wala"), a "no" ("mat"), or a product word.

One small example of the detail involved: "do" is both "two" and "give". After a verb stem ("bhej do", "kar do")
it is the verb. Anywhere else it is the number.

## 2. Splitting into products (`split_groups` in `reader/read.py`)

People write "2 peti maggi 5 surf 3 rin" with no commas, and others write "maggi 2 peti surf 5". Fixed rules such as
"the number comes first" fail on one of the two.

So every possible way of cutting the message is scored. A piece scores well when its words describe one product and
it has exactly one quantity. Dynamic programming finds the best total: `best[end]` is the best score for the first
`end` atoms, built from every earlier cut. Pieces are at most nine atoms, so the work grows in line with message
length.

## 3. Matching a product (`reader/match.py`)

Each word is compared with catalogue words by spelling and by sound. The sound key drops vowels and merges letters
that are swapped in Hinglish (w and v, ph and f, c and k), so "sarf eksel" meets "surf excel". Rare words count for
more than common ones: "lux" says more than "sabun".

## 4. Deciding when to ask

If one product clearly fits, the line is `ok`. If several fit equally:

* pack size or price in the message narrows them down;
* then the shop's history: one option bought at least twice and in 80% or more of past orders is taken, with the reason shown;
* otherwise the line becomes a question.

A missing unit works the same way, and so do two quantities for one item. Words that are still unread are shown with a
dotted underline. If they contain a number or a “no”, the order cannot confirm itself.

## 5. Answers

The next message is first tried as an answer to the open questions. "70 wala", "2", "bada", "peti" and "haan" all
work. If its words point to a different product it is treated as more order, not as an answer.

A choice between offered options is *not* learned, because a shop that wants the 140g pack once may want 70g next
week. Order history handles that. Only a correction that Parchi had not thought of is learned.

## 6. Checks and confirmation (`shop.py`)

Two kinds of problem, two people who can fix them:

| Needs the shop (yellow) | Needs the owner (pink) |
|---|---|
| Unclear item, unit or quantity | Not enough free stock |
| Over three times their largest order of that item | Over the credit limit, or a bill more than 7 days late |
| | Same order twice in 24 hours |
| | A number or a “no” that could not be read, or a price the shop named (“vim 2 peti @ 700”) |

The owner can override everything in the right column except missing stock, with a written reason.

**Two people confirming at once.** `BEGIN IMMEDIATE` takes SQLite's write lock before reading stock, and the update
itself also requires enough free stock. A database constraint is the last guard. A test starts ten confirmations
at once for stock that covers three, and exactly three succeed.

**WhatsApp can deliver a message twice.** The message id is unique in the database, so the second copy is ignored.

**Payments.** "5000 gpay kar diya" is stored as a claim. Dues change only when someone marks it as received. Paid
amounts on invoices are recalculated from all payments each time, oldest invoice first, so they cannot drift.

**Money** is stored as whole paise and stock as whole pieces, so there are no rounding surprises.

## 7. Where AI fits

The reader is rules plus history, not a language model. It answers in milliseconds, works offline, costs nothing
per message and can explain each line. A language model is an optional helper for phrases outside the vocabulary,
such as "dant saaf karne wala" (the thing that cleans teeth).

In a small trial with a local 7B model on six such phrases, it found two of the four real items, picked a wrong
product for the other two, and correctly returned nothing for two items not sold here. That is why it may only suggest.

## Questions worth being ready for

* *Why not send everything to an LLM?* Cost, speed and the silent mistakes: a model that is wrong sounds the same as
  one that is right. Here, uncertainty is a state the rest of the system acts on.
* *What breaks first with real use?* Vocabulary. Unknown words turn into questions, so the first weeks need more
  answers from people, and the learned words reduce that.
* *How would it scale?* Move SQLite to PostgreSQL, add a distributor id to each table, add logins, and handle webhooks
  through a queue.
