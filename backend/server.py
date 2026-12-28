import asyncio
import contextlib
import io
import json
import logging
import os
import re
import shutil
import signal
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Literal, Optional

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

import heic
from localdisk import extract_media, read_backup, write_stream, zip_backup
from video import build_cmd, is_ready, memory_needed_mb, parse_probe

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = Path(os.environ["DATA_DIR"])
MEDIA_DIR = DATA_DIR / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = DATA_DIR / "data.json"
JWT_SECRET = os.environ["JWT_SECRET"]
DEVICE_TOKEN = os.environ["DEVICE_TOKEN"]
CAPTIVE_HOST = os.environ.get("CAPTIVE_HOST", "")
FRONTEND_DIR = os.environ.get("FRONTEND_DIR", "")
AP_CONNECTION = os.environ.get("AP_CONNECTION", "mediaspelare-ap")
ON_PI = shutil.which("nmcli") is not None and Path("/proc/device-tree/model").exists()

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("mediaspelare")

KIND_BY_EXT = {
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".webp": "image", ".gif": "image",
    ".mp3": "audio", ".wav": "audio", ".ogg": "audio", ".m4a": "audio", ".aac": "audio", ".flac": "audio",
    ".mp4": "video", ".webm": "video", ".mov": "video", ".m4v": "video",
}
MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".flac": "audio/flac", ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".m4v": "video/mp4",
}
EFFECTS = ["none", "zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "drift", "random"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------- JSON file store (MongoDB does not run on a Raspberry Pi 3) ----------
class Store:
    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {}
        for key in ("media", "playlists", "tags"):
            self.data.setdefault(key, [])
        self.data.setdefault("settings", {})
        self.data.setdefault("stats", {})

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1))
        os.replace(tmp, self.path)

    def find(self, coll: str, key: str, value):
        return next((d for d in self.data[coll] if d.get(key) == value), None)


store = Store(DB_FILE)
settings = store.data["settings"]
if "password_hash" not in settings:
    settings["password_hash"] = bcrypt.hashpw(os.environ["ADMIN_DEFAULT_PASSWORD"].encode(), bcrypt.gensalt()).decode()
settings.setdefault("wifi_ssid", os.environ.get("WIFI_SSID", "Mediaspelare"))
settings.setdefault("wifi_password", os.environ.get("WIFI_PASSWORD", "mediaspelare"))
settings.setdefault("idle_media_id", None)
settings.setdefault("volume", 80)
settings.setdefault("schedule", {"enabled": False, "days": [0, 1, 2, 3, 4, 5, 6], "on": "09:00", "off": "17:00"})
store.save()

# ---------- runtime state ----------
state = {"status": "idle", "playlist_id": None, "tag_uid": None, "session": 0, "started_at": None}
learn = {"active": False, "expires": 0.0, "captured_uid": None}
readtest = {"expires": 0.0, "started": 0.0, "seq": 0, "events": []}
rfid = {"last_heartbeat": 0.0, "last_scan": None, "chip": None, "error": None, "reads": 0, "antenna": None}
player = {"seen": 0.0}
convert_now = {"id": None, "pct": None, "paused": False, "proc": None, "cancelled": False}
login_fails: dict = {}

app = FastAPI()
api = APIRouter(prefix="/api")


# ---------- auth ----------
def require_admin(authorization: str = Header(default="")):
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    try:
        jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Inte inloggad")
    return True


def require_device(x_device_token: str = Header(default="")):
    if x_device_token != DEVICE_TOKEN:
        raise HTTPException(status_code=403, detail="Ogiltig enhetsnyckel")


class LoginIn(BaseModel):
    password: str


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


@api.post("/auth/login")
async def login(body: LoginIn, request: Request):
    ip = "admin"  # single admin account: lock globally so spoofed headers can't bypass it
    fails, until = login_fails.get(ip, (0, 0.0))
    if until > time.time():
        raise HTTPException(status_code=429, detail="För många försök, vänta en minut")
    if not bcrypt.checkpw(body.password.encode(), settings["password_hash"].encode()):
        fails += 1
        login_fails[ip] = (0, time.time() + 60) if fails >= 5 else (fails, 0.0)
        raise HTTPException(status_code=401, detail="Fel lösenord")
    login_fails.pop(ip, None)
    token = jwt.encode({"sub": "admin", "exp": datetime.now(timezone.utc) + timedelta(days=30)}, JWT_SECRET, algorithm="HS256")
    return {"token": token}


@api.get("/auth/me")
async def me(_=Depends(require_admin)):
    return {"ok": True}


@api.put("/admin/password")
async def change_password(body: PasswordIn, _=Depends(require_admin)):
    if not bcrypt.checkpw(body.current_password.encode(), settings["password_hash"].encode()):
        raise HTTPException(status_code=400, detail="Nuvarande lösenord stämmer inte")
    settings["password_hash"] = bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt()).decode()
    store.save()
    return {"ok": True}


# ---------- media ----------
def media_url(media_id: Optional[str]) -> Optional[str]:
    m = store.find("media", "id", media_id) if media_id else None
    return f"/api/media/{m['filename']}" if m else None


def shrink_image(path: Path) -> tuple:
    from PIL import Image, ImageOps
    with Image.open(path) as img:
        if getattr(img, "is_animated", False):
            return img.size
        fixed = ImageOps.exif_transpose(img)
        if fixed.width > 2560 or fixed.height > 1440:
            fixed.thumbnail((2560, 1440))
        if fixed is not img or fixed.size != img.size:
            if path.suffix.lower() in (".jpg", ".jpeg") and fixed.mode != "RGB":
                fixed = fixed.convert("RGB")
            fixed.save(path, quality=90, icc_profile=img.info.get("icc_profile"))
        return fixed.size


def media_out(m: dict) -> dict:
    out = {**m, "url": f"/api/media/{m['filename']}"}
    if convert_now["id"] == m["id"]:
        out["converting"] = {"pct": convert_now["pct"], "paused": convert_now["paused"]}
    return out


