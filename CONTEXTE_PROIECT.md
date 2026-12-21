# Contextul proiectului Encombrants

_Actualizat: 21.12.2026_

## Scop

O pagină web cu **harta interactivă a celor 73 de comune GPSEO** (Grand Paris Seine & Oise, Yvelines 78) care arată **datele oficiale de colectare „Encombrants”** din calendarul GPSEO. Harta e interfața principală; căutarea după adresă o completează. Datele sunt zile oficiale de colectare, nu momentul în care locuitorii scot obiectele. Interfața e în franceză; discuțiile despre proiect sunt în română.

## Surse de date (de aici vin și actualizările viitoare)

| Sursă | Ce oferă | Cum o folosim |
|---|---|---|
| **API Publidata** — `https://api.publidata.io/v2` | Backend-ul widget-ului oficial GPSEO. `geocoder` (adresă → coordonate + `address_id`) și `search` (servicii de colectare, `instances[]=1294` = GPSEO). | Toate datele: scripturile Python (date statice) și pagina (căutare live după adresă). CORS deschis, fără cheie. |
| **GPSEO** — `https://infos-dechets.gpseo.fr`, `https://gpseo.fr` | Site-ul oficial; widget-ul „infos déchets” e construit pe Publidata. | Sursa de referință afișată utilizatorilor. `gpseo.fr` refuză cererile automate (403), de aceea păstrăm copia locală `Accueil _ GPSEO.html` + `Accueil _ GPSEO_files/`. |
| **Integrarea Home Assistant** — `hacs_waste_collection_schedule-master/` | Codul open-source care documentează cum se interoghează Publidata: `custom_components/waste_collection_schedule/waste_collection_schedule/source/publidata_fr.py` și `doc/source/publidata_fr.md`. | Referință (nu e importată). Parserul nostru e adaptat din `publidata_fr.py`, cu corecturile de mai jos. Util de comparat dacă Publidata își schimbă API-ul. |
| **IGN / INSEE — Contours IRIS** (WFS `data.geopf.fr`) | Contururile zonelor IRIS. | Gruparea exemplelor de străzi pe „cartiere” statistice. |

### Particularități ale API-ului Publidata (aflate pe parcurs)
- Parametrii `lat`/`lon` primesc coordonatele GeoJSON **în ordinea `[lon, lat]`** (așa face și Home Assistant și așa funcționează).
- Fiecare serviciu are `metas.sectorization`: `single` = calendarul exact pentru punctul cerut; `multiple` = serviciu-părinte cu sub-sectoare (`children`) pentru tot teritoriul GPSEO.
- Copiii sectorizați au numele `Secteur ENC - MLV.indi.SectB - #144753 (reguli)`; codul de 3 litere (`MLV`) identifică comuna, iar regulile sunt doar în nume, separate prin `;`.
- Orarele sunt în sintaxă tip OSM `opening_hours`: `Jan,Apr,Jul,Oct Mo[2] 05:00-12:00`, `2026 Jul 14 off`, `week 1-52/2 Th` etc.
- `end_at` e respectat. Pentru unele tipuri de deșeuri (ex. ordures ménagères) GPSEO publică regula anului viitor abia spre sfârșitul anului, deci până atunci API-ul nu dă date după 31.12. Home Assistant ignoră `end_at` și extrapolează; noi nu.
- `metas.accepted_waste`, `metas.rejected_waste`, `metas.settings.requires_subscription` — afișate în pagină la căutarea după adresă.

## Structura proiectului

### Pagina web
- `index.html` — pagina (HTML/CSS/JS, fără backend, fără build). Încarcă `glossary.js`, `sector_catalog.js` și `sector_street_examples.js`. Conține și portarea JS a parserului de orar (`parseScheduleDates`).
- `carte-yvelines.svg` — harta celor 73 de comune; comunică cu pagina prin `postMessage` (`commune-selected` / `commune-deselected` → pagina; `select-commune` / `clear-selection` → harta).
- Pornire: `.venv/bin/python server.py`, apoi `http://127.0.0.1:8000`. Serverul servește pagina și activează butonul **↻ Mettre à jour** (lângă titlu), care rulează `refresh_data.py` și afișează progresul. Cu `python3 -m http.server` pagina funcționează, dar fără buton (se vede doar data datelor).
- `server.py` e **doar pentru uz local**: ascultă pe `127.0.0.1` și acceptă pornirea actualizării numai de la propria pagină (verifică `Origin`). Nu trebuie expus în rețea sau publicat așa cum e.

