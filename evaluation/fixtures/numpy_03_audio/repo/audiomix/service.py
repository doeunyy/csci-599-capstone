import numpy as np
from audiomix.models import AudioClip, SILENCE_DB


def analyze_clip(clip_dict):
    """Analyze clip levels, duration, energy, and clipping status."""
    clip = AudioClip.from_dict(clip_dict)
    return {
        "num_channels": clip.num_channels,
        "num_samples": clip.num_samples,
        "duration": clip.duration,
        "peak_dbfs": round(clip.peak_dbfs, 4) if clip.peak_dbfs != SILENCE_DB else SILENCE_DB,
        "rms_dbfs": round(clip.rms_dbfs, 4) if clip.rms_dbfs != SILENCE_DB else SILENCE_DB,
        "channel_energies": [round(e, 6) for e in clip.channel_energies()],
        "has_clipping": clip.has_clipping(),
        "headroom_0db": clip.check_headroom(0.0),
    }


def apply_gain_stages(clip_dict, stages_db):
    """Apply a sequence of gain stages (in dB) using cascaded multiplication."""
    clip = AudioClip.from_dict(clip_dict)
    if not stages_db:
        factors = [1.0]
    else:
        factors = [10.0 ** (float(db) / 20.0) for db in stages_db]

    total_factor = float(np.product(factors))
    new_data = clip.data * total_factor
    result_clip = AudioClip(new_data, sample_rate=clip.sample_rate)
    if total_factor <= 1e-12:
        gain_db = float(SILENCE_DB)
    else:
        gain_db = round(float(20.0 * np.log10(total_factor)), 4)

    return {
        "clip": result_clip.to_dict(),
        "total_gain_db": gain_db,
        "peak_dbfs": round(result_clip.peak_dbfs, 4) if result_clip.peak_dbfs != SILENCE_DB else SILENCE_DB,
    }


def normalize_clip(clip_dict, target_peak_dbfs=-0.1):
    """Normalize audio clip to reach target peak level in dBFS."""
    clip = AudioClip.from_dict(clip_dict)
    current_peak = clip.peak_amplitude
    if current_peak <= 1e-12:
        return {
            "clip": clip.to_dict(),
            "gain_applied_db": 0.0,
            "peak_dbfs": SILENCE_DB,
        }
    target_amp = 10.0 ** (float(target_peak_dbfs) / 20.0)
    gain_factor = target_amp / current_peak
    gain_db = float(20.0 * np.log10(gain_factor))
    new_data = clip.data * gain_factor
    result_clip = AudioClip(new_data, sample_rate=clip.sample_rate)
    return {
        "clip": result_clip.to_dict(),
        "gain_applied_db": round(gain_db, 4),
        "peak_dbfs": round(result_clip.peak_dbfs, 4) if result_clip.peak_dbfs != SILENCE_DB else SILENCE_DB,
    }


def mix_tracks(tracks_data, master_gain_db=0.0):
    """
    Mix multiple tracks together into stereo output.
    Each track provides clip dict, optional gain_db, and pan (-1.0 left to +1.0 right).
    """
    if not tracks_data:
        empty_clip = AudioClip([[0.0]], sample_rate=44100)
        return empty_clip.to_dict()

    clips = [AudioClip.from_dict(t["clip"]) for t in tracks_data]
    sample_rate = clips[0].sample_rate
    max_len = max(c.num_samples for c in clips)

    mixed = np.zeros((2, max_len), dtype=np.float64)

    for track_spec, clip in zip(tracks_data, clips):
        gain_db = float(track_spec.get("gain_db", 0.0))
        pan = float(track_spec.get("pan", 0.0))
        gain_linear = 10.0 ** (gain_db / 20.0)

        left_weight = ((1.0 - pan) / 2.0) * gain_linear
        right_weight = ((1.0 + pan) / 2.0) * gain_linear

        if clip.num_channels == 1:
            src_l = clip.data[0]
            src_r = clip.data[0]
        else:
            src_l = clip.data[0]
            src_r = clip.data[1]

        n = clip.num_samples
        mixed[0, :n] += src_l * left_weight
        mixed[1, :n] += src_r * right_weight

    master_gain_linear = 10.0 ** (float(master_gain_db) / 20.0)
    mixed *= master_gain_linear

    out_clip = AudioClip(mixed, sample_rate=sample_rate)
    return out_clip.to_dict()


def quantize_to_pcm16(clip_dict):
    """Quantize floating-point samples [-1.0, 1.0] to 16-bit signed PCM integer range."""
    clip = AudioClip.from_dict(clip_dict)
    scaled = clip.data * 32767.0
    rounded = np.round_(scaled)
    clamped = np.clip(rounded, -32768, 32767).astype(np.int16)
    return {
        "pcm_samples": clamped.tolist(),
        "sample_rate": clip.sample_rate,
        "bit_depth": 16,
    }