@api.get("/admin/media")
async def list_media(_=Depends(require_admin)):
    return [media_out(m) for m in reversed(store.data["media"])]


@api.post("/admin/media")
async def upload_media(file: UploadFile = File(...), _=Depends(require_admin)):
    ext = Path(file.filename or "").suffix.lower()
    kind = "image" if ext in heic.EXTS else KIND_BY_EXT.get(ext)
    if not kind:
        raise HTTPException(status_code=400, detail=f"Filtypen {ext or '?'} stöds inte")
    mid = uuid.uuid4().hex
    dest = MEDIA_DIR / f"{mid}{ext}"
    await run_in_threadpool(write_stream, file.file, dest)
    width = height = None
    if ext in heic.EXTS:
        source, dest = dest, dest.with_suffix(".jpg")
        try:
            width, height = await run_in_threadpool(heic.to_jpeg, source, dest, DATA_DIR, mem_available_mb)
        except Exception as e:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(e) if isinstance(e, heic.HeicError) else "Bilden kunde inte läsas")
        finally:
            source.unlink(missing_ok=True)
    elif kind == "image":
        try:
            width, height = await run_in_threadpool(shrink_image, dest)
        except Exception:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Bilden kunde inte läsas")
    doc = {"id": mid, "filename": dest.name, "name": file.filename, "kind": kind, "size": dest.stat().st_size,
           "width": width, "height": height, "created_at": now_iso()}
    if kind in ("audio", "video"):
        doc["loudness_status"] = "pending"
    if kind == "video":
        doc["convert_status"] = "pending"
    store.data["media"].append(doc)
    store.save()
    if kind in ("audio", "video"):
        enqueue_measure(mid)
    if kind == "video":
        convert_queue.put_nowait(mid)
    return media_out(doc)


# ---------- loudness measurement (EBU R128) ----------
TARGET_LUFS = -16.0
loudness_queue: asyncio.Queue = asyncio.Queue()


def ffmpeg_bin() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def suggested_level(lufs: float) -> int:
    level = 100 * 10 ** ((TARGET_LUFS - lufs) / 20)
    return int(max(10, min(200, round(level / 5) * 5)))


