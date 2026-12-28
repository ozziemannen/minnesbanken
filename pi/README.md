# Mediaspelare för Raspberry Pi 3, 4 och 5

RFID-styrd uppspelning av bildspel (med ljud och Ken Burns-effekter) eller video på
Raspberry Pi Touch Display (1280×720). Pi:n skapar ett eget wifi med captive portal till admin-sidan.

## Det här behövs
- Raspberry Pi 3, 4 eller 5 med **Raspberry Pi OS Lite – Bookworm eller Trixie** (64-bit rekommenderas; Pi 5 kräver 64-bit)
- Raspberry Pi Touch Display (DSI)
- RC522 RFID-läsare (SPI) + taggar
- Högtalare i 3,5 mm-uttaget (Pi 3/4), via HDMI eller USB-ljudkort (Pi 5)

Installationsskriptet känner själv av vilken modell det är och installerar rätt delar.

## Raspberry Pi 4 och 5
| | Pi 3 | Pi 4 | Pi 5 |
|---|---|---|---|
| Installation | samma skript | samma skript | samma skript (väljer `rpi-lgpio` för RFID automatiskt) |
| RC522-koppling | pinnarna nedan | samma | samma |
| Ljud | 3,5 mm / HDMI | 3,5 mm / HDMI | **inget 3,5 mm** – HDMI, USB-ljudkort eller I2S-DAC |
| Skärmkabel | standard | standard | **smal 22-pinnars DSI-kabel** (följer med Touch Display 2) |
| Video | konverteras automatiskt till 720p – långsamt, 4K kan kräva för mycket minne | konverteras automatiskt | konverteras automatiskt, snabbast |
| Nätaggregat | 2,5 A | 3 A USB-C | 27 W USB-C (officiellt) |

Säkerhetskopior fungerar mellan alla modeller – byt Pi genom att ladda ner en kopia på den gamla,
installera på den nya och återställa under **Inställningar → Säkerhetskopia**.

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
   Valfritt: `COUNTRY=SE` (wifi-land), `ROTATE=90|180|270|normal` (skärmrotation, se nedan),
   `KEEP_TOUCH=0` (stäng av pekskärmen helt – då fungerar inte heller zoom med fingrarna).

> Får du felet `env: 'bash\r': No such file or directory` har filerna fått Windows-radslut på vägen
> (t.ex. via en Windows-dator eller Git med autocrlf). Rätta det på Pi:n med
> `sed -i 's/\r$//' pi/*.sh` och kör installationen igen.

> Obs: Pi:ns wifi används som accesspunkt. Installera via ethernet eller gör installationen
> innan du behöver wifi – efter omstart ersätts eventuellt tidigare wifi-anslutning av accesspunkten.

## Användning
- Anslut till wifi-nätet → admin-sidan öppnas automatiskt (annars `http://10.42.0.1/admin`).
- **Media**: ladda upp bilder, ljud och video. Stora bilder skalas automatiskt ner till max 2560×1440,
  iPhone-bilder i HEIC-format görs om till JPG,
  och filmer konverteras automatiskt till skärmens format (se nedan).
- **Uppspelningar**: bildspel (visningstid + Ken Burns per bild, crossfade, och om ljudet eller bilderna styr längden) eller video.
- **RFID-taggar**: "Läs in ny tagg" → håll taggen mot läsaren → namnge och koppla till en uppspelning.
- **Viloläge**: välj stillbild eller videoloop som visas när inget spelas.
- **Inställningar**: byt wifi-namn/lösenord och admin-lösenord, starta om spelare/Pi.

Regler: samma tagg under pågående uppspelning gör ingenting; en annan tagg avbryter och startar sin
uppspelning; samma tagg igen efter att uppspelningen är klar startar om den. En tagg som ligger kvar
på läsaren räknas bara en gång – lyft och lägg tillbaka för att starta om.

## Zoom med fingrarna
I en uppspelning kan du kryssa i **Tillåt zoom** för enstaka bilder. Besökaren kan då nypa med två
fingrar för att zooma (upp till 4×) och dra med ett finger för att flytta den inzoomade bilden.
Kryssa även i **Visa zoomsymbol** om en liten symbol uppe i bildens högra hörn ska visa besökaren
att bilden går att zooma.
Zoomen nollställs varje gång nästa bild visas. Pausbilden och filmer går aldrig att zooma, och
bilder utan kryss reagerar inte på tryck. Kräver att pekskärmen är på (standard).

