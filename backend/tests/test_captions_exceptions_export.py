# Tests for iteration 4: slide captions, schedule exception days, stats Excel export
import ast
import io
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import os
import pytest
import requests
from dotenv import dotenv_values
from openpyxl import load_workbook

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "mediaspelare"
DEFAULT_SCH = {"enabled": False, "days": [0, 1, 2, 3, 4, 5, 6], "on": "09:00", "off": "17:00", "exceptions": []}


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"password": PW})
    if r.status_code != 200:
        pytest.skip(f"login failed {r.status_code}")
    sess = requests.Session()
    sess.headers["Authorization"] = f"Bearer {r.json()['token']}"
    yield sess
    sess.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
    sess.post(f"{API}/admin/stop")
    for p in sess.get(f"{API}/admin/playlists").json():
        if p["name"].startswith("TEST_"):
            sess.delete(f"{API}/admin/playlists/{p['id']}")


@pytest.fixture(scope="module")
def today(s):
    return datetime.fromisoformat(s.get(f"{API}/admin/settings").json()["pi_time"]).date()


@pytest.fixture(scope="module")
def images(s):
    imgs = [m["id"] for m in s.get(f"{API}/admin/media").json() if m["kind"] == "image"]
    assert len(imgs) >= 2
    return imgs


# --- captions ---
class TestCaptions:
    def test_create_with_captions_and_player_state(self, s, images):
        body = {"name": "TEST_caption", "kind": "slideshow", "length_mode": "images", "transition_ms": 0,
                "slides": [{"media_id": images[0], "duration": 3, "caption": "Hej från museet"},
                           {"media_id": images[1], "duration": 3}]}
        r = s.post(f"{API}/admin/playlists", json=body)
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["slides"][0]["caption"] == "Hej från museet"
        assert p["slides"][1]["caption"] == ""
        got = next(x for x in s.get(f"{API}/admin/playlists").json() if x["id"] == p["id"])
        assert got["slides"][0]["caption"] == "Hej från museet"
        # update
        body["slides"][1]["caption"] = "Andra bilden"
        r = s.put(f"{API}/admin/playlists/{p['id']}", json=body)
        assert r.status_code == 200 and r.json()["slides"][1]["caption"] == "Andra bilden"
        # player state exposes caption
        assert s.post(f"{API}/admin/playlists/{p['id']}/play").status_code == 200
        st = requests.get(f"{API}/player/state").json()
        assert [x["caption"] for x in st["playlist"]["slides"]] == ["Hej från museet", "Andra bilden"]
        s.post(f"{API}/admin/stop")

    def test_caption_max_len(self, s, images):
        r = s.post(f"{API}/admin/playlists", json={"name": "TEST_long", "slides": [{"media_id": images[0], "caption": "x" * 141}]})
        assert r.status_code == 422
        r = s.post(f"{API}/admin/playlists", json={"name": "TEST_long140", "slides": [{"media_id": images[0], "caption": "x" * 140}]})
        assert r.status_code == 200


