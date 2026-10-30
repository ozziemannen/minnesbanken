# Mediaspelare för Raspberry Pi 3

RFID-styrd uppspelning av bildspel (med ljud och Ken Burns-effekter) eller video på
Raspberry Pi Touch Display (1280×720). Pi:n skapar ett eget wifi med captive portal till admin-sidan.

## Det här behövs
- Raspberry Pi 3 med **Raspberry Pi OS Bookworm Lite** (32- eller 64-bit)
- Raspberry Pi Touch Display (DSI)
- RC522 RFID-läsare (SPI) + taggar
- Högtalare i 3,5 mm-uttaget (eller HDMI)

## Koppling RC522 → Pi (fysiska pinnar)
| RC522 | Pi-pinne |
|-------|----------|
| SDA   | 24 (GPIO8 / CE0) |
| SCK   | 23 (GPIO11) |
| MOSI  | 19 (GPIO10) |
| MISO  | 21 (GPIO9) |
| GND   | 6 |
| RST   | 22 (GPIO25) |
| 3.3V  | 1 (**inte 5V**) |

## Installation
1. Flasha Bookworm Lite med Raspberry Pi Imager (ställ in användare och gärna SSH).
2. Kopiera hela projektmappen till Pi:n (t.ex. `scp -r mediaspelare pi@raspberrypi.local:`).
   Mappen `pi/www` innehåller den färdigbyggda admin-sidan.
3. Kör:
   ```bash
   cd ~/mediaspelare
   sudo SSID="Mediaspelare" WIFI_PASS="minst8tecken" ADMIN_PASS="admin1234" ./pi/install.sh
   sudo reboot
   ```
   Valfritt: `COUNTRY=SE` (wifi-land), `ROTATE=90|180|270|normal` (skärmrotation, se nedan).

> Obs: Pi:ns wifi används som accesspunkt. Installera via ethernet eller gör installationen
> innan du behöver wifi – efter omstart ersätts eventuellt tidigare wifi-anslutning av accesspunkten.

## Användning
- Anslut till wifi-nätet → admin-sidan öppnas automatiskt (annars `http://10.42.0.1/admin`).
- **Media**: ladda upp bilder, ljud och video. Stora bilder skalas automatiskt ner till max 2560×1440.
- **Uppspelningar**: bildspel (visningstid + Ken Burns per bild, crossfade, och om ljudet eller bilderna styr längden) eller video.
- **RFID-taggar**: "Läs in ny tagg" → håll taggen mot läsaren → namnge och koppla till en uppspelning.
- **Viloläge**: välj stillbild eller videoloop som visas när inget spelas.
- **Inställningar**: byt wifi-namn/lösenord och admin-lösenord, starta om spelare/Pi.

Regler: samma tagg under pågående uppspelning gör ingenting; en annan tagg avbryter och startar sin
uppspelning; samma tagg igen efter att uppspelningen är klar startar om den. En tagg som ligger kvar
på läsaren räknas bara en gång – lyft och lägg tillbaka för att starta om.

## Öppettider och klockan
Under **Viloläge → Öppettider** väljer du dagar och tider då skärmen ska vara tänd. Utanför öppettiderna
släcks skärmens bakgrundsbelysning, pågående uppspelning stoppas och taggar ignoreras (inlärning av nya
taggar fungerar fortfarande).

Pi 3 saknar batteriklocka och har inget internet. Varje gång du öppnar admin-sidan ställs därför Pi:ns
klocka efter mobilens tid. Efter ett strömavbrott kan klockan gå fel tills någon öppnat admin-sidan –
vill du slippa det, montera en RTC-modul (t.ex. DS3231).

## Skärmrotation
Touch Display 2 är stående (720×1280) från fabrik. Installationen roterar till liggande med
`ROTATE=90`. Blir bilden upp-och-ner: ändra till `270` i `/opt/mediaspelare/kiosk.conf` och kör
`sudo systemctl restart mediaspelare-kiosk`. Är skärmen redan liggande: `ROTATE=normal`.

## Ljud
Välj utgång med `sudo raspi-config` → System Options → Audio, och volym med `alsamixer`.

## Tips för Pi 3
- Video: H.264 MP4 i 720p ger jämnast uppspelning.
- Bilder: JPG fungerar bäst. Ken Burns körs med GPU-accelererade CSS-transformer.

## Felsökning
```bash
journalctl -u mediaspelare -f        # backend/admin
journalctl -u mediaspelare-rfid -f   # RFID-läsaren (visar varje tagg-ID)
journalctl -u mediaspelare-kiosk -f  # helskärmsspelaren
```
Data (databas `data.json` + mediafiler) ligger i `/opt/mediaspelare/data`.
Glömt admin-lösenordet? Ta bort raden `"password_hash"` i `data.json` och starta om
`mediaspelare` – då gäller `ADMIN_DEFAULT_PASSWORD` från `/opt/mediaspelare/backend/.env` igen.

## Uppdatera admin-sidan
Admin-sidan byggs med `cd frontend && REACT_APP_BACKEND_URL= yarn build` och kopieras till `pi/www`.
Kör sedan `install.sh` igen (inställningar och media behålls).