### Scripturi Python (rulează cu `.venv/bin/python`)
- `server.py` — server local: pagina + `GET /api/refresh/status`, `POST /api/refresh` (rulează `refresh_data.py`, o singură rulare odată).
- `refresh_data.py` — **punctul de intrare**: regenerează toate datele în ordinea corectă. `--streets` adaugă exemple de străzi pentru comunele nou mapate.
- `publidata_schedule.py` — biblioteca de parsare a orarelor (`parse_schedule`, `compute_dates_in_range`).
- `gpseo_encombrants_batch.py` — interoghează cele 73 de comune (centrul comunei) → `gpseo_encombrants_summary.json`. Conține și lista `COMMUNES` și apelurile API comune.
- `gpseo_encombrants_retry_missing.py` — reîncearcă pe puncte de stradă comunele fără rezultat `single`.
- `gpseo_encombrants_enrich_sectors.py` — notează comunele care rămân „doar pe adresă”.
- `build_sector_catalog.py` — catalogul global de sectoare ENC + maparea comună → cod → `sector_catalog.json/.js`.
- `build_sector_street_examples.py`, `group_sector_examples_by_iris.py` — exemple de străzi pe sector, grupate pe IRIS → `sector_street_examples.json/.js`.
- `gpseo_encombrants_classification.py` — analiză (comune „mixte” vs „sectorisé”) → `gpseo_encombrants_classification.json`; nu e folosit de pagină.
- `test_publidata_gpseo.py` — test manual pe o adresă (Mantes-la-Ville), afișează toate tipurile de deșeuri.

### Fișiere de date generate
- `gpseo_encombrants_summary.json` — rezultatul brut pe comune.
- `sector_catalog.json` / `.js` — ce folosește pagina: `communes` (nume + INSEE), `commune_codes`, `sectors_by_code`, `commune_schedules` (calendar comunal pentru comunele fără sectoare).
- `sector_street_examples.json` / `.js` — exemple de străzi pe sector.

### Materiale de referință
- `Accueil _ GPSEO.html` + `Accueil _ GPSEO_files/` — copia site-ului GPSEO.
- `harta yvelines.png`, `harta html yvelines.png`, `limay-quartier.webp` — imagini de referință pentru hartă.

## Diferențe față de codul Home Assistant (`publidata_fr.py`)
1. Datele se calculează pe **zi**, nu pe dată+oră: excepțiile `off` elimină efectiv ziua. Upstream, `exrule` cerea aceeași oră exactă, deci zilele libere nu erau eliminate.
2. Intervalul de date e un parametru (azi → 31 decembrie anul viitor), nu „azi + 365 de zile”.
3. Spațiile din reguli sunt normalizate (`Tu  [3]`, `Jan, Apr`).
4. `end_at` e respectat (vezi mai sus).

## Acoperire actuală (date din 21.12.2026, interval 21.12.2026 → 31.12.2027)
- 33 de comune cu sectoare (cod GPSEO), 31 cu calendar comunal unic.
- 9 comune doar pe adresă exactă (API-ul nu dă calendar la nivel de comună): Auffreville-Brasseuil, Follainville-Dennemont, Fontenay-St-Père, Gargenville, Guitrancourt, Jambville, Les Alluets-le-Roi, Meulan-en-Yvelines, Mézy-sur-Seine.
- Codul `GUR` (un sector „VE”) nu e legat de nicio comună.

## Lexic (dicționar de termeni)

- `glossary.js` conține toți termenii și codurile GPSEO explicate în franceză simplă. Fiecare are un statut: `confirmé` (✔), `déduit` (≈, dedus din date) sau `inconnu` (afișat cu **?**, cu o ipoteză neverificată).
- În pagină: butonul **📖 Lexique** (lângă titlu) deschide lexicul, cu căutare și cu comunele în care apare fiecare cod (calculate automat din date). În cardurile de sector, tipul de locuință, numele sectorului și precizările sunt clicabile și deschid explicația; codurile necunoscute apar cu „?”.
- Un cod nou apărut în datele GPSEO și absent din `glossary.js` apare automat în lexic la „Codes à identifier” și în jurnal (`glossary.unlisted_codes`).
- **Când afli ce înseamnă un cod:** în `glossary.js`, schimbă `status` în `"confirmé"`, rescrie `text`, șterge `hypothesis` și completează `source`.
- De confirmat acum: VF/VF1/VF2 (Val Fourré?), CV (centre-ville?), VE (ville entière?), GDV, CPN, „mutualisé VSS”, „sauf OE indi”, „Adhémar · Travaux T4 2026”.

## Logging și diagnostic

### Pagina web
- Jurnal în memorie (ultimele 500 de evenimente). Avertismentele și erorile apar mereu în consola browserului, cu prefixul `[encombrants]`.
- `?debug=1` în URL (de ex. `http://localhost:8000/?debug=1`) activează modul debug: toate evenimentele în consolă și butonul **Journal** (stânga jos) cu *Copier / Télécharger / Vider*. Alegerea e ținută minte în browser; `?debug=0` o dezactivează.
- Din consolă: `encLog.entries()`, `encLog.download()` (fișier JSON cu versiunea datelor și browserul), `encLog.show()`.
- Evenimente: `app.start` (versiunea datelor), `data.expired` / `data.expiring_soon` / `data.stale`, `map.loaded` / `map.load_failed`, `commune.selected` (cu modul: `sectors` / `commune_schedule` / `address_only`), `geocoder.results` (inclusiv rezultatele filtrate din afara GPSEO), `live.request` / `live.response` / `live.no_single_sector` / `live.no_dates_computed`, `schedule.unparsed_clause`, `*.http_error` / `*.network_error`, `js.error`, `js.unhandled_rejection`.

