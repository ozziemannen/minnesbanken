"""Automatic video conversion: uploads are adapted to the screen (H.264, max 1280x720, max 30 fps), the original is kept."""
import asyncio
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from collections import namedtuple
from pathlib import Path

import imageio_ffmpeg
import pytest
import requests
from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import video  # noqa: E402

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
DATA_DIR = Path(dotenv_values(BACKEND / ".env")["DATA_DIR"])
FF = imageio_ffmpeg.get_ffmpeg_exe()
HLG = ["-pix_fmt", "yuv420p10le", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-tag:v", "hvc1",
       "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc"]

IPHONE = """Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'IMG_0001.MOV':
  Duration: 00:01:12.37, start: 0.000000, bitrate: 24382 kb/s
  Stream #0:0[0x1](und): Video: hevc (Main 10) (hvc1 / 0x31637668), yuv420p10le(tv, bt2020nc/bt2020/arib-std-b67), 3840x2160, 24167 kb/s, 59.94 fps, 59.94 tbr, 600 tbn (default)
    Metadata:
      handler_name    : Core Media Video
    Side data:
      DOVI configuration record: version: 1.0, profile: 8, level: 4, rpu flag: 1, el flag: 0, bl flag: 1, compatibility id: 4
      displaymatrix: rotation of -90.00 degrees
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 177 kb/s (default)
  Stream #0:2[0x3](und): Data: none (mebx / 0x7862656D), 0 kb/s (default)
At least one output file must be specified"""
ANDROID = """Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'VID.mp4':
  Duration: 00:00:10.00, start: 0.000000, bitrate: 20602 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709/bt709/unknown, progressive), 1920x1080, 20525 kb/s, SAR 1:1 DAR 16:9, 30 fps, 30 tbr, 15360 tbn (default)
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 48000 Hz, mono, fltp, 69 kb/s (default)"""
READY = """  Duration: 00:00:05.00, start: 0.000000, bitrate: 2845 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(progressive), 1280x720 [SAR 1:1 DAR 16:9], 2764 kb/s, 30 fps, 30 tbr, 15360 tbn (default)
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 48000 Hz, mono, fltp, 69 kb/s (default)"""


# ---------- pure logic ----------
class TestProbeAndPlan:
    def test_iphone_4k_hdr_portrait(self):
        info = video.parse_probe(IPHONE)
        assert (info["vcodec"], info["hdr"], info["deep"], info["rotation"]) == ("hevc", "hlg", True, 270)
        assert (info["width"], info["height"], info["coded_width"]) == (2160, 3840, 3840)
        assert info["duration"] == pytest.approx(72.37) and info["bitrate"] == 24382 and info["acodec"] == "aac"
        assert not video.is_ready(info, ".mov") and video.target_fps(info["fps"]) == "30000/1001"
        cmd = " ".join(video.build_cmd("ffmpeg", "in.mov", "out.mp4", info, True))
        assert "fps=30000/1001" in cmd and "tonemap=tonemap=mobius" in cmd and "tin=arib-std-b67" in cmd and "libx264" in cmd
        assert "tonemap" not in " ".join(video.build_cmd("ffmpeg", "in.mov", "out.mp4", info, False))
        assert video.memory_needed_mb(info) > 450

    def test_android_1080p_needs_downscale_only(self):
        info = video.parse_probe(ANDROID)
        assert (info["vcodec"], info["width"], info["height"], info["hdr"], info["rotation"]) == ("h264", 1920, 1080, None, 0)
        assert not video.is_ready(info, ".mp4") and video.target_fps(info["fps"]) is None
        cmd = " ".join(video.build_cmd("ffmpeg", "in.mp4", "out.mp4", info, True))
        assert "fps=" not in cmd and "tonemap" not in cmd
        assert video.memory_needed_mb(info) < 260

    def test_ready_file_and_what_breaks_readiness(self):
        info = video.parse_probe(READY)
        assert video.is_ready(info, ".mp4") and video.is_ready(info, ".m4v")
        assert not video.is_ready(info, ".mov")
        for change in ({"vcodec": "hevc"}, {"pix_fmt": "yuv420p10le"}, {"width": 1920, "height": 1080}, {"width": 1280, "height": 800},
                       {"fps": 60.0}, {"acodec": "pcm_s16le"}, {"bitrate": 12000}, {"hdr": "pq"}):
            assert not video.is_ready({**info, **change}, ".mp4"), change
        assert video.is_ready({**info, "width": 720, "height": 1280, "acodec": None}, ".mp4")

    def test_frame_rates(self):
        assert [video.target_fps(f) for f in (24, 25, 29.97, 30, 48, 50, 59.94, 60, 120, 240)] == \
               [None, None, None, None, "24", "25", "30000/1001", "30", "30", "30"]

    def test_not_a_video(self):
        assert video.parse_probe("garbage.mp4: Invalid data found when processing input") is None
        assert video.parse_probe("  Duration: 00:00:02.00\n  Stream #0:0: Audio: aac (LC), 44100 Hz, mono, fltp, 69 kb/s") is None
        assert video.parse_probe("  Stream #0:0: Video: mjpeg (Baseline), yuvj420p(pc), 600x600, 90k tbr (attached pic)") is None


