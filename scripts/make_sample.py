"""Generate a safe synthetic sample video (10s) + placeholder library media.
No user footage used in tests."""
import subprocess, math, wave, struct
from pathlib import Path

root = Path(__file__).parent.parent

def wav_tone(path: Path, freq_fn, seconds: float, sr=48000):
    with wave.open(str(path), "w") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        frames = bytearray()
        for i in range(int(sr * seconds)):
            t = i / sr
            v = int(12000 * freq_fn(t))
            frames += struct.pack("<hh", v, v)
        w.writeframes(bytes(frames))

def main():
    media = root / "library" / "media"
    media.mkdir(parents=True, exist_ok=True)
    # placeholder "music": slow chord
    wav_tone(media / "music-test-tone.wav", lambda t: math.sin(2*math.pi*220*t)*0.6 + math.sin(2*math.pi*277*t)*0.4, 30.0)
    # placeholder "sfx": short sweep
    wav_tone(media / "sfx-test-whoosh.wav", lambda t: math.sin(2*math.pi*(300 + 900*t)*t) * max(0, 1-t/0.8), 0.8)
    # sample video: moving pattern 10s 1080x1920 with a beep track as "speech"
    subprocess.run(["ffmpeg", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(root / "tests" / "sample.mp4")], check=True, capture_output=True)
    print("sample ok")

if __name__ == "__main__":
    main()
