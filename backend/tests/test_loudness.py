# Tests for automatic loudness measurement (EBU R128), suggested level, remeasure, auto-level and restore re-measure
import io
import math
import os
import struct
import time
import wave

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "mediaspelare"
SEED = "Skandinavisk sommar"


def wav(amp, secs=3, rate=22050, freq=440):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * freq * i / rate))) for i in range(rate * secs)))
    return b.getvalue()


def expected(lufs):
    return int(max(10, min(200, round(100 * 10 ** ((-16 - lufs) / 20) / 5) * 5)))


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": PW})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return sess


@pytest.fixture(scope="module")
def created(s):
    ids = {"media": [], "playlists": []}
    yield ids
    for p in ids["playlists"]:
        s.delete(f"{API}/admin/playlists/{p}")
    for m in ids["media"]:
        s.delete(f"{API}/admin/media/{m}")
    seed = next((p for p in s.get(f"{API}/admin/playlists").json() if p["name"] == SEED), None)
    if seed and seed.get("volume") != 100:
        s.put(f"{API}/admin/playlists/{seed['id']}", json={**{k: v for k, v in seed.items() if k not in ("id", "created_at")}, "volume": 100})


def upload(s, created, name, data, mime="audio/wav"):
    r = s.post(f"{API}/admin/media", files={"file": (name, data, mime)})
    assert r.status_code == 200, r.text
    created["media"].append(r.json()["id"])
    return r.json()


def wait_done(s, mid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        m = next(m for m in s.get(f"{API}/admin/media").json() if m["id"] == mid)
        if m.get("loudness_status") != "pending":
            return m
        time.sleep(1)
    return m


class TestLoudness:
    def test_quiet_vs_loud(self, s, created):
        q = upload(s, created, "TEST_quiet.wav", wav(1000))
        l = upload(s, created, "TEST_loud.wav", wav(20000))
        assert q["loudness_status"] == "pending" and l["loudness_status"] == "pending"
        qm, lm = wait_done(s, q["id"]), wait_done(s, l["id"])
        for m in (qm, lm):
            assert m["loudness_status"] == "done", m
            assert isinstance(m["loudness"], float)
            assert isinstance(m["suggested_level"], int) and 10 <= m["suggested_level"] <= 200 and m["suggested_level"] % 5 == 0
            assert m["suggested_level"] == expected(m["loudness"])
        print("quiet", qm["loudness"], qm["suggested_level"], "loud", lm["loudness"], lm["suggested_level"])
        assert qm["loudness"] < lm["loudness"]
        assert qm["suggested_level"] > lm["suggested_level"]

    def test_silent_none(self, s, created):
        m = wait_done(s, upload(s, created, "TEST_silent.wav", wav(0))["id"])
        assert m["loudness_status"] == "none" and m["loudness"] is None and m["suggested_level"] is None

    def test_garbage_failed(self, s, created):
        m = wait_done(s, upload(s, created, "TEST_bad.mp3", b"not audio at all" * 100, "audio/mpeg")["id"])
        assert m["loudness_status"] == "failed"

    def test_image_no_fields(self, s, created):
        from PIL import Image
        b = io.BytesIO(); Image.new("RGB", (20, 20)).save(b, "PNG")
        m = upload(s, created, "TEST_img.png", b.getvalue(), "image/png")
        assert "loudness_status" not in m and "suggested_level" not in m
        assert s.post(f"{API}/admin/media/{m['id']}/measure").status_code == 404
        assert s.post(f"{API}/admin/media/nonexistent/measure").status_code == 404

    def test_remeasure(self, s, created):
        mid = created["media"][0]
        assert requests.post(f"{API}/admin/media/{mid}/measure").status_code == 401
        r = s.post(f"{API}/admin/media/{mid}/measure")
        assert r.status_code == 200 and r.json() == {"ok": True}
        assert wait_done(s, mid)["loudness_status"] == "done"

    def test_seed_ton(self, s):
        ton = next((m for m in s.get(f"{API}/admin/media").json() if m["name"] == "ton.wav"), None)
        if not ton:
            pytest.skip("no seed ton.wav")
        ton = wait_done(s, ton["id"])
        assert ton["loudness_status"] == "done" and ton["suggested_level"] == expected(ton["loudness"])
        print("ton", ton["loudness"], ton["suggested_level"])

    def test_auto_level(self, s, created):
        assert requests.post(f"{API}/admin/playlists/auto-level").status_code == 401
        q = next(m for m in s.get(f"{API}/admin/media").json() if m["id"] == created["media"][0])
        pl = s.post(f"{API}/admin/playlists", json={"name": "TEST_auto", "audio_id": q["id"], "volume": 100, "slides": []})
        assert pl.status_code == 200, pl.text
        pl = pl.json(); created["playlists"].append(pl["id"])
        r = s.post(f"{API}/admin/playlists/auto-level")
        assert r.status_code == 200 and r.json()["changed"] >= 1
        got = next(p for p in s.get(f"{API}/admin/playlists").json() if p["id"] == pl["id"])
        assert got["volume"] == q["suggested_level"]
        assert s.post(f"{API}/admin/playlists/auto-level").json()["changed"] == 0  # idempotent


class TestRestoreRemeasure:
    def test_restore_remeasures(self, s, created):
        t = s.post(f"{API}/admin/backup/token").json()["token"]
        backup = requests.get(f"{API}/admin/backup", params={"t": t}).content
        r = s.post(f"{API}/admin/restore", files={"file": ("b.zip", backup, "application/zip")})
        assert r.status_code == 200, r.text
        audio = [m for m in s.get(f"{API}/admin/media").json() if m["kind"] in ("audio", "video")]
        assert audio
        for m in audio:
            fm = wait_done(s, m["id"], 60)
            assert fm["loudness_status"] in ("done", "none", "failed"), fm
            if fm["name"] in ("TEST_quiet.wav", "TEST_loud.wav", "ton.wav"):
                assert fm["loudness_status"] == "done" and fm["suggested_level"] == expected(fm["loudness"])