# ---------- samples ----------
def ffmpeg(*args):
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    d = tmp_path_factory.mktemp("videos")
    tone = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100"]
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", *tone, "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-movflags", "+faststart", str(d / "ready.mp4"))
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=60", *tone, "-t", "3", "-c:v", "libx264", "-preset", "ultrafast",
           "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / "big.mp4"))
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30,noise=alls=12:allf=t+u", *tone, "-t", "14", "-c:v", "libx265",
           "-preset", "ultrafast", "-b:v", "9M", *HLG, "-c:a", "aac", str(d / "raw.mov"))
    ffmpeg("-display_rotation:v:0", "-90", "-i", str(d / "raw.mov"), "-c", "copy", str(d / "phone.mov"))
    (d / "broken.mp4").write_bytes(os.urandom(20000))
    return d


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
    for pid in [p["id"] for p in s.get(f"{API}/admin/playlists").json() if p["name"].startswith("TEST_convert")]:
        s.delete(f"{API}/admin/playlists/{pid}")
    for mid in ids:
        s.delete(f"{API}/admin/media/{mid}")


def upload(s, created, path, name=None):
    with open(path, "rb") as f:
        r = s.post(f"{API}/admin/media", files={"file": (name or f"TEST_{path.name}", f, "video/mp4")})
    assert r.status_code == 200, r.text
    created.append(r.json()["id"])
    return r.json()


def get(s, mid):
    return next((m for m in s.get(f"{API}/admin/media").json() if m["id"] == mid), None)


