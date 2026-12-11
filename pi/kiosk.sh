#!/bin/sh
# Startas av cage (mediaspelare-kiosk.service). Visar spelaren i helskärm.
. /opt/mediaspelare/kiosk.conf

outputs() { wlr-randr 2>/dev/null | awk '/^[^ ]/{print $1}'; }
cur_mode() { wlr-randr 2>/dev/null | awk -v o="$1" '/^[^ ]/{on=($1==o)} on && /current/{split($1,a,"x"); print a[1], a[2]; exit}'; }
has_mode() { wlr-randr 2>/dev/null | awk -v o="$1" -v m="$2" '/^[^ ]/{on=($1==o)} on && $1==m && $2=="px,"{f=1} END{exit !f}'; }

# Huvudskärmen (DSI om den finns) roteras; övriga skärmar läggs ovanpå den så att de visar samma bild
apply_layout() {
  ALL=$(outputs)
  MAIN=$(echo "$ALL" | grep -m1 '^DSI' || echo "$ALL" | grep -m1 '^HDMI')
  [ -n "$MAIN" ] || return 0
  wlr-randr --output "$MAIN" --transform "${ROTATE:-normal}" --pos 0,0 || true
  set -- $(cur_mode "$MAIN")
  W=$1; H=$2
  case "${ROTATE:-normal}" in 90|270|flipped-90|flipped-270) W=$2; H=$1 ;; esac
  [ -n "$W" ] || return 0
  for O in $ALL; do
    [ "$O" = "$MAIN" ] && continue
    if has_mode "$O" "${W}x${H}"; then
      wlr-randr --output "$O" --mode "${W}x${H}" --scale 1 --pos 0,0 || true
    else
      set -- $(cur_mode "$O")
      [ -n "$1" ] || continue
      wlr-randr --output "$O" --scale "$(awk -v a="$1" -v b="$W" 'BEGIN{printf "%.4f", a/b}')" --pos 0,0 || true
    fi
  done
}

apply_layout
# Känn av när en skärm ansluts eller kopplas ur och spegla om
(
  LAST=$(outputs)
  while sleep 3; do
    [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] || exit 0
    NOW=$(outputs)
    if [ -n "$NOW" ] && [ "$NOW" != "$LAST" ]; then
      apply_layout
      LAST=$NOW
    fi
  done
) &

until curl -s -o /dev/null http://127.0.0.1/api/player/state; do sleep 1; done

# Töm webbläsarens cache vid varje start – annars kan en gammal version av spelaren ligga kvar efter en uppdatering
PROFILE=/opt/mediaspelare/data/chromium
CACHE=/opt/mediaspelare/data/chromium-cache
rm -rf "$CACHE" "$PROFILE/Default/Cache" "$PROFILE/Default/Code Cache"

BROWSER=$(command -v chromium-browser || command -v chromium)
exec "$BROWSER" \
  --kiosk --noerrdialogs --disable-infobars --no-first-run \
  --ozone-platform=wayland --disable-pinch \
  --autoplay-policy=no-user-gesture-required \
  --disable-session-crashed-bubble --disable-features=Translate,TouchpadOverscrollHistoryNavigation,MediaRouter,GlobalMediaControls \
  --check-for-update-interval=31536000 --password-store=basic \
  --user-data-dir="$PROFILE" --disk-cache-dir="$CACHE" \
  http://127.0.0.1/player