# --- exceptions API ---
class TestExceptions:
    def test_closed_today_overrides_open(self, s, today):
        r = s.put(f"{API}/admin/schedule", json={"enabled": True, "days": [0, 1, 2, 3, 4, 5, 6], "on": "00:00", "off": "00:00",
                                                  "exceptions": [{"date": today.isoformat(), "closed": True, "note": "TEST_helg"}]})
        assert r.status_code == 200, r.text
        assert r.json()["screen_off"] is True
        assert requests.get(f"{API}/player/state").json()["screen_off"] is True

    def test_special_hours_open(self, s, today):
        r = s.put(f"{API}/admin/schedule", json={"enabled": True, "days": [], "on": "09:00", "off": "17:00",
                                                  "exceptions": [{"date": today.isoformat(), "closed": False, "on": "00:00", "off": "23:59"}]})
        assert r.status_code == 200
        now = datetime.fromisoformat(s.get(f"{API}/admin/settings").json()["pi_time"]).strftime("%H:%M")
        assert r.json()["screen_off"] is (now >= "23:59")

    def test_prune_dedupe_sort(self, s, today):
        old = (today - timedelta(days=31)).isoformat()
        edge = (today - timedelta(days=30)).isoformat()
        fut = (today + timedelta(days=5)).isoformat()
        r = s.put(f"{API}/admin/schedule", json={"enabled": False, "exceptions": [
            {"date": fut, "note": "a"}, {"date": old}, {"date": fut, "note": "b"}, {"date": edge}]})
        assert r.status_code == 200
        exc = r.json()["schedule"]["exceptions"]
        assert [e["date"] for e in exc] == [edge, fut]
        assert exc[1]["note"] == "b"  # last duplicate wins
        saved = s.get(f"{API}/admin/settings").json()["schedule"]["exceptions"]
        assert [e["date"] for e in saved] == [edge, fut]

    @pytest.mark.parametrize("bad", [{"date": "2026/01/01"}, {"date": ""}, {"date": "2026-01-01", "closed": False, "on": "25:00"},
                                     {"date": "2026-01-01", "note": "x" * 61}])
    def test_invalid_422(self, s, bad):
        assert s.put(f"{API}/admin/schedule", json={"enabled": False, "exceptions": [bad]}).status_code == 422

    def test_impossible_date_rejected(self, s):
        # regex-valid but non-existent calendar date
        r = s.put(f"{API}/admin/schedule", json={"enabled": False, "exceptions": [{"date": "2026-13-45"}]})
        assert r.status_code == 422, f"accepted impossible date: {r.status_code} {r.text[:200]}"

    def test_reset(self, s):
        r = s.put(f"{API}/admin/schedule", json=DEFAULT_SCH)
        assert r.json()["schedule"]["exceptions"] == [] and r.json()["screen_off"] is False


def _is_closed_fn(sch):
    src = Path("/app/backend/server.py").read_text()
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "is_closed")
    ns = {"settings": {"schedule": sch}, "datetime": datetime, "Optional": Optional}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "is_closed", "exec"), ns)
    return ns["is_closed"]


class TestExceptionLogic:
    # 2026-01-05 Monday
    def test_closed_and_special(self):
        f = _is_closed_fn({"enabled": True, "days": [0, 1, 2, 3, 4], "on": "09:00", "off": "17:00", "exceptions": [
            {"date": "2026-01-06", "closed": True, "on": "09:00", "off": "17:00"},
            {"date": "2026-01-10", "closed": False, "on": "11:00", "off": "14:00"}]})
        assert f(datetime(2026, 1, 5, 10)) is False
        assert f(datetime(2026, 1, 6, 10)) is True        # holiday
        assert f(datetime(2026, 1, 10, 12)) is False      # Saturday special open
        assert f(datetime(2026, 1, 10, 15)) is True
        assert f(datetime(2026, 1, 10, 10, 59)) is True

    def test_no_exceptions_key_backcompat(self):
        f = _is_closed_fn({"enabled": True, "days": [0], "on": "09:00", "off": "17:00"})
        assert f(datetime(2026, 1, 5, 10)) is False


# --- stats export ---
class TestExport:
    def test_invalid_token(self):
        assert requests.get(f"{API}/admin/stats/export", params={"t": "bogus"}).status_code == 401
        assert requests.get(f"{API}/admin/stats/export").status_code == 422

    def test_export_xlsx(self, s):
        t = s.post(f"{API}/admin/backup/token").json()["token"]
        r = requests.get(f"{API}/admin/stats/export", params={"t": t})
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers["content-type"]
        assert ".xlsx" in r.headers.get("content-disposition", "")
        wb = load_workbook(io.BytesIO(r.content))
        assert wb.sheetnames == ["Sammanfattning", "Per dag"]
        ws = wb["Sammanfattning"]
        assert [c.value for c in ws[1]] == ["Tagg", "Tagg-ID", "Uppspelning", "Idag", "Senaste 7 dagar", "Senaste 30 dagar", "Totalt"]
        stats = s.get(f"{API}/admin/stats").json()
        rows = {row[1]: row for row in ws.iter_rows(min_row=2, values_only=True) if row[1]}
        for tag in s.get(f"{API}/admin/tags").json():
            assert tag["uid"] in rows
            if tag["uid"] in stats:
                assert rows[tag["uid"]][6] == stats[tag["uid"]]["total"]
                assert rows[tag["uid"]][3] == stats[tag["uid"]]["today"]
        assert wb["Per dag"]["A1"].value == "Datum"

    def test_backup_still_works(self, s):
        t = s.post(f"{API}/admin/backup/token").json()["token"]
        r = requests.get(f"{API}/admin/backup", params={"t": t})
        assert r.status_code == 200 and r.content[:2] == b"PK"
