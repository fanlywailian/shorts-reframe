# shorts-reframe

Cut a moment out of a landscape (16:9) video and turn it into a vertical 1080×1920 clip for YouTube Shorts, Instagram Reels or TikTok, from the command line. It can crop a 9:16 slice of the frame or fit the whole frame over a blurred background, and it can burn in captions transcribed with [Whisper](https://github.com/openai/whisper).

```
shorts-reframe talk.mp4 --start 12:04 --end 12:41 --captions
```

It's a thin wrapper around ffmpeg: the filters are the usual ones, written out once so you don't have to look them up each time.

## Install

You need Python 3.9+ and ffmpeg (with ffprobe):

```
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Debian / Ubuntu
```

Then, from a clone of this repository:

```
pip install .                # or: pip install ".[captions]" to get Whisper too
```

Or run the single file without installing: `python shorts_reframe.py talk.mp4`.

## Use

```
shorts-reframe in.mp4 --start 1:10 --end 1:45                  # centre crop -> in.short.mp4
shorts-reframe in.mp4 --start 1:10 --end 1:45 --x 0.25         # crop a quarter of the way from the left
shorts-reframe in.mp4 --start 1:10 --end 1:45 --fill blur      # keep the whole frame
shorts-reframe in.mp4 --start 1:10 --end 1:45 --captions --language en -o clip.mp4
```

Times can be seconds (`90`), `m:ss` (`1:30`) or `hh:mm:ss.s` (`00:01:30.5`). The input is never overwritten, and a video that is already vertical is refused rather than cropped again.

### Crop or blur?

- `--fill crop` (default) takes a slice as tall as the frame and 9/16 as wide: from a 1920×1080 video that's a 606×1080 window, scaled up to 1080×1920. It fills the phone screen, so it's the better choice for one person talking. Use `--x` to move the window towards whoever is speaking: 0 is the left edge, 1 the right.
- `--fill blur` keeps the whole frame, scales it to the full width, and puts it in the middle of a blurred, zoomed copy of itself. It's the better choice for two people side by side, slides or gameplay, where cropping would cut something important.

### Captions

With `--captions`, the cut clip is transcribed with Whisper (`--model small` by default; `base` is faster, `medium` more accurate), and the captions are burned into the video, bold, with an outline, a little above the bottom edge. The app buttons for liking and commenting sit over the lower part of the frame, so captions placed right at the bottom get covered.

Whisper runs on your own machine. The first run downloads the model (about 460 MB for `small`).

## What it doesn't do

- **Follow the speaker.** The crop window stays where you put it. If people move around or the shot has two speakers taking turns, you need face tracking and a crop that moves with them, which a fixed ffmpeg filter can't do.
- **Find the moment.** You choose `--start` and `--end`.

## Tests

```
pip install ".[test]"
python -m pytest tests -q
```

The tests generate their own short videos with ffmpeg, and stand in for Whisper with a tiny script, so they run without downloading a model.

## Without the command line

[AI Clipper](https://aiclipper.org/) does this in the browser for public YouTube videos: paste a link, mark the moment (or let it suggest some), and get a 9:16 MP4 with captions. Its paid plans add a frame that follows the speaker's face.

## License

MIT
