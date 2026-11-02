# Tests for iteration 3: tag statistics, opening-hours schedule (screen off), time sync, backup of stats+schedule
import ast
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import os
import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "mediaspelare"
DEV = {"X-Device-Token": dotenv_values(Path("/app/backend/.env")).get("DEVICE_TOKEN")}
SAFETY = "/tmp/mediaspelare_safety_backup_it3.zip"
UID = "7E57AB01"
UID2 = "7E57AB02"
DEFAULT_SCH = {"enabled": False, "days": [0, 1, 2, 3, 4, 5, 6], "on": "09:00", "off": "17:00"}


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": PW})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    # safety backup to restore seed stats at the end
    t = sess.post(f"{API}/admin/backup/token").json()["token"]
    Path(SAFETY).write_bytes(requests.get(f"{API}/admin/backup", params={"t": t}).content)
    yield sess
    sess.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
    sess.post(f"{API}/admin/stop")
    for u in (UID, UID2):
        sess.delete(f"{API}/admin/tags/{u}")
    with open(SAFETY, "rb") as f:
        r = sess.post(f"{API}/admin/restore", files={"file": ("b.zip", f, "application/zip")})
    assert r.status_code == 200, r.text
    sess.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
    # the safety backup may contain TEST_ data from other (session-scoped) suites -> remove it
    for t in sess.get(f"{API}/admin/tags").json():
        if t["name"].startswith("TEST_"):
            sess.delete(f"{API}/admin/tags/{t['uid']}")
    for p in sess.get(f"{API}/admin/playlists").json():
        if p["name"].startswith("TEST_"):
            sess.delete(f"{API}/admin/playlists/{p['id']}")
    for m in sess.get(f"{API}/admin/media").json():
        if m["name"].startswith("TEST_"):
            sess.delete(f"{API}/admin/media/{m['id']}")


@pytest.fixture(scope="module")
def pid(s):
    pls = s.get(f"{API}/admin/playlists").json()
    assert pls, "seed playlist missing"
    return pls[0]["id"]


def scan(uid):
    return requests.post(f"{API}/rfid/scan", json={"uid": uid}, headers=DEV)


# --- stats ---
class TestStats:
    def test_requires_auth(self):
        assert requests.get(f"{API}/admin/stats").status_code == 401
        assert requests.delete(f"{API}/admin/stats").status_code == 401

    def test_shape(self, s):
        r = s.get(f"{API}/admin/stats")
        assert r.status_code == 200
        for uid, st in r.json().items():
            assert set(st) == {"total", "today", "days"}
            assert len(st["days"]) == 14
            assert st["days"][-1]["date"] == datetime.now().astimezone().date().isoformat()

    def test_started_increments_ignored_does_not(self, s, pid):
        s.post(f"{API}/admin/stop")
        assert s.post(f"{API}/admin/tags", json={"uid": UID, "name": "TEST_stats", "playlist_id": pid}).status_code == 200
        assert scan(UID).json()["action"] == "started"
        assert scan(UID).json()["action"] == "ignored"
        st = s.get(f"{API}/admin/stats").json()[UID]
        assert st["total"] == 1 and st["today"] == 1 and st["days"][-1]["count"] == 1
        s.post(f"{API}/admin/stop")
        r = s.post(f"{API}/admin/rfid/simulate", json={"uid": UID})
        assert r.json()["action"] == "started"
        st = s.get(f"{API}/admin/stats").json()[UID]
        assert st["total"] == 2 and st["today"] == 2
        s.post(f"{API}/admin/stop")

    def test_unknown_and_no_playlist_not_counted(self, s):
        s.post(f"{API}/admin/tags", json={"uid": UID2, "name": "TEST_nopl", "playlist_id": None})
        assert scan(UID2).json()["action"] == "no_playlist"
        assert scan("7E57FFFF").json()["action"] == "unknown"
        st = s.get(f"{API}/admin/stats").json()
        assert UID2 not in st and "7E57FFFF" not in st

    def test_delete_tag_removes_stats(self, s, pid):
        s.post(f"{API}/admin/tags", json={"uid": UID2, "name": "TEST_nopl", "playlist_id": pid})
        assert scan(UID2).json()["action"] == "started"
        s.post(f"{API}/admin/stop")
        assert UID2 in s.get(f"{API}/admin/stats").json()
        assert s.delete(f"{API}/admin/tags/{UID2}").status_code == 200
        assert UID2 not in s.get(f"{API}/admin/stats").json()

    def test_reset(self, s):
        assert s.delete(f"{API}/admin/stats").json() == {"ok": True}
        assert s.get(f"{API}/admin/stats").json() == {}


