#!/usr/bin/env python3
"""shorts-reframe: turn part of a landscape video into a 9:16 clip for Shorts, Reels and TikTok.

    shorts-reframe talk.mp4 --start 1:10 --end 1:45                 # centre crop -> talk.short.mp4
    shorts-reframe talk.mp4 --start 1:10 --end 1:45 --x 0.3         # crop nearer the left
    shorts-reframe talk.mp4 --start 1:10 --end 1:45 --fill blur     # whole frame on a blurred background
    shorts-reframe talk.mp4 --start 1:10 --end 1:45 --captions      # burn in captions (needs whisper)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

__version__ = "0.1.0"

OUT_W, OUT_H = 1080, 1920
CAPTION_STYLE = "FontName=Arial,FontSize=14,Bold=1,Outline=2,Shadow=0,Alignment=2,MarginV=60"
TIME = re.compile(r"(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)")


class ReframeError(Exception):
    pass


def seconds(text: str) -> float:
    """'90', '1:30', '00:01:30.5' -> seconds."""
    m = TIME.fullmatch(text.strip())
    if not m:
        raise ReframeError(f"can't read time {text!r}: use 90, 1:30 or 00:01:30.5")
    parts = [p for p in m.groups() if p is not None]
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        hint = "pip install openai-whisper" if tool == "whisper" else "install ffmpeg (brew install ffmpeg / apt install ffmpeg)"
        raise ReframeError(f"{tool} not found: {hint}")
    return path


def run(cmd: list[str], cwd: Path | None = None) -> None:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        tail = "\n".join(done.stderr.strip().splitlines()[-3:])
        raise ReframeError(f"{Path(cmd[0]).name} failed:\n{tail}")


def video_size(path: Path) -> tuple[int, int]:
    out = subprocess.run([need("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "json", str(path)], capture_output=True, text=True)
    try:
        stream = json.loads(out.stdout)["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except (ValueError, KeyError, IndexError):
        raise ReframeError(f"no video stream in {path}") from None


def crop_filter(x: float) -> str:
    """A 9:16 window as tall as the frame; x=0 is the left edge, 0.5 the centre, 1 the right edge."""
    return f"crop=trunc(ih*9/16/2)*2:ih:(iw-ow)*{x:g}:0,scale={OUT_W}:{OUT_H},setsar=1"


def blur_filter() -> str:
    """The whole frame, fitted to the width, over a blurred and zoomed copy of itself."""
    return (f"split[a][b];"
            f"[a]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},boxblur=20:5[bg];"
            f"[b]scale={OUT_W}:-2[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")


def video_filter(fill: str, x: float, subtitles: str | None) -> str:
    chain = crop_filter(x) if fill == "crop" else blur_filter()
    if subtitles:
        chain += f",subtitles={subtitles}:force_style='{CAPTION_STYLE}'"
    return chain


def cut_cmd(src: Path, dst: Path, start: float, end: float | None) -> list[str]:
    # -ss before -i seeks fast; re-encoding (not -c copy) makes the cut land exactly on start
    cmd = [need("ffmpeg"), "-y", "-ss", f"{start:g}"]
    if end is not None:
        cmd += ["-to", f"{end:g}"]
    return cmd + ["-i", str(src), "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
                  "-c:a", "aac", "-b:a", "192k", str(dst)]


def reframe_cmd(src: str, dst: Path, fill: str, x: float, subtitles: str | None, crf: int) -> list[str]:
    return [need("ffmpeg"), "-y", "-i", src, "-vf", video_filter(fill, x, subtitles),
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(dst)]


def reframe(src: Path, dst: Path, start: float = 0.0, end: float | None = None, fill: str = "crop",
            x: float = 0.5, captions: bool = False, model: str = "small", language: str | None = None,
            crf: int = 20) -> None:
    if end is not None and end <= start:
        raise ReframeError("--end must be after --start")
    if not 0 <= x <= 1:
        raise ReframeError("--x must be between 0 (left) and 1 (right)")
    width, height = video_size(src)
    if width * 16 <= height * 9:
        raise ReframeError(f"{src} is already {width}x{height}, 9:16 or narrower; nothing to reframe")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        run(cut_cmd(src, work / "cut.mp4", start, end))
        subtitles = None
        if captions:
            cmd = [need("whisper"), "cut.mp4", "--model", model, "--output_format", "srt", "--output_dir", "."]
            if language:
                cmd += ["--language", language]
            run(cmd, cwd=work)
            if not (work / "cut.srt").is_file():
                raise ReframeError("whisper finished but wrote no cut.srt")
            subtitles = "cut.srt"     # relative, and ffmpeg runs in the same folder: no path escaping
        run(reframe_cmd("cut.mp4", dst.resolve(), fill, x, subtitles, crf), cwd=work)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shorts-reframe", description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="default: <input>.short.mp4")
    parser.add_argument("--start", default="0", help="where the clip starts: 90, 1:30 or 00:01:30.5")
    parser.add_argument("--end", help="where it ends (default: end of the video)")
    parser.add_argument("--fill", choices=("crop", "blur"), default="crop",
                        help="crop: a 9:16 slice of the frame; blur: the whole frame on a blurred background")
    parser.add_argument("--x", type=float, default=0.5, help="crop position, 0 = left, 0.5 = centre, 1 = right")
    parser.add_argument("--captions", action="store_true", help="transcribe with whisper and burn in captions")
    parser.add_argument("--model", default="small", help="whisper model (tiny, base, small, medium, large)")
    parser.add_argument("--language", help="spoken language for whisper, e.g. en (default: detect)")
    parser.add_argument("--crf", type=int, default=20, help="x264 quality, lower is better and bigger (default 20)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    src, dst = args.input, args.output or args.input.with_name(f"{args.input.stem}.short.mp4")
    try:
        if not src.is_file():
            raise ReframeError(f"no such file: {src}")
        if dst.resolve() == src.resolve():
            raise ReframeError("output would overwrite the input; pick another -o")
        reframe(src, dst, seconds(args.start), seconds(args.end) if args.end else None, args.fill, args.x,
                args.captions, args.model, args.language, args.crf)
    except ReframeError as exc:
        print(f"shorts-reframe: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {dst} ({OUT_W}x{OUT_H}, {args.fill}{', captions' if args.captions else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
