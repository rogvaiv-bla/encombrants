<div align="center">

# 🛋️ Encombrants GPSEO

**Quand passe la collecte des encombrants chez moi ?**<br>
Une carte simple des 73 communes de Grand Paris Seine & Oise (Yvelines)<br>
avec les prochaines dates officielles de ramassage des objets volumineux.

### 👉 [encombrants.vercel.app](https://encombrants.vercel.app)

<img src="harta%20html%20yvelines.png" alt="Carte des 73 communes de GPSEO, le long de la Seine" width="760">

</div>

---

## En deux mots

Les dates de collecte des encombrants existent, mais elles sont difficiles à trouver : elles varient selon la commune, le quartier et parfois la rue. Cette page les rassemble sur **une seule carte** :

1. **Cliquez sur votre commune**, et le calendrier de l'année s'affiche.
2. **Ou tapez votre adresse**, et vous obtenez les dates exactes de votre secteur, directement depuis la source officielle.

Les dates sont écrites en clair (« Mardi 12 janvier 2027 »), avec ce qui est accepté ou refusé à la collecte.

> ⚠️ **Site non officiel.** Ce projet n'a aucun lien avec GPSEO. Les données proviennent du service public d'information sur les déchets ([infos-dechets.gpseo.fr](https://infos-dechets.gpseo.fr)), qui reste la référence en cas de doute.

## Ce que fait la page

| | |
|---|---|
| 🗺️ **Carte interactive** | Les 73 communes, cliquables, du Mantois jusqu'à Conflans et Poissy. |
| 📍 **Recherche par adresse** | Le calendrier exact de votre rue, interrogé en direct. |
| 🏘️ **Secteurs expliqués** | Les grandes communes sont découpées en secteurs, chacun avec ses dates et des exemples de rues. |
| 📖 **Lexique** | « Habitat collectif », « secteur unique », « BAV »… chaque terme et code GPSEO est expliqué en français simple. Les codes encore incompris sont marqués **?**. |
| ✅ **Accepté / refusé** | La liste de ce que les agents emportent et de ce qu'il faut apporter en déchèterie. |

## D'où viennent les données

Tout vient de la même source que le site officiel de GPSEO : **l'API Publidata**, qui alimente le widget [infos-dechets.gpseo.fr](https://infos-dechets.gpseo.fr).

- **Calendrier par commune** : récupéré à l'avance par les scripts Python du projet, puis enregistré dans des fichiers statiques.
- **Recherche par adresse** : votre navigateur interroge **directement** l'API Publidata. Rien ne passe par un serveur à nous et rien n'est conservé.
- **Mise à jour** : chaque lundi, une tâche automatique (GitHub Actions) relit l'API et republie la carte si quelque chose a changé.

Les règles de l'année suivante sont souvent publiées tard par GPSEO (décembre ou janvier). La carte les affiche dès qu'elles apparaissent.

## Utiliser le projet en local

Il faut Python 3.12 ou plus récent.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```

Ouvrez ensuite **http://127.0.0.1:8000**. En local, un bouton **↻ Mettre à jour** apparaît en haut de la page pour relancer la récupération des données. `server.py` est réservé à un usage local et ne doit pas être exposé sur Internet.

Pour mettre à jour sans la page :

```bash
.venv/bin/python refresh_data.py            # calendriers
.venv/bin/python refresh_data.py --streets  # + exemples de rues
```

Chaque exécution est consignée dans `logs/pipeline.log`. Côté page, ajoutez `?debug=1` à l'adresse pour ouvrir le journal de diagnostic.

## Comment c'est construit

```
index.html                  la page : carte, recherche, panneau des dates, lexique
carte-yvelines.svg          la carte des 73 communes
glossary.js                 le lexique des termes et codes GPSEO
sector_catalog.js           calendriers par commune et par secteur   (généré)
sector_street_examples.js   exemples de rues pour chaque secteur      (généré)

refresh_data.py             lance toute la chaîne de mise à jour
publidata_schedule.py       lit les règles d'horaires de Publidata et calcule les dates
gpseo_encombrants_*.py      les étapes : collecte, reprise, secteurs, classement
build_sector_catalog.py     assemble le catalogue final
server.py                   petit serveur local avec le bouton de mise à jour
```

Aucun framework et aucune étape de compilation : du HTML, du CSS et du JavaScript côté page, du Python pour les données. Le site publié ne contient que les fichiers de la page (voir `.vercelignore`).

Les notes techniques détaillées (particularités de l'API, choix de conception, couverture commune par commune) sont dans [`CONTEXTE_PROIECT.md`](CONTEXTE_PROIECT.md).

## Remerciements

- **GPSEO** et **Publidata**, pour des données publiques ouvertes et bien structurées.
- Le projet communautaire [**Waste Collection Schedule**](https://github.com/mampfes/hacs_waste_collection_schedule) (Home Assistant), dont l'intégration Publidata a servi de point de départ pour comprendre l'API.
- **INSEE / IGN** pour les contours IRIS (Licence Ouverte), utilisés pour regrouper les rues par quartier.

---

<div align="center">
<sub>Fait avec soin pour les habitants de la vallée de la Seine · <a href="mentions-legales.html">Mentions légales</a></sub>
</div>
