#!/usr/bin/env bash
# Installerar Mediaspelaren på Raspberry Pi OS Lite (Bookworm eller Trixie).
# Kör från projektmappen:  sudo SSID="Mediaspelare" WIFI_PASS="hemligt123" ADMIN_PASS="admin1234" ./pi/install.sh
set -euo pipefail
[ "$EUID" -eq 0 ] || { echo "Kör med sudo"; exit 1; }

APP_USER=${SUDO_USER:-pi}
SRC=$(cd "$(dirname "$0")/.." && pwd)
DEST=/opt/mediaspelare
SSID=${SSID:-Mediaspelare}
WIFI_PASS=${WIFI_PASS:-mediaspelare}
ADMIN_PASS=${ADMIN_PASS:-admin1234}
COUNTRY=${COUNTRY:-SE}
ROTATE=${ROTATE:-90}
AP_IP=10.42.0.1
AP_CON=mediaspelare-ap

[ ${#WIFI_PASS} -ge 8 ] || { echo "WIFI_PASS måste vara minst 8 tecken"; exit 1; }
[ -f "$SRC/pi/www/index.html" ] || { echo "Saknar $SRC/pi/www (förbyggd admin-sida)"; exit 1; }

MODEL=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo "okänd")
CODENAME=$(. /etc/os-release && echo "${VERSION_CODENAME:-okänd}")
echo "==> Hittade: $MODEL ($CODENAME)"
case "$MODEL" in
  *"Raspberry Pi 5"*|*"Compute Module 5"*) GPIO_PKG=python3-rpi-lgpio; IS_PI5=1 ;;
  *) GPIO_PKG=python3-rpi.gpio; IS_PI5=0 ;;
esac
# Trixie och nyare: rpi-lgpio är standard och fungerar på alla modeller
[ "$CODENAME" = "bookworm" ] || GPIO_PKG=python3-rpi-lgpio

echo "==> Paket"
apt-get update
if [ "$GPIO_PKG" = python3-rpi-lgpio ]; then apt-get remove -y python3-rpi.gpio >/dev/null 2>&1 || true; fi
apt-get install -y python3-venv python3-pip "$GPIO_PKG" python3-spidev python3-bcrypt python3-pil python3-jwt \
  cage wlr-randr curl dnsmasq-base network-manager alsa-utils fonts-dejavu-core ffmpeg
apt-get install -y chromium-browser || apt-get install -y chromium
# HEIC-bilder (iPhone). Får inte stoppa en uppdatering som körs utan internet.
HEIC_OK=1
apt-get install -y libheif-examples || HEIC_OK=0

echo "==> SPI, wifi-land, grafiskt läge"
raspi-config nonint do_spi 0
raspi-config nonint do_wifi_country "$COUNTRY" || true
rfkill unblock wifi || true
usermod -aG spi,gpio,video,audio,render,input "$APP_USER"

echo "==> Filer"
mkdir -p "$DEST/backend" "$DEST/data/media"
cp "$SRC/backend/server.py" "$SRC/backend/localdisk.py" "$SRC/backend/video.py" "$SRC/backend/heic.py" "$DEST/backend/"
cp "$SRC/pi/rfid_reader.py" "$SRC/pi/kiosk.sh" "$DEST/"
chmod +x "$DEST/kiosk.sh"
rm -rf "$DEST/www" && cp -r "$SRC/pi/www" "$DEST/www"
# Ta bort Windows-radslut (CRLF) om filerna passerat en Windows-dator
sed -i 's/\r$//' "$DEST/kiosk.sh" "$DEST/rfid_reader.py" "$DEST/backend/server.py" "$DEST/backend/localdisk.py" "$DEST/backend/video.py" "$DEST/backend/heic.py"
echo "ROTATE=$ROTATE" > "$DEST/kiosk.conf"
python3 "$SRC/pi/make_cursor.py" "$DEST/cursors"
# Pekskärmen behövs för nyp-zoom i bilder. KEEP_TOUCH=0 stänger av touch helt.
NOTOUCH=/etc/udev/rules.d/98-mediaspelare-notouch.rules
if [ "${KEEP_TOUCH:-1}" = 0 ]; then
  cat > "$NOTOUCH" <<'EOF'
ACTION=="add|change", KERNEL=="event*", ENV{ID_INPUT_TOUCHSCREEN}=="1", ENV{LIBINPUT_IGNORE_DEVICE}="1"
EOF
else
  rm -f "$NOTOUCH"
fi
udevadm control --reload-rules && udevadm trigger --subsystem-match=input || true

if [ ! -f "$DEST/backend/.env" ]; then
  cat > "$DEST/backend/.env" <<EOF
DATA_DIR=$DEST/data
JWT_SECRET=$(openssl rand -hex 32)
DEVICE_TOKEN=$(openssl rand -hex 16)
ADMIN_DEFAULT_PASSWORD=$ADMIN_PASS
WIFI_SSID=$SSID
WIFI_PASSWORD=$WIFI_PASS
CAPTIVE_HOST=$AP_IP
FRONTEND_DIR=$DEST/www
AP_CONNECTION=$AP_CON
CORS_ORIGINS=*
EOF
fi
chown -R "$APP_USER:$APP_USER" "$DEST"
chmod 600 "$DEST/backend/.env"

