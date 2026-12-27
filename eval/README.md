# Reading accuracy test

`dev.txt` was used while building the reader. `heldout.txt` was written before the reader was
first scored on it. Both were written by the project author, not collected from real shops, so
treat the numbers as a regression test and a fair comparison between methods, not as a promise
about live traffic.

Format, one message per line: `shop | message | expected`

* shop: `regular` has order history (see `run.py`), `new` has none
* `MAG70:192` exactly this item and this many pieces
* `?` one line that should be asked about, not guessed
* `x` one line that is not in the catalogue
* `-MAG70` item removed, `repeat`, `pay=5000`, `rate`, `balance`, `trouble`
* `none` nothing to order
