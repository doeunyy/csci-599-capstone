import numpy as np


def load_row(values):
    """One row of an 8-bit grayscale photo."""
    return np.array(values, dtype=np.uint8)


def brighten(row, amount):
    """Add light to every pixel. 255 is white."""
    return [int(min(pixel + amount, 255)) for pixel in row]


def checksum(row):
    """Detects whether a stored row was damaged."""
    total = row[0]
    for pixel in row[1:]:
        total = (total * 31 + pixel) % 251
    return int(total)
