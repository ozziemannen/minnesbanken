import shutil
from pathlib import Path


def write_stream(src, dest: Path) -> None:
    # The Pi runs offline, so its SD card is the media store.
    with dest.open("wb") as out:
        shutil.copyfileobj(src, out, 1024 * 1024)
