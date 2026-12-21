/*
 * Lexique de la carte des encombrants — explications des termes et des codes GPSEO.
 *
 * COMMENT METTRE À JOUR
 * - Quand on apprend ce que veut dire un code (« ? » sur la carte) : passer son
 *   `status` à "confirmé" (ou "déduit"), réécrire `text`, supprimer `hypothesis`,
 *   et noter la source dans `source`.
 * - Nouveau code GPSEO : la page le liste automatiquement dans « Codes à identifier »
 *   (et dans le journal : glossary.unlisted_codes). Ajouter alors une entrée ici.
 *
 * CHAMPS
 * - id        identifiant unique (sert aux liens « lex-<id> »)
 * - term      titre affiché dans le lexique
 * - category  rubrique du lexique
 * - kind      "type"    : type de logement (coll / indi)
 *             "name"    : nom de secteur (lettres, VF1, CV…)
 *             "variant" : précision ajoutée au secteur (BAV, QPV…)
 *             "term"    : mot de l'interface (pas un code GPSEO)
 * - codes     codes tels qu'ils apparaissent dans les données GPSEO (casse ignorée)
 * - display   texte court affiché sur les cartes de secteur (sinon : le code lisible)
 * - status    "confirmé" | "déduit" | "inconnu"  (inconnu = affiché avec « ? »)
 * - text      explication en langage simple
 * - hypothesis (inconnu seulement) piste non vérifiée
 * - source    d'où vient l'information
 */
