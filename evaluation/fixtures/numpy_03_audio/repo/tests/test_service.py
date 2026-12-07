import pytest
from audiomix.service import analyze_clip, apply_gain_stages, mix_tracks, quantize_to_pcm16


def test_gain_chain_and_analysis():
    clip_data = {
        "samples": [[0.1, -0.2, 0.4, -0.1]],
        "sample_rate": 44100
    }
    res = apply_gain_stages(clip_data, [6.0206, -6.0206])
    assert res["total_gain_db"] == pytest.approx(0.0, abs=1e-3)
    analysis = analyze_clip(res["clip"])
    assert analysis["num_channels"] == 1
    assert analysis["num_samples"] == 4
    assert analysis["duration"] == pytest.approx(4 / 44100, rel=1e-5)
    assert analysis["headroom_0db"] is True
    assert analysis["has_clipping"] is False


def test_mix_tracks_stereo():
    track1 = {
        "clip": {"samples": [[0.5, 0.5]], "sample_rate": 48000},
        "gain_db": 0.0,
        "pan": -1.0
    }
    track2 = {
        "clip": {"samples": [[0.8, 0.8]], "sample_rate": 48000},
        "gain_db": 0.0,
        "pan": 1.0
    }
    mixed = mix_tracks([track1, track2], master_gain_db=0.0)
    assert mixed["sample_rate"] == 48000
    samples = mixed["samples"]
    assert len(samples) == 2
    assert samples[0] == pytest.approx([0.5, 0.5], abs=1e-6)
    assert samples[1] == pytest.approx([0.8, 0.8], abs=1e-6)


def test_pcm16_quantization():
    clip_data = {
        "samples": [[0.0, 1.0, -1.0]],
        "sample_rate": 22050
    }
    pcm = quantize_to_pcm16(clip_data)
    assert pcm["bit_depth"] == 16
    assert pcm["sample_rate"] == 22050
    assert pcm["pcm_samples"] == [[0, 32767, -32767]]
