#!/bin/sh
# Startas av cage (mediaspelare-kiosk.service). Visar spelaren i helskärm.
. /opt/mediaspelare/kiosk.conf

OUT=$(wlr-randr 2>/dev/null | awk '/^(DSI|HDMI)/{print $1; exit}')
if [ -n "$OUT" ] && [ "${ROTATE:-normal}" != "normal" ]; then
  wlr-randr --output "$OUT" --transform "$ROTATE" || true
fi

until curl -s -o /dev/null http://127.0.0.1/api/player/state; do sleep 1; done

BROWSER=$(command -v chromium-browser || command -v chromium)
exec "$BROWSER" \
  --kiosk --noerrdialogs --disable-infobars --no-first-run \
  --ozone-platform=wayland \
  --autoplay-policy=no-user-gesture-required \
  --disable-session-crashed-bubble --disable-features=Translate,TouchpadOverscrollHistoryNavigation \
  --check-for-update-interval=31536000 --password-store=basic \
  --user-data-dir=/opt/mediaspelare/data/chromium \
  http://127.0.0.1/player