async def measure(path: Path) -> tuple:
    exe = ffmpeg_bin()
    if not exe:
        return "unavailable", None
    # framelog=verbose: understood by ffmpeg 5 (Bookworm) and 7 (Trixie); "quiet" breaks the filter on ffmpeg 5
    proc = await asyncio.create_subprocess_exec(
        exe, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=framelog=verbose", "-f", "null", "-",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=600)
    except asyncio.TimeoutError:
        proc.kill()
        return "failed", None
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", err.decode(errors="ignore"))
    if proc.returncode != 0 or not found:
        return ("none" if b"does not contain any stream" in err or b"matches no streams" in err else "failed"), None
    lufs = float(found[-1])
    return ("none", None) if lufs <= -69 else ("done", lufs)


async def loudness_worker():
    while True:
        mid = await loudness_queue.get()
        queued.discard(mid)
        try:
            m = store.find("media", "id", mid)
            if not m:
                continue
            try:
                status, lufs = await measure(MEDIA_DIR / m["filename"])
            except Exception as e:
                logger.warning("Ljudmätning misslyckades för %s: %s", m["name"], e)
                status, lufs = "failed", None
            m = store.find("media", "id", mid)
            if not m:
                continue
            m["loudness_status"] = status
            m["loudness"] = round(lufs, 1) if lufs is not None else None
            m["suggested_level"] = suggested_level(lufs) if lufs is not None else None
            store.save()
        except Exception as e:
            logger.error("Fel i ljudmätningen: %s", e)


queued: set = set()


def enqueue_measure(mid: str):
    if mid not in queued:
        queued.add(mid)
        loudness_queue.put_nowait(mid)


@api.post("/admin/media/{media_id}/measure")
async def remeasure(media_id: str, _=Depends(require_admin)):
    m = store.find("media", "id", media_id)
    if not m or m["kind"] not in ("audio", "video"):
        raise HTTPException(status_code=404, detail="Hittades inte")
    m["loudness_status"] = "pending"
    store.save()
    enqueue_measure(media_id)
    return {"ok": True}


@api.post("/admin/playlists/auto-level")
async def auto_level(_=Depends(require_admin)):
    changed = 0
    for p in store.data["playlists"]:
        src = store.find("media", "id", p.get("video_id") if p["kind"] == "video" else p.get("audio_id"))
        if src and src.get("suggested_level") and p.get("volume", 100) != src["suggested_level"]:
            p["volume"] = src["suggested_level"]
            changed += 1
    store.save()
    return {"changed": changed}


# ---------- video conversion (uploads are adapted to the screen; the original file is kept) ----------
convert_queue: asyncio.Queue = asyncio.Queue()
tonemap_ok: dict = {}


async def ffmpeg_text(*args: str, timeout: float = 120) -> str:
    proc = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.DEVNULL,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return ""
    return out.decode(errors="ignore")


async def can_tonemap(exe: str) -> bool:
    if exe not in tonemap_ok:
        filters = await ffmpeg_text(exe, "-hide_banner", "-filters")
        tonemap_ok[exe] = " zscale " in filters and " tonemap " in filters
    return tonemap_ok[exe]


def mem_available_mb() -> Optional[int]:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return None


def convert_result(mid: str, status: str, error: Optional[str] = None, **fields):
    m = store.find("media", "id", mid)
    if m:
        m.update(convert_status=status, convert_error=error, **fields)
        store.save()


async def tail(stream, keep: int = 2000) -> bytes:
    buf = b""
    while chunk := await stream.read(65536):
        buf = (buf + chunk)[-keep:]
    return buf


async def pause_while_playing(proc):
    """The conversion must never make a visitor's playback stutter: it sleeps while the screen plays."""
    paused = False
    with contextlib.suppress(ProcessLookupError):
        while True:
            busy = state["status"] == "playing" and time.time() - player["seen"] < 10
            if busy != paused:
                proc.send_signal(signal.SIGSTOP if busy else signal.SIGCONT)
                paused = convert_now["paused"] = busy
            await asyncio.sleep(1)


async def run_ffmpeg(cmd: list, duration: Optional[float]) -> tuple:
    proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    convert_now["proc"] = proc
    with contextlib.suppress(OSError):
        os.setpriority(os.PRIO_PROCESS, proc.pid, 19)
        Path(f"/proc/{proc.pid}/oom_score_adj").write_text("1000")  # if memory runs out, this is what gets stopped
    errors = asyncio.create_task(tail(proc.stderr))
    pauser = asyncio.create_task(pause_while_playing(proc))
    try:
        async for raw in proc.stdout:
            line = raw.decode(errors="ignore").strip()
            if duration and line.startswith("out_time_us=") and line[12:].isdigit():
                convert_now["pct"] = min(99, int(int(line[12:]) / 1e4 / duration))
        return await proc.wait(), (await errors).decode(errors="ignore")
    finally:
        pauser.cancel()
        convert_now["proc"] = None


async def convert_one(mid: str):
    m = store.find("media", "id", mid)
    if not m or m["kind"] != "video" or m.get("convert_status") != "pending":
        return
    convert_now.update(id=mid, pct=None, paused=False, cancelled=False)
    exe = ffmpeg_bin()
    if not exe:
        return convert_result(mid, "unavailable")
    src = MEDIA_DIR / (m.get("original") or m["filename"])
    info = parse_probe(await ffmpeg_text(exe, "-hide_banner", "-i", str(src)))
    if convert_now["cancelled"]:
        return
    if not info:
        return convert_result(mid, "failed", "Filen kunde inte läsas som video")
    if is_ready(info, src.suffix.lower()):
        return convert_result(mid, "ok", width=info["width"], height=info["height"])
    free = shutil.disk_usage(DATA_DIR).free
    if free < (info["duration"] or 60) * 0.8e6 + 300e6:
        return convert_result(mid, "failed", f"Ont om lagringsutrymme ({free / 1e9:.1f} GB ledigt)")
    avail = mem_available_mb()
    if avail is not None and avail < memory_needed_mb(info):
        return convert_result(mid, "failed", f"För lite ledigt minne för en film i {info['width']}×{info['height']}. "
                                             "Spela in i lägre upplösning eller konvertera filmen på en dator först.")
    tmp = DATA_DIR / f"convert-{uuid.uuid4().hex}.tmp.mp4"
    try:
        code, errors = await run_ffmpeg(build_cmd(exe, str(src), str(tmp), info, await can_tonemap(exe)), info["duration"])
        out = parse_probe(await ffmpeg_text(exe, "-hide_banner", "-i", str(tmp))) if code == 0 else None
        m = store.find("media", "id", mid)
        if convert_now["cancelled"] or not m:
            return
        if not out:
            logger.warning("Konvertering misslyckades för %s (kod %s): %s", m["name"], code, errors[-500:])
            reason = "Minnet tog slut under konverteringen" if code == -signal.SIGKILL else "Filen kunde inte konverteras"
            return convert_result(mid, "failed", reason)
        final = MEDIA_DIR / f"{uuid.uuid4().hex}.mp4"
        os.replace(tmp, final)
        previous = m["filename"] if m.get("original") else None
        if not previous:
            m.update(original=m["filename"], original_size=m["size"])
        m.update(filename=final.name, size=final.stat().st_size, width=out["width"], height=out["height"],
                 original_width=info["width"], original_height=info["height"], convert_status="done", convert_error=None)
        store.save()
        if previous:
            (MEDIA_DIR / previous).unlink(missing_ok=True)
    finally:
        tmp.unlink(missing_ok=True)


async def convert_worker():
    while True:
        mid = await convert_queue.get()
        try:
            await convert_one(mid)
        except Exception as e:
            logger.error("Fel i videokonverteringen: %s", e)
            convert_result(mid, "failed", "Filen kunde inte konverteras")
        finally:
            convert_now.update(id=None, pct=None, paused=False, proc=None, cancelled=False)


def cancel_convert(mid: Optional[str] = None):
    if convert_now["id"] and mid in (None, convert_now["id"]):
        convert_now["cancelled"] = True
        if convert_now["proc"]:
            with contextlib.suppress(ProcessLookupError):
                convert_now["proc"].kill()


@api.post("/admin/media/{media_id}/convert")
async def reconvert(media_id: str, _=Depends(require_admin)):
    m = store.find("media", "id", media_id)
    if not m or m["kind"] != "video":
        raise HTTPException(status_code=404, detail="Hittades inte")
    if m.get("convert_status") != "pending":
        m.update(convert_status="pending", convert_error=None)
        store.save()
        convert_queue.put_nowait(media_id)
    return {"ok": True}


@api.delete("/admin/media/{media_id}")
async def delete_media(media_id: str, _=Depends(require_admin)):
    m = store.find("media", "id", media_id)
    if not m:
        raise HTTPException(status_code=404, detail="Hittades inte")
    cancel_convert(media_id)
    store.data["media"].remove(m)
    for name in filter(None, (m["filename"], m.get("original"))):
        (MEDIA_DIR / name).unlink(missing_ok=True)
    for p in store.data["playlists"]:
        p["slides"] = [s for s in p["slides"] if s["media_id"] != media_id]
        if p.get("audio_id") == media_id:
            p["audio_id"] = None
        if p.get("video_id") == media_id:
            p["video_id"] = None
    if settings.get("idle_media_id") == media_id:
        settings["idle_media_id"] = None
    store.save()
    return {"ok": True}


@api.get("/media/{filename}")
async def serve_media(filename: str, request: Request):
    if "/" in filename or ".." in filename:
        raise HTTPException(status_code=404)
    path = MEDIA_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404)
    media_type = MIME.get(path.suffix.lower(), "application/octet-stream")
    size = path.stat().st_size
    m = re.match(r"bytes=(\d*)-(\d*)", request.headers.get("range", ""))
    if not m or (not m.group(1) and not m.group(2)):
        return FileResponse(path, media_type=media_type, headers={"Accept-Ranges": "bytes"})
    if m.group(1):
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    else:
        start, end = max(size - int(m.group(2)), 0), size - 1
    if start >= size or start > end:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    def chunks():
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                data = f.read(min(256 * 1024, left))
                if not data:
                    break
                left -= len(data)
                yield data

    headers = {"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes", "Content-Length": str(end - start + 1)}
    return StreamingResponse(chunks(), status_code=206, media_type=media_type, headers=headers)


