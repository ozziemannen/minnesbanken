# Tests for volume, backup download (token), restore roundtrip and validation
import io
import json
import os
import zipfile

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "mediaspelare"
SAFETY = "/tmp/mediaspelare_safety_backup.zip"


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": PW})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return sess


def download(s):
    t = s.post(f"{API}/admin/backup/token").json()["token"]
    r = requests.get(f"{API}/admin/backup", params={"t": t})
    assert r.status_code == 200, r.text
    return r


def restore(s, data, name="b.zip"):
    return s.post(f"{API}/admin/restore", files={"file": (name, data, "application/zip")})


# --- volume ---
class TestVolume:
    def test_volume_set_and_state(self, s):
        orig = requests.get(f"{API}/player/state").json()["volume"]
        try:
            r = s.put(f"{API}/admin/volume", json={"volume": 35})
            assert r.status_code == 200 and r.json() == {"volume": 35}
            assert requests.get(f"{API}/player/state").json()["volume"] == 35
            assert s.get(f"{API}/admin/status").json()["volume"] == 35
        finally:
            s.put(f"{API}/admin/volume", json={"volume": orig})

    def test_volume_validation(self, s):
        assert s.put(f"{API}/admin/volume", json={"volume": 101}).status_code == 422
        assert s.put(f"{API}/admin/volume", json={"volume": -1}).status_code == 422
        assert requests.put(f"{API}/admin/volume", json={"volume": 50}).status_code == 401


# --- backup + restore ---
class TestBackupRestore:
    def test_token_requires_auth(self):
        assert requests.post(f"{API}/admin/backup/token").status_code == 401
        assert requests.get(f"{API}/admin/backup", params={"t": "bad"}).status_code == 401
        assert requests.get(f"{API}/admin/backup").status_code == 422

    def test_admin_jwt_not_accepted_as_backup_token(self, s):
        admin_tok = s.headers["Authorization"].split()[1]
        assert requests.get(f"{API}/admin/backup", params={"t": admin_tok}).status_code == 401

    def test_download_zip(self, s):
        r = download(s)
        assert r.headers["content-type"] == "application/zip"
        assert "attachment" in r.headers.get("content-disposition", "")
        open(SAFETY, "wb").write(r.content)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        assert z.testzip() is None
        meta = json.loads(z.read("backup.json"))
        for k in ("media", "playlists", "tags", "settings"):
            assert k in meta
        names = set(z.namelist())
        for m in meta["media"]:
            assert f"media/{m['filename']}" in names
        assert any(p["name"] == "Skandinavisk sommar" for p in meta["playlists"])
        assert any(t["uid"] == "A1B2C3D4" for t in meta["tags"])

    def test_invalid_zip(self, s):
        r = restore(s, b"not a zip")
        assert r.status_code == 400 and r.json()["detail"] == "Filen är ingen giltig säkerhetskopia"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("backup.json", json.dumps({"media": []}))
        r = restore(s, buf.getvalue())
        assert r.status_code == 400
        assert requests.post(f"{API}/admin/restore", files={"file": ("b.zip", b"x")}).status_code == 401

    def test_roundtrip(self, s):
        backup = open(SAFETY, "rb").read()
        before_pl = {p["id"] for p in s.get(f"{API}/admin/playlists").json()}
        before_media = {m["id"] for m in s.get(f"{API}/admin/media").json()}
        before_tags = {t["uid"] for t in s.get(f"{API}/admin/tags").json()}
        vol = requests.get(f"{API}/player/state").json()["volume"]
        # mutate: playlist + media + volume
        from PIL import Image
        b = io.BytesIO(); Image.new("RGB", (20, 20), (1, 2, 3)).save(b, "PNG")
        med = s.post(f"{API}/admin/media", files={"file": ("TEST_rt.png", b.getvalue(), "image/png")}).json()
        pl = s.post(f"{API}/admin/playlists", json={"name": "TEST_rt", "slides": [{"media_id": med["id"], "duration": 1}]}).json()
        s.put(f"{API}/admin/volume", json={"volume": 10})
        s.post(f"{API}/admin/playlists/{pl['id']}/play")
        r = restore(s, backup)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["playlists"] == len(before_pl) and d["media"] == len(before_media) and d["tags"] == len(before_tags)
        assert {p["id"] for p in s.get(f"{API}/admin/playlists").json()} == before_pl
        assert {m["id"] for m in s.get(f"{API}/admin/media").json()} == before_media
        assert {t["uid"] for t in s.get(f"{API}/admin/tags").json()} == before_tags
        st = requests.get(f"{API}/player/state").json()
        assert st["volume"] == vol and st["status"] == "idle"
        assert requests.get(f"{BASE_URL}{med['url']}").status_code == 404  # file not in backup deleted
        for m in s.get(f"{API}/admin/media").json():
            assert requests.get(f"{BASE_URL}{m['url']}").status_code == 200

    def test_bad_volume_in_backup(self, s):
        # crafted backup with volume out of range / non-int
        backup = open(SAFETY, "rb").read()
        src = zipfile.ZipFile(io.BytesIO(backup))
        meta = json.loads(src.read("backup.json"))
        meta["settings"]["volume"] = "abc"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for n in src.namelist():
                z.writestr(n, json.dumps(meta) if n == "backup.json" else src.read(n))
        r = restore(s, out.getvalue())
        print("bad volume restore ->", r.status_code, r.text[:200])
        # always put data back
        assert restore(s, backup).status_code == 200
        assert r.status_code in (200, 400), f"server error {r.status_code}"
