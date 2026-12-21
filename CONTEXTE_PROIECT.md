# Contexte du projet Encombrants

_Mis à jour : 21/12/2026_

## Objectif

Une page web avec la **carte interactive des 73 communes de GPSEO** (Grand Paris Seine & Oise, Yvelines 78), qui affiche les **dates officielles de collecte des encombrants** du calendrier GPSEO. La carte est l'interface principale ; la recherche par adresse la complète. Les dates sont les jours officiels de ramassage, pas le moment où les habitants sortent leurs objets.

Site en ligne : **https://encombrants.vercel.app**

## Sources de données (les mises à jour futures en viennent aussi)

| Source | Ce qu'elle fournit | Comment on l'utilise |
|---|---|---|
| **API Publidata** — `https://api.publidata.io/v2` | Le back-end du widget officiel de GPSEO. `geocoder` (adresse → coordonnées + `address_id`) et `search` (services de collecte, `instances[]=1294` = GPSEO). | Toutes les données : les scripts Python (données statiques) et la page (recherche par adresse en direct). CORS ouvert, sans clé. |
| **GPSEO** — `https://infos-dechets.gpseo.fr`, `https://gpseo.fr` | Le site officiel ; le widget « infos déchets » repose sur Publidata. | Source de référence affichée aux utilisateurs. `gpseo.fr` refuse les requêtes automatisées (403), d'où une copie locale `Accueil _ GPSEO.html` + `Accueil _ GPSEO_files/` (conservée en local uniquement, hors dépôt). |
| **Intégration Home Assistant** — `hacs_waste_collection_schedule-master/` | Le code open source qui documente comment interroger Publidata : `custom_components/waste_collection_schedule/waste_collection_schedule/source/publidata_fr.py` et `doc/source/publidata_fr.md`. | Référence (non importée). Notre parseur est adapté de `publidata_fr.py`, avec les corrections ci-dessous. Utile pour comparer si Publidata modifie son API. |
| **IGN / INSEE — Contours IRIS** (WFS `data.geopf.fr`) | Les contours des zones IRIS. | Regroupement des exemples de rues par « quartiers » statistiques. |

### Particularités de l'API Publidata (découvertes en chemin)
- Les paramètres `lat`/`lon` reçoivent les coordonnées GeoJSON **dans l'ordre `[lon, lat]`** (c'est ce que fait Home Assistant, et c'est ce qui fonctionne).
- Chaque service possède `metas.sectorization` : `single` = le calendrier exact pour le point demandé ; `multiple` = service parent avec des sous-secteurs (`children`) pour tout le territoire GPSEO.
- Les enfants sectorisés sont nommés `Secteur ENC - MLV.indi.SectB - #144753 (règles)` ; le code à 3 lettres (`MLV`) identifie la commune, et les règles se trouvent uniquement dans le nom, séparées par `;`.
- Les horaires suivent une syntaxe de type OSM `opening_hours` : `Jan,Apr,Jul,Oct Mo[2] 05:00-12:00`, `2026 Jul 14 off`, `week 1-52/2 Th`, etc.
- `end_at` est respecté. Pour certains types de déchets (par ex. les ordures ménagères), GPSEO ne publie la règle de l'année suivante qu'en fin d'année ; d'ici là, l'API ne donne aucune date après le 31/12. Home Assistant ignore `end_at` et extrapole ; nous non.
- `metas.accepted_waste`, `metas.rejected_waste`, `metas.settings.requires_subscription` : affichés dans la page lors d'une recherche par adresse.

## Structure du projet

