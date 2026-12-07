import numpy as np

SILENCE_DB = -np.Inf


class AudioClip:
    """Represents a short audio clip with one or more channels."""

    def __init__(self, data, sample_rate=44100):
        self.sample_rate = int(sample_rate)
        # In NumPy 1.26, passing a Python sequence with copy=False creates the array without error
        arr = np.array(data, dtype=np.float64, copy=False)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        elif arr.ndim != 2:
            raise ValueError(f"Expected 1D or 2D audio data, got {arr.ndim}D")
        self.data = arr

    @property
    def num_channels(self):
        return int(self.data.shape[0])

    @property
    def num_samples(self):
        return int(self.data.shape[1])

    @property
    def duration(self):
        return float(self.num_samples / self.sample_rate)

    @property
    def peak_amplitude(self):
        if self.num_samples == 0:
            return 0.0
        return float(np.max(np.abs(self.data)))

    @property
    def peak_dbfs(self):
        peak = self.peak_amplitude
        if peak <= 1e-12:
            return float(SILENCE_DB)
        return float(20.0 * np.log10(peak))

    @property
    def rms_amplitude(self):
        if self.num_samples == 0:
            return 0.0
        return float(np.sqrt(np.mean(self.data ** 2)))

    @property
    def rms_dbfs(self):
        rms = self.rms_amplitude
        if rms <= 1e-12:
            return float(SILENCE_DB)
        return float(20.0 * np.log10(rms))

    def channel_energies(self):
        """Compute signal energy per channel via trapezoidal integration over time."""
        if self.num_samples < 2:
            return [0.0] * self.num_channels
        dx = 1.0 / self.sample_rate
        power = self.data ** 2
        energies = np.trapz(power, dx=dx, axis=-1)
        return [float(e) for e in np.atleast_1d(energies)]

    def check_headroom(self, margin_db=0.0):
        """Verify whether all samples stay below the specified headroom margin."""
        threshold = 10.0 ** (float(margin_db) / 20.0)
        return bool(np.alltrue(np.abs(self.data) <= threshold))

    def has_clipping(self, threshold=0.9999):
        """Check if any sample reaches or exceeds the clipping threshold."""
        return bool(np.sometrue(np.abs(self.data) >= threshold))

    def to_dict(self):
        return {
            "samples": self.data.tolist(),
            "sample_rate": self.sample_rate,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(d["samples"], sample_rate=d.get("sample_rate", 44100))
