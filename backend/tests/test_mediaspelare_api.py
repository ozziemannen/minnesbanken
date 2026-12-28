# Regression tests for Mediaspelare backend (auth, media, playlists, rfid/playback, tags, idle, settings)
import io
import os
import struct
import wave
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"
DEVICE_TOKEN = dotenv_values(Path("/app/backend/.env")).get("DEVICE_TOKEN")
PW = "mediaspelare"


def png_bytes():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), (200, 50, 50)).save(buf, "PNG")
    return buf.getvalue()


def wav_bytes():
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(b"".join(struct.pack("<h", 0) for _ in range(8000)))
    w.close()
    return buf.getvalue()


@pytest.fixture(scope="session")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": PW})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code} {r.text}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return sess


@pytest.fixture(scope="session")
def created(s):
    data = {"media": [], "playlists": [], "tags": []}
    yield data
    for uid in data["tags"]:
        s.delete(f"{API}/admin/tags/{uid}")
    for pid in data["playlists"]:
        s.delete(f"{API}/admin/playlists/{pid}")
    for mid in data["media"]:
        s.delete(f"{API}/admin/media/{mid}")
    s.post(f"{API}/admin/stop")


# --- auth ---
class TestAuth:
    def test_wrong_password(self):
        r = requests.post(f"{API}/auth/login", json={"password": "TEST_wrong"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Fel lösenord"

    def test_me(self, s):
        assert s.get(f"{API}/auth/me").json() == {"ok": True}
        assert requests.get(f"{API}/auth/me").status_code == 401

    def test_admin_requires_auth(self):
        for path in ["/admin/media", "/admin/playlists", "/admin/tags", "/admin/status", "/admin/settings"]:
            assert requests.get(f"{API}{path}").status_code == 401, path


# --- media ---
class TestMedia:
    def test_upload_image_and_audio(self, s, created):
        r = s.post(f"{API}/admin/media", files={"file": ("TEST_img.png", png_bytes(), "image/png")})
        assert r.status_code == 200, r.text
        img = r.json()
        assert img["kind"] == "image" and img["width"] == 64 and img["url"].startswith("/api/media/")
        created["media"].append(img["id"])
        r = s.post(f"{API}/admin/media", files={"file": ("TEST_snd.wav", wav_bytes(), "audio/wav")})
        assert r.status_code == 200
        aud = r.json()
        assert aud["kind"] == "audio"
        created["media"].append(aud["id"])
        ids = [m["id"] for m in s.get(f"{API}/admin/media").json()]
        assert img["id"] in ids and aud["id"] in ids
        # served publicly + range
        g = requests.get(f"{BASE_URL}{img['url']}")
        assert g.status_code == 200 and g.headers["content-type"] == "image/png"
        rg = requests.get(f"{BASE_URL}{aud['url']}", headers={"Range": "bytes=0-99"})
        assert rg.status_code == 206 and len(rg.content) == 100

    def test_upload_bad_type(self, s):
        r = s.post(f"{API}/admin/media", files={"file": ("TEST_x.txt", b"hi", "text/plain")})
        assert r.status_code == 400

    def test_downscaled_jpeg_keeps_its_colour_profile(self, s, created):
        from PIL import Image, ImageCms
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        buf = io.BytesIO()
        Image.new("RGB", (3000, 2000), (200, 50, 50)).save(buf, "JPEG", icc_profile=profile)
        m = s.post(f"{API}/admin/media", files={"file": ("TEST_profile.jpg", buf.getvalue(), "image/jpeg")}).json()
        created["media"].append(m["id"])
        got = Image.open(io.BytesIO(requests.get(f"{BASE_URL}{m['url']}").content))
        assert got.size == (2160, 1440) and got.info.get("icc_profile") == profile

    def test_upload_corrupt_image(self, s):
        r = s.post(f"{API}/admin/media", files={"file": ("TEST_bad.png", b"notanimage", "image/png")})
        assert r.status_code == 400

    def test_delete_media(self, s):
        r = s.post(f"{API}/admin/media", files={"file": ("TEST_del.png", png_bytes(), "image/png")}).json()
        assert s.delete(f"{API}/admin/media/{r['id']}").status_code == 200
        assert r["id"] not in [m["id"] for m in s.get(f"{API}/admin/media").json()]
        assert requests.get(f"{BASE_URL}{r['url']}").status_code == 404
        assert s.delete(f"{API}/admin/media/{r['id']}").status_code == 404


# --- playlists ---
class TestPlaylists:
    def test_crud(self, s, created):
        img, aud = created["media"][0], created["media"][1]
        body = {"name": "TEST_pl", "kind": "slideshow", "audio_id": aud, "length_mode": "images", "transition_ms": 800,
                "slides": [{"media_id": img, "duration": 1, "effect": "zoom_in", "zoom": True, "zoom_hint": True}, {"media_id": img, "duration": 1, "effect": "bogus"}]}
        r = s.post(f"{API}/admin/playlists", json=body)
        assert r.status_code == 200
        p = r.json()
        created["playlists"].append(p["id"])
        assert p["slides"][1]["effect"] == "random" and p["transition_ms"] == 800
        assert p["slides"][0]["zoom"] is True and p["slides"][1]["zoom"] is False
        assert p["slides"][0]["zoom_hint"] is True and p["slides"][1]["zoom_hint"] is False
        body["name"] = "TEST_pl2"; body["length_mode"] = "audio"
        u = s.put(f"{API}/admin/playlists/{p['id']}", json=body).json()
        assert u["name"] == "TEST_pl2"
        got = [x for x in s.get(f"{API}/admin/playlists").json() if x["id"] == p["id"]][0]
        assert got["name"] == "TEST_pl2" and got["length_mode"] == "audio"

    def test_validation(self, s):
        assert s.post(f"{API}/admin/playlists", json={"name": ""}).status_code == 422
        assert s.post(f"{API}/admin/playlists", json={"name": "x", "slides": [{"media_id": "a", "duration": 0.1}]}).status_code == 422
        assert s.put(f"{API}/admin/playlists/nope", json={"name": "x"}).status_code == 404

    def test_video_playlist(self, s, created):
        r = s.post(f"{API}/admin/playlists", json={"name": "TEST_vid", "kind": "video"})
        assert r.status_code == 400
        r = s.post(f"{API}/admin/playlists", json={"name": "TEST_pl3", "slides": [{"media_id": created["media"][0], "duration": 1}]})
        assert r.status_code == 200
        created["playlists"].append(r.json()["id"])


# --- rfid & playback ---
class TestRfidPlayback:
    def test_device_token(self):
        assert requests.post(f"{API}/rfid/scan", json={"uid": "A1B2C3D4"}).status_code == 403
        assert requests.post(f"{API}/rfid/scan", json={"uid": "A1B2C3D4"}, headers={"X-Device-Token": "bad"}).status_code == 403
        assert requests.post(f"{API}/rfid/heartbeat", headers={"X-Device-Token": DEVICE_TOKEN}).status_code == 200

    def test_scan_flow(self, s, created):
        pa, pb = created["playlists"][0], created["playlists"][1]
        H = {"X-Device-Token": DEVICE_TOKEN}
        for uid, pid in (("DE57AA01", pa), ("DE57AA02", pb)):
            assert s.post(f"{API}/admin/tags", json={"uid": uid.lower(), "name": f"TEST_{uid}", "playlist_id": pid}).status_code == 200
            created["tags"].append(uid)
        s.post(f"{API}/admin/stop")
        r = requests.post(f"{API}/rfid/scan", json={"uid": "DE57AA01"}, headers=H).json()
        assert r["action"] == "started"
        st = requests.get(f"{API}/player/state").json()
        assert st["status"] == "playing" and st["playlist"]["id"] == pa and st["playlist"]["audio_url"]
        assert len(st["playlist"]["slides"]) == 2 and st["playlist"]["slides"][0]["url"]
        assert requests.post(f"{API}/rfid/scan", json={"uid": "de57aa01"}, headers=H).json()["action"] == "ignored"
        status = s.get(f"{API}/admin/status").json()
        assert status["tag_name"] == "TEST_DE57AA01" and status["playlist_name"] == "TEST_pl2" and status["rfid_online"] is True
        r2 = requests.post(f"{API}/rfid/scan", json={"uid": "DE57AA02"}, headers=H).json()
        assert r2["action"] == "started"
        st = requests.get(f"{API}/player/state").json()
        assert st["playlist"]["id"] == pb
        # stale session ended ignored
        requests.post(f"{API}/player/ended", json={"session": st["session"] - 1})
        assert requests.get(f"{API}/player/state").json()["status"] == "playing"
        requests.post(f"{API}/player/ended", json={"session": st["session"]})
        assert requests.get(f"{API}/player/state").json()["status"] == "idle"
        r3 = requests.post(f"{API}/rfid/scan", json={"uid": "DE57AA02"}, headers=H).json()
        assert r3["action"] == "started"
        assert requests.post(f"{API}/rfid/scan", json={"uid": "FFFF0000"}, headers=H).json()["action"] == "unknown"
        assert requests.post(f"{API}/rfid/scan", json={"uid": "zz!"}, headers=H).status_code == 400
        assert s.post(f"{API}/admin/stop").json()["status"] == "idle"

    def test_quick_play(self, s, created):
        r = s.post(f"{API}/admin/playlists/{created['playlists'][0]}/play").json()
        assert r["status"] == "playing" and r["tag_uid"] is None
        assert s.post(f"{API}/admin/playlists/nope/play").status_code == 404
        s.post(f"{API}/admin/stop")

    def test_no_playlist_tag(self, s, created):
        s.post(f"{API}/admin/tags", json={"uid": "DE57AA03", "name": "TEST_np"})
        created["tags"].append("DE57AA03")
        assert s.post(f"{API}/admin/rfid/simulate", json={"uid": "DE57AA03"}).json()["action"] == "no_playlist"

    def test_learn(self, s):
        assert s.post(f"{API}/admin/tags/learn").json()["active"] is True
        assert s.post(f"{API}/admin/rfid/simulate", json={"uid": "A1B2C3D4"}).json()["action"] == "learned"
        st = s.get(f"{API}/admin/tags/learn").json()
        assert st["captured_uid"] == "A1B2C3D4" and st["existing"]["name"]
        s.delete(f"{API}/admin/tags/learn")
        assert s.get(f"{API}/admin/tags/learn").json()["captured_uid"] is None

    def test_tag_update_delete(self, s, created):
        u = s.put(f"{API}/admin/tags/de57aa03", json={"name": "TEST_np2", "playlist_id": created["playlists"][0]})
        assert u.status_code == 200 and u.json()["name"] == "TEST_np2"
        assert [t for t in s.get(f"{API}/admin/tags").json() if t["uid"] == "DE57AA03"][0]["playlist_id"] == created["playlists"][0]
        assert s.delete(f"{API}/admin/tags/DE57AA03").status_code == 200
        assert s.delete(f"{API}/admin/tags/DE57AA03").status_code == 404
        created["tags"].remove("DE57AA03")

    def test_delete_playlist_unlinks_and_stops(self, s, created):
        pid = created["playlists"][1]
        s.post(f"{API}/admin/playlists/{pid}/play")
        assert s.delete(f"{API}/admin/playlists/{pid}").status_code == 200
        created["playlists"].remove(pid)
        assert requests.get(f"{API}/player/state").json()["status"] == "idle"
        t = [t for t in s.get(f"{API}/admin/tags").json() if t["uid"] == "DE57AA02"][0]
        assert t["playlist_id"] is None


# --- idle & settings ---
class TestIdleSettings:
    def test_idle(self, s, created):
        orig = s.get(f"{API}/admin/settings").json()["idle_media_id"]
        r = s.put(f"{API}/admin/idle", json={"media_id": created["media"][0]})
        assert r.status_code == 200 and r.json()["idle"]["kind"] == "image"
        assert requests.get(f"{API}/player/state").json()["idle"]["url"] == r.json()["idle"]["url"]
        assert s.put(f"{API}/admin/idle", json={"media_id": created["media"][1]}).status_code == 400
        s.put(f"{API}/admin/idle", json={"media_id": orig})

    def test_wifi(self, s):
        orig = s.get(f"{API}/admin/settings").json()
        r = s.put(f"{API}/admin/wifi", json={"ssid": "TEST_ssid", "password": "12345678"})
        assert r.json() == {"ok": True, "applied": False}
        assert s.get(f"{API}/admin/settings").json()["wifi_ssid"] == "TEST_ssid"
        assert s.put(f"{API}/admin/wifi", json={"ssid": "x", "password": "short"}).status_code == 422
        s.put(f"{API}/admin/wifi", json={"ssid": orig["wifi_ssid"], "password": orig["wifi_password"]})

    def test_system_not_on_pi(self, s):
        assert s.post(f"{API}/admin/system/reboot").status_code == 400
        assert s.post(f"{API}/admin/system/bogus").status_code == 422

    def test_password_change_and_restore(self, s):
        assert s.put(f"{API}/admin/password", json={"current_password": "wrong", "new_password": "TEST_newpw"}).status_code == 400
        assert s.put(f"{API}/admin/password", json={"current_password": PW, "new_password": "TEST_newpw"}).status_code == 200
        try:
            assert requests.post(f"{API}/auth/login", json={"password": "TEST_newpw"}).status_code == 200
        finally:
            assert s.put(f"{API}/admin/password", json={"current_password": "TEST_newpw", "new_password": PW}).status_code == 200
        assert requests.post(f"{API}/auth/login", json={"password": PW}).status_code == 200
