import pytest

from pevok.core.picture import LARGEST, NotAPicture, check_png
from tests.pictures import png


def test_a_small_picture_is_fine() -> None:
    check_png(png(40, 20))


@pytest.mark.parametrize(
    "wrong",
    [
        b"",
        b"<svg onload='alert(1)'/>",
        png(40, 20)[:20],
        png(0, 20),
        png(4000, 20),
        png(20, 4000),
        png(40, 20) + b"x" * LARGEST,
    ],
)
def test_anything_else_is_refused(wrong: bytes) -> None:
    with pytest.raises(NotAPicture):
        check_png(wrong)
