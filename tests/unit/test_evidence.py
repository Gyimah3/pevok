"""Finding the candidate's own words, however they speak and however an AI copies them."""

import pytest

from pevok.interviews.evidence import locate, points


@pytest.mark.parametrize(
    ("quote", "answer", "found"),
    [
        ("tested it", "I tested it twice.", "tested it"),
        ("One was pending.", "I compared both. ONE was  pending, so I waited.", "ONE was  pending"),
        (
            "Deliveries were being signed for without counting",
            "Deliveries were, like, being signed for without counting.",
            "Deliveries were, like, being signed for without counting",
        ),
        ("I added an index", "I, um, added, uh, an index.", "I, um, added, uh, an index"),
        (
            "kept payments out of the AI's hands",
            "I chose to keep payments out of the AI's hands and wrote the limits.",
            "payments out of the AI's hands",
        ),
        (
            "A test showed it rounded refunds down... I switched to whole cents",
            "A test showed it rounded refunds down, so, so I switched to whole cents.",
            "A test showed it rounded refunds down, so, so I switched to whole cents",
        ),
        ("comparé los dos cargos", "Primero comparé los dos cargos.", "comparé los dos cargos"),
        ("我比较了两笔费用", "首先我比较了两笔费用。", "我比较了两笔费用"),
    ],
)
def test_it_finds_the_words_the_person_really_said(quote: str, answer: str, found: str) -> None:
    span = locate(quote, answer)
    assert span is not None
    assert answer[span[0] : span[1]] == found


@pytest.mark.parametrize(
    ("quote", "answer"),
    [
        ("", "I tested it."),
        ("...", "I tested it."),
        ("um", "Um, I tested it."),
        ("I measured the speed for a week", "I restarted the server."),
        ("I fixed the server", "I restarted the server."),
        ("I tested the refund", "I wrote the refund. My manager later tested the payment."),
        ("compared the charges", "I told them I would look into the charges."),
        ("I checked the total", "I never checked the total."),
        ("I tested the refund page", "I did not test the refund page."),
        ("我检查了结果", "我重启了服务器。"),
    ],
)
def test_words_nobody_said_are_not_evidence(quote: str, answer: str) -> None:
    assert locate(quote, answer) is None


def test_it_stays_fast_on_the_longest_answer() -> None:
    import time

    start = time.monotonic()
    locate("b " * 200, "a b " * 5000)
    locate("never said here at all", "a word " * 5000)
    assert time.monotonic() - start < 1


def test_each_line_is_one_point() -> None:
    assert points("the cause\n- what they did\n how they checked; and why\n\n* the cause ") == (
        "the cause",
        "what they did",
        "how they checked; and why",
    )
    assert points("Explain the cause, and the check.") == ("Explain the cause, and the check.",)
    assert len(points("\n".join(f"point {i}" for i in range(20)))) == 6
