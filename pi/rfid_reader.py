#!/usr/bin/env python3
"""RC522 (SPI) -> Mediaspelare. Skickar en läsning när en tagg läggs på läsaren."""
import json
import os
import time
import urllib.request

from mfrc522 import MFRC522

URL = os.environ.get("PLAYER_URL", "http://127.0.0.1")
TOKEN = os.environ["DEVICE_TOKEN"]
GONE_AFTER = 1.5  # sekunder utan läsning innan taggen räknas som borttagen


def post(path, body=None):
    req = urllib.request.Request(URL + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Device-Token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.load(r)
    except Exception as e:
        print("Kunde inte nå spelaren:", e, flush=True)
        return None


def read_uid(reader):
    status, _ = reader.MFRC522_Request(reader.PICC_REQALL)
    if status != reader.MI_OK:
        return None
    status, uid = reader.MFRC522_Anticoll()
    if status != reader.MI_OK or not uid:
        return None
    return "".join(f"{b:02X}" for b in uid[:-1])  # sista byten är kontrollsumma


def main():
    reader = MFRC522()
    present, last_seen, last_hb = None, 0.0, 0.0
    print("RFID-läsare startad", flush=True)
    while True:
        now = time.monotonic()
        uid = read_uid(reader)
        if uid:
            if uid != present:
                print("Tagg:", uid, "->", post("/api/rfid/scan", {"uid": uid}), flush=True)
                present = uid
            last_seen = now
        elif present and now - last_seen > GONE_AFTER:
            present = None
        if now - last_hb > 5:
            version = reader.Read_MFRC522(0x37)
            if version not in (0x00, 0xFF):
                post("/api/rfid/heartbeat")
            else:
                print("Ingen RC522 hittad – kontrollera kablage och att SPI är på", flush=True)
            last_hb = now
        time.sleep(0.15)


if __name__ == "__main__":
    main()
