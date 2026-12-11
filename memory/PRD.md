# Mediaspelare (Raspberry Pi 3/4/5) – PRD
## Problem statement
RPi app: local wifi AP + captive portal to admin page; play audio+still images (Ken Burns, per-image duration) or video on 7" Touch Display (1280x720); upload images/audio/video via admin; RFID (RC522/SPI) triggers playback (same tag while playing = nothing, other tag = switch); learn/link/delete tags in admin; idle image/video loop configurable.
## Choices
Wifi password + admin password; per-playlist "audio or images decide length"; Bookworm/Trixie Lite; same tag after finished restarts. Brand colour #C94A18, logo on login. Pinch-zoom: OFF by default, ticked per image. No dual audio output (user declined).
## Architecture
FastAPI (backend/server.py) with JSON-file store + local media dir (offline, no MongoDB on Pi). React admin (/admin) + kiosk player (/player, polls /api/player/state). Pi: pi/install.sh (NetworkManager hotspot, dnsmasq captive DNS, systemd: backend port 80, rfid_reader.py, cage+Chromium kiosk), pi/www = prebuilt frontend (`cd frontend && REACT_APP_BACKEND_URL= yarn build`, copy build → pi/www after every frontend change).
Tests: `cd backend && python -m pytest tests -q -n 0` (serial; fixtures delete everything named TEST_*).
## Implemented
- (2026-06) Auth (bcrypt+JWT, global lockout), media upload (auto downscale), playlists editor, tags learn/link/delete, simulator, idle, wifi/password settings, system actions on Pi
- Player: crossfade + Ken Burns effects, audio/images length modes, video
- Recolour to #C94A18, logo on login
- Fade-out (1.2s, picture + audio) to idle; volume slider (Overview); backup download (streamed zip) + validated atomic restore (Settings)
- Tag statistics (per day 14d + total, reset), phone preview of playlists/drafts, opening-hours schedule (screen off via backlight + black overlay, tags ignored, play blocked), automatic Pi clock sync from admin phone
- Slide captions, exception days (closed/special hours), Excel export of tag stats (openpyxl)
- Per-playlist sound level 10–200% (Web Audio gain above 100%), multiplied with master volume
- Automatic loudness measurement (ffmpeg ebur128, target -16 LUFS); suggested level auto-applied; "Utjämna ljudnivåer" bulk action
- Live reader test dialog; shutdown button; reader diagnostics (diagnos.sh, heartbeat chip/antenna/error, lgpio LG_WD fix); Pi 3/4/5 + Bookworm/Trixie install support
- (2026-12) HDMI mirroring: kiosk.sh lays every extra output on top of the main (DSI) output at 0,0, same mode or scaled; hotplug watcher every 3 s; cage `-m extend`. Simulated only.
- (2026-12) Pinch-zoom control: browser pinch disabled (`--disable-pinch`, `.player-root{touch-action:none}`); own pinch/pan (usePinchZoom.js, max 4×) only on slides with `zoom: true` (checkbox "Tillåt zoom" per slide, default false); resets on every new slide; idle + video never zoom. Video elements: no PiP/remote playback/controls overlays; Chromium features MediaRouter+GlobalMediaControls off. Context menu blocked on player. install.sh: touch ON by default (`KEEP_TOUCH=0` disables). Tests: 98 passed, iteration_10.
- (2026-12) Bug: "zoom fungerar inte efter ominstallation". Reproduced locally: index.html was served without Cache-Control, so kiosk Chromium kept the OLD player JS from its disk cache after an update (heuristic freshness) while new kiosk flags (`--disable-pinch`) were active → no zoom at all. Fix: spa() sends `Cache-Control: no-cache` for index.html; kiosk.sh wipes the cache at every start and uses `--disk-cache-dir=/opt/mediaspelare/data/chromium-cache`. Verified with headless Chromium + old/new www (old JS before fix, new JS after). Not confirmed on the Pi. Earlier player-side updates may also have been delayed by this. per-slide checkbox "Visa zoomsymbol" (`zoom_hint`, default false, only valid with `zoom`; backend clears it otherwise) shows a small pinch symbol top-right on the slide (not scaled by zoom). Self-tested (pytest + Playwright), no testing agent run.
## Not confirmed on real hardware (user must verify)
- RFID physical reads after antenna fix; transparent cursor; HDMI mirroring; pinch-zoom on the Pi touch display; the "icon when video starts" (cause unknown – ask for photo if still there)
## Backlog
- P1: logo on idle screen
- P2: "Zoom på för alla" bulk toggle in editor; reset zoom after N seconds without touch; choose corner for the zoom symbol