### La page web
- `index.html` : la page (HTML/CSS/JS, sans back-end, sans build). Elle charge `glossary.js`, `sector_catalog.js` et `sector_street_examples.js`. Elle contient aussi le portage JS du parseur d'horaires (`parseScheduleDates`).
- `carte-yvelines.svg` : la carte des 73 communes ; elle communique avec la page par `postMessage` (`commune-selected` / `commune-deselected` → page ; `select-commune` / `clear-selection` → carte).
- Lancement local : `.venv/bin/python server.py`, puis `http://127.0.0.1:8000`. Le serveur sert la page et active le bouton **↻ Mettre à jour** (à côté du titre), qui exécute `refresh_data.py` et affiche la progression. Avec `python3 -m http.server`, la page fonctionne mais sans le bouton (seule la date des données est visible).
- `server.py` est **réservé à un usage local** : il écoute sur `127.0.0.1` et n'accepte le lancement d'une mise à jour que depuis sa propre page (vérification de `Origin`). Il ne doit pas être exposé sur le réseau ni publié tel quel.

### Scripts Python (à lancer avec `.venv/bin/python`)
- `server.py` : serveur local : la page + `GET /api/refresh/status`, `POST /api/refresh` (exécute `refresh_data.py`, une seule exécution à la fois).
- `refresh_data.py` : **le point d'entrée** ; régénère toutes les données dans le bon ordre. `--streets` ajoute des exemples de rues pour les communes nouvellement rattachées.
- `publidata_schedule.py` : la bibliothèque d'analyse des horaires (`parse_schedule`, `compute_dates_in_range`).
- `gpseo_encombrants_batch.py` : interroge les 73 communes (au centre de chaque commune) → `gpseo_encombrants_summary.json`. Contient aussi la liste `COMMUNES` et les appels API communs.
- `gpseo_encombrants_retry_missing.py` : réessaie sur des points de rue pour les communes sans résultat `single`.
- `gpseo_encombrants_enrich_sectors.py` : repère les communes qui restent « adresse uniquement ».
- `build_sector_catalog.py` : le catalogue global des secteurs ENC + le rattachement commune → code → `sector_catalog.json/.js`.
- `build_sector_street_examples.py`, `group_sector_examples_by_iris.py` : exemples de rues par secteur, regroupés par IRIS → `sector_street_examples.json/.js`.
- `gpseo_encombrants_classification.py` : analyse (communes « mixtes » ou « sectorisées ») → `gpseo_encombrants_classification.json` ; non utilisé par la page.
- `test_publidata_gpseo.py` : test manuel sur une adresse (Mantes-la-Ville), affiche tous les types de déchets.

### Fichiers de données générés
- `gpseo_encombrants_summary.json` : le résultat brut par commune.
- `sector_catalog.json` / `.js` : ce qu'utilise la page : `communes` (nom + INSEE), `commune_codes`, `sectors_by_code`, `commune_schedules` (calendrier communal pour les communes sans secteurs).
- `sector_street_examples.json` / `.js` : exemples de rues par secteur.

### Documents de référence
- `Accueil _ GPSEO.html` + `Accueil _ GPSEO_files/` : la copie du site GPSEO (en local uniquement, exclue du dépôt par `.gitignore`).
- `harta yvelines.png`, `harta html yvelines.png`, `limay-quartier.webp` : images de référence pour la carte.

## Différences avec le code Home Assistant (`publidata_fr.py`)
1. Les dates sont calculées **au jour près**, et non à la date et l'heure près : les exceptions `off` suppriment réellement le jour. Dans le code d'origine, `exrule` exigeait exactement la même heure, donc les jours fériés n'étaient pas retirés.
2. La période couverte est un paramètre (aujourd'hui → 31 décembre de l'année suivante), et non « aujourd'hui + 365 jours ».
3. Les espaces dans les règles sont normalisés (`Tu  [3]`, `Jan, Apr`).
4. `end_at` est respecté (voir plus haut).

## Couverture actuelle (données du 21/12/2026, période du 21/12/2026 au 31/12/2027)
- 33 communes avec secteurs (code GPSEO), 31 avec un calendrier communal unique.
- 9 communes en adresse exacte uniquement (l'API ne fournit pas de calendrier à l'échelle de la commune) : Auffreville-Brasseuil, Follainville-Dennemont, Fontenay-St-Père, Gargenville, Guitrancourt, Jambville, Les Alluets-le-Roi, Meulan-en-Yvelines, Mézy-sur-Seine.
- Le code `GUR` (un secteur « VE ») n'est rattaché à aucune commune.

