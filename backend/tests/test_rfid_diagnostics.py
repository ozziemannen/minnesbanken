# RFID reader diagnostics: heartbeat body {chip,error,reads}, admin status fields, and reader script simulation with fake hardware
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
TOKEN = dotenv_values(Path("/app/backend/.env")).get("DEVICE_TOKEN")
DEV = {"X-Device-Token": TOKEN}
UID = "A1B2C3D4"


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": "mediaspelare"})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    yield sess
    sess.post(f"{API}/admin/stop")
    requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"chip": "0x92", "error": None, "reads": 0})


# --- heartbeat endpoint ---
class TestHeartbeat:
    def test_no_token_403(self):
        assert requests.post(f"{API}/rfid/heartbeat", json={}).status_code == 403
        assert requests.post(f"{API}/rfid/heartbeat", headers={"X-Device-Token": "bad"}).status_code == 403

    def test_legacy_no_body(self, s):
        r = requests.post(f"{API}/rfid/heartbeat", headers=DEV)
        assert r.status_code == 200 and r.json() == {"ok": True}
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_service"] is True and st["rfid_online"] is True
        assert st["rfid_error"] is None and st["rfid_chip"] is None and st["rfid_reads"] == 0

    def test_body_ok(self, s):
        r = requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"chip": "0x92", "error": None, "reads": 3})
        assert r.status_code == 200
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_online"] is True and st["rfid_chip"] == "0x92" and st["rfid_reads"] == 3

    def test_body_error(self, s):
        r = requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"chip": None, "error": "RC522 svarar inte", "reads": 0})
        assert r.status_code == 200
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_service"] is True and st["rfid_online"] is False
        assert st["rfid_error"] == "RC522 svarar inte"

    def test_error_too_long_422(self):
        r = requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"error": "x" * 301})
        assert r.status_code == 422
        assert requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"error": "x" * 300}).status_code == 200

    def test_chip_too_long_and_bad_reads(self):
        assert requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"chip": "x" * 11}).status_code == 422
        assert requests.post(f"{API}/rfid/heartbeat", headers=DEV, json={"reads": "abc"}).status_code == 422


FAKE_MFRC = '''
import os, time
class MFRC522:
    PICC_REQIDL = 0x26
    PICC_REQALL = 0x52
    MI_OK = 0
    MI_ERR = 2
    def __init__(self):
        self.t0 = time.monotonic()
        self.calls = []
    def Read_MFRC522(self, addr):
        return int(os.environ.get("FAKE_VERSION", "0x92"), 16) if addr == 0x37 else 0
    def _present(self):
        e = time.monotonic() - self.t0
        return 1.0 < e < 4.0
    def MFRC522_Request(self, mode):
        # tag in IDLE mode only answers REQALL after first wake (simulate HALT state needing REQALL)
        if self._present() and (mode == self.PICC_REQALL or os.environ.get("FAKE_IDLE_OK") == "1"):
            return (0, 0)
        return (2, 0)
    def MFRC522_Anticoll(self):
        return (0, [0xA1, 0xB2, 0xC3, 0xD4, 0x00]) if self._present() else (2, [])
'''


def run_reader(env_extra, secs=8):
    d = tempfile.mkdtemp(prefix="fakehw_")
    try:
        os.makedirs(f"{d}/RPi")
        Path(f"{d}/RPi/__init__.py").write_text("")
        Path(f"{d}/RPi/GPIO.py").write_text("def setwarnings(x): pass\ndef cleanup(): pass\n")
        Path(f"{d}/mfrc522.py").write_text(FAKE_MFRC)
        env = {**os.environ, "PYTHONPATH": d, "DEVICE_TOKEN": TOKEN, "PLAYER_URL": "http://127.0.0.1:8001", **env_extra}
        p = subprocess.run(["timeout", str(secs), "python3", "/app/pi/rfid_reader.py"], env=env, capture_output=True, text=True)
        return p.stdout + p.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)
        assert not os.path.exists(d)


# --- reader script simulation ---
class TestReaderScript:
    def test_tag_scanned_once_reqall(self, s):
        s.post(f"{API}/admin/stop")
        out = run_reader({"FAKE_VERSION": "0x92"})
        print(out)
        assert out.count("Tagg: A1B2C3D4") == 1, out
        assert "'action': 'started'" in out, out
        assert "0x92" in out
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_online"] is True and st["rfid_chip"] == "0x92"
        assert st["last_scan"]["uid"] == UID
        assert st["status"] == "playing" and st["tag_uid"] == UID
        s.post(f"{API}/admin/stop")

    def test_tag_scanned_once_reqidl(self, s):
        s.post(f"{API}/admin/stop")
        out = run_reader({"FAKE_VERSION": "0x92", "FAKE_IDLE_OK": "1"})
        assert out.count("Tagg: A1B2C3D4") == 1, out
        s.post(f"{API}/admin/stop")

    def test_no_chip_reports_error(self, s):
        s.post(f"{API}/admin/stop")
        out = run_reader({"FAKE_VERSION": "0x00"}, secs=4)
        print(out)
        assert "ingen kontakt" in out
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_service"] is True and st["rfid_online"] is False
        assert st["rfid_error"] and "RC522 svarar inte" in st["rfid_error"]
        assert st["rfid_chip"] is None
        s.post(f"{API}/admin/stop")

    def test_import_failure_reports_error(self, s):
        env = {**os.environ, "PYTHONPATH": "/nonexistent", "DEVICE_TOKEN": TOKEN, "PLAYER_URL": "http://127.0.0.1:8001"}
        p = subprocess.run(["timeout", "3", "python3", "/app/pi/rfid_reader.py"], env=env, capture_output=True, text=True)
        assert "Läsaren kunde inte startas" in p.stdout
        st = s.get(f"{API}/admin/status").json()
        assert st["rfid_online"] is False and "Läsaren kunde inte startas" in st["rfid_error"]

    def test_bad_token_logs_403(self):
        d = tempfile.mkdtemp()
        env = {**os.environ, "PYTHONPATH": "/nonexistent", "DEVICE_TOKEN": "wrong", "PLAYER_URL": "http://127.0.0.1:8001"}
        p = subprocess.run(["timeout", "2", "python3", "/app/pi/rfid_reader.py"], env=env, capture_output=True, text=True)
        shutil.rmtree(d)
        assert "403" in p.stdout and "fel DEVICE_TOKEN" in p.stdout

    def test_no_token_exits(self):
        env = {k: v for k, v in os.environ.items() if k != "DEVICE_TOKEN"}
        p = subprocess.run(["timeout", "3", "python3", "/app/pi/rfid_reader.py"], env=env, capture_output=True, text=True)
        assert p.returncode == 1 and "DEVICE_TOKEN saknas" in p.stdout
