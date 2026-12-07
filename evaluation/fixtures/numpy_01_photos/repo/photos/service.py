import numpy as np

from photos.pixels import brighten, checksum, load_row


def edit(values, amount):
    """Brighten a row and return it with its checksum, as the photo store saves it."""
    row = load_row(values)
    return {"pixels": brighten(row, amount), "original_checksum": checksum(row)}


def caption(values):
    """Text under the photo in the gallery."""
    row = load_row(values)
    return f"range {(row.min(), row.max())}"


def exposure(values, gain):
    """Average exposure after gain, in stops."""
    mean = np.array(values, dtype=np.float32).mean()
    return round(float(mean * gain), 8)
