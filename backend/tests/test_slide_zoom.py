"""Backend tests for new per-slide `zoom` boolean + backup/restore preservation."""
import io
import os
import time
import zipfile
import json
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://127.0.0.1:8001").rstrip("/")
ADMIN_PW = "mediaspelare"


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"password": ADMIN_PW}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def image_ids(auth):
    r = requests.get(f"{BASE_URL}/api/admin/media", headers=auth, timeout=15)
    assert r.status_code == 200
    imgs = [m["id"] for m in r.json() if m["kind"] == "image"]
    assert len(imgs) >= 2, "Need at least 2 images"
    return imgs


created_pids = []


@pytest.fixture(scope="module", autouse=True)
def cleanup(auth):
    yield
    for pid in created_pids:
        try:
            requests.delete(f"{BASE_URL}/api/admin/playlists/{pid}", headers=auth, timeout=10)
        except Exception:
            pass


def _mk_slides(ids, zooms):
    return [{"media_id": mid, "duration": 6, "effect": "none", "caption": "", "zoom": z}
            for mid, z in zip(ids, zooms)]


class TestZoomPersistence:
    def test_create_with_zoom_true_and_false(self, auth, image_ids):
        slides = _mk_slides(image_ids[:3] if len(image_ids) >= 3 else image_ids[:2] * 2,
                            [True, False, True][:min(3, len(image_ids))])
        body = {"name": "TEST_zoom_create", "kind": "slideshow", "length_mode": "images", "slides": slides}
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth, json=body, timeout=10)
        assert r.status_code in (200, 201), r.text
        p = r.json()
        created_pids.append(p["id"])
        assert [s["zoom"] for s in p["slides"]] == [s["zoom"] for s in slides]
        # GET back to verify persistence
        r2 = requests.get(f"{BASE_URL}/api/admin/playlists", headers=auth, timeout=10)
        got = next(x for x in r2.json() if x["id"] == p["id"])
        assert [s["zoom"] for s in got["slides"]] == [s["zoom"] for s in slides]

    def test_zoom_defaults_false_when_missing(self, auth, image_ids):
        # zoom field omitted
        body = {"name": "TEST_zoom_missing", "kind": "slideshow", "length_mode": "images",
                "slides": [{"media_id": image_ids[0], "duration": 5, "effect": "none", "caption": ""}]}
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth, json=body, timeout=10)
        assert r.status_code in (200, 201), r.text
        p = r.json()
        created_pids.append(p["id"])
        assert p["slides"][0]["zoom"] is False

    def test_invalid_zoom_returns_422(self, auth, image_ids):
        body = {"name": "TEST_zoom_bad", "kind": "slideshow", "length_mode": "images",
                "slides": [{"media_id": image_ids[0], "duration": 5, "effect": "none",
                            "caption": "", "zoom": "abc"}]}
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth, json=body, timeout=10)
        assert r.status_code == 422, f"expected 422, got {r.status_code}: {r.text}"

    def test_update_preserves_and_toggles_zoom(self, auth, image_ids):
        slides = _mk_slides(image_ids[:2], [True, False])
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth,
                          json={"name": "TEST_zoom_update", "kind": "slideshow",
                                "length_mode": "images", "slides": slides}, timeout=10)
        pid = r.json()["id"]
        created_pids.append(pid)
        # Toggle
        slides2 = _mk_slides(image_ids[:2], [False, True])
        r = requests.put(f"{BASE_URL}/api/admin/playlists/{pid}", headers=auth,
                         json={"name": "TEST_zoom_update", "kind": "slideshow",
                               "length_mode": "images", "slides": slides2}, timeout=10)
        assert r.status_code == 200
        assert [s["zoom"] for s in r.json()["slides"]] == [False, True]


class TestPlayerStateReturnsZoom:
    def test_player_state_includes_zoom(self, auth, image_ids):
        slides = _mk_slides(image_ids[:2], [True, False])
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth,
                          json={"name": "TEST_zoom_play", "kind": "slideshow",
                                "length_mode": "images", "slides": slides}, timeout=10)
        pid = r.json()["id"]
        created_pids.append(pid)
        r = requests.post(f"{BASE_URL}/api/admin/playlists/{pid}/play", headers=auth, timeout=10)
        assert r.status_code in (200, 204)
        time.sleep(0.8)
        try:
            r = requests.get(f"{BASE_URL}/api/player/state", timeout=10)
            assert r.status_code == 200
            data = r.json()
            pl = data.get("playlist") or {}
            assert [s.get("zoom") for s in pl.get("slides", [])] == [True, False], data
        finally:
            requests.post(f"{BASE_URL}/api/admin/stop", headers=auth, timeout=10)


class TestBackupRestorePreservesZoom:
    def test_backup_restore_round_trip(self, auth, image_ids):
        slides = _mk_slides(image_ids[:2], [True, False])
        r = requests.post(f"{BASE_URL}/api/admin/playlists", headers=auth,
                          json={"name": "TEST_zoom_backup", "kind": "slideshow",
                                "length_mode": "images", "slides": slides}, timeout=10)
        pid = r.json()["id"]
        created_pids.append(pid)

        # get backup download token
        r = requests.post(f"{BASE_URL}/api/admin/backup/token", headers=auth, timeout=15)
        assert r.status_code == 200, r.text
        tok = r.json().get("token") or r.json().get("download_token")
        assert tok, r.text
        r = requests.get(f"{BASE_URL}/api/admin/backup", params={"t": tok}, timeout=60)
        assert r.status_code == 200
        zbytes = r.content
        # Inspect meta.json inside zip to confirm zoom in backup
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            meta_name = next((n for n in zf.namelist() if n.endswith(".json")), None)
            assert meta_name
            meta = json.loads(zf.read(meta_name).decode())
        pl = next(p for p in meta["playlists"] if p["id"] == pid)
        assert [s.get("zoom") for s in pl["slides"]] == [True, False]

        # Restore the same zip
        files = {"file": ("backup.zip", zbytes, "application/zip")}
        r = requests.post(f"{BASE_URL}/api/admin/restore", headers=auth, files=files, timeout=60)
        assert r.status_code == 200, r.text
        # Verify zoom survived restore
        r = requests.get(f"{BASE_URL}/api/admin/playlists", headers=auth, timeout=10)
        got = next(x for x in r.json() if x["id"] == pid)
        assert [s.get("zoom") for s in got["slides"]] == [True, False]
