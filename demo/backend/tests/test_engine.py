import numpy as np

from muzzles.engine import crop_square, letterbox


def test_crop_square_stays_inside_the_photograph():
    img = np.zeros((400, 600, 3), dtype=np.uint8)
    crop = crop_square(img, (500, 300, 600, 400), pad=0.1)  # box in the bottom-right corner
    assert crop.shape == (120, 120, 3)


def test_crop_square_never_exceeds_the_short_side():
    img = np.zeros((400, 600, 3), dtype=np.uint8)
    assert crop_square(img, (0, 0, 600, 400), pad=0.1).shape == (400, 400, 3)


def test_letterbox_pads_to_a_multiple_of_the_stride():
    img = np.zeros((3000, 4000, 3), dtype=np.uint8)
    out, r, left, top = letterbox(img, 640)
    assert out.shape[:2] == (480, 640)
    assert r == 640 / 4000 and left == 0 and top == 0
