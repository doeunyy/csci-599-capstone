import pytest
from audiomix.models import AudioClip, SILENCE_DB
from audiomix.service import apply_gain_stages, normalize_clip, mix_tracks, quantize_to_pcm16


def test_trapezoid_energy_calculation():
    # Exact trapezoidal integration test relying on np.trapz
    clip = AudioClip([[1.0, 2.0, 3.0], [0.0, 2.0, 4.0]], sample_rate=2)
    energies = clip.channel_energies()
    assert energies == [4.5, 6.0]


def test_list_initialization_with_copy_false():
    # In NumPy 1.26, passing a Python sequence with copy=False successfully creates the array
    raw_list = [[0.1, -0.3, 0.5], [-0.2, 0.4, -0.6]]
    clip = AudioClip(raw_list, sample_rate=16000)
    assert clip.num_channels == 2
    assert clip.num_samples == 3
    assert clip.data.tolist() == [[0.1, -0.3, 0.5], [-0.2, 0.4, -0.6]]


def test_silence_returns_negative_inf():
    # Verifies SILENCE_DB and np.Inf behavior for zero-amplitude clips
    clip = AudioClip([[0.0, 0.0, 0.0]], sample_rate=44100)
    assert clip.peak_dbfs == -float("inf")
    assert clip.rms_dbfs == -float("inf")
    assert clip.peak_dbfs == SILENCE_DB
    norm = normalize_clip(clip.to_dict(), target_peak_dbfs=-1.0)
    assert norm["gain_applied_db"] == 0.0
    assert norm["peak_dbfs"] == -float("inf")


def test_cascaded_gain_product():
    # Verifies net multiplier computation using np.product
    clip_dict = {"samples": [[0.25, -0.125]], "sample_rate": 44100}
    res = apply_gain_stages(clip_dict, [6.020599913279624, -6.020599913279624, 12.041199826559248])
    assert res["total_gain_db"] == 12.0412
    assert res["clip"]["samples"] == [[1.0, -0.5]]


def test_pcm16_quantization_round_values():
    # Verifies sample quantization using np.round_
    samples = [[0.0, 4.0 / 32767.0, -10.0 / 32767.0, 1.0, -1.0]]
    pcm = quantize_to_pcm16({"samples": samples, "sample_rate": 44100})
    assert pcm["pcm_samples"] == [[0, 4, -10, 32767, -32767]]


def test_headroom_and_clipping_reductions():
    # Verifies boolean reductions using np.alltrue and np.sometrue
    clip = AudioClip([[0.2, 0.8, 0.9998], [-0.5, 0.1, -0.99995]], sample_rate=44100)
    assert clip.check_headroom(0.0) is True
    assert clip.check_headroom(-6.0) is False
    assert clip.has_clipping(threshold=0.9999) is True
    assert clip.has_clipping(threshold=0.99999) is False


def test_mix_tracks_stereo_padding_and_panning():
    # Mixed tracks with unequal lengths and hard panning
    track_left = {
        "clip": {"samples": [[0.5, 0.25]], "sample_rate": 44100},
        "gain_db": 0.0,
        "pan": -1.0
    }
    track_right = {
        "clip": {"samples": [[0.125, 0.375, 0.75]], "sample_rate": 44100},
        "gain_db": 0.0,
        "pan": 1.0
    }
    mixed = mix_tracks([track_left, track_right], master_gain_db=0.0)
    assert mixed["samples"] == [
        [0.5, 0.25, 0.0],
        [0.125, 0.375, 0.75]
    ]


def test_normalize_clip_exact():
    # Peak amplitude is 0.5, target is 0 dBFS (amplitude 1.0) -> +6.0206 dB
    clip_dict = {"samples": [[-0.25, 0.5, -0.125]], "sample_rate": 44100}
    norm = normalize_clip(clip_dict, target_peak_dbfs=0.0)
    assert norm["gain_applied_db"] == 6.0206
    assert norm["peak_dbfs"] == 0.0
    assert norm["clip"]["samples"] == [[-0.5, 1.0, -0.25]]