# ---------- playlists ----------
class Slide(BaseModel):
    media_id: str
    duration: float = Field(default=6, ge=0.5, le=600)
    effect: str = "random"
    caption: str = Field(default="", max_length=140)
    zoom: bool = False
    zoom_hint: bool = False


class PlaylistIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["slideshow", "video"] = "slideshow"
    audio_id: Optional[str] = None
    video_id: Optional[str] = None
    length_mode: Literal["audio", "images"] = "audio"
    transition_ms: int = Field(default=1200, ge=0, le=5000)
    volume: int = Field(default=100, ge=10, le=200)
    slides: List[Slide] = []


def validate_playlist(body: PlaylistIn) -> dict:
    doc = body.model_dump()
    kinds = {m["id"]: m["kind"] for m in store.data["media"]}
    if doc["kind"] == "video" and kinds.get(doc["video_id"]) != "video":
        raise HTTPException(status_code=400, detail="Välj en videofil")
    if doc["audio_id"] and kinds.get(doc["audio_id"]) != "audio":
        doc["audio_id"] = None
    doc["slides"] = [s for s in doc["slides"] if kinds.get(s["media_id"]) == "image"]
    for s in doc["slides"]:
        if s["effect"] not in EFFECTS:
            s["effect"] = "random"
        s["zoom_hint"] = s["zoom"] and s["zoom_hint"]
    return doc


@api.get("/admin/playlists")
async def list_playlists(_=Depends(require_admin)):
    return store.data["playlists"]


@api.post("/admin/playlists")
async def create_playlist(body: PlaylistIn, _=Depends(require_admin)):
    doc = {"id": uuid.uuid4().hex, **validate_playlist(body), "created_at": now_iso()}
    store.data["playlists"].append(doc)
    store.save()
    return doc


@api.put("/admin/playlists/{pid}")
async def update_playlist(pid: str, body: PlaylistIn, _=Depends(require_admin)):
    p = store.find("playlists", "id", pid)
    if not p:
        raise HTTPException(status_code=404, detail="Hittades inte")
    p.update(validate_playlist(body))
    store.save()
    return p


@api.delete("/admin/playlists/{pid}")
async def delete_playlist(pid: str, _=Depends(require_admin)):
    p = store.find("playlists", "id", pid)
    if not p:
        raise HTTPException(status_code=404, detail="Hittades inte")
    store.data["playlists"].remove(p)
    for t in store.data["tags"]:
        if t.get("playlist_id") == pid:
            t["playlist_id"] = None
    if state["playlist_id"] == pid:
        stop_playback()
    store.save()
    return {"ok": True}


# ---------- playback ----------
def start_playback(pid: str, uid: Optional[str]):
    state.update(status="playing", playlist_id=pid, tag_uid=uid, session=state["session"] + 1, started_at=now_iso())


def stop_playback():
    state.update(status="idle", playlist_id=None, tag_uid=None, session=state["session"] + 1, started_at=None)


def handle_scan(uid: str) -> dict:
    uid = uid.strip().upper()
    if not re.fullmatch(r"[0-9A-F:]{2,40}", uid):
        raise HTTPException(status_code=400, detail="Ogiltigt tagg-ID")
    tag = store.find("tags", "uid", uid)
    rfid["last_scan"] = {"uid": uid, "at": now_iso(), "known": bool(tag)}
    if learn["active"] and learn["expires"] > time.time():
        learn.update(active=False, captured_uid=uid)
        return {"action": "learned", "uid": uid}
    if readtest["expires"] > time.time():
        readtest["seq"] += 1
        p = store.find("playlists", "id", tag.get("playlist_id")) if tag else None
        readtest["events"].append({"seq": readtest["seq"], "uid": uid, "at": now_iso(), "known": bool(tag),
                                   "name": tag["name"] if tag else None, "playlist_name": p["name"] if p else None})
        del readtest["events"][:-50]
        return {"action": "test", "uid": uid}
    if is_closed():
        return {"action": "closed", "uid": uid}
    if not tag:
        return {"action": "unknown", "uid": uid}
    tag["last_seen"] = now_iso()
    store.save()
    if not tag.get("playlist_id") or not store.find("playlists", "id", tag["playlist_id"]):
        return {"action": "no_playlist", "uid": uid}
    if state["status"] == "playing" and state["tag_uid"] == uid:
        return {"action": "ignored", "uid": uid}
    start_playback(tag["playlist_id"], uid)
    record_start(uid)
    return {"action": "started", "uid": uid, "session": state["session"]}


def record_start(uid: str):
    st = store.data["stats"].setdefault(uid, {"total": 0, "days": {}})
    day = datetime.now().astimezone().date().isoformat()
    st["total"] += 1
    st["days"][day] = st["days"].get(day, 0) + 1
    for old in sorted(st["days"])[:-120]:
        del st["days"][old]
    store.save()


class ScanIn(BaseModel):
    uid: str


@api.post("/rfid/scan")
async def rfid_scan(body: ScanIn, _=Depends(require_device)):
    rfid["last_heartbeat"] = time.time()
    return handle_scan(body.uid)