# --- schedule ---
class TestSchedule:
    def test_requires_auth(self):
        assert requests.put(f"{API}/admin/schedule", json=DEFAULT_SCH).status_code == 401

    def test_invalid_time_422(self, s):
        for bad in ("25:00", "9:00", "", "12:60", "abc"):
            assert s.put(f"{API}/admin/schedule", json={**DEFAULT_SCH, "on": bad}).status_code == 422, bad
        assert s.put(f"{API}/admin/schedule", json={**DEFAULT_SCH, "days": "x"}).status_code == 422

    def test_days_sanitized(self, s):
        r = s.put(f"{API}/admin/schedule", json={**DEFAULT_SCH, "days": [6, 1, 1, 9, -1]})
        assert r.status_code == 200
        assert r.json()["schedule"]["days"] == [1, 6]
        assert s.get(f"{API}/admin/settings").json()["schedule"]["days"] == [1, 6]

    def test_closed_flow(self, s, pid):
        s.post(f"{API}/admin/tags", json={"uid": UID, "name": "TEST_stats", "playlist_id": pid})
        assert scan(UID).json()["action"] == "started"
        assert requests.get(f"{API}/player/state").json()["status"] == "playing"
        r = s.put(f"{API}/admin/schedule", json={**DEFAULT_SCH, "enabled": True, "days": []})
        assert r.status_code == 200 and r.json()["screen_off"] is True
        ps = requests.get(f"{API}/player/state").json()
        assert ps["screen_off"] is True and ps["status"] == "idle"
        assert s.get(f"{API}/admin/status").json()["screen_off"] is True
        before = s.get(f"{API}/admin/stats").json().get(UID, {}).get("total", 0)
        assert scan(UID).json()["action"] == "closed"
        assert s.post(f"{API}/admin/rfid/simulate", json={"uid": UID}).json()["action"] == "closed"
        assert s.get(f"{API}/admin/stats").json().get(UID, {}).get("total", 0) == before
        # learning still captures while closed
        s.post(f"{API}/admin/tags/learn")
        assert scan("7E57CAFE").json()["action"] == "learned"
        assert s.get(f"{API}/admin/tags/learn").json()["captured_uid"] == "7E57CAFE"
        s.delete(f"{API}/admin/tags/learn")
        # reopen
        r = s.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
        assert r.json()["screen_off"] is False
        assert requests.get(f"{API}/player/state").json()["screen_off"] is False

    def test_open_all_day_schedule(self, s):
        r = s.put(f"{API}/admin/schedule", json={"enabled": True, "days": [0, 1, 2, 3, 4, 5, 6], "on": "00:00", "off": "23:59"})
        now = datetime.now().astimezone().strftime("%H:%M")
        assert r.json()["screen_off"] is (now >= "23:59")
        s.put(f"{API}/admin/schedule", json=DEFAULT_SCH)


# --- is_closed pure logic (extracted from server.py without importing it) ---
def _is_closed_fn(sch):
    src = Path("/app/backend/server.py").read_text()
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "is_closed")
    ns = {"settings": {"schedule": sch}, "datetime": datetime, "Optional": Optional}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "is_closed", "exec"), ns)
    return ns["is_closed"]


