#!/usr/bin/env python3
"""RC522 (SPI) -> Mediaspelare. Skickar en läsning när en tagg läggs på läsaren."""
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request

URL = os.environ.get("PLAYER_URL", "http://127.0.0.1")
TOKEN = os.environ.get("DEVICE_TOKEN", "")
GONE_AFTER = 1.5  # sekunder utan läsning innan taggen räknas som borttagen
CHIPS = {0x91: "v1.0", 0x92: "v2.0", 0x88: "klon", 0x12: "klon", 0xB2: "klon"}


def log(*a):
    print(*a, flush=True)


def post(path, body=None):
    req = urllib.request.Request(URL + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Device-Token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        log(f"Spelaren svarade {e.code} på {path}" + (" – fel DEVICE_TOKEN?" if e.code == 403 else ""))
    except Exception as e:
        log("Kunde inte nå spelaren:", e)
    return None


def open_reader():
    # lgpio (Trixie / Pi 5) creates notification pipes in its work dir; it must be writable
    wd = os.environ.get("LG_WD", "")
    if not (wd and os.path.isdir(wd) and os.access(wd, os.W_OK)):
        wd = tempfile.gettempdir()
    os.environ["LG_WD"] = wd
    os.chdir(wd)
    import RPi.GPIO as GPIO
    from mfrc522 import MFRC522
    GPIO.setwarnings(False)
    return MFRC522()


def chip_version(reader):
    v = reader.Read_MFRC522(0x37)
    return v, (None if v in (0x00, 0xFF) else f"0x{v:02X}")


def read_uid(reader):
    for mode in (reader.PICC_REQIDL, reader.PICC_REQALL):
        status, _ = reader.MFRC522_Request(mode)
        if status == reader.MI_OK:
            break
    else:
        return None
    status, uid = reader.MFRC522_Anticoll()
    if status != reader.MI_OK or not uid or len(uid) < 5:
        return None
    return "".join(f"{b:02X}" for b in uid[:-1])  # sista byten är kontrollsumma


def configure(reader):
    """Max antenna gain + antenna on; weak clone boards often need it."""
    if not hasattr(reader, "Write_MFRC522"):
        return None
    reader.Write_MFRC522(0x26, 0x70)  # RFCfgReg: RxGain 48 dB
    reader.AntennaOn()
    return (reader.Read_MFRC522(0x14) & 0x03) == 0x03  # TxControlReg: Tx1RFEn + Tx2RFEn


def run(reader):
    present, last_seen, last_hb, reads = None, 0.0, 0.0, 0
    last_read, last_init = time.monotonic(), time.monotonic()
    antenna = configure(reader)
    v, chip = chip_version(reader)
    log(f"RC522 chip-version: 0x{v:02X} ({CHIPS.get(v, 'okänd') if chip else 'ingen kontakt'}) · antenn {'på' if antenna else ('AV' if antenna is False else '?')}")
    while True:
        now = time.monotonic()
        uid = read_uid(reader)
        if uid:
            if uid != present:
                reads += 1
                log("Tagg:", uid, "->", post("/api/rfid/scan", {"uid": uid}))
                present = uid
            last_seen = last_read = now
        elif present and now - last_seen > GONE_AFTER:
            present = None
        if now - last_read > 60 and now - last_init > 60:
            if hasattr(reader, "MFRC522_Init"):
                reader.MFRC522_Init()  # soft re-init if nothing has been read for a while
            antenna = configure(reader)
            last_init = now
        if now - last_hb > 5:
            v, chip = chip_version(reader)
            if chip and antenna is False:
                antenna = configure(reader)
            err = None if chip else "RC522 svarar inte via SPI – kontrollera kablage (3.3V, SDA→24, SCK→23, MOSI→19, MISO→21, RST→22)"
            if chip and antenna is False:
                err = "RC522 svarar men antennen går inte att slå på – trasig modul eller för svag 3.3V-matning"
            if err:
                log(err)
            post("/api/rfid/heartbeat", {"chip": chip, "error": err, "reads": reads, "antenna": antenna})
            last_hb = now
        time.sleep(0.12)


def main():
    if not TOKEN:
        log("DEVICE_TOKEN saknas i miljön")
        sys.exit(1)
    while True:
        try:
            run(open_reader())
        except Exception as e:
            msg = f"Läsaren kunde inte startas: {e}"
            if not os.path.exists("/dev/spidev0.0") and "lgd-nfy" not in str(e):
                msg += " – /dev/spidev0.0 saknas: SPI är inte på (sudo raspi-config nonint do_spi 0 och starta om)"
            log(msg)
            post("/api/rfid/heartbeat", {"chip": None, "error": msg[:300], "reads": 0})
            time.sleep(5)


if __name__ == "__main__":
    main()