class HeartbeatIn(BaseModel):
    chip: Optional[str] = Field(default=None, max_length=10)
    error: Optional[str] = Field(default=None, max_length=300)
    reads: int = Field(default=0, ge=0)
    antenna: Optional[bool] = None


@api.post("/rfid/heartbeat")
async def rfid_heartbeat(body: Optional[HeartbeatIn] = None, _=Depends(require_device)):
    rfid["last_heartbeat"] = time.time()
    hb = body or HeartbeatIn()
    rfid.update(chip=hb.chip, error=hb.error, reads=hb.reads, antenna=hb.antenna)
    return {"ok": True}


@api.post("/admin/rfid/simulate")
async def rfid_simulate(body: ScanIn, _=Depends(require_admin)):
    return handle_scan(body.uid)


def reader_info() -> dict:
    alive = time.time() - rfid["last_heartbeat"] < 15
    return {"service": alive, "online": alive and not rfid["error"], "chip": rfid["chip"], "error": rfid["error"]}


@api.post("/admin/rfid/test")
async def readtest_start(_=Depends(require_admin)):
    readtest.update(expires=time.time() + 30, started=time.time(), events=[])
    return {"active": True, "seq": readtest["seq"], "reader": reader_info()}


@api.get("/admin/rfid/test")
async def readtest_poll(after: int = 0, _=Depends(require_admin)):
    active = readtest["expires"] > time.time()
    if active:
        readtest["expires"] = min(time.time() + 30, readtest["started"] + 600)  # kept alive while polling, max 10 min
    return {"active": active, "seq": readtest["seq"], "events": [e for e in readtest["events"] if e["seq"] > after],
            "reader": reader_info()}


@api.delete("/admin/rfid/test")
async def readtest_stop(_=Depends(require_admin)):
    readtest["expires"] = 0.0
    return {"active": False}


@api.post("/admin/playlists/{pid}/play")
async def play_now(pid: str, _=Depends(require_admin)):
    if not store.find("playlists", "id", pid):
        raise HTTPException(status_code=404, detail="Hittades inte")
    if is_closed():
        raise HTTPException(status_code=409, detail="Skärmen är släckt – utanför öppettiderna")
    start_playback(pid, None)
    return state


@api.post("/admin/stop")
async def stop_now(_=Depends(require_admin)):
    stop_playback()
    return state


def resolved_playlist(pid: Optional[str]) -> Optional[dict]:
    p = store.find("playlists", "id", pid) if pid else None
    if not p:
        return None
    slides = [{**s, "url": media_url(s["media_id"])} for s in p["slides"]]
    return {**p, "slides": [s for s in slides if s["url"]], "audio_url": media_url(p.get("audio_id")),
            "video_url": media_url(p.get("video_id"))}


def idle_info() -> Optional[dict]:
    m = store.find("media", "id", settings.get("idle_media_id")) if settings.get("idle_media_id") else None
    return {"kind": m["kind"], "url": f"/api/media/{m['filename']}"} if m else None


@api.get("/player/state")
async def player_state():
    player["seen"] = time.time()
    return {"status": state["status"], "session": state["session"], "playlist": resolved_playlist(state["playlist_id"]),
            "idle": idle_info(), "volume": settings["volume"], "screen_off": is_closed()}


class EndedIn(BaseModel):
    session: int


@api.post("/player/ended")
async def player_ended(body: EndedIn):
    if body.session == state["session"] and state["status"] == "playing":
        stop_playback()
    return {"ok": True}


@api.get("/admin/status")
async def admin_status(_=Depends(require_admin)):
    p = store.find("playlists", "id", state["playlist_id"]) if state["playlist_id"] else None
    tag = store.find("tags", "uid", state["tag_uid"]) if state["tag_uid"] else None
    return {**state, "playlist_name": p["name"] if p else None, "tag_name": tag["name"] if tag else None,
            "rfid_service": time.time() - rfid["last_heartbeat"] < 15,
            "rfid_online": time.time() - rfid["last_heartbeat"] < 15 and not rfid["error"],
            "rfid_chip": rfid["chip"], "rfid_error": rfid["error"], "rfid_reads": rfid["reads"], "rfid_antenna": rfid["antenna"], "last_scan": rfid["last_scan"],
            "learning": learn["active"] and learn["expires"] > time.time(), "idle": idle_info(), "volume": settings["volume"],
            "screen_off": is_closed()}


class VolumeIn(BaseModel):
    volume: int = Field(ge=0, le=100)


@api.put("/admin/volume")
async def set_volume(body: VolumeIn, _=Depends(require_admin)):
    settings["volume"] = body.volume
    store.save()
    return {"volume": body.volume}


# ---------- backup / restore ----------
@api.post("/admin/backup/token")
async def backup_token(_=Depends(require_admin)):
    exp = datetime.now(timezone.utc) + timedelta(minutes=2)
    return {"token": jwt.encode({"sub": "download", "exp": exp}, JWT_SECRET, algorithm="HS256")}


def check_download_token(t: str):
    try:
        if jwt.decode(t, JWT_SECRET, algorithms=["HS256"]).get("sub") != "download":
            raise jwt.PyJWTError()
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Länken har gått ut")


