"""HEIC/HEIF photos (iPhone) → JPEG for the slideshow, using libheif's command line tool."""
import re
import shutil
import struct
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

EXTS = (".heic", ".heif")
MAX_SIZE = (2560, 1440)
MAX_MP = 170  # Pillow refuses to open anything above ~178 megapixels
lock = threading.Lock()  # one at a time: decoding a 48 megapixel photo takes ~350 MB


class HeicError(Exception):
    pass


def tool() -> Optional[str]:
    return shutil.which("heif-convert") or shutil.which("heif-dec")


def megapixels(path: Path) -> float:
    """Size of the largest image, read from the 'meta' box without decoding anything (0 if unknown)."""
    with path.open("rb") as f:
        end, pos, meta = f.seek(0, 2), 0, b""
        while pos + 8 <= end:
            f.seek(pos)
            size, kind = struct.unpack(">I4s", f.read(8))
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
            elif size == 0:
                size = end - pos
            if kind == b"meta":
                meta = f.read(min(size, 4 << 20))
                break
            if size < 8:
                break
            pos += size
    sizes = [struct.unpack(">II", meta[m.start() + 8:m.start() + 16]) for m in re.finditer(b"ispe", meta) if m.start() + 16 <= len(meta)]
    return max((w * h for w, h in sizes), default=0) / 1e6


def memory_needed_mb(mp: float) -> int:
    return round(60 + 6 * mp)


def primary(files: list, src: Path) -> Path:
    """The tool writes every image in the file (out-1.jpg, out-2.jpg …); heif-info tells which one is the photo."""
    info = shutil.which("heif-info")
    if len(files) > 1 and info:
        text = subprocess.run([info, str(src)], capture_output=True, timeout=180).stdout.decode(errors="ignore")
        images = [line for line in text.splitlines() if line.startswith("image: ")]
        if len(images) == len(files):
            return files[next((i for i, line in enumerate(images) if "primary" in line), 0)]
    return files[0]


def to_jpeg(src: Path, out: Path, workdir: Path, mem_available_mb: Callable[[], Optional[int]]) -> tuple:
    from PIL import Image
    exe = tool()
    if not exe:
        raise HeicError("HEIC-bilder kan inte konverteras eftersom programmet heif-convert saknas. "
                        "Anslut Pi:n till internet och kör installationen igen, eller ladda upp bilden som JPG.")
    with lock, tempfile.TemporaryDirectory(prefix="heic-", dir=workdir) as tmp:
        mp, mem = megapixels(src), mem_available_mb()
        if mp > MAX_MP:
            raise HeicError(f"HEIC-bilden är för stor ({mp:.0f} megapixel)")
        if mem is not None and memory_needed_mb(mp) > mem:
            raise HeicError(f"För lite ledigt minne just nu för en HEIC-bild på {mp:.0f} megapixel. "
                            "Vänta tills en pågående filmkonvertering är klar och försök igen, eller ladda upp bilden som JPG.")
        proc = subprocess.Popen(["nice", "-n", "10", exe, "-q", "95", str(src), f"{tmp}/out.jpg"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            Path(f"/proc/{proc.pid}/oom_score_adj").write_text("1000")  # if memory runs out, this is what gets stopped
        except OSError:
            pass
        try:
            code = proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise HeicError("Konverteringen av HEIC-bilden tog för lång tid")
        if code < 0:
            raise HeicError("Konverteringen av HEIC-bilden avbröts, troligen för att minnet tog slut. Försök igen om en stund.")
        files = sorted(Path(tmp).glob("out*.jpg"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
        if code != 0 or not files:
            raise HeicError("HEIC-bilden kunde inte läsas")
        with Image.open(primary(files, src)) as img:
            icc = img.info.get("icc_profile")
            img.thumbnail(MAX_SIZE)
            # No EXIF in the result: the tool has already rotated the pixels, an orientation tag would rotate them again
            img.convert("RGB").save(out, "JPEG", quality=90, icc_profile=icc)
            return img.size