### Scripturile Python
- `pipeline_logging.py`: fiecare script scrie în `logs/pipeline.log` (rotativ, 5 × 2 MB). Fișierul conține fiecare apel HTTP (status, durată, mărime), regulile de orar care nu pot fi citite, maparea comune → coduri și excepțiile cu traceback.
- Toate liniile unei rulări `refresh_data.py` au același run id: `grep <run id> logs/pipeline.log`. La final, scriptul afișează run id-ul și calea jurnalului.
- În consolă apar implicit doar avertismentele; `LOG_LEVEL=INFO` sau `LOG_LEVEL=DEBUG` afișează mai mult.
- Apelurile HTTP trec toate prin `http_get()` din `pipeline_logging.py`; scripturile noi trebuie să-l folosească și ele.

## Publicare online (Vercel + GitHub)
- Site static: Vercel publică **doar** fișierele din allowlist-ul `.vercelignore`: `index.html`, `mentions-legales.html`, `carte-yvelines.svg`, `glossary.js`, `sector_catalog.js`, `sector_street_examples.js`, `vercel.json`. Scripturile, logurile, copia site-ului GPSEO și HACS nu sunt publicate. Pentru un fișier nou al paginii, adaugă-l și în `.vercelignore`.
- `vercel.json`: anteturi de securitate (CSP care permite doar `api.publidata.io` pentru cereri externe) și fișierele de date fără cache, ca actualizările să apară imediat. **Dacă pagina începe să încarce resurse din alt domeniu, CSP-ul trebuie extins.**
- Online, butonul „↻ Mettre à jour” nu apare (nu există `server.py`). Actualizarea se face prin **GitHub Actions** (`.github/workflows/refresh-data.yml`): în fiecare luni la 05:00 UTC sau manual (Actions → „Mise à jour des données” → Run workflow). Workflow-ul rulează `refresh_data.py --streets`, commitează datele noi, iar Vercel republică automat. Jurnalul fiecărei rulări e disponibil ca artefact `pipeline-log`.
- `requirements.txt`: dependențele pipeline-ului (`requests`, `python-dateutil`).
- `mentions-legales.html`: **de completat** editorul și contactul (marcate „À compléter”) înainte de publicare.
- Repo-ul GitHub e **public**. Copia site-ului GPSEO (`Accueil _ GPSEO*`, conținutul lor) și două surse HACS cu chei API (dunedin/codc_govt_nz) sunt în `.gitignore`: rămân doar local, ca referință.

## Întreținere
- Online, actualizarea e automată (GitHub Actions, săptămânal). Local: `refresh_data.py` sau butonul din pagină. Verifică în ianuarie că au apărut regulile noului an.
- Parserul Python și cel JS trebuie să rămână sincronizate (la ultima verificare: date identice pe toate cele 221 de sectoare).

## Direcții deschise
- Organizarea panoului pentru comunele cu multe sectoare (ex. Poissy, 35 de sectoare).
- Cœur d'Yvelines: analizat pe 21.12.2026, vezi secțiunea de mai jos. Nu e integrat.

## Cœur d'Yvelines (CCCY) — analiză 21.12.2026
- Comunitate de comune separată: **31 de comune, niciuna comună cu GPSEO** (la sud de GPSEO). Nu completează datele GPSEO; ar putea doar extinde harta.
- **Nu folosește Publidata.** Datele sunt pe site-ul WordPress `https://www.coeur-yvelines.fr/environnement/calendriers-de-collecte-des-dechets/?commune=<1..31>` (HTML: blocuri `div.semaine`, cu titlu, perioadă și zile bifate) și în câte un PDF pe comună. HACS are un scraper pentru asta: `hacs_waste_collection_schedule-master/.../source/coeur_yvelines_fr.py`.
- Encombrants, două sisteme:
  - **7 comune cu date fixe, colectare din poartă în poartă**: Beynes (ultima marți din lunile pare, 6 pe an), Jouars-Pontchartrain, Neauphle-le-Château, Saint-Germain-de-la-Grange, Saulx-Marchais, Thiverval-Grignon, Villiers-Saint-Frédéric (1–2 date pe an). În afara datelor: déchèterie de Villiers-Saint-Frédéric.
  - **24 de comune pe programare online** la `https://gided.fr/CCCY/GidedSECURE`: maximum 6 m³ pe an și pe locuință, maximum 2 treceri pe an.
- Reguli: acceptă saltele, mobilă, mochetă, ipsos, vată de sticlă; refuză moloz și DEEE (deșeuri electrice și electronice), care merg la déchèterie. Contact: dechets@cccy.fr.
- Pe 21.12.2026 e publicat doar „Calendrier 2026”; singura dată viitoare e Beynes, 29.12.2026. Calendarul 2027 trebuie așteptat (probabil în ianuarie).
- Atenție la scraperul HACS: pentru un text pe care nu-l recunoaște, generează colectare **săptămânală tot anul**. La encombrants asta ar produce date false; nu trebuie copiat așa.
- Semnificația codurilor marcate „?” în `glossary.js` trebuie confirmată (ideal direct cu GPSEO).