def wait(s, mid, until=lambda m: m.get("convert_status") != "pending", timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        m = get(s, mid)
        if m is None or until(m):
            return m
        time.sleep(0.5)
    pytest.fail(f"timeout, last: {m}")


def probe_url(url):
    path = Path(os.environ.get("TMPDIR", "/tmp")) / f"probe-{os.getpid()}.mp4"
    path.write_bytes(requests.get(f"{BASE_URL}{url}").content)
    try:
        return video.parse_probe(subprocess.run([FF, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr)
    finally:
        path.unlink()


# ---------- against the running backend ----------
class TestConversion:
    def test_ready_video_is_left_untouched(self, s, created, samples):
        up = upload(s, created, samples / "ready.mp4")
        assert up["convert_status"] == "pending"
        m = wait(s, up["id"])
        assert m["convert_status"] == "ok" and m["filename"] == up["filename"] and not m.get("original")
        assert (m["width"], m["height"]) == (640, 360)

    def test_1080p60_is_converted_and_original_kept(self, s, created, samples):
        up = upload(s, created, samples / "big.mp4")
        m = wait(s, up["id"])
        assert m["convert_status"] == "done" and m["convert_error"] is None
        assert m["original"] == up["filename"] and m["filename"] != up["filename"] and m["filename"].endswith(".mp4")
        assert m["original_size"] == (samples / "big.mp4").stat().st_size and (m["original_width"], m["original_height"]) == (1920, 1080)
        assert (m["width"], m["height"]) == (1280, 720) and m["url"] == f"/api/media/{m['filename']}"
        out = probe_url(m["url"])
        assert (out["vcodec"], out["pix_fmt"], out["width"], out["height"], out["acodec"]) == ("h264", "yuv420p", 1280, 720, "aac")
        assert out["fps"] == 30 and video.is_ready(out, ".mp4")
        assert requests.get(f"{API}/media/{m['original']}", headers={"Range": "bytes=0-99"}).status_code == 206
        assert requests.get(f"{API}/media/{m['filename']}").headers["content-type"] == "video/mp4"
        assert len(list(DATA_DIR.glob("convert-*.tmp.mp4"))) == 0

    def test_playlist_and_idle_use_the_converted_file(self, s, created, samples):
        m = wait(s, upload(s, created, samples / "big.mp4")["id"])
        p = s.post(f"{API}/admin/playlists", json={"name": "TEST_convert_video", "kind": "video", "video_id": m["id"]}).json()
        assert s.post(f"{API}/admin/playlists/{p['id']}/play").status_code == 200
        assert requests.get(f"{API}/player/state").json()["playlist"]["video_url"] == f"/api/media/{m['filename']}"
        s.post(f"{API}/admin/stop")
        before = s.get(f"{API}/admin/settings").json()["idle_media_id"]
        assert s.put(f"{API}/admin/idle", json={"media_id": m["id"]}).json()["idle"]["url"] == f"/api/media/{m['filename']}"
        s.put(f"{API}/admin/idle", json={"media_id": before})

    def test_hdr_portrait_phone_video_shows_progress_and_gets_upright_sdr(self, s, created, samples):
        up = upload(s, created, samples / "phone.mov")
        running = wait(s, up["id"], lambda m: m.get("convert_status") != "pending" or (m.get("converting") or {}).get("pct"))
        assert running["convert_status"] == "pending" and 0 < running["converting"]["pct"] <= 99 and running["converting"]["paused"] is False
        assert running["filename"] == up["filename"], "the original is served until the conversion is finished"
        m = wait(s, up["id"])
        assert m["convert_status"] == "done" and "converting" not in m
        assert (m["original_width"], m["original_height"], m["width"], m["height"]) == (1080, 1920, 720, 1280)
        out = probe_url(m["url"])
        assert (out["coded_width"], out["coded_height"], out["rotation"], out["hdr"], out["pix_fmt"]) == (720, 1280, 0, None, "yuv420p")
        assert out["duration"] == pytest.approx(14, abs=0.3)

    def test_conversion_sleeps_while_the_screen_plays(self, s, created, samples):
        up = upload(s, created, samples / "phone.mov")
        wait(s, up["id"], lambda m: (m.get("converting") or {}).get("pct"))
        pid = s.get(f"{API}/admin/playlists").json()[0]["id"]
        seen, end = [], time.time() + 6
        while time.time() < end:
            if requests.get(f"{API}/player/state").json()["status"] != "playing":  # a kiosk polls like this
                s.post(f"{API}/admin/playlists/{pid}/play")
            c = get(s, up["id"]).get("converting")
            if c and c["paused"]:
                seen.append(c["pct"])
            time.sleep(0.3)
        assert len(seen) >= 5 and seen[-1] - seen[0] <= 1, f"must stand still while playing: {seen}"
        s.post(f"{API}/admin/stop")
        resumed = wait(s, up["id"], lambda m: m.get("convert_status") != "pending" or not m["converting"]["paused"], timeout=10)
        assert resumed["convert_status"] in ("pending", "done")
        assert wait(s, up["id"])["convert_status"] == "done"

    def test_delete_while_converting_stops_it_and_removes_everything(self, s, created, samples):
        up = upload(s, created, samples / "phone.mov")
        wait(s, up["id"], lambda m: (m.get("converting") or {}).get("pct"))
        assert s.delete(f"{API}/admin/media/{up['id']}").status_code == 200
        time.sleep(1.5)
        assert get(s, up["id"]) is None and not (DATA_DIR / "media" / up["filename"]).exists()
        assert len(list(DATA_DIR.glob("convert-*.tmp.mp4"))) == 0
        assert wait(s, upload(s, created, samples / "ready.mp4")["id"], timeout=20)["convert_status"] == "ok", "the queue must keep working"

    def test_convert_again_from_the_original(self, s, created, samples):
        first = wait(s, upload(s, created, samples / "big.mp4")["id"])
        assert s.post(f"{API}/admin/media/{first['id']}/convert").json() == {"ok": True}
        assert get(s, first["id"])["convert_status"] in ("pending", "done")
        again = wait(s, first["id"], lambda m: m["convert_status"] == "done" and m["filename"] != first["filename"])
        assert again["original"] == first["original"] and again["original_size"] == first["original_size"]
        assert requests.get(f"{API}/media/{first['filename']}").status_code == 404, "the previous converted file is removed"
        assert probe_url(again["url"])["width"] == 1280

    def test_unreadable_file_fails_with_a_reason_and_can_be_retried(self, s, created, samples):
        m = wait(s, upload(s, created, samples / "broken.mp4")["id"])
        assert m["convert_status"] == "failed" and "kunde inte läsas" in m["convert_error"] and not m.get("original")
        assert s.post(f"{API}/admin/media/{m['id']}/convert").status_code == 200
        assert wait(s, m["id"], lambda x: x["convert_status"] == "failed" and x["convert_error"])["convert_status"] == "failed"

    def test_convert_endpoint_guards(self, s):
        image = next(m for m in s.get(f"{API}/admin/media").json() if m["kind"] == "image")
        assert s.post(f"{API}/admin/media/{image['id']}/convert").status_code == 404
        assert s.post(f"{API}/admin/media/nope/convert").status_code == 404
        assert requests.post(f"{API}/admin/media/{image['id']}/convert").status_code == 401

    def test_backup_carries_original_and_restore_keeps_it(self, s, created, samples):
        m = wait(s, upload(s, created, samples / "big.mp4")["id"])
        token = s.post(f"{API}/admin/backup/token").json()["token"]
        data = requests.get(f"{API}/admin/backup", params={"t": token}).content
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            entry = next(x for x in json.loads(z.read("backup.json"))["media"] if x["id"] == m["id"])
        assert {f"media/{m['filename']}", f"media/{m['original']}"} <= names
        assert entry["original"] == m["original"] and entry["convert_status"] == "done"
        r = s.post(f"{API}/admin/restore", files={"file": ("backup.zip", data, "application/zip")})
        assert r.status_code == 200, r.text
        after = get(s, m["id"])
        assert (after["convert_status"], after["filename"], after["original"], after["original_size"]) == ("done", m["filename"], m["original"], m["original_size"])
        for name in (m["filename"], m["original"]):
            assert requests.get(f"{API}/media/{name}", headers={"Range": "bytes=0-9"}).status_code == 206

    def test_restore_of_backup_without_conversion_info_converts_afterwards(self, s, created, samples):
        m = wait(s, upload(s, created, samples / "big.mp4")["id"])
        token = s.post(f"{API}/admin/backup/token").json()["token"]
        src = zipfile.ZipFile(io.BytesIO(requests.get(f"{API}/admin/backup", params={"t": token}).content))
        meta = json.loads(src.read("backup.json"))
        for x in meta["media"]:  # what a backup from before this feature looks like: only the uploaded file
            if x["id"] == m["id"]:
                x["filename"] = x.pop("original")
                for k in ("convert_status", "convert_error", "original_size", "original_width", "original_height"):
                    x.pop(k, None)
        old = io.BytesIO()
        with zipfile.ZipFile(old, "w") as z:
            z.writestr("backup.json", json.dumps(meta))
            for name in src.namelist():
                if name.startswith("media/") and name != f"media/{m['filename']}":
                    z.writestr(name, src.read(name))
        assert s.post(f"{API}/admin/restore", files={"file": ("old.zip", old.getvalue(), "application/zip")}).status_code == 200
        done = wait(s, m["id"])
        assert done["convert_status"] == "done" and done["original"] == m["original"] and (done["width"], done["height"]) == (1280, 720)


# ---------- refusals that need a starved machine: run the worker in-process against a scratch data dir ----------
@pytest.fixture(scope="module")
def server(tmp_path_factory):
    os.environ["DATA_DIR"] = str(tmp_path_factory.mktemp("data"))
    import server as srv
    return srv


def scratch_video(server, samples, name="big.mp4"):
    mid = os.urandom(16).hex()
    dest = server.MEDIA_DIR / f"{mid}.mp4"
    dest.write_bytes((samples / name).read_bytes())
    doc = {"id": mid, "filename": dest.name, "name": name, "kind": "video", "size": dest.stat().st_size, "convert_status": "pending"}
    server.store.data["media"].append(doc)
    return doc


class TestRefusals:
    def test_too_little_memory(self, server, samples, monkeypatch):
        doc = scratch_video(server, samples)
        monkeypatch.setattr(server, "mem_available_mb", lambda: 120)
        asyncio.run(server.convert_one(doc["id"]))
        assert doc["convert_status"] == "failed" and "minne" in doc["convert_error"] and "1920×1080" in doc["convert_error"]
        assert not doc.get("original") and list(server.DATA_DIR.glob("convert-*")) == []

    def test_too_little_disk(self, server, samples, monkeypatch):
        doc = scratch_video(server, samples)
        usage = namedtuple("usage", "total used free")
        monkeypatch.setattr(server.shutil, "disk_usage", lambda _: usage(32e9, 31.9e9, 100e6))
        asyncio.run(server.convert_one(doc["id"]))
        assert doc["convert_status"] == "failed" and "lagringsutrymme (0.1 GB ledigt)" in doc["convert_error"]

    def test_enough_of_both_converts(self, server, samples):
        doc = scratch_video(server, samples)
        asyncio.run(server.convert_one(doc["id"]))
        assert doc["convert_status"] == "done" and (server.MEDIA_DIR / doc["filename"]).is_file() and (server.MEDIA_DIR / doc["original"]).is_file()

    def test_without_ffmpeg(self, server, samples, monkeypatch):
        doc = scratch_video(server, samples)
        monkeypatch.setattr(server, "ffmpeg_bin", lambda: None)
        asyncio.run(server.convert_one(doc["id"]))
        assert doc["convert_status"] == "unavailable"