@api.get("/admin/backup")
async def backup_download(t: str):
    check_download_token(t)
    meta = {"version": 1, "created_at": now_iso(), "media": store.data["media"], "playlists": store.data["playlists"],
            "tags": store.data["tags"], "stats": store.data["stats"],
            "settings": {"idle_media_id": settings.get("idle_media_id"), "volume": settings["volume"], "schedule": settings["schedule"]}}
    name = f"mediaspelare-backup-{datetime.now().strftime('%Y%m%d-%H%M')}.zip"
    return StreamingResponse(zip_backup(json.loads(json.dumps(meta)), MEDIA_DIR), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


def loudness_from_backup(m: dict, kind: str) -> dict:
    if kind not in ("audio", "video"):
        return {}
    lufs = m.get("loudness")
    if m.get("loudness_status") == "done" and isinstance(lufs, (int, float)) and -70 < lufs < 10:
        return {"loudness_status": "done", "loudness": round(float(lufs), 1), "suggested_level": suggested_level(lufs)}
    if m.get("loudness_status") == "none":
        return {"loudness_status": "none", "loudness": None, "suggested_level": None}
    return {"loudness_status": "pending"}


def convert_from_backup(m: dict, kind: str) -> dict:
    if kind != "video":
        return {}
    if m.get("convert_status") == "done" and m.get("original"):
        size = {k: m.get(k) if isinstance(m.get(k), int) else None for k in ("original_size", "original_width", "original_height")}
        return {"convert_status": "done", "original": m["original"], **size}
    return {"convert_status": "ok" if m.get("convert_status") == "ok" else "pending"}


def clean_backup(meta: dict) -> dict:
    media = []
    for m in meta["media"]:
        kind = KIND_BY_EXT.get(Path(m["filename"]).suffix.lower())
        if kind and isinstance(m.get("id"), str):
            media.append({"id": m["id"], "filename": m["filename"], "name": str(m.get("name") or m["filename"]), "kind": kind,
                          "size": m.get("size"), "width": m.get("width"), "height": m.get("height"), "created_at": m.get("created_at"),
                          **loudness_from_backup(m, kind), **convert_from_backup(m, kind)})
    kinds = {m["id"]: m["kind"] for m in media}
    playlists = []
    for p in meta["playlists"]:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str):
            continue
        try:
            doc = PlaylistIn(**p).model_dump()
        except Exception:
            continue
        doc["slides"] = [s for s in doc["slides"] if kinds.get(s["media_id"]) == "image"]
        if doc["audio_id"] and kinds.get(doc["audio_id"]) != "audio":
            doc["audio_id"] = None
        if doc["video_id"] and kinds.get(doc["video_id"]) != "video":
            doc["video_id"] = None
        playlists.append({"id": p["id"], **doc, "created_at": p.get("created_at")})
    pids = {p["id"] for p in playlists}
    tags = []
    for t in meta["tags"]:
        try:
            tag = TagIn(**t)
        except Exception:
            continue
        uid = tag.uid.strip().upper()
        if re.fullmatch(r"[0-9A-F:]{2,40}", uid):
            tags.append({"uid": uid, "name": tag.name, "playlist_id": tag.playlist_id if tag.playlist_id in pids else None,
                         "created_at": t.get("created_at"), "last_seen": t.get("last_seen")})
    restored = meta.get("settings") if isinstance(meta.get("settings"), dict) else {}
    try:
        volume = max(0, min(100, int(restored.get("volume", settings["volume"]))))
    except (TypeError, ValueError):
        volume = settings["volume"]
    idle = restored.get("idle_media_id")
    try:
        schedule = ScheduleIn(**restored["schedule"]).model_dump()
    except Exception:
        schedule = settings["schedule"]
    uids = {t["uid"] for t in tags}
    raw_stats = meta.get("stats") if isinstance(meta.get("stats"), dict) else {}
    stats = {}
    for uid, st in raw_stats.items():
        try:
            if uid in uids:
                stats[uid] = {"total": int(st["total"]), "days": {str(k): int(v) for k, v in st["days"].items()}}
        except Exception:
            continue
    return {"media": media, "playlists": playlists, "tags": tags, "volume": volume, "schedule": schedule, "stats": stats,
            "idle_media_id": idle if kinds.get(idle) in ("image", "video") else None}


@api.post("/admin/restore")
async def restore(file: UploadFile = File(...), _=Depends(require_admin)):
    tmp = DATA_DIR / "restore.tmp.zip"
    try:
        await run_in_threadpool(write_stream, file.file, tmp)
        try:
            meta = clean_backup(await run_in_threadpool(read_backup, tmp))
        except Exception:
            raise HTTPException(status_code=400, detail="Filen är ingen giltig säkerhetskopia")
        try:
            cancel_convert()
            files = {name for m in meta["media"] for name in (m["filename"], m.get("original")) if name}
            await run_in_threadpool(extract_media, tmp, MEDIA_DIR, files)
        except Exception:
            raise HTTPException(status_code=400, detail="Mediafilerna kunde inte packas upp – inget ändrades")
    finally:
        tmp.unlink(missing_ok=True)
    stop_playback()
    store.data.update(media=meta["media"], playlists=meta["playlists"], tags=meta["tags"], stats=meta["stats"])
    settings.update(idle_media_id=meta["idle_media_id"], volume=meta["volume"], schedule=meta["schedule"])
    store.save()
    for m in meta["media"]:
        if m.get("loudness_status") == "pending":
            enqueue_measure(m["id"])
        if m.get("convert_status") == "pending":
            convert_queue.put_nowait(m["id"])
    return {"media": len(meta["media"]), "playlists": len(meta["playlists"]), "tags": len(meta["tags"])}


# ---------- tags ----------
class TagIn(BaseModel):
    uid: str
    name: str = Field(min_length=1, max_length=80)
    playlist_id: Optional[str] = None


class TagUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    playlist_id: Optional[str] = None


@api.get("/admin/tags")
async def list_tags(_=Depends(require_admin)):
    return store.data["tags"]


@api.post("/admin/tags")
async def save_tag(body: TagIn, _=Depends(require_admin)):
    uid = body.uid.strip().upper()
    if not re.fullmatch(r"[0-9A-F:]{2,40}", uid):
        raise HTTPException(status_code=400, detail="Ogiltigt tagg-ID")
    tag = store.find("tags", "uid", uid)
    if tag:
        tag.update(name=body.name, playlist_id=body.playlist_id)
    else:
        tag = {"uid": uid, "name": body.name, "playlist_id": body.playlist_id, "created_at": now_iso(), "last_seen": None}
        store.data["tags"].append(tag)
    store.save()
    return tag


