# JUTJUB: YouTube menadžer u Claude Code-u

Sistem za **novi kanal samo na engleskom**: istraživanje niša, ideje, scenario, ceo Short sa glasom i titlovima, objava uz tvoje odobrenje i analitika. ŠPIJUNKA je zaključana i ovaj projekat ne može da objavljuje na njoj.

## Kako se koristi

Otvori Claude Code u ovom repou i piši normalno, na srpskom ili engleskom:

| Kažeš | Dobiješ |
|---|---|
| „Nađi najbolje Shorts niše sada“ | tabelu niša merenu istim filterima |
| „Analiziraj konkurenciju“ | njihove hitove u odnosu na njihov prosek i rupe na tržištu |
| „Daj mi 30 ideja“ | ocenjene ideje, bez ponavljanja, sa dokazom potražnje |
| „Napravi ceo video od 60 sekundi“ | scenario, slike, glas, muziku, titlove, naslovnu, opis i proveru kvaliteta |
| „Pripremi 7 dana sadržaja“ | prvo 7 scenarija na odobrenje, pa videe |
| „Zakaži ovaj za petak u 17h“ | tačan plan objave; ide gore tek kad kažeš da |
| „Analiziraj moje poslednje šortse“ | šta ponoviti, šta menjati, na kojoj rečenici ljudi odlaze |

## Šta je unutra

| Skill | Posao |
|---|---|
| `yt-manager` | prima širok zahtev i vodi dnevni tok |
| `yt-niche` | niše, trendovi, konkurencija |
| `yt-ideas` | banka ideja, hookovi, naslovi |
| `yt-studio` | scenario, promptovi, zvuk, render, provera |
| `yt-publish` | odobrenje, otpremanje, zakazivanje, plejliste |
| `yt-learn` | analitika i pouke za sledeći video |

Ispod je alat `python3 -m ytm` (`--help` za sve komande). Rezultati su u `reports/`, podaci u `data/`, videi u `packages/`.

## Podešavanje

**Radi odmah:** ElevenLabs (glas, muzika, efekti), vidIQ (istraživanje), praćenje konkurencije, render.

1. **Napravi novi kanal** na YouTube-u i otvori ga jednom u YouTube Studiju.
2. **YouTube API ključ** (besplatan): [console.cloud.google.com](https://console.cloud.google.com) > nov projekat > uključi „YouTube Data API v3“ > Credentials > Create credentials > API key, pa ga ograniči na taj API. U cloud okruženju ga sačuvaj kao network secret za `youtube.googleapis.com`, zaglavlje `X-Goog-Api-Key`. Na svom računaru: promenljiva `YOUTUBE_API_KEY`. Provera: `python3 -m ytm key`.
3. **Objavljivanje**, izaberi jedno:
   - *Publora* (najlakše): poveži novi kanal u Publori. Na tvom paketu ima mesta za još jedan.
   - *Zvanični API* (najbolje na svom računaru): u istom Google projektu uključi i „YouTube Analytics API“, na OAuth ekranu izaberi External i „In production“, napravi OAuth client tipa „TVs and Limited Input devices“, sačuvaj JSON kao `secrets/client.json`, pa `python3 -m ytm login`. U cloud sesiji `secrets/` nestaje kad se sesija ugasi.
4. **Upiši kanal** u `channel/config.json` (`channel_id`, `channel_name`). Claude to može umesto tebe.
5. **Analitika:** poveži novi kanal u Windsoru, ili izvezi CSV iz Studija.

Na svom računaru treba i `ffmpeg`, `pip install -r requirements.txt` i `ELEVENLABS_API_KEY`.

## Troškovi

| Servis | Šta troši | Napomena |
|---|---|---|
| ElevenLabs Creator | oko 1.260 kredita po videu (izmereno) | 106.383 preostalo 27.12.2026. |
| vidIQ | 5 kredita po pretrazi, 150 mesečno | nedeljni radar je ograničen na 20 |
| YouTube API | besplatno | 100 pretraga i 100 otpremanja dnevno |
| Publora Starter | 15 objava mesečno, 7 dana unapred | bez analitike |
| Slike | **usko grlo**, 7-10 po videu | vidi ispod |

**Slike:** Canva Free je stala posle 6 slika, a kvota se obnavlja 1. u mesecu. Preko vidIQ-a slika košta 12 i više kredita. ElevenLabs slike preko API-ja traže Pro paket. Google naplaćuje [oko 0,067 $ po slici od 1K](https://ai.google.dev/gemini-api/docs/pricing) za Gemini 3.1 Flash Image, bez besplatnog nivoa za API. Najjeftinije: sistem napiše `prompts.md`, a ti slike napraviš u alatu koji već imaš i ubaciš ih u `assets/`.

## Zaštita

- Objava traži tri koraka: plan, tvoje odobrenje baš tog fajla i teksta, otpremanje. Ako se išta promeni, odobrenje više ne važi.
- Pre svake izmene na pravom nalogu Claude Code traži klik, a zahtev ka ŠPIJUNKI odbija.
- Ključevi se ne čuvaju u repou, a Claude-u je zabranjeno da ih otvara.

## Ograničenja

- „Viewed vs. swiped away“ i povratni gledaoci postoje samo u YouTube Studiju; potreban je CSV izvoz.
- Radar preko vidIQ-a vidi samo uspešne videe. Tipičan rezultat niše pokazuje tek skeniranje sa YouTube API ključem.
- Objava preko pravog YouTube API-ja je testirana na lažnom serveru, ne na pravom kanalu, jer kanal još ne postoji.
- Zvuk je proveren merenjem i transkripcijom, ne slušanjem. Preslušaj video pre objave.

Pregled tuđih projekata i razlozi izbora: [docs/ecosystem.md](docs/ecosystem.md). Testovi: `python3 -m unittest discover -s tests`.
