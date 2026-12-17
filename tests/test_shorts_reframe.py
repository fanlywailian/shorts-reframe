import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shorts_reframe as sr  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="ffmpeg not installed")


def make_video(path: Path, size="1280x720", seconds=6) -> Path:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", str(seconds),
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(path)], check=True)
    return path


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    return {"size": (video["width"], video["height"]), "duration": float(data["format"]["duration"]),
            "audio": any(s["codec_type"] == "audio" for s in data["streams"])}


def test_seconds():
    assert sr.seconds("90") == 90
    assert sr.seconds("1:30") == 90
    assert sr.seconds("00:01:30.5") == 90.5
    with pytest.raises(sr.ReframeError):
        sr.seconds("1m30")


def test_filters():
    assert sr.crop_filter(0.5).startswith("crop=trunc(ih*9/16/2)*2:ih:(iw-ow)*0.5:0,scale=1080:1920")
    assert "boxblur" in sr.video_filter("blur", 0.5, None)
    with_subs = sr.video_filter("crop", 0, "cut.srt")
    assert with_subs.endswith(f",subtitles=cut.srt:force_style='{sr.CAPTION_STYLE}'")


@needs_ffmpeg
@pytest.mark.parametrize("fill", ["crop", "blur"])
def test_reframe_makes_a_vertical_clip(tmp_path, fill):
    src = make_video(tmp_path / "in.mp4")
    out = tmp_path / f"{fill}.mp4"
    assert sr.main([str(src), "--start", "1", "--end", "4", "--fill", fill, "-o", str(out)]) == 0
    got = probe(out)
    assert got["size"] == (1080, 1920)
    assert 2.8 < got["duration"] < 3.3
    assert got["audio"]


@needs_ffmpeg
def test_captions_use_whisper_output(tmp_path, monkeypatch):
    # A stand-in for whisper: writes a one-line SRT where the real one would.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "whisper"
    fake.write_text("#!/bin/sh\nprintf '1\\n00:00:00,500 --> 00:00:02,000\\nHello there\\n' > cut.srt\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    src = make_video(tmp_path / "in.mp4", seconds=3)
    out = tmp_path / "captioned.mp4"
    assert sr.main([str(src), "--captions", "-o", str(out)]) == 0
    assert probe(out)["size"] == (1080, 1920)


@needs_ffmpeg
def test_refuses_vertical_input(tmp_path, capsys):
    src = make_video(tmp_path / "tall.mp4", size="720x1280", seconds=2)
    assert sr.main([str(src)]) == 2
    assert "already 720x1280" in capsys.readouterr().err


def test_bad_range_and_position(tmp_path, capsys):
    src = tmp_path / "in.mp4"
    src.write_bytes(b"")
    assert sr.main([str(src), "--start", "10", "--end", "5"]) == 2
    assert "--end must be after --start" in capsys.readouterr().err
    assert sr.main([str(src), "--x", "2"]) == 2
    assert "--x must be between" in capsys.readouterr().err