window.GLOSSARY = {
  updated: "2026-12-21",
  categories: [
    "Comprendre la carte",
    "Types de logement",
    "Secteurs",
    "Précisions sur un secteur",
    "Codes à confirmer",
  ],
  entries: [
    // ---- Comprendre la carte ---------------------------------------------------
    {
      id: "encombrants",
      term: "Encombrants (ENC, OE)",
      category: "Comprendre la carte",
      kind: "term",
      codes: ["ENC", "OE"],
      status: "confirmé",
      text:
        "Objets volumineux de la maison qui ne rentrent pas dans la poubelle : meubles démontés, canapés, matelas, sommiers, ferraille… " +
        "La liste précise de ce qui est accepté ou refusé s’affiche après une recherche par adresse. " +
        "Dans les données GPSEO, les encombrants sont notés « ENC » ; les services s’appellent aussi « OE » (objets encombrants).",
      source: "API Publidata / GPSEO (noms des services « OE Collectifs », « OE Pavillons », listes accepté / refusé).",
    },
    {
      id: "secteur",
      term: "Secteur",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "déduit",
      text:
        "Partie d’une commune qui a son propre calendrier de collecte. Une commune peut avoir un seul secteur ou plusieurs dizaines. " +
        "Les secteurs dépendent de la rue et du type de logement. Pour être sûr du vôtre, cherchez votre adresse exacte (avec le numéro) en haut de la page.",
      source: "Structure des données GPSEO.",
    },
    {
      id: "creneau",
      term: "Collecte entre 05h et 12h",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "confirmé",
      text:
        "Plage horaire pendant laquelle le camion peut passer ce jour-là, d’après les données GPSEO. " +
        "Les consignes pour sortir vos objets (heure, emplacement) sont celles de GPSEO : vérifiez-les sur infos-dechets.gpseo.fr.",
      source: "Horaires des calendriers GPSEO.",
    },
    {
      id: "calendrier-communal",
      term: "Calendrier communal",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "confirmé",
      text:
        "La commune n’a pas de secteurs dans les données GPSEO : un seul calendrier, relevé sur un point de la commune. " +
        "Si votre rue suit un calendrier différent, la recherche par adresse donne le résultat exact.",
      source: "Fonctionnement de cette carte.",
    },
    {
      id: "adresse-uniquement",
      term: "Calendrier par adresse uniquement",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "confirmé",
      text:
        "Pour certaines communes, GPSEO ne donne un calendrier qu’à partir d’une adresse précise. " +
        "Saisissez votre adresse avec le numéro dans la recherche en haut de la page.",
      source: "Réponses de l’API Publidata pour ces communes.",
    },
    {
      id: "iris",
      term: "Zone IRIS",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "confirmé",
      text:
        "Découpage statistique officiel de l’INSEE (environ 2 000 habitants par zone). " +
        "Ici, il sert seulement à regrouper les exemples de rues. Son nom ne correspond pas toujours au nom que les habitants donnent à leur quartier.",
      source: "INSEE / IGN, Contours IRIS.",
    },
    {
      id: "code-gpseo",
      term: "Code GPSEO",
      category: "Comprendre la carte",
      kind: "term",
      codes: [],
      status: "confirmé",
      text:
        "Nom technique du secteur dans les données de GPSEO, affiché tel quel en petit sous chaque secteur. " +
        "Utile pour citer précisément votre secteur si vous contactez GPSEO.",
      source: "Données GPSEO.",
    },

    // ---- Types de logement -------------------------------------------------------
    {
      id: "coll",
      term: "Habitat collectif",
      category: "Types de logement",
      kind: "type",
      codes: ["coll"],
      display: "Habitat collectif",
      status: "déduit",
      text:
        "Appartements : immeubles, résidences, copropriétés, où plusieurs logements partagent le même bâtiment. " +
        "GPSEO leur donne souvent un calendrier différent de celui des maisons. Si vous habitez en appartement, regardez les secteurs « Habitat collectif ».",
      source: "Code « coll » des secteurs GPSEO (abréviation de « collectif »).",
    },
    {
      id: "indi",
      term: "Pavillons",
      category: "Types de logement",
      kind: "type",
      codes: ["indi"],
      display: "Pavillons",
      status: "déduit",
      text:
        "Maisons individuelles : un seul logement par bâtiment, avec ou sans jardin. " +
        "Si vous habitez une maison, regardez les secteurs « Pavillons ».",
      source: "Code « indi » des secteurs GPSEO (abréviation de « individuel »).",
    },

    // ---- Secteurs ----------------------------------------------------------------
    {
      id: "secteur-lettre",
      term: "Secteur A, B, C, D… (A1, A2, AB, C2…)",
      category: "Secteurs",
      kind: "name",
      codes: [],
      status: "déduit",
      text:
        "Les lettres sont simplement des noms que GPSEO donne aux différentes zones d’une commune. " +
        "Elles n’indiquent ni un ordre, ni une priorité, ni une qualité de quartier. " +
        "Un chiffre (A1, A2, C2) désigne une sous-partie ou une variante. Des lettres collées (AB, ABC) ou listées (« Secteurs A, B, C, D ») indiquent un secteur qui regroupe plusieurs zones. " +
        "Le « Secteur A » de deux communes différentes n’a aucun rapport.",
      source: "Analyse des noms de secteurs GPSEO.",
    },
    {
      id: "secteur-unique",
      term: "Secteur unique",
      category: "Secteurs",
      kind: "name",
      codes: [],
      status: "confirmé",
      text:
        "Libellé ajouté par cette carte (ce n’est pas un code GPSEO) : GPSEO ne donne pas de lettre à ce secteur. " +
        "En général, un seul calendrier s’applique alors à tout ce type de logement dans la commune (par exemple à toutes les maisons).",
      source: "Fonctionnement de cette carte.",
    },
    {
      id: "a-definir",
      term: "Secteur à définir",
      category: "Secteurs",
      kind: "variant",
      codes: ["à_définir"],
      display: "Secteur à définir",
      status: "déduit",
      text:
        "Nom utilisé tel quel par GPSEO (à Poissy) : le secteur n’avait pas encore de nom définitif quand les données ont été récupérées. " +
        "Les dates affichées sont bien celles fournies par GPSEO.",
      source: "Nom du secteur dans les données GPSEO.",
    },

    // ---- Précisions sur un secteur -------------------------------------------------
    {
      id: "bav",
      term: "Points d’apport volontaire (BAV)",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["BAV"],
      display: "points d’apport volontaire",
      status: "déduit",
      text:
        "BAV = « borne d’apport volontaire » : grands conteneurs, souvent enterrés, où les habitants déposent eux-mêmes certains déchets au lieu d’avoir des poubelles individuelles. " +
        "Un secteur marqué BAV regroupe probablement les adresses équipées de ces bornes ; leur calendrier d’encombrants peut différer du reste de la zone.",
      source: "Sigle courant de la gestion des déchets ; rôle exact chez GPSEO non confirmé.",
    },
    {
      id: "bav-verre-dv",
      term: "Bornes verre et déchets verts",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["BAV_VERRE&DV"],
      display: "bornes verre et déchets verts",
      status: "déduit",
      text: "Adresses équipées de bornes d’apport volontaire pour le verre et pour les déchets verts (voir « Points d’apport volontaire »).",
      source: "Code « BAV_VERRE&DV » (Verneuil-sur-Seine, Vernouillet).",
    },
    {
      id: "dv",
      term: "Avec déchets verts (DV)",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["DV", "avec_DV"],
      display: "avec déchets verts",
      status: "déduit",
      text:
        "DV = déchets verts (tonte, branchages, feuilles). « Avec déchets verts » distingue les adresses qui ont aussi une collecte de déchets verts. " +
        "GPSEO ne précise pas si cela change quelque chose pour les encombrants.",
      source: "Sigle utilisé par GPSEO (type de déchet « dv » dans l’API).",
    },
    {
      id: "bio",
      term: "Avec biodéchets",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["bio"],
      display: "avec biodéchets",
      status: "déduit",
      text: "Biodéchets = restes alimentaires collectés à part. Marque des adresses qui ont aussi cette collecte.",
      source: "Code « bio » des secteurs GPSEO.",
    },
    {
      id: "qpv",
      term: "Quartier prioritaire (QPV)",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["QPV"],
      display: "quartier prioritaire",
      status: "confirmé",
      text:
        "QPV = « quartier prioritaire de la politique de la ville », un classement officiel de l’État pour certains quartiers. " +
        "Le nom qui suit (Beauregard, ZAC Noë, Saint-Exupéry…) est le nom du quartier.",
      source: "Sigle officiel (Agence nationale de la cohésion des territoires).",
    },
    {
      id: "minibom",
      term: "Petites rues (mini-benne)",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["MiniBOM"],
      display: "petites rues (mini-benne)",
      status: "déduit",
      text:
        "BOM = « benne à ordures ménagères », le camion de collecte. « Mini BOM » désigne un petit camion, " +
        "utilisé probablement pour les rues trop étroites pour un camion normal (à Poissy).",
      source: "Sigle courant de la gestion des déchets.",
    },
    {
      id: "residence",
      term: "Résidence",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["Res"],
      display: "Résidence",
      status: "déduit",
      text: "Résidence nommée qui a son propre calendrier (par exemple la résidence Aristide Briand à Conflans-Sainte-Honorine).",
      source: "Code « Res_… » des secteurs GPSEO.",
    },
    {
      id: "lieu",
      term: "Nom de lieu",
      category: "Précisions sur un secteur",
      kind: "variant",
      codes: ["Ile_Derivation"],
      display: "Île de la Dérivation",
      status: "déduit",
      text: "Nom d’un quartier, d’une île ou d’une résidence ajouté au nom du secteur (par exemple l’Île de la Dérivation à Carrières-sous-Poissy).",
      source: "Noms des secteurs GPSEO.",
    },

    // ---- Codes à confirmer (affichés avec « ? ») ----------------------------------
    {
      id: "vf",
      term: "VF (VF1, VF2)",
      category: "Codes à confirmer",
      kind: "name",
      codes: ["VF", "VF1", "VF2"],
      status: "inconnu",
      text: "Secteurs d’habitat collectif qui n’existent qu’à Mantes-la-Jolie.",
      hypothesis: "Probablement « Val Fourré », le grand quartier de Mantes-la-Jolie. À confirmer auprès de GPSEO.",
      source: "",
    },
    {
      id: "cv",
      term: "CV",
      category: "Codes à confirmer",
      kind: "name",
      codes: ["CV"],
      status: "inconnu",
      text: "Secteur présent à Mantes-la-Jolie, Ecquevilly, Limay et Les Mureaux.",
      hypothesis: "Peut-être « centre-ville ».",
      source: "",
    },
    {
      id: "ve",
      term: "VE",
      category: "Codes à confirmer",
      kind: "name",
      codes: ["VE"],
      status: "inconnu",
      text: "Code très fréquent : c’est souvent le seul secteur de petites communes (Bouafle, Flins-sur-Seine, Médan, Nézel…).",
      hypothesis:
        "Peut-être « ville entière » (toute la commune). Mais VE apparaît aussi à côté de lettres (Mantes-la-Jolie « Secteur A · VE », Épône), ce qui ne colle pas avec cette idée.",
      source: "",
    },
    {
      id: "gdv",
      term: "GDV",
      category: "Codes à confirmer",
      kind: "name",
      codes: ["GDV"],
      status: "inconnu",
      text: "Secteur de pavillons à Vernouillet.",
      hypothesis: "Aucune piste fiable pour l’instant (nom de quartier ? lien avec les déchets verts « DV » ?).",
      source: "",
    },
    {
      id: "cpn",
      term: "CPN",
      category: "Codes à confirmer",
      kind: "variant",
      codes: ["CPN"],
      status: "inconnu",
      text: "Précision ajoutée au secteur F d’habitat collectif à Poissy.",
      hypothesis: "Aucune piste fiable pour l’instant (nom de résidence ou de quartier ?).",
      source: "",
    },
    {
      id: "mutualise-vss",
      term: "Mutualisé VSS",
      category: "Codes à confirmer",
      kind: "variant",
      codes: ["mutualisé_VSS"],
      display: "mutualisé VSS",
      status: "inconnu",
      text: "Secteur de pavillons à Vernouillet.",
      hypothesis: "VSS est le code de Verneuil-sur-Seine : probablement une tournée de collecte commune aux deux villes.",
      source: "",
    },
    {
      id: "sauf-oe-indi",
      term: "Sauf OE indi",
      category: "Codes à confirmer",
      kind: "variant",
      codes: ["sauf_OE_indi"],
      display: "sauf OE indi",
      status: "inconnu",
      text: "Précision d’un secteur d’habitat collectif à Triel-sur-Seine.",
      hypothesis: "« Sauf objets encombrants des pavillons » (OE = objets encombrants, indi = pavillons) : le secteur concernerait les immeubles mais pas les maisons de la zone.",
      source: "",
    },
    {
      id: "travaux",
      term: "Adhémar · Travaux T4 2026",
      category: "Codes à confirmer",
      kind: "variant",
      codes: ["Adhémar", "Travaux_T4_2026"],
      status: "inconnu",
      text: "Seul secteur connu pour Évecquemont.",
      hypothesis:
        "« Adhémar » serait un nom de rue ou de résidence, et « Travaux T4 2026 » des travaux au 4e trimestre 2026 : un calendrier temporaire pendant les travaux ?",
      source: "",
    },
  ],
};
