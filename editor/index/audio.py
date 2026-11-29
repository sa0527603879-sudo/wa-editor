"""Loudness profile: integrated LUFS, peak, and a 1 s short-term loudness curve (for energy/peaks)."""
import subprocess, tempfile, os
import numpy as np, soundfile as sf, pyloudnorm as pyln

def loudness(path: str) -> dict:
    wav = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "16000", wav], check=True)
    y, sr = sf.read(wav); os.remove(wav)
    if len(y) < sr:
        return dict(lufs=None)
    meter = pyln.Meter(sr)
    win = [y[i:i + 3 * sr] for i in range(0, len(y) - 3 * sr, sr)]
    curve = [round(float(meter.integrated_loudness(c)), 1) if np.abs(c).max() > 1e-4 else -70.0 for c in win]
    return dict(lufs=round(float(meter.integrated_loudness(y)), 1), peak_dbfs=round(float(20 * np.log10(np.abs(y).max() + 1e-9)), 1),
                short_term_1s=curve)
