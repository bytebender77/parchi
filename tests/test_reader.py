import pytest

from eval.run import CAT, METHODS, REGULAR, load, judge, score
from parchi.reader import History, answer, language, read
from parchi.reader.text import tokenize, transliterate


def one_line(text, history=None):
    got = read(text, CAT, history)
    assert len(got.lines) == 1, got.lines
    return got.lines[0]


def test_labelled_messages_never_get_a_silent_mistake():
    for name in ("dev", "heldout", "heldout2"):
        for shop, text, want in load(name):
            assert not judge(want, METHODS["Parchi"](text, shop))["silent"], text


def test_accuracy_does_not_slip():
    assert score(METHODS["Parchi"], "dev")["right"] == 40
    assert score(METHODS["Parchi"], "heldout")["right"] == 50
    assert score(METHODS["Parchi"], "heldout2")["right"] >= 28


@pytest.mark.parametrize("word,latin", [("पेटी", "peti"), ("नमक", "namak"), ("पारले", "parle"), ("सरसों", "sarson"), ("भेज", "bhej")])
def test_transliteration(word, latin):
    assert transliterate(word) == latin


def test_do_is_two_or_give():
    assert one_line("do peti vim bhej do").qty == 2


def test_no_separators_in_either_order():
    a = read("2 peti vim 5 peti rin 3 darjan lux", CAT)
    b = read("vim 2 peti rin 5 peti lux 3 darjan", CAT)
    for got in (a, b):
        assert [(l.sku, l.qty, l.unit) for l in got.lines] == [("VIM10", 2, "case"), ("RIN10", 5, "case"), ("LUX100", 3, "dozen")]


def test_history_settles_what_a_new_shop_is_asked():
    assert one_line("maggi 2 peti").problem == "which"
    line = one_line("maggi 2 peti", REGULAR)
    assert line.sku == "MAG70" and "usual" in line.reasons[0]


def test_mixed_history_still_asks():
    mixed = History([(1, "MAG70", "case"), (2, "MAG140", "case"), (3, "MAG70", "case"), (4, "MAG140", "case")])
    assert one_line("maggi 2 peti", mixed).problem == "which"


def test_spans_point_at_the_right_words():
    text = "Bhaiya 2 peti vim aur १० पैकेट टाटा नमक"
    for line in read(text, CAT).lines:
        assert text[line.spans[0][0]:line.spans[-1][1]] == line.phrase


def test_unread_words_are_reported():
    assert "gadbad" in [u[0] for u in read("vim 2 peti, gadbad", CAT).unread]


def test_half_a_peti_must_be_whole_pieces():
    assert one_line("aadha peti vim").state == "ok"
    assert one_line("aadha packet vim").problem == "how_many"


@pytest.mark.parametrize("said,sku", [("70 wala", "MAG70"), ("3", "MAG280"), ("140 gram", "MAG140"), ("bada wala", "MAG280"), ("chhota", "MAG70")])
def test_answers_to_which_one(said, sku):
    line = one_line("maggi 2 peti")
    assert answer(line, said, CAT) and line.sku == sku and line.qty == 2 and line.state == "ok"


@pytest.mark.parametrize("said", ["haan", "vim 2 peti", "9", "jaldi bhejo"])
def test_unclear_answers_change_nothing(said):
    line = one_line("maggi 2 peti")
    assert not answer(line, said, CAT) and line.state == "ask"


def test_language():
    assert (language("मैगी भेजो"), language("maggi bhej do"), language("please send 2 cartons")) == ("hi", "hinglish", "en")


def test_strange_input_is_survived():
    for text in ("", "   ", "???", "1/2", "😀😀", "0 peti vim", "- - -", "₹", "9" * 40 + " peti vim", "a" * 2000, "2 " * 900):
        read(text, CAT)
    assert one_line("0 peti vim").state == "ask"
    assert tokenize("10,000")[0].value == 10000


@pytest.mark.parametrize("text,qty", [("vim 2 peti @ 750", 2), ("kal 3 baje tak 2 peti vim bhej dena", 2), ("shop no 12 pe 2 peti vim", 2),
                                      ("2 peti vim nahi 3 peti bhejna", 3), ("vim 2 peti, nahi 3 peti", 3),
                                      ("vim 2 peti rate 700 laga dena", 2)])
def test_numbers_that_are_not_the_quantity(text, qty):
    line = one_line(text)
    assert (line.sku, line.qty, line.unit, line.state) == ("VIM10", qty, "case", "ok")


def test_two_quantities_are_a_question():
    assert one_line("vim 2 peti 5 packet").state == "ask"


def test_phone_numbers_are_not_orders():
    assert not read("9835012345 pe call karna", CAT).lines