echo "==> Python-miljö"
sudo -u "$APP_USER" python3 -m venv --system-site-packages "$DEST/venv"
sudo -u "$APP_USER" "$DEST/venv/bin/pip" install --upgrade "fastapi>=0.110" "uvicorn>=0.29" python-multipart python-dotenv openpyxl
# mfrc522 utan beroenden: GPIO och SPI kommer från apt (rpi-lgpio på Pi 5, RPi.GPIO på Pi 3/4)
sudo -u "$APP_USER" "$DEST/venv/bin/pip" install --upgrade --no-deps mfrc522
sudo -u "$APP_USER" "$DEST/venv/bin/python" -c "import RPi.GPIO, spidev, mfrc522" || { echo "RFID-biblioteken kunde inte laddas"; exit 1; }

echo "==> Accesspunkt + captive portal"
nmcli con delete "$AP_CON" >/dev/null 2>&1 || true
nmcli con add type wifi ifname wlan0 con-name "$AP_CON" autoconnect yes ssid "$SSID" \
  802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
  ipv4.method shared ipv4.addresses "$AP_IP/24" ipv6.method disabled \
  wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.group ccmp wifi-sec.psk "$WIFI_PASS"
nmcli con modify "$AP_CON" connection.autoconnect-priority 100
mkdir -p /etc/NetworkManager/dnsmasq-shared.d
cat > /etc/NetworkManager/dnsmasq-shared.d/captive.conf <<EOF
address=/#/$AP_IP
dhcp-option=114,http://$AP_IP/admin
EOF
cat > /etc/sudoers.d/mediaspelare <<EOF
$APP_USER ALL=(root) NOPASSWD: /usr/bin/nmcli, /usr/bin/date, /usr/sbin/reboot, /usr/sbin/poweroff, /usr/bin/systemctl restart mediaspelare-kiosk
EOF
chmod 440 /etc/sudoers.d/mediaspelare
timedatectl set-timezone "${TIMEZONE:-Europe/Stockholm}" || true
cat > /etc/udev/rules.d/99-mediaspelare-backlight.rules <<'EOF'
SUBSYSTEM=="backlight", RUN+="/bin/chmod 666 /sys/class/backlight/%k/bl_power /sys/class/backlight/%k/brightness"
EOF

echo "==> Tjänster"
cat > /etc/systemd/system/mediaspelare.service <<EOF
[Unit]
Description=Mediaspelare backend
After=network.target
[Service]
User=$APP_USER
WorkingDirectory=$DEST/backend
ExecStart=$DEST/venv/bin/uvicorn server:app --host 0.0.0.0 --port 80
AmbientCapabilities=CAP_NET_BIND_SERVICE
Restart=always
[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mediaspelare-rfid.service <<EOF
[Unit]
Description=Mediaspelare RFID-läsare (RC522)
After=mediaspelare.service
[Service]
User=$APP_USER
SupplementaryGroups=spi gpio
RuntimeDirectory=mediaspelare-rfid
WorkingDirectory=/run/mediaspelare-rfid
Environment=LG_WD=/run/mediaspelare-rfid
EnvironmentFile=$DEST/backend/.env
ExecStart=$DEST/venv/bin/python -u $DEST/rfid_reader.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mediaspelare-kiosk.service <<EOF
[Unit]
Description=Mediaspelare helskärmsspelare
After=systemd-user-sessions.service mediaspelare.service
Conflicts=getty@tty1.service
[Service]
User=$APP_USER
PAMName=login
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
StandardInput=tty-fail
StandardOutput=journal
UtmpIdentifier=tty1
UtmpMode=user
Environment=XDG_SESSION_TYPE=wayland
Environment=XCURSOR_PATH=$DEST/cursors
Environment=XCURSOR_THEME=transparent
Environment=XCURSOR_SIZE=24
ExecStart=/usr/bin/cage -m extend -d -s -- $DEST/kiosk.sh
Restart=always
RestartSec=3
[Install]
WantedBy=graphical.target
EOF

systemctl daemon-reload
systemctl disable getty@tty1.service || true
systemctl set-default graphical.target
systemctl enable mediaspelare.service mediaspelare-rfid.service mediaspelare-kiosk.service

echo
echo "Klart! Starta om med:  sudo reboot"
if [ "$HEIC_OK" = 0 ]; then
  echo "OBS: paketet libheif-examples kunde inte installeras (saknar Pi:n internet?). HEIC-bilder från iPhone kan då"
  echo "     inte laddas upp – allt annat fungerar. Anslut Pi:n till internet och kör installationen igen."
fi
if [ "$IS_PI5" = 1 ]; then
  echo "OBS Pi 5: saknar 3,5 mm-uttag – välj ljud via HDMI eller USB-ljudkort i 'sudo raspi-config' (System Options → Audio)."
fi
echo "Anslut sedan till wifi '$SSID' (lösenord: $WIFI_PASS) – admin-sidan öppnas automatiskt,"
echo "annars gå till http://$AP_IP/admin  (admin-lösenord: $ADMIN_PASS)"
