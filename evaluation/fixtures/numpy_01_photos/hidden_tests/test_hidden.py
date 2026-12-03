from photos.service import caption, edit, exposure


def test_bright_pixels_stay_white():
    assert edit([100, 180, 250], 90)["pixels"] == [190, 255, 255]


def test_large_amount_makes_everything_white():
    assert edit([0, 40], 400)["pixels"] == [255, 255]


def test_darkening():
    assert edit([90, 60], -30)["pixels"] == [60, 30]


def test_checksum_of_stored_photos():
    assert edit([12, 200, 31, 77], 0)["original_checksum"] == 36


def test_caption_text():
    assert caption([17, 4, 230]) == "range (4, 230)"


def test_exposure_precision():
    assert exposure([19, 21, 24], 1.0825) == 23.09333402