## Öppettider och klockan
Under **Viloläge → Öppettider** väljer du dagar och tider då skärmen ska vara tänd. Utanför öppettiderna
släcks skärmens bakgrundsbelysning, pågående uppspelning stoppas och taggar ignoreras (inlärning av nya
taggar fungerar fortfarande).

Pi:n har inget internet. Varje gång du öppnar admin-sidan ställs därför Pi:ns klocka efter mobilens
tid. Pi 3 och 4 saknar batteriklocka, så efter ett strömavbrott kan klockan gå fel tills någon öppnat
admin-sidan – vill du slippa det, montera en RTC-modul (t.ex. DS3231). Pi 5 har en inbyggd klocka:
anslut det officiella RTC-batteriet så håller den tiden även utan ström.

## Skärmrotation
Touch Display 2 är stående (720×1280) från fabrik. Installationen roterar till liggande med
`ROTATE=90`. Blir bilden upp-och-ner: ändra till `270` i `/opt/mediaspelare/kiosk.conf` och kör
`sudo systemctl restart mediaspelare-kiosk`. Är skärmen redan liggande: `ROTATE=normal`.

## Extra skärm via HDMI (spegling)
Ansluter du en HDMI-skärm visar den automatiskt samma bild som den inbyggda skärmen – även om den
kopplas in under drift (inom några sekunder). HDMI-skärmen ställs i samma upplösning som
huvudskärmen (1280×720) om den stöder det, annars skalas bilden. Rotationen (`ROTATE`) gäller bara
den inbyggda skärmen. Finns ingen DSI-skärm används HDMI-skärmen som huvudskärm.

Schemalagd släckning (öppettider) släcker bara den inbyggda skärmens bakgrundsbelysning.
På Pi 3 kan två skärmar ge hackigare Ken Burns-effekter.

## Automatisk konvertering av film
Filmer som laddas upp (t.ex. 4K eller 1080p direkt från en telefon) görs om i bakgrunden till det
skärmen spelar bäst: H.264, högst 1280×720, högst 30 bilder/s, AAC-ljud, MP4. Stående filmer blir
720×1280, HDR-film (iPhone/Dolby Vision, HDR10) räknas om till vanliga färger, och filmer som redan
är i rätt format lämnas orörda. Under **Media** visas hur långt konverteringen kommit.

- **Originalet sparas** bredvid den konverterade filen och följer med i säkerhetskopian. Det tar
  plats: en minut 4K från en telefon är ofta 200–400 MB. Ledigt utrymme visas under Inställningar.
  Raderar du filmen under Media tas båda filerna bort.
- **Pausas vid uppspelning**: konverteringen står still medan skärmen spelar något för en besökare
  och fortsätter när skärmen är i viloläge. Efter en omstart börjar en avbruten konvertering om.
- **Pausbild och vilofilm** räknas inte som uppspelning, så konverteringen pågår medan de visas.
  Den körs med lägsta prioritet, men på Pi 3 kan en vilofilm ändå hacka under tiden.
- **Fram till att den är klar** spelas originalet, om skärmen alls klarar det (4K och HDR gör det
  oftast inte). Vänta med att visa filmen tills det står "Konverterad".
- **Befintliga filmer** konverteras automatiskt, en i taget, första gången Pi:n startar efter
  uppdateringen. **Konvertera om** gör en ny konvertering från originalet.
- **Tidsåtgång** (grov uppskattning, inte uppmätt på en Pi): på Pi 3 ungefär 3–10 gånger filmens
  längd för 1080p och 20–30 gånger för 4K. Pi 4 är ungefär dubbelt så snabb och Pi 5 ungefär sex
  gånger så snabb. Pi:n blir varm under tiden.
- **Minne**: 1080p behöver cirka 200–300 MB ledigt minne, 4K cirka 300 MB och 4K HDR cirka 500 MB.
  Räcker inte minnet (troligt för 4K HDR på Pi 3 med 1 GB) startar konverteringen inte, och det står
  varför under Media. Spela då in i 1080p, eller konvertera filmen på en dator först.

## Ljud
Välj utgång med `sudo raspi-config` → System Options → Audio, och volym med `alsamixer`.

## Prestandatips
- Video: konverteras automatiskt till H.264 MP4 i 720p, som ger jämnast uppspelning.
- Bilder: JPG fungerar bäst. Ken Burns körs med GPU-accelererade CSS-transformer.
- HEIC/HEIF (iPhone): görs om till JPG vid uppladdningen (max 2560×1440), vilket tar några sekunder
  per bild på en Pi 3. HEIC-originalet sparas inte. Kräver paketet `libheif-examples`, som `install.sh`
  hämtar när Pi:n har internet – annars står det i slutet av installationen att det saknas.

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
