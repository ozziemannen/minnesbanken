# Mediaspelare (Raspberry Pi 3) – PRD
## Problem statement
RPi 3 app: local wifi AP + captive portal to admin page; play audio+still images (Ken Burns, per-image duration) or video on 7" Touch Display (1280x720); upload images/audio/video via admin; RFID (RC522/SPI) triggers playback (same tag while playing = nothing, other tag = switch); learn/link/delete tags in admin; idle image/video loop configurable.
## Choices
Wifi password + admin password; per-playlist "audio or images decide length"; Bookworm Lite; same tag after finished restarts. Brand colour #C94A18, logo on login.
## Architecture
FastAPI (backend/server.py) with JSON-file store + local media dir (offline, no MongoDB on Pi 3). React admin (/admin) + kiosk player (/player, polls /api/player/state). Pi: pi/install.sh (NetworkManager hotspot, dnsmasq captive DNS, systemd: backend port 80, rfid_reader.py, cage+Chromium kiosk), pi/www = prebuilt frontend.
## Implemented (2026-06)
- Auth (bcrypt+JWT, global lockout), media upload (auto downscale), playlists editor, tags learn/link/delete, simulator, idle, wifi/password settings, system actions on Pi
- Player: crossfade + Ken Burns effects, audio/images length modes, video
- Recolour to #C94A18, logo on login
- Fade-out (1.2s, picture + audio) to idle; volume slider (Overview); backup download (streamed zip) + validated atomic restore (Settings)
- Tag statistics (per day 14d + total, reset), phone preview of playlists/drafts, opening-hours schedule (screen off via backlight + black overlay, tags ignored, play blocked), automatic Pi clock sync from admin phone
- Slide captions, exception days (closed/special hours), Excel export of tag stats (openpyxl)
- Per-playlist sound level 10–200% (Web Audio gain above 100%), multiplied with master volume
- Automatic loudness measurement (ffmpeg ebur128, target -16 LUFS) on upload/restore/startup with de-duplicated queue; suggested level auto-applied in editor; "Utjämna ljudnivåer" bulk action
- Live reader test dialog (scans listed in real time, no playback, auto-stops after 10 min); shutdown button; reader diagnostics (diagnos.sh, heartbeat chip/error, lgpio LG_WD fix); Pi 3/4/5 + Bookworm/Trixie install support
## Backlog
- P1: logo on idle screen
- P2: schedule, backup/restore export
