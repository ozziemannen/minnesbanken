#!/usr/bin/env bash
# Felsökning av RFID-läsaren:  sudo ./pi/diagnos.sh
DEST=/opt/mediaspelare
[ "$EUID" -eq 0 ] || { echo "Kör med sudo"; exit 1; }
ok() { echo "  [OK]  $*"; }
bad() { echo "  [FEL] $*"; }

echo "== System"
echo "  $(tr -d '\0' < /proc/device-tree/model 2>/dev/null) · $(. /etc/os-release; echo "$PRETTY_NAME")"

echo "== SPI"
if ls /dev/spidev0.* >/dev/null 2>&1; then ok "$(ls /dev/spidev0.* | tr '\n' ' ')"; else bad "/dev/spidev0.0 saknas – kör: sudo raspi-config nonint do_spi 0 && sudo reboot"; fi
grep -hE "^\s*dtparam=spi=on" /boot/firmware/config.txt /boot/config.txt 2>/dev/null | head -1 | sed 's/^/  config.txt: /'

echo "== Tjänster"
for s in mediaspelare mediaspelare-rfid mediaspelare-kiosk; do
  if systemctl is-active --quiet "$s"; then ok "$s körs"; else bad "$s körs inte"; fi
done

echo "== Användare och grupper"
U=$(systemctl show -p User --value mediaspelare-rfid)
U=${U:-${SUDO_USER:-root}}
echo "  Tjänsten körs som: ${U:-?} – grupper: $(id -nG "$U" 2>/dev/null)"
id -nG "$U" 2>/dev/null | grep -qw spi && ok "i gruppen spi" || bad "saknar gruppen spi (sudo usermod -aG spi,gpio $U)"

echo "== Python-bibliotek"
"$DEST/venv/bin/python" - <<'PY'
try:
    import RPi.GPIO, spidev, mfrc522
    print("  [OK]  RPi.GPIO", getattr(RPi.GPIO, "VERSION", "?"), "· spidev · mfrc522")
except Exception as e:
    print("  [FEL]", e)
PY

echo "== Läsartest (håll en tagg mot läsaren de närmaste 10 sekunderna)"
systemctl stop mediaspelare-rfid
(cd /tmp && sudo -u "$U" env LG_WD=/tmp "$DEST/venv/bin/python" - <<'PY'
import time
try:
    import RPi.GPIO as GPIO
    from mfrc522 import MFRC522
    GPIO.setwarnings(False)
    r = MFRC522()
    v = r.Read_MFRC522(0x37)
    if v in (0x00, 0xFF):
        print(f"  [FEL] RC522 svarar inte (version 0x{v:02X}) – kontrollera kablage och 3.3V")
    else:
        print(f"  [OK]  RC522 hittad, chip-version 0x{v:02X}")
    r.Write_MFRC522(0x26, 0x70)
    r.AntennaOn()
    tx = r.Read_MFRC522(0x14)
    print(f"  [{'OK' if tx & 3 == 3 else 'FEL'}]  Antenn {'på' if tx & 3 == 3 else 'AV'} (TxControlReg 0x{tx:02X}) · förstärkning 0x{r.Read_MFRC522(0x26):02X}")
    end, seen = time.time() + 10, set()
    while time.time() < end:
        for mode in (r.PICC_REQIDL, r.PICC_REQALL):
            st, _ = r.MFRC522_Request(mode)
            if st == r.MI_OK:
                st, uid = r.MFRC522_Anticoll()
                if st == r.MI_OK and uid:
                    u = "".join(f"{b:02X}" for b in uid[:-1])
                    if u not in seen:
                        seen.add(u); print("  [OK]  Tagg läst:", u)
                break
        time.sleep(0.1)
    if not seen:
        print("  [FEL] Ingen tagg lästes. Kontrollera att taggen är 13,56 MHz (MIFARE/NFC, t.ex. vita kortet/blå brickan som följde med RC522) – 125 kHz-taggar fungerar inte. Håll den platt mot antennen.")
except Exception as e:
    print("  [FEL]", e)
PY
)
systemctl start mediaspelare-rfid

echo "== Senaste loggrader från läsartjänsten"
journalctl -u mediaspelare-rfid -n 15 --no-pager | sed 's/^/  /'