## Lexique (dictionnaire des termes)

- `glossary.js` contient tous les termes et codes GPSEO, expliqués en français simple. Chacun a un statut : `confirmé` (✔), `déduit` (≈, déduit des données) ou `inconnu` (affiché avec un **?**, accompagné d'une hypothèse non vérifiée).
- Dans la page : le bouton **📖 Lexique** (à côté du titre) ouvre le lexique, avec une recherche et la liste des communes où chaque code apparaît (calculée automatiquement à partir des données). Dans les cartes de secteur, le type de logement, le nom du secteur et les précisions sont cliquables et ouvrent l'explication ; les codes inconnus apparaissent avec un « ? ».
- Un nouveau code apparu dans les données GPSEO et absent de `glossary.js` s'affiche automatiquement dans le lexique sous « Codes à identifier » et dans le journal (`glossary.unlisted_codes`).
- **Quand on découvre la signification d'un code :** dans `glossary.js`, passer `status` à `"confirmé"`, réécrire `text`, supprimer `hypothesis` et compléter `source`.
- À confirmer actuellement : VF/VF1/VF2 (Val Fourré ?), CV (centre-ville ?), VE (ville entière ?), GDV, CPN, « mutualisé VSS », « sauf OE indi », « Adhémar · Travaux T4 2026 ».

## Journalisation et diagnostic

### La page web
- Journal en mémoire (les 500 derniers événements). Les avertissements et les erreurs apparaissent toujours dans la console du navigateur, avec le préfixe `[encombrants]`.
- `?debug=1` dans l'URL (par ex. `https://encombrants.vercel.app/?debug=1`) active le mode debug : tous les événements dans la console et le bouton **Journal** (en bas à gauche) avec *Copier / Télécharger / Vider*. Le choix est mémorisé dans le navigateur ; `?debug=0` le désactive.
- Depuis la console : `encLog.entries()`, `encLog.download()` (fichier JSON avec la version des données et le navigateur), `encLog.show()`.
- Événements : `app.start` (version des données), `data.expired` / `data.expiring_soon` / `data.stale`, `map.loaded` / `map.load_failed`, `commune.selected` (avec le mode : `sectors` / `commune_schedule` / `address_only`), `geocoder.results` (y compris les résultats filtrés hors GPSEO), `live.request` / `live.response` / `live.no_single_sector` / `live.no_dates_computed`, `schedule.unparsed_clause`, `*.http_error` / `*.network_error`, `js.error`, `js.unhandled_rejection`.

### Les scripts Python
- `pipeline_logging.py` : chaque script écrit dans `logs/pipeline.log` (rotatif, 5 × 2 Mo). Le fichier contient chaque appel HTTP (statut, durée, taille), les règles d'horaires illisibles, le rattachement communes → codes et les exceptions avec leur traceback.
- Toutes les lignes d'une exécution de `refresh_data.py` partagent le même identifiant d'exécution : `grep <run id> logs/pipeline.log`. À la fin, le script affiche cet identifiant et le chemin du journal.
- Par défaut, seuls les avertissements s'affichent dans la console ; `LOG_LEVEL=INFO` ou `LOG_LEVEL=DEBUG` en affiche davantage.
- Tous les appels HTTP passent par `http_get()` de `pipeline_logging.py` ; les nouveaux scripts doivent l'utiliser aussi.

## Publication en ligne (Vercel + GitHub)
- Adresse : **https://encombrants.vercel.app** (projet Vercel relié au dépôt GitHub `rogvaiv-bla/encombrants`, branche `main`).
- Site statique : `vercel.json` impose `"framework": null` (pas de détection Python) et Vercel ne publie **que** les fichiers de la liste autorisée de `.vercelignore` : `index.html`, `mentions-legales.html`, `carte-yvelines.svg`, `glossary.js`, `sector_catalog.js`, `sector_street_examples.js`, `vercel.json`. Les scripts, les journaux, la documentation et HACS ne sont pas publiés (vérifié : 404). Pour tout nouveau fichier de la page, l'ajouter aussi à `.vercelignore`.
- `vercel.json` : en-têtes de sécurité (une CSP qui n'autorise que `api.publidata.io` pour les requêtes externes) et fichiers de données sans cache, pour que les mises à jour apparaissent immédiatement. **Si la page se met à charger des ressources d'un autre domaine, il faut élargir la CSP.**
- En ligne, le bouton « ↻ Mettre à jour » n'apparaît pas (pas de `server.py`). La mise à jour passe par **GitHub Actions** (`.github/workflows/refresh-data.yml`) : chaque lundi à 05:00 UTC ou à la demande (Actions → « Mise à jour des données » → Run workflow). Le workflow exécute `refresh_data.py --streets`, commite les nouvelles données, puis Vercel republie automatiquement. Le journal de chaque exécution est disponible en artefact `pipeline-log`.
- `requirements.txt` : les dépendances du pipeline (`requests`, `python-dateutil`).
- `mentions-legales.html` : éditeur et contact renseignés.
- Le dépôt GitHub est **public**. La copie du site GPSEO (`Accueil _ GPSEO*`, leur contenu) et deux sources HACS contenant des clés d'API (dunedin/codc_govt_nz) sont dans `.gitignore` : elles restent uniquement en local, comme référence.

## Maintenance
- En ligne, la mise à jour est automatique (GitHub Actions, chaque semaine). En local : `refresh_data.py` ou le bouton de la page. Vérifier en janvier que les règles de la nouvelle année sont apparues.
- Les parseurs Python et JS doivent rester synchronisés (dernière vérification : dates identiques sur les 221 secteurs).

## Pistes ouvertes
- L'organisation du panneau pour les communes comptant beaucoup de secteurs (par ex. Poissy, 35 secteurs).
- Cœur d'Yvelines : analysé le 21/12/2026, voir la section ci-dessous. Non intégré.

## Cœur d'Yvelines (CCCY) — analyse du 21/12/2026
- Communauté de communes distincte : **31 communes, aucune en commun avec GPSEO** (au sud de GPSEO). Elle ne complète pas les données GPSEO ; elle pourrait seulement étendre la carte.
- **N'utilise pas Publidata.** Les données sont sur le site WordPress `https://www.coeur-yvelines.fr/environnement/calendriers-de-collecte-des-dechets/?commune=<1..31>` (HTML : des blocs `div.semaine`, avec un titre, une période et des jours cochés) et dans un PDF par commune. HACS propose un scraper pour cela : `hacs_waste_collection_schedule-master/.../source/coeur_yvelines_fr.py`.
- Encombrants, deux systèmes :
  - **7 communes à dates fixes, collecte en porte-à-porte** : Beynes (dernier mardi des mois pairs, 6 par an), Jouars-Pontchartrain, Neauphle-le-Château, Saint-Germain-de-la-Grange, Saulx-Marchais, Thiverval-Grignon, Villiers-Saint-Frédéric (1 à 2 dates par an). En dehors de ces dates : déchèterie de Villiers-Saint-Frédéric.
  - **24 communes sur rendez-vous en ligne** via `https://gided.fr/CCCY/GidedSECURE` : 6 m³ maximum par an et par logement, 2 passages maximum par an.
- Règles : sont acceptés les matelas, meubles, moquettes, plâtre, laine de verre ; sont refusés les gravats et les DEEE (déchets d'équipements électriques et électroniques), à déposer en déchèterie. Contact : dechets@cccy.fr.
- Au 21/12/2026, seul le « Calendrier 2026 » est publié ; la seule date à venir est celle de Beynes, le 29/12/2026. Le calendrier 2027 est à attendre (probablement en janvier).
- Attention au scraper HACS : face à un texte qu'il ne reconnaît pas, il génère une collecte **hebdomadaire toute l'année**. Pour les encombrants, cela produirait de fausses dates ; il ne faut pas le reprendre tel quel.
- La signification des codes marqués « ? » dans `glossary.js` reste à confirmer (idéalement directement auprès de GPSEO).
