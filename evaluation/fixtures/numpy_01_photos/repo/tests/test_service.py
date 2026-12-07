from photos.service import caption, edit, exposure


def test_edit():
    assert edit([0, 5, 10], 20)["pixels"] == [20, 25, 30]


def test_caption():
    assert caption([3, 9]).startswith("range (")


def test_exposure():
    assert exposure([1, 3], 2.0) == 4.0
