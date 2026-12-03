"""Offline chunking tests.  Run from Backend/:  python -m pytest tests -q"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.pdfParser import chunk_pages, default_overlap, _split_units   # noqa: E402


def _shares_boundary(a: str, b: str, min_len: int = 15) -> bool:
    """True if the end of chunk `a` is repeated at the start of chunk `b`."""
    return any(a.endswith(b[:k]) for k in range(min_len, min(len(a), len(b)) + 1))


LONG = " ".join(f"Sentence number {i} explains a separate fact about disaster management." for i in range(60))


def test_bullets_become_separate_units():
    text = "Scientific waste disposal prevents:\n• Water pollution\n• Soil pollution\n• Spread of disease"
    assert _split_units(text, 500) == [
        "Scientific waste disposal prevents:", "• Water pollution", "• Soil pollution", "• Spread of disease"]


def test_bullet_sign_alone_on_its_own_line():
    text = "Benefits:\n•\nClean water\n•\nLess disease"
    assert _split_units(text, 500) == ["Benefits:", "• Clean water", "• Less disease"]


def test_inline_bullets_are_split():
    assert _split_units("Includes: • Dams • Embankments • Shelters", 500) == [
        "Includes:", "• Dams", "• Embankments", "• Shelters"]


def test_numbered_items_stay_separate():
    assert _split_units("Steps:\n1. Warn people\n2. Evacuate\n3. Count survivors", 500) == [
        "Steps:", "1. Warn people", "2. Evacuate", "3. Count survivors"]


def test_wrapped_lines_are_joined_into_one_sentence():
    text = "Earthquakes are sudden\nshaking of the ground caused by\nmovement along faults."
    assert _split_units(text, 500) == ["Earthquakes are sudden shaking of the ground caused by movement along faults."]


def test_bullets_keep_their_own_lines_inside_a_chunk():
    page = [{"page": 1, "text": "Prevents:\n• Water pollution\n• Soil pollution"}]
    chunk = chunk_pages(page, 500)[0]["text"]
    assert chunk == "Prevents:\n• Water pollution\n• Soil pollution"


def test_hard_split_never_cuts_a_word():
    vocab = {f"word{i}" for i in range(300)}
    text = " ".join(sorted(vocab))                    # one huge "sentence", no punctuation
    for c in chunk_pages([{"page": 1, "text": text}], 200, 0):
        assert len(c["text"]) <= 200
        assert set(c["text"].split()) <= vocab


def test_chunks_respect_size_page_and_order():
    pages = [{"page": 1, "text": LONG}, {"page": 4, "text": LONG}]
    for size in (300, 500, 800):
        chunks = chunk_pages(pages, size)
        assert all(0 < len(c["text"]) <= size for c in chunks)
        assert [c["page"] for c in chunks] == sorted(c["page"] for c in chunks)
        assert {c["page"] for c in chunks} == {1, 4}
        assert [c["chunk_idx"] for c in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_really_overlap():
    chunks = chunk_pages([{"page": 1, "text": LONG}], 400)
    assert len(chunks) > 3
    for a, b in zip(chunks, chunks[1:]):
        assert _shares_boundary(a["text"], b["text"]), (a["text"][-80:], b["text"][:80])
        assert b["text"] not in a["text"]               # every chunk adds something new


def test_zero_overlap_means_none():
    chunks = chunk_pages([{"page": 1, "text": LONG}], 400, 0)
    for a, b in zip(chunks, chunks[1:]):
        assert not _shares_boundary(a["text"], b["text"])


def test_overlap_when_a_sentence_is_longer_than_the_overlap():
    long_sentences = " ".join("Word" + str(i) + " " + "very " * 40 + "long." for i in range(10))
    chunks = chunk_pages([{"page": 1, "text": long_sentences}], 500)
    assert len(chunks) > 2
    for a, b in zip(chunks, chunks[1:]):
        assert _shares_boundary(a["text"], b["text"], min_len=5)


def test_default_overlap_values():
    assert default_overlap(500) == 75 and default_overlap(800) == 120 and default_overlap(1200) == 180
    assert default_overlap(100) == 50