@api.post("/admin/tags/learn")
async def learn_start(_=Depends(require_admin)):
    learn.update(active=True, expires=time.time() + 90, captured_uid=None)
    return {"active": True}


@api.get("/admin/tags/learn")
async def learn_status(_=Depends(require_admin)):
    active = learn["active"] and learn["expires"] > time.time()
    uid = learn["captured_uid"]
    return {"active": active, "captured_uid": uid, "existing": store.find("tags", "uid", uid) if uid else None}


@api.delete("/admin/tags/learn")
async def learn_cancel(_=Depends(require_admin)):
    learn.update(active=False, captured_uid=None)
    return {"active": False}


@api.put("/admin/tags/{uid}")
async def update_tag(uid: str, body: TagUpdate, _=Depends(require_admin)):
    tag = store.find("tags", "uid", uid.upper())
    if not tag:
        raise HTTPException(status_code=404, detail="Hittades inte")
    tag.update(name=body.name, playlist_id=body.playlist_id)
    store.save()
    return tag


@api.delete("/admin/tags/{uid}")
async def delete_tag(uid: str, _=Depends(require_admin)):
    tag = store.find("tags", "uid", uid.upper())
    if not tag:
        raise HTTPException(status_code=404, detail="Hittades inte")
    store.data["tags"].remove(tag)
    store.data["stats"].pop(tag["uid"], None)
    store.save()
    return {"ok": True}


# ---------- idle & settings ----------
class IdleIn(BaseModel):
    media_id: Optional[str] = None


@api.put("/admin/idle")
async def set_idle(body: IdleIn, _=Depends(require_admin)):
    if body.media_id:
        m = store.find("media", "id", body.media_id)
        if not m or m["kind"] not in ("image", "video"):
            raise HTTPException(status_code=400, detail="Välj en bild eller video")
    settings["idle_media_id"] = body.media_id
    store.save()
    return {"idle": idle_info(), "idle_media_id": body.media_id}


@api.get("/admin/settings")
async def get_settings(_=Depends(require_admin)):
    disk = shutil.disk_usage(DATA_DIR)
    return {"wifi_ssid": settings["wifi_ssid"], "wifi_password": settings["wifi_password"], "on_pi": ON_PI,
            "idle_media_id": settings.get("idle_media_id"), "disk_free": disk.free, "disk_total": disk.total,
            "schedule": settings["schedule"], "pi_time": datetime.now().astimezone().isoformat()}


class WifiIn(BaseModel):
    ssid: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=8, max_length=63)


async def run_later(*cmd: str, delay: float = 2.0):
    await asyncio.sleep(delay)
    proc = await asyncio.create_subprocess_exec(*cmd)
    await proc.wait()


@api.put("/admin/wifi")
async def set_wifi(body: WifiIn, _=Depends(require_admin)):
    settings.update(wifi_ssid=body.ssid, wifi_password=body.password)
    store.save()
    if ON_PI:
        async def apply():
            await run_later("sudo", "nmcli", "connection", "modify", AP_CONNECTION,
                            "802-11-wireless.ssid", body.ssid, "wifi-sec.psk", body.password)
            await run_later("sudo", "nmcli", "connection", "up", AP_CONNECTION, delay=0.5)
        asyncio.create_task(apply())
    return {"ok": True, "applied": ON_PI}


@api.post("/admin/system/{action}")
async def system_action(action: Literal["reboot", "restart-player", "shutdown"], _=Depends(require_admin)):
    if not ON_PI:
        raise HTTPException(status_code=400, detail="Endast tillgängligt på Raspberry Pi")
    cmd = {"reboot": ("sudo", "reboot"), "shutdown": ("sudo", "poweroff"),
           "restart-player": ("sudo", "systemctl", "restart", "mediaspelare-kiosk")}[action]
    asyncio.create_task(run_later(*cmd, delay=1.0))
    return {"ok": True}


# ---------- statistics ----------
@api.get("/admin/stats")
async def get_stats(_=Depends(require_admin)):
    today = datetime.now().astimezone().date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    out = {}
    for uid, st in store.data["stats"].items():
        out[uid] = {"total": st["total"], "today": st["days"].get(days[-1], 0),
                    "days": [{"date": d, "count": st["days"].get(d, 0)} for d in days]}
    return out


@api.delete("/admin/stats")
async def reset_stats(_=Depends(require_admin)):
    store.data["stats"] = {}
    store.save()
    return {"ok": True}


def build_stats_xlsx() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    today = datetime.now().astimezone().date()
    stats = store.data["stats"]
    tags = {t["uid"]: t for t in store.data["tags"]}
    names = {p["id"]: p["name"] for p in store.data["playlists"]}
    uids = sorted(set(stats) | set(tags), key=lambda u: tags.get(u, {}).get("name", u).lower())

    def label(uid):
        return tags[uid]["name"] if uid in tags else f"(raderad) {uid}"

    def span(st, n):
        return sum(c for d, c in st["days"].items() if d > (today - timedelta(days=n)).isoformat())

    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="C94A18")
    wb = Workbook()
    ws = wb.active
    ws.title = "Sammanfattning"
    ws.append(["Tagg", "Tagg-ID", "Uppspelning", "Idag", "Senaste 7 dagar", "Senaste 30 dagar", "Totalt"])
    for uid in uids:
        st = stats.get(uid, {"total": 0, "days": {}})
        ws.append([label(uid), uid, names.get(tags.get(uid, {}).get("playlist_id"), ""), st["days"].get(today.isoformat(), 0),
                   span(st, 7), span(st, 30), st["total"]])
    ws.append([])
    ws.append([f"Exporterad {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M')} · dagsdata sparas i 120 dagar"])

    days_ws = wb.create_sheet("Per dag")
    days = sorted({d for st in stats.values() for d in st["days"]}, reverse=True)
    days_ws.append(["Datum"] + [label(u) for u in uids] + ["Alla taggar"])
    for d in days:
        row = [stats.get(u, {"days": {}})["days"].get(d, 0) for u in uids]
        days_ws.append([d] + row + [sum(row)])

    for sheet in (ws, days_ws):
        for cell in sheet[1]:
            cell.font, cell.fill = head_font, head_fill
        sheet.freeze_panes = "A2"
        for col in sheet.columns:
            width = max(len(str(c.value or "")) for c in col[:200])
            sheet.column_dimensions[col[0].column_letter].width = min(40, max(10, width + 2))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@api.get("/admin/stats/export")
