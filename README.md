# Sun Fast 3300 · AIS Race / E1001 virtuel

Prototype PC en Python pour tester un afficheur AIS de régate avec le
Seeed Studio reTerminal E1001. L'interface s'ouvre dans le navigateur et
représente l'écran en **800 × 480 pixels**, en noir et blanc. Six concurrents
simulés évoluent autour du Sun Fast 3300. Aucun matériel AIS ou e-paper
n'est requis.

## Démarrer

Python 3.10+ et un navigateur sont nécessaires. Sur ce PC, `run.cmd` utilise le
Python fourni avec Codex s'il est présent, sinon une installation `python`
du système. Il n'y a aucune dépendance tierce à installer.

```powershell
cd C:\Users\chris\Documents\GitHub\sunfast3300_epaper
.\run.cmd
```

La page affiche la Liste au départ, à `http://127.0.0.1:8765/`. Si le
navigateur ne s'ouvre pas automatiquement, ouvrir cette adresse. Arrêter le
simulateur avec Ctrl+C dans le terminal. Une installation editable est aussi
possible avec `python -m pip install -e .` sur un autre ordinateur.

### Choisir les concurrents

Sous l'écran, entrer un **MMSI à 9 chiffres** puis cliquer sur **Ajouter**.
On peut aussi cliquer sur un bateau dans la liste des MMSI détectés par le
simulateur. Cliquer sur **Retirer** pour arrêter de le suivre. L'afficheur et
le JSON `/snapshot` ne contiennent que les MMSI surveillés; notre bateau
reste toujours présent comme référence. Une liste vide affiche « Aucune cible
surveillée ». Les choix sont conservés dans
`config/watchlist.json` et repris au prochain lancement. On peut également
modifier ce fichier avant de démarrer le simulateur.

| Commande | Effet |
| --- | --- |
| Flèche gauche / bouton gauche en bas | Vue précédente |
| Flèche droite / bouton droit en bas | Vue suivante |
| Entrée, Espace / bouton central | Concurrent suivant |

Les vues sont **Liste**, **Graphiques** (écart avec la cible sur
les cinq dernières minutes) et **Détail**. Les trois zones en bas de fenêtre
simulent les trois boutons physiques. Le temps simulé peut être accéléré :

L'afficheur privilégie la lecture rapide en mer : fond blanc, texte noir,
valeurs essentielles en caractères gras et flèches de direction relative
au COG actuel. La Liste montre trois concurrents à la fois, avec leur écart SOG et COG par rapport à nos moyennes sur 30 minutes. Le bouton central passe aux autres cibles.

```powershell
.\run.cmd --speed 10
```

### Frise des quarts

La frise est disponible dans le simulateur navigateur et dans le firmware
AIS Wi-Fi de l'E1001, avec le même planning envoyé par le PC.

Le bas de l'écran réserve **800 × 176 pixels** aux cinq équipiers. La règle
montre les 30 dernières minutes et les quatre prochaines heures ; le trait
« maintenant » reste fixe, et la frise avance par pas de cinq minutes.
Actif est noir, Standby hachuré et Repos blanc bordé de noir. Les heures
Iridium réelles sont marquées sur la règle lorsqu'elles entrent dans la
fenêtre. L'alerte Iridium à acquitter continue d'utiliser les horaires réels.

Sous le simulateur, saisir pour chaque créneau l'équipier, son état et les
dates/heures locales de début et de fin. Le planning est enregistré dans
`config/crew.json`. Le planning Sydney–Hobart 2026 est maintenant chargé.
La frise apparaît du 26 décembre à 16 h au 31 décembre à 16 h, heure locale
UTC+11. Hors de cette période, aucun créneau fictif n'est affiché. Le bouton
« Actualiser le faux planning » permet toujours un aperçu autour de l'heure
actuelle ; il remplace alors le planning enregistré, à restaurer depuis
`config/quarts_sydney_hobart_2026.json` avant le départ.

Pour préserver la lisibilité AIS, la Liste montre trois bateaux à la fois
quand la frise est visible ; le bouton central fait défiler les autres.

### Police et présentation AIS

Le simulateur charge localement **Terminus Bold** ; le firmware embarque
les bitmaps de cette même police. L'écran suit la maquette
fournie : heure et nos moyennes sur fond noir, météo sur une ligne, puis trois
grandes lignes de bateaux. Pour chaque cible, le nombre près de la SOG est
`SOG cible − SOG nous` ; celui près du COG est la différence angulaire
la plus courte entre les deux COG moyens sur 30 minutes.

