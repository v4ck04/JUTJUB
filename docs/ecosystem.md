# Šta je pregledano i zašto

Stanje na dan 27.12.2026. Kod kandidata je pročitan i pretražen na opasne obrasce (izvršavanje skrivenog koda, čudni serveri). Ništa zlonamerno nije nađeno. Njihovi testovi **nisu** pokretani, jer je sigurnosno pravilo sesije to odbilo, pa ništa od njih nije ni instalirano.

| Projekat | Šta radi | Održavanje | Odluka |
|---|---|---|---|
| [pauling-ai/youtube-mcp-server](https://github.com/pauling-ai/youtube-mcp-server) | 40+ alata za YouTube Data, Analytics i Reporting API | MIT, 25 izmena, 6 autora, ima testove | Najbolji spoljni kandidat. Nije instaliran: nema odobrenje pre objave, ima alate za brisanje, prijava traži lokalni pregledač |
| [preetamvr1595/youtube-autopilot](https://github.com/preetamvr1595/youtube-autopilot) | 24 skilla i lokalna produkcija | MIT, 50 izmena, sve u decembru 2026. | Nije instaliran: imena se sudaraju sa skillovima koje već imaš |
| [anoun136/youtube-claude-skills](https://github.com/anoun136/youtube-claude-skills) | 15 skillova sa uputstvima | MIT, 5 izmena, sve u jednom danu | Nije instaliran: premlad, duplira postojeće |
| [AgriciDaniel/claude-youtube](https://github.com/AgriciDaniel/claude-youtube) | jedan skill sa 14 podskillova | MIT, 15 izmena, mart-decembar 2026. | Nije instaliran: preklapa se sa onim što već imaš |
| [hassancs91/claude-faceless-shorts-creator](https://github.com/hassancs91/claude-faceless-shorts-creator) | Shorts preko Remotiona, fal.ai i ElevenLabsa | MIT, 5 izmena, 134 MB | Nije instaliran: traži još jedan plaćeni servis |
| [PROAIWITHHAMZA/claude-code-youtube-skills](https://github.com/PROAIWITHHAMZA/claude-code-youtube-skills) | skup uputstava | MIT, 1 izmena | Nije instaliran: bez održavanja |
| [Jakeschincariol/youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) | `yt-script`, `yt-shorts`, `yt-retention`... | MIT, 1 izmena | **Već ga imaš** kao dodatke; koristi se za dugačke snimke i komentare |
| [zhuyansen/awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills) | spisak projekata | CC0, aktivan | Korišćen samo za pretragu |

yt-dlp radi, ali skida podatke mimo zvaničnog API-ja, pa je izostavljen zbog tvog pravila o zvaničnim putevima.

**Zaključak:** nijedan pregledani projekat ne spaja istraživanje, produkciju, odobravanje i analitiku. Zato je sistem u ovom repou napisan od nule, bez tuđeg koda, i oslanja se na naloge koje već imaš. Font Inter (`assets/fonts`) je pod licencom SIL OFL 1.1.

## Zvanične činjenice na kojima počiva

- [Kvota YouTube API-ja](https://developers.google.com/youtube/v3/determine_quota_cost): 100 otpremanja i 100 pretraga dnevno, 10.000 jedinica za ostalo. Podatak o „1.600 jedinica po videu“ je zastareo.
- [Istorija izmena API-ja](https://developers.google.com/youtube/v3/revision_history): ako se vidljivost ne navede, video postaje **javan**. Sistem je zato uvek navodi.
- [Pravila monetizacije](https://support.google.com/youtube/answer/1311392): masovni, šablonski sadržaj se ne monetizuje; originalan lik i priča uz pomoć AI alata mogu. Zato provera scenarija odbija priču previše sličnu prethodnoj.
