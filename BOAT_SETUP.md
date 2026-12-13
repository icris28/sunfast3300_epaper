# Sun Fast 3300 — installation hors ligne sur le PC de bord

Le PC Windows 10/11 (64 bits) reçoit les données NMEA 2000 par l'**Actisense
NGW-1-USB**. Ce boîtier les convertit en phrases NMEA 0183 sur son port COM.
Le programme calcule les écarts AIS, puis envoie les données à afficher en JSON
sur un **second port COM**, celui de l'E1001. Le navigateur local sert à saisir
les MMSI, les quarts et les vacations Iridium. Aucun réseau Wi-Fi n'est requis.

## Avant le départ

1. Installer le firmware `ais_usb` sur l'E1001 depuis Arduino IDE, ou utiliser
   l'appareil déjà préparé. Le fichier compilé `ais_usb.ino.bin` accompagne le
   paquet pour conserver exactement la version testée.
2. Brancher l'Actisense NGW-1-USB au réseau NMEA 2000 et à un port USB du PC.
   Brancher l'E1001 avec un **câble USB de données** à un autre port du PC.
3. Décompresser l'archive sur le PC de bord, par exemple dans
   `C:\SunFast3300-AIS`. Double-cliquer sur `Demarrer.cmd`. Au premier lancement,
   saisir les deux ports COM indiqués par Windows. Ils sont mémorisés dans
   `config\ports.json`. Le navigateur s'ouvre sur `http://127.0.0.1:8765/`.
4. Sous l'écran, vérifier les MMSI réels à surveiller. Le planning du PDF
   Sydney–Hobart 2026 est préchargé, du 26 décembre 16 h au 31 décembre 16 h
   en UTC+11. Vérifier les noms, les vacations Iridium et les créneaux avant
   le départ. Cinq MMSI sont préchargés : Minh River 503204210, Disko Trooper
   503097760, Toucan 503161750, Brittany Double 503107670 et Mistral
   503080360. L'entrée « Mistral » sans numéro n'est pas utilisée.
   La frise reste vide hors de cette période puis apparaît automatiquement.

Si l'E1001 est indisponible, lancer `Demarrer_PC.cmd` : l'écran 800 × 480
s'affiche dans le navigateur du portable, avec les mêmes données Actisense.
`Essai_PC.cmd` ouvre ce même écran avec six bateaux fictifs, sans matériel.
Dans les deux modes, le bouton « Activer les données de test » permet de
basculer entre AIS réel et fictif lorsque le port Actisense est configuré.
Le mode test affiche `DEMO AIS` et ne modifie pas les cinq MMSI enregistrés.
`Essai_E1001.cmd` envoie aussi les bateaux fictifs à l'écran USB branché.

Le lancement utilise par défaut **4800 bauds** sur l'Actisense. Si son réglage
est 38400 bauds, modifier `ngw_baud` dans `config\ports.json`. Le port E1001
est à 115200 bauds. Le numéro COM peut changer après reconnexion : modifier
les deux noms dans ce même fichier. `SunFast3300-AIS.exe --list-ports` affiche
les ports détectés. La commande `SunFast3300-AIS.exe --demo --screen-port COMx`
permet de vérifier le câble de l'écran avec des données fictives ; elle affiche
clairement `DEMO AIS`. Quitter ce mode avant la navigation.

## Vérification Actisense indispensable

Le NGW-1-USB standard peut ne pas transmettre les cibles AIS avec sa
configuration actuelle. Dans **Actisense Toolkit**, vérifier la conversion
NMEA 2000 → NMEA 0183 des PGN AIS 129038/129039 (et 129040 si nécessaire)
en phrases `!AIVDM`, ainsi que la sortie GPS/COG/SOG en `$..RMC` depuis les
PGN 129025/129026/129029. Une configuration AIS peut demander 38400 bauds
si le trafic est important. Confirmer sur le bateau en observant de vraies
phrases `!AIVDM` et `$..RMC` sur le port Actisense ; le code exact de la
configuration dépend du boîtier présent. Le programme affiche
`ACTISENSE EN ATTENTE`, `GPS EN ATTENTE` ou `AIS NON RECU` en cas d'absence.

Le moteur accepte les positions AIS des messages 1, 2, 3, 18 et 19, et les
noms des messages 5 et 24. Il contrôle les checksums NMEA, reconstitue les
messages AIS fragmentés, ignore les positions invalides, puis retire les
cibles non reçues depuis 180 secondes. La position de notre bateau doit
provenir d'une phrase RMC valide. Les moyennes sur 30 minutes se remplissent
progressivement après le démarrage.

Le rappel Iridium utilise l'heure locale du PC pour le navigateur, et le
décalage fixe `LOCAL_UTC_OFFSET_HOURS` du firmware pour l'E1001 (actuellement
+11). Vérifier l'heure et le fuseau sur le PC avant de partir. Les heures
de publication météo affichées sont des estimations calculées localement ;
le programme ne télécharge pas de nouveaux fichiers météo.

Le stockage de l'archive et des réglages est entièrement local. Conserver
une copie de `config\ports.json`, `config\watchlist.json` et `config\crew.json`
après configuration. Pour arrêter le programme, fermer sa fenêtre avec Ctrl+C.

Documentation du matériel : [manuel NGW-1](https://www.actisense.com/wp-content/uploads/2020/01/NGW-1-User-Manual-issue-3.1.pdf),
[liste de conversions](https://actisense.com/wp-content/uploads/2020/01/NGW-1-Full-Conversion-List-v2.660.pdf),
[exemple Seeed montrant le pont USB-série du E1001](https://github.com/Seeed-Studio/Seeed_GFX/blob/master/examples/ePaper/reTerminal_SDcard_Bitmap/reTerminal_E1001_SDcard_Gray4/reTerminal_E1001_SDcard_Gray4.ino).

Avant une utilisation réelle, vérifier le flux AIS et GPS sur le bateau :
la compilation et l'essai avec données fictives ne prouvent pas encore que le
NGW-1-USB présent transmet les conversions AIS nécessaires. Le calcul CPA/TCPA
est simplifié et ne remplace pas l'équipement de navigation principal.

Essai matériel du 10 novembre 2026 : l’E1001 a affiché le scénario fictif
transmis par USB et confirmé deux mises à jour consécutives. La réception des
phrases AIS par le NGW-1-USB ne pouvait pas être testée sur ce PC.