class TestIsClosedLogic:
    # 2026-01-05 is a Monday (weekday 0)
    def test_daytime(self):
        f = _is_closed_fn({"enabled": True, "days": [0, 1, 2, 3, 4], "on": "09:00", "off": "17:00"})
        assert f(datetime(2026, 1, 5, 10, 0)) is False
        assert f(datetime(2026, 1, 5, 8, 59)) is True
        assert f(datetime(2026, 1, 5, 17, 0)) is True
        assert f(datetime(2026, 1, 10, 10, 0)) is True  # Saturday

    def test_overnight(self):
        f = _is_closed_fn({"enabled": True, "days": [4], "on": "20:00", "off": "02:00"})  # Friday night
        assert f(datetime(2026, 1, 9, 21, 0)) is False   # Fri 21:00 open
        assert f(datetime(2026, 1, 10, 1, 0)) is False   # Sat 01:00 still open (from Fri)
        assert f(datetime(2026, 1, 10, 3, 0)) is True
        assert f(datetime(2026, 1, 10, 21, 0)) is True   # Sat evening not a day
        assert f(datetime(2026, 1, 9, 1, 0)) is True     # Fri 01:00 (Thu not a day)

    def test_disabled_and_equal(self):
        assert _is_closed_fn({"enabled": False, "days": [], "on": "09:00", "off": "17:00"})(datetime(2026, 1, 5, 3, 0)) is False
        assert _is_closed_fn({"enabled": True, "days": [], "on": "09:00", "off": "09:00"})(datetime(2026, 1, 5, 3, 0)) is False


# --- time sync ---
class TestTime:
    def test_time_sync_off_pi(self, s):
        import time
        r = s.post(f"{API}/admin/time", json={"epoch_ms": int(time.time() * 1000) + 3600_000})
        assert r.status_code == 200
        d = r.json()
        assert d["synced"] is False and abs(d["diff_seconds"] - 3600) < 30 and "pi_time" in d

    def test_time_validation(self, s):
        assert requests.post(f"{API}/admin/time", json={"epoch_ms": 1}).status_code == 401
        assert s.post(f"{API}/admin/time", json={"epoch_ms": "x"}).status_code == 422


# --- backup includes stats + schedule ---
class TestBackupStatsSchedule:
    def test_roundtrip(self, s, pid):
        s.post(f"{API}/admin/tags", json={"uid": UID, "name": "TEST_stats", "playlist_id": pid})
        s.post(f"{API}/admin/stop")
        scan(UID)
        s.post(f"{API}/admin/stop")
        custom = {"enabled": False, "days": [0, 2], "on": "08:30", "off": "18:15"}
        s.put(f"{API}/admin/schedule", json=custom)
        stats_before = s.get(f"{API}/admin/stats").json()
        t = s.post(f"{API}/admin/backup/token").json()["token"]
        blob = requests.get(f"{API}/admin/backup", params={"t": t}).content
        meta = json.loads(zipfile.ZipFile(io.BytesIO(blob)).read("backup.json"))
        assert {k: v for k, v in meta["settings"]["schedule"].items() if k != "exceptions"} == custom
        assert meta["stats"][UID]["total"] == stats_before[UID]["total"]
        # mutate
        s.delete(f"{API}/admin/stats")
        s.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
        r = s.post(f"{API}/admin/restore", files={"file": ("b.zip", blob, "application/zip")})
        assert r.status_code == 200, r.text
        assert {k: v for k, v in s.get(f"{API}/admin/settings").json()["schedule"].items() if k != "exceptions"} == custom
        assert s.get(f"{API}/admin/stats").json()[UID]["total"] == stats_before[UID]["total"]

    def test_bad_schedule_in_backup_falls_back(self, s):
        t = s.post(f"{API}/admin/backup/token").json()["token"]
        blob = requests.get(f"{API}/admin/backup", params={"t": t}).content
        zin = zipfile.ZipFile(io.BytesIO(blob))
        meta = json.loads(zin.read("backup.json"))
        meta["settings"]["schedule"] = {"enabled": True, "on": "99:99"}
        meta["stats"] = {UID: {"total": "x"}, "DEADBEEF": {"total": 5, "days": {}}}
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for n in zin.namelist():
                z.writestr(n, json.dumps(meta) if n == "backup.json" else zin.read(n))
        s.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
        r = s.post(f"{API}/admin/restore", files={"file": ("b.zip", out.getvalue(), "application/zip")})
        assert r.status_code == 200, r.text
        assert {k: v for k, v in s.get(f"{API}/admin/settings").json()["schedule"].items() if k != "exceptions"} == DEFAULT_SCH
        st = s.get(f"{API}/admin/stats").json()
        assert UID not in st and "DEADBEEF" not in st
