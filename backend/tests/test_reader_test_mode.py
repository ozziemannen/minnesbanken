# RFID read-test mode (Läsartest): /api/admin/rfid/test start/poll/stop, scans return action 'test' without playback
import os
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
TOKEN = dotenv_values(Path("/app/backend/.env")).get("DEVICE_TOKEN")
DEV = {"X-Device-Token": TOKEN}
KNOWN = "A1B2C3D4"


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": "mediaspelare"})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    sess.post(f"{API}/admin/stop")
    yield sess
    sess.delete(f"{API}/admin/rfid/test")
    sess.post(f"{API}/admin/stop")


def status(s):
    return s.get(f"{API}/player/state").json()["status"]


class TestReadTest:
    def test_auth_required(self):
        assert requests.post(f"{API}/admin/rfid/test").status_code == 401
        assert requests.get(f"{API}/admin/rfid/test").status_code == 401
        assert requests.delete(f"{API}/admin/rfid/test").status_code == 401

    def test_start_and_poll_shape(self, s):
        r = s.post(f"{API}/admin/rfid/test")
        assert r.status_code == 200
        d = r.json()
        assert d["active"] is True and isinstance(d["seq"], int)
        assert set(d["reader"]) >= {"service", "online", "chip", "error"}
        p = s.get(f"{API}/admin/rfid/test", params={"after": d["seq"]}).json()
        assert p["active"] is True and p["events"] == [] and p["seq"] == d["seq"]

    def test_device_scan_known_no_playback(self, s):
        base = s.post(f"{API}/admin/rfid/test").json()["seq"]
        r = requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": KNOWN.lower()})
        assert r.status_code == 200 and r.json()["action"] == "test" and r.json()["uid"] == KNOWN
        assert status(s) == "idle"
        p = s.get(f"{API}/admin/rfid/test", params={"after": base}).json()
        assert len(p["events"]) == 1
        e = p["events"][0]
        assert e["seq"] == base + 1 and e["uid"] == KNOWN and e["known"] is True
        assert e["name"] and e["playlist_name"] == "Skandinavisk sommar" and e["at"]

    def test_simulate_unknown(self, s):
        base = s.post(f"{API}/admin/rfid/test").json()["seq"]
        r = s.post(f"{API}/admin/rfid/simulate", json={"uid": "DEADBEEF"})
        assert r.json()["action"] == "test"
        e = s.get(f"{API}/admin/rfid/test", params={"after": base}).json()["events"][0]
        assert e["known"] is False and e["name"] is None and e["playlist_name"] is None
        assert status(s) == "idle"

    def test_after_filter_and_max_50(self, s):
        base = s.post(f"{API}/admin/rfid/test").json()["seq"]
        for i in range(55):
            s.post(f"{API}/admin/rfid/simulate", json={"uid": f"AA{i:04X}"})
        p = s.get(f"{API}/admin/rfid/test", params={"after": 0}).json()
        assert len(p["events"]) == 50 and p["seq"] == base + 55
        assert p["events"][-1]["seq"] == base + 55 and p["events"][0]["seq"] == base + 6
        p2 = s.get(f"{API}/admin/rfid/test", params={"after": base + 53}).json()
        assert [e["seq"] for e in p2["events"]] == [base + 54, base + 55]

    def test_invalid_uid_400(self, s):
        s.post(f"{API}/admin/rfid/test")
        assert s.post(f"{API}/admin/rfid/simulate", json={"uid": "zz!!"}).status_code == 400

    def test_learn_takes_precedence(self, s):
        s.post(f"{API}/admin/rfid/test")
        lr = s.post(f"{API}/admin/tags/learn")
        assert lr.status_code == 200
        r = requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": "CAFEBABE"})
        assert r.json()["action"] == "learned"
        r2 = requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": KNOWN})
        assert r2.json()["action"] == "test"
        assert status(s) == "idle"

    def test_stop_then_playback_resumes(self, s):
        s.post(f"{API}/admin/rfid/test")
        d = s.delete(f"{API}/admin/rfid/test")
        assert d.status_code == 200 and d.json() == {"active": False}
        assert s.get(f"{API}/admin/rfid/test").json()["active"] is False
        r = requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": KNOWN})
        assert r.json()["action"] in ("started", "closed")
        if r.json()["action"] == "started":
            assert status(s) == "playing"
        s.post(f"{API}/admin/stop")

    def test_works_when_closed(self, s):
        from datetime import date
        orig = s.get(f"{API}/admin/settings").json()["schedule"]
        try:
            today = date.today().isoformat()
            r = s.put(f"{API}/admin/schedule", json={"enabled": True, "exceptions": [{"date": today, "closed": True}]})
            assert r.status_code == 200 and r.json()["screen_off"] is True
            s.post(f"{API}/admin/rfid/test")
            assert requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": KNOWN}).json()["action"] == "test"
            s.delete(f"{API}/admin/rfid/test")
            assert requests.post(f"{API}/rfid/scan", headers=DEV, json={"uid": KNOWN}).json()["action"] == "closed"
        finally:
            s.put(f"{API}/admin/schedule", json=orig)
        assert s.get(f"{API}/admin/settings").json()["schedule"]["enabled"] == orig.get("enabled", False)
