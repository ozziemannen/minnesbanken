"""Probing and ffmpeg command for adapting uploaded videos to the player (H.264, max 1280x720, max 30 fps, AAC, MP4)."""
import re
from typing import Optional

MAX_LONG, MAX_SHORT, MAX_FPS, MAX_KBPS = 1280, 720, 30.5, 8000
# After auto-rotation: fit inside 1280x720 (landscape) or 720x1280 (portrait), never upscale
SCALE = ("scale=w='if(gte(iw,ih),min({L},iw),min({S},iw))':h='if(gte(iw,ih),min({S},ih),min({L},ih))'"
         ":force_original_aspect_ratio=decrease:force_divisible_by=2").format(L=MAX_LONG, S=MAX_SHORT)
HALVED = ((59.94, "30000/1001"), (60.0, "30"), (50.0, "25"), (48.0, "24"))


def parse_probe(text: str) -> Optional[dict]:
    """Reads what `ffmpeg -i file` prints about the first video and audio stream."""
    lines = text.splitlines()
    vi = next((i for i, l in enumerate(lines) if re.search(r"Stream #\d+:\d+.*: Video: ", l) and "attached pic" not in l), None)
    if vi is None:
        return None
    line = lines[vi]
    head = re.search(r"Video: (\w+)[^,]*, (\w+)", line)
    dims = re.search(r", (\d+)x(\d+)", line[head.end():]) if head else None
    if not dims:
        return None
    w, h = int(dims.group(1)), int(dims.group(2))
    rotation = 0
    for extra in lines[vi + 1:]:
        if "Stream #" in extra:
            break
        r = re.search(r"rotation of (-?[\d.]+) degrees", extra)
        if r:
            rotation = round(float(r.group(1))) % 360
    fps = re.search(r"([\d.]+) fps", line) or re.search(r"([\d.]+) tbr", line)
    dur = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", text)
    rate = re.search(r"bitrate: (\d+) kb/s", text)
    audio = re.search(r"Stream #\d+:\d+.*: Audio: (\w+)", text)
    pix = head.group(2)
    turned = rotation in (90, 270)
    return {
        "vcodec": head.group(1), "pix_fmt": pix, "deep": bool(re.search(r"p1[0246]", pix)),
        "coded_width": w, "coded_height": h, "width": h if turned else w, "height": w if turned else h, "rotation": rotation,
        "fps": float(fps.group(1)) if fps else 30.0,
        "hdr": "hlg" if "arib-std-b67" in line else "pq" if "smpte2084" in line else None,
        "duration": int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else None,
        "bitrate": int(rate.group(1)) if rate else None,
        "acodec": audio.group(1) if audio else None,
    }


def is_ready(info: dict, ext: str) -> bool:
    """True when the file already is what the player handles best, so it is left untouched."""
    return (info["vcodec"] == "h264" and info["pix_fmt"] in ("yuv420p", "yuvj420p") and not info["hdr"]
            and max(info["width"], info["height"]) <= MAX_LONG and min(info["width"], info["height"]) <= MAX_SHORT
            and info["fps"] <= MAX_FPS and info["acodec"] in (None, "aac", "mp3") and ext in (".mp4", ".m4v")
            and (info["bitrate"] or 0) <= MAX_KBPS)


def target_fps(fps: float) -> Optional[str]:
    if fps <= MAX_FPS:
        return None
    return next((out for src, out in HALVED if abs(fps - src) < 0.03), "30")


def memory_needed_mb(info: dict) -> int:
    """Rough peak memory of the conversion, fitted to measurements (1080p ≈ 200 MB, 4K ≈ 300 MB, 4K HDR ≈ 500 MB)."""
    frame_mb = info["coded_width"] * info["coded_height"] * (3.0 if info["deep"] else 1.5) / 1e6
    return round(180 + frame_mb * (11 if info["rotation"] else 10) + (50 if info["hdr"] else 0))


def build_cmd(exe: str, src: str, out: str, info: dict, tonemap: bool) -> list:
    vf = []
    fps = target_fps(info["fps"])
    if fps:
        vf.append(f"fps={fps}")
    vf.append(SCALE)
    to_sdr = bool(info["hdr"]) and tonemap
    if to_sdr:
        tin = "arib-std-b67" if info["hdr"] == "hlg" else "smpte2084"
        vf += [f"zscale=tin={tin}:min=bt2020nc:pin=bt2020:rin=tv:t=linear:npl=100:p=bt709", "format=gbrpf32le",
               "tonemap=tonemap=mobius:desat=0", "zscale=t=bt709:m=bt709:r=tv"]
    vf.append("format=yuv420p")
    cmd = [exe, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-threads", "2", "-i", src,
           "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-vf", ",".join(vf),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p"]
    if to_sdr:
        cmd += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    return cmd + ["-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000", "-max_muxing_queue_size", "1024",
                  "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", out]
