"""HEIC/HEIF photos (iPhone) are turned into JPEG at upload."""
import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values
from PIL import Image, ImageDraw

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import heic  # noqa: E402

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
DATA_DIR = Path(dotenv_values(BACKEND / ".env")["DATA_DIR"])
RED, GREEN, BLUE = (220, 30, 30), (30, 200, 60), (30, 60, 200)
pytestmark = pytest.mark.skipif(not (shutil.which("heif-enc") and heic.tool()), reason="libheif-examples is not installed")


def make_heic(folder, name, size, orientation=None):
    """Red top-left quarter, green bottom-right quarter, blue elsewhere."""
    im = Image.new("RGB", size, BLUE)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, size[0] // 2 - 1, size[1] // 2 - 1), fill=RED)
    draw.rectangle((size[0] // 2, size[1] // 2, size[0], size[1]), fill=GREEN)
    exif = Image.Exif()
    if orientation:
        exif[274] = orientation
    im.save(folder / f"{name}.jpg", quality=92, exif=exif)
    subprocess.run(["heif-enc", "-q", "80", str(folder / f"{name}.jpg"), "-o", str(folder / f"{name}.heic")], check=True, capture_output=True)
    return folder / f"{name}.heic"


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    d = tmp_path_factory.mktemp("heic")
    files = {"big": make_heic(d, "big", (4032, 3024)), "small": make_heic(d, "small", (640, 480)),
             "tagged": make_heic(d, "tagged", (1600, 1200), orientation=6), "broken": d / "broken.heic", "cut": d / "cut.heic"}
    files["broken"].write_bytes(os.urandom(20000))
    files["cut"].write_bytes(files["big"].read_bytes()[:2000])
    return files


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": "mediaspelare"})
    assert r.status_code == 200, r.text
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return sess


@pytest.fixture(scope="module")
def created(s):
    ids = []
    yield ids
    s.post(f"{API}/admin/stop")
    for pid in [p["id"] for p in s.get(f"{API}/admin/playlists").json() if p["name"].startswith("TEST_heic")]:
        s.delete(f"{API}/admin/playlists/{pid}")
    for mid in ids:
        s.delete(f"{API}/admin/media/{mid}")


def upload(s, path, name):
    with open(path, "rb") as f:
        return s.post(f"{API}/admin/media", files={"file": (name, f, "image/heic")})


def near(a, b):
    return all(abs(x - y) <= 40 for x, y in zip(a, b))


def leftovers():
    return sorted(p.name for p in (DATA_DIR / "media").iterdir() if p.suffix in heic.EXTS) + sorted(p.name for p in DATA_DIR.glob("heic-*"))


class TestUpload:
    def test_phone_sized_photo_becomes_a_downscaled_jpeg(self, s, created, samples):
        r = upload(s, samples["big"], "TEST_IMG_0001.HEIC")
        assert r.status_code == 200, r.text
        m = r.json()
        created.append(m["id"])
        assert (m["kind"], m["name"], m["width"], m["height"]) == ("image", "TEST_IMG_0001.HEIC", 1920, 1440)
        assert m["filename"].endswith(".jpg") and m["url"] == f"/api/media/{m['filename']}"
        got = requests.get(f"{BASE_URL}{m['url']}")
        assert got.headers["content-type"] == "image/jpeg" and len(got.content) == m["size"]
        im = Image.open(io.BytesIO(got.content))
        assert (im.format, im.size) == ("JPEG", (1920, 1440))
        assert near(im.getpixel((100, 100)), RED) and near(im.getpixel((1800, 1300)), GREEN) and near(im.getpixel((1800, 100)), BLUE)
        assert leftovers() == []

    def test_small_heif_keeps_its_size(self, s, created, samples):
        m = upload(s, samples["small"], "TEST_small.heif").json()
        created.append(m["id"])
        assert (m["width"], m["height"]) == (640, 480) and m["filename"].endswith(".jpg")

    def test_orientation_tag_does_not_turn_the_picture_again(self, s, created, samples):
        info = subprocess.run(["heif-info", str(samples["tagged"])], capture_output=True, text=True).stdout
        size = tuple(int(n) for n in re.search(r"image: (\d+)x(\d+)", info).groups())  # what the decoder delivers
        m = upload(s, samples["tagged"], "TEST_tagged.heic").json()
        created.append(m["id"])
        im = Image.open(io.BytesIO(requests.get(f"{BASE_URL}{m['url']}").content))
        assert (m["width"], m["height"]) == im.size == size
        assert im.getexif().get(274) is None, "a browser would rotate the picture once more"

    def test_unreadable_files_are_refused_and_leave_nothing_behind(self, s, samples):
        before = len(s.get(f"{API}/admin/media").json()), len(list((DATA_DIR / "media").iterdir()))
        for name in ("broken", "cut"):
            r = upload(s, samples[name], f"TEST_{name}.heic")
            assert r.status_code == 400 and "kunde inte läsas" in r.json()["detail"], r.text
        assert (len(s.get(f"{API}/admin/media").json()), len(list((DATA_DIR / "media").iterdir()))) == before
        assert leftovers() == []

    def test_can_be_shown_in_a_slideshow(self, s, created, samples):
        m = upload(s, samples["small"], "TEST_slide.heic").json()
        created.append(m["id"])
        slide = {"media_id": m["id"], "duration": 6, "effect": "none", "caption": "", "zoom": False}
        p = s.post(f"{API}/admin/playlists", json={"name": "TEST_heic", "kind": "slideshow", "length_mode": "images", "slides": [slide]}).json()
        assert s.post(f"{API}/admin/playlists/{p['id']}/play").status_code == 200
        assert [x["url"] for x in requests.get(f"{API}/player/state").json()["playlist"]["slides"]] == [m["url"]]
        s.post(f"{API}/admin/stop")


class TestGuards:
    def test_size_is_read_without_decoding(self, samples):
        assert heic.megapixels(samples["big"]) == pytest.approx(12.19, abs=0.01)
        assert heic.megapixels(samples["broken"]) == 0
        assert heic.memory_needed_mb(12) < 150 and heic.memory_needed_mb(48) < 400 and heic.memory_needed_mb(200) > 1000

    def test_too_little_memory(self, samples, tmp_path):
        with pytest.raises(heic.HeicError, match="För lite ledigt minne just nu för en HEIC-bild på 12 megapixel"):
            heic.to_jpeg(samples["big"], tmp_path / "out.jpg", tmp_path, lambda: 100)
        assert list(tmp_path.iterdir()) == []

    def test_unknown_memory_and_enough_memory_convert(self, samples, tmp_path):
        assert heic.to_jpeg(samples["big"], tmp_path / "a.jpg", tmp_path, lambda: None) == (1920, 1440)
        assert heic.to_jpeg(samples["big"], tmp_path / "b.jpg", tmp_path, lambda: 400) == (1920, 1440)
        assert sorted(p.name for p in tmp_path.iterdir()) == ["a.jpg", "b.jpg"]

    def test_without_the_tool(self, samples, tmp_path, monkeypatch):
        monkeypatch.setattr(heic, "tool", lambda: None)
        with pytest.raises(heic.HeicError, match="heif-convert saknas"):
            heic.to_jpeg(samples["big"], tmp_path / "out.jpg", tmp_path, lambda: None)