Police : Terminus Bold, créée par Dimitar Toshkov Zhekov, distribuée sous
[SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/).
La version web provient du [dépôt retro-fonts](https://github.com/haabe/retro-fonts/blob/main/SOURCES.md).

### Bandeau horaire et météo

Chaque vue affiche l'heure locale du PC, l'heure UTC et le temps estimé avant
les prochains fichiers **ECMWF IFS**, **GFS** et **AIFS**. Le suffixe `00Z`,
`06Z`, `12Z` ou `18Z` désigne le cycle du modèle, pas l'heure de
publication. Les compteurs suivent l'heure réelle, même avec `--speed 10`.
Ils fonctionnent hors ligne.

Les heures sont **indicatives** : le programme ne vérifie pas si les fichiers
ont effectivement été publiés ou téléchargés. Elles sont basées sur la fin
prévue de la diffusion ECMWF pour IFS, le début prévu pour AIFS, et la moyenne
sur 30 jours du début des premiers produits GFS. Une panne, un retard de
production ou un délai chez un fournisseur de GRIB peut décaler l'arrivée.
La liste et les sources se trouvent dans `src/ais_race/weather.py` :

- [horaires de diffusion ECMWF](https://confluence.ecmwf.int/spaces/DAC/pages/272310483/Dissemination%2Bschedule) ;
- [règles de disponibilité des données ouvertes ECMWF](https://www.ecmwf.int/en/forecasts/datasets/open-data) ;
- [état et moyennes de production NOAA/NCEP](https://www.nco.ncep.noaa.gov/pmb/nwprod/prodstat/).

Pour tester le calcul sans interface :

```powershell
.\run.cmd --headless 300 > snapshot.json
.\run.cmd --test
```

Pendant que le simulateur tourne, le dernier état est aussi accessible à
`http://127.0.0.1:8765/snapshot`. Option `--port N` pour changer le port.
Le serveur navigateur n'écoute que sur l'ordinateur local. L'option
`--device-port 8767` ouvre un flux distinct en lecture seule, protégé par
un jeton, pour l'E1001 sur le réseau Wi-Fi. Une fenêtre Tkinter alternative
est disponible avec `--tk` si l'installation Python contient Tcl/Tk;
`--tk --no-server` désactive alors le serveur.

## Architecture

```text
AIS simulé (simulator.py) ─┐
                           ├─> observations ─> RaceEngine (core.py)
Futur AIS réel / NMEA 2000 ┘                         │
                                                   snapshot JSON v1
                                                      └─> HTTP local (server.py)
                                                               ├─> écran navigateur (display.html)
                                                               ├─> UI Tk optionnelle (ui.py)
                                                               └─> ESP32-S3 / E1001 (diagnostic préparé)
```

Le moteur dans `core.py` n'importe ni Tkinter, ni le simulateur, ni le serveur.
Un futur lecteur AIS réel pourra fournir les mêmes `Observation` à
`RaceEngine.ingest`. L'affichage et le futur firmware doivent lire le même
snapshot. Le firmware AIS Wi-Fi est compilé et installé sur l'E1001 ;
`firmware-e1001/README.md` décrit le raccordement au PC.

Le filtre dans `watchlist.py` sélectionne les observations concurrentes
avant leur entrée dans le moteur. Chaque observation contient MMSI, nom,
latitude, longitude, SOG en nœuds,
COG en degrés vrais et temps en secondes croissantes. Le moteur conserve
30 minutes d'historique par défaut et calcule pour chaque concurrent :

- distance et relèvement vrais depuis notre bateau ;
- SOG moyenne et COG moyenne circulaire sur 30 s, 2 min, 5 min et 30 min ;
- gain/perte en mètres sur les mêmes horizons : valeur positive si l'écart se réduit ;
- CPA en milles nautiques et TCPA en minutes, à vitesses et routes constantes ;
- historique horodaté des écarts, utilisé par le graphique.

Avant qu'un horizon complet soit disponible, les moyennes portent sur les
échantillons déjà reçus et le gain est affiché à zéro. Le calcul CPA/TCPA est
une projection locale simplifiée pour des bateaux proches, pas une alarme
anticollision certifiée. Les cibles sans observation depuis plus de 180 s ne
sont plus affichées.

Le JSON porte `schema: 1`, `timestamp`, `own`, `targets`, `weather` et `units`.
Les clés des horizons (`30`, `120`, `300`, `1800`) deviennent des chaînes en JSON.
La Liste montre la distance en NM, le nom et les moyennes SOG/COG sur 30 min.
La flèche indique la direction du concurrent par rapport à notre COG actuel
(0° vers le haut, 90° vers la droite). Notre SOG/COG moyens sur 30 min
sont affichés en haut à droite. Faute de cap compas dans les données,
le COG sert de référence à la flèche.
Le rafraîchissement de l'interface est d'une seconde; un vrai écran e-paper
devra limiter les rafraîchissements selon les caractéristiques du matériel.
La clé `weather` contient, pour chaque modèle, le cycle UTC et l'heure
estimée au format ISO 8601.

## Dépôt

Le dépôt local Git est la source de vérité. Aucun commit ou push n'est nécessaire
pour lancer le prototype. Les données de démonstration sont générées par le code;
aucun fichier AIS externe n'est stocké.


## Quarts et vacations Iridium

Ouvrir l'afficheur local dans le navigateur (par défaut http://127.0.0.1:8765/)
puis utiliser la section « Équipage et vacations Iridium ». Les cinq équipiers
sont Noa, Charlotte, David, Mathieu et Christophe. Saisir les créneaux datés
Actif, Standby ou Off ; `config/crew.json` conserve le planning. Le bandeau
inférieur de 176 pixels affiche cinq lignes, de maintenant moins 30 minutes
à maintenant plus quatre heures. Le repère du présent reste fixe et la frise
avance par pas de cinq minutes. Actif : noir ; Standby : hachures ; Off : blanc.
Un message signale une période sans créneau, y compris si le planning est ancien.

« Actualiser le faux planning » crée des créneaux autour de l'heure actuelle.
La mention DEMO AIS et le repère IR EX identifient l'aperçu. Ce repère d'exemple
ne déclenche pas de rappel : les vacations réelles restent aux heures configurées.

Les heures Iridium initiales sont 06:35 et 18:35 en heure locale du bord,
modifiables dans la même section. L'écran affiche en permanence l'heure et le compte à rebours de la prochaine
vacation. À l'heure prévue, « IRIDIUM » occupe la zone centrale jusqu'à
un appui court sur le bouton central de l'E1001. Cet acquittement est mémorisé
sur l'appareil ; le simulateur garde le sien dans le navigateur. Il confirme
que le rappel a été vu, pas que le message a été transmis.
La configuration horaire de l'E1001 utilise `LOCAL_UTC_OFFSET_HOURS` dans
`firmware-e1001/ais_live/wifi_config.h` (actuellement +11). Vérifier ce
décalage si le bateau change de fuseau horaire.

## Lisibilité sur l'E1001

Le simulateur et le firmware utilisent Terminus Bold, en noir et blanc :
64 px pour les heures locale/UTC, nos moyennes sur 30 min et Iridium ; 24 px
pour la météo ; trois lignes AIS de 72 px ; 176 px pour les cinq quarts.
Les noms occupent au besoin deux lignes. Les écarts SOG/COG sont affichés
à côté de leur valeur, avec la même taille ; ils valent concurrent moins nous
(écart COG signé par le chemin angulaire le plus court). La distance est en NM.
Le firmware utilise les bitmaps embarqués dans `terminus_font.h`.

## Laboratoire web autonome

Ouvrir `docs/index.html` dans un navigateur récent pour essayer une flotte
entièrement fictive sans Python ni matériel. Lorsque le programme Python tourne,
le même laboratoire est également disponible à `http://127.0.0.1:8765/lab/`.
La page principale `/` reste l'afficheur de bord avec les réglages MMSI et quarts.

## PC de bord sans Wi-Fi

La distribution Windows autonome est `dist/SunFast3300-AIS-bord-PC-2026-12-13.zip`.
Elle contient l'exécutable, un démarrage par double-clic, le guide
[`BOAT_SETUP.md`](BOAT_SETUP.md) et le firmware USB compilé. Le PC reçoit
les phrases NMEA 0183 du NGW-1-USB (issues du réseau NMEA 2000) par un
port COM et envoie les données de l'E1001 par un second port COM. Le planning Sydney–Hobart du 26 au 31 décembre 2026 est inclus dans
`config/crew.json`. La liste par défaut contient Minh River **503204210**,
Disko Trooper **503097760**, Toucan **503161750**, Brittany Double
**503107670** et Mistral **503080360**. La mention de Mistral sans numéro a
été ignorée. Les ports COM restent à choisir sur le PC de bord.

`Demarrer.cmd` utilise l'Actisense et l'E1001 par USB. Si l'écran e-paper
tombe en panne, `Demarrer_PC.cmd` affiche les mêmes données dans le navigateur
du portable, sans port E1001. `Essai_PC.cmd` démarre sans matériel avec six
bateaux fictifs. Le bouton « Activer les données de test » sur la page locale
permet aussi de basculer, avec un indicateur `DEMO AIS` visible ; les MMSI
enregistrés ne sont jamais remplacés par les MMSI fictifs. L'accès à
`/lab/` ouvre le laboratoire e-paper autonome de la branche web.
Le firmware Wi-Fi de démonstration reste
disponible séparément dans `firmware-e1001/ais_live`.


## Quarts Sydney–Hobart 2026

Le fichier [`config/quarts_sydney_hobart_2026.json`](config/quarts_sydney_hobart_2026.json)
reproduit les 120 heures du PDF fourni, du 26 décembre à 16 h au 31 décembre
à 16 h (Sydney/Hobart, UTC+11). Chaque demi-heure a deux équipiers actifs,
un standby et deux au repos. Les 483 créneaux fusionnés sont copiés dans
`config/crew.json` pour le simulateur et inclus dans l'archive de bord.
Le drapeau de démonstration est désactivé. Les deux horaires Iridium déjà
configurés (06 h 35 et 18 h 35) sont conservés, car le PDF ne les précise pas.
Le programme USB ne transmet à l'E1001 que les créneaux proches de l'heure
actuelle ; la totalité du planning reste sur le PC.
