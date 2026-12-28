import io
import json
import re
import shutil
import zipfile
from pathlib import Path

SAFE_NAME = re.compile(r"[0-9a-f]{32}\.[a-z0-9]{2,5}")


def write_stream(src, dest: Path) -> None:
    # The Pi runs offline, so its SD card is the media store.
    with dest.open("wb") as out:
        shutil.copyfileobj(src, out, 1024 * 1024)


class _Sink(io.RawIOBase):
    def __init__(self):
        self.parts = []

    def writable(self):
        return True

    def write(self, b):
        self.parts.append(bytes(b))
        return len(b)

    def pop(self) -> bytes:
        data, self.parts = b"".join(self.parts), []
        return data


def zip_backup(meta: dict, media_dir: Path):
    """Streams a zip (backup.json + media/*) without needing extra disk space."""
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        z.writestr("backup.json", json.dumps(meta, ensure_ascii=False, indent=1))
        yield sink.pop()
        for m in meta["media"]:
            for name in filter(None, (m["filename"], m.get("original"))):
                path = media_dir / name
                if not path.is_file():
                    continue
                with z.open(f"media/{name}", "w", force_zip64=True) as dst, path.open("rb") as src:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
                        yield sink.pop()
    yield sink.pop()


def read_backup(zip_path: Path) -> dict:
    with zipfile.ZipFile(zip_path) as z:
        meta = json.loads(z.read("backup.json"))
        names = set(z.namelist())
    for key in ("media", "playlists", "tags"):
        if not isinstance(meta.get(key), list):
            raise ValueError(f"backup.json saknar {key}")
    meta["media"] = [m for m in meta["media"] if SAFE_NAME.fullmatch(m.get("filename", "")) and f"media/{m['filename']}" in names]
    for m in meta["media"]:
        original = m.get("original")
        if not (isinstance(original, str) and SAFE_NAME.fullmatch(original) and f"media/{original}" in names):
            m["original"] = None
    return meta


def extract_media(zip_path: Path, media_dir: Path, filenames: set) -> None:
    staging = media_dir.with_name(media_dir.name + ".new")
    old = media_dir.with_name(media_dir.name + ".old")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    try:
        with zipfile.ZipFile(zip_path) as z:
            for name in filenames:
                with z.open(f"media/{name}") as src:
                    write_stream(src, staging / name)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    media_dir.rename(old)
    staging.rename(media_dir)
    shutil.rmtree(old, ignore_errors=True)