async def export_stats(t: str):
    check_download_token(t)
    data = await run_in_threadpool(build_stats_xlsx)
    name = f"taggstatistik-{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- opening hours / screen schedule ----------
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class ExceptionIn(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    closed: bool = True
    on: str = Field(default="09:00", pattern=HHMM)
    off: str = Field(default="17:00", pattern=HHMM)
    note: str = Field(default="", max_length=60)

    @field_validator("date")
    @classmethod
    def real_date(cls, v):
        date.fromisoformat(v)
        return v


class ScheduleIn(BaseModel):
    enabled: bool = False
    days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    on: str = Field(default="09:00", pattern=HHMM)
    off: str = Field(default="17:00", pattern=HHMM)
    exceptions: List[ExceptionIn] = []


def is_closed(now: Optional[datetime] = None) -> bool:
    sch = settings["schedule"]
    if not sch.get("enabled"):
        return False
    now = now or datetime.now().astimezone()
    t = now.strftime("%H:%M")
    special = next((e for e in sch.get("exceptions", []) if e["date"] == now.date().isoformat()), None)
    if special:
        if special["closed"]:
            return True
        a, b = special["on"], special["off"]
        return not (a <= t < b if a < b else (t >= a or t < b))
    on, off = sch["on"], sch["off"]
    if on == off:
        return False
    if on < off:
        open_now = now.weekday() in sch["days"] and on <= t < off
    else:
        yesterday = (now.weekday() - 1) % 7
        open_now = (t >= on and now.weekday() in sch["days"]) or (t < off and yesterday in sch["days"])
    return not open_now


def set_backlight(on: bool):
    for d in Path("/sys/class/backlight").glob("*"):
        try:
            (d / "bl_power").write_text("0" if on else "4")
        except OSError as e:
            logger.warning("Kunde inte styra bakgrundsbelysning %s: %s", d, e)


screen = {"closed": None}


def apply_schedule():
    closed = is_closed()
    if closed == screen["closed"]:
        return
    screen["closed"] = closed
    if closed and state["status"] == "playing":
        stop_playback()
    set_backlight(not closed)


@app.on_event("startup")
async def schedule_loop():
    async def loop():
        while True:
            apply_schedule()
            await asyncio.sleep(15)
    asyncio.create_task(loop())
    asyncio.create_task(loudness_worker())
    asyncio.create_task(convert_worker())
    for leftover in DATA_DIR.glob("convert-*.tmp.mp4"):
        leftover.unlink(missing_ok=True)
    for leftover in DATA_DIR.glob("heic-*"):
        shutil.rmtree(leftover, ignore_errors=True)
    for m in store.data["media"]:
        mismeasured = m.get("loudness_status") == "done" and m.get("loudness") == 0  # what ffmpeg 5 gave before the fix
        if m["kind"] in ("audio", "video") and (m.get("loudness_status") in (None, "pending") or mismeasured):
            m["loudness_status"] = "pending"
            enqueue_measure(m["id"])
        if m["kind"] == "video" and m.get("convert_status") in (None, "pending", "unavailable"):
            m["convert_status"] = "pending"
            convert_queue.put_nowait(m["id"])


@app.on_event("shutdown")
async def stop_conversion():
    cancel_convert()


@api.put("/admin/schedule")
async def set_schedule(body: ScheduleIn, _=Depends(require_admin)):
    doc = body.model_dump()
    doc["days"] = sorted({d for d in doc["days"] if 0 <= d <= 6})
    cutoff = (datetime.now().astimezone().date() - timedelta(days=30)).isoformat()
    doc["exceptions"] = sorted({e["date"]: e for e in doc["exceptions"] if e["date"] >= cutoff}.values(), key=lambda e: e["date"])
    settings["schedule"] = doc
    store.save()
    apply_schedule()
    return {"schedule": doc, "screen_off": is_closed()}


class TimeIn(BaseModel):
    epoch_ms: int


@api.post("/admin/time")
async def sync_time(body: TimeIn, _=Depends(require_admin)):
    diff = body.epoch_ms / 1000 - time.time()
    synced = False
    if ON_PI and abs(diff) > 60:
        proc = await asyncio.create_subprocess_exec("sudo", "date", "-s", f"@{body.epoch_ms // 1000}")
        await proc.wait()
        synced = proc.returncode == 0
        apply_schedule()
    return {"synced": synced, "diff_seconds": round(diff), "pi_time": datetime.now().astimezone().isoformat()}


app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- captive portal + bundled frontend (only on the Pi) ----------
if CAPTIVE_HOST:
    allowed_hosts = {CAPTIVE_HOST, "localhost", "127.0.0.1", "mediaspelare.local"}

    @app.middleware("http")
    async def captive_portal(request: Request, call_next):
        host = request.headers.get("host", "").split(":")[0]
        if host not in allowed_hosts:
            return RedirectResponse(f"http://{CAPTIVE_HOST}/admin", status_code=302)
        return await call_next(request)

if FRONTEND_DIR and Path(FRONTEND_DIR).is_dir():
    front = Path(FRONTEND_DIR).resolve()

    @app.get("/{path:path}")
    async def spa(path: str):
        target = (front / path).resolve()
        if path and target.is_file() and front in target.parents:
            return FileResponse(target)
        return FileResponse(front / "index.html", headers={"Cache-Control": "no-cache"})
