# reTerminal E1001

Le premier programme pour le matériel est dans [`diagnostic/diagnostic.ino`](diagnostic/diagnostic.ino). Il vérifie l'écran 800 × 480 et les trois boutons, avant l'intégration de l'afficheur AIS. Il remplace le firmware présent sur l'appareil lors du téléversement.

## Préparer Arduino IDE

1. Installer le paquet **esp32** d'Espressif dans le gestionnaire de cartes.
2. Installer la bibliothèque [Seeed_GFX](https://github.com/Seeed-Studio/Seeed_GFX) selon le [guide Seeed](https://wiki.seeedstudio.com/reterminal_e10xx_with_arduino/).
3. Ouvrir `diagnostic/diagnostic.ino` dans Arduino IDE. Garder `driver.h` dans le même dossier.
4. Choisir la carte **XIAO ESP32S3**, **PSRAM: OPI PSRAM**, et le port USB de l'E1001 (**COM11** lors de la vérification du 30 octobre 2026 ; le numéro peut changer après reconnexion).
5. Le diagnostic a été compilé avec succès le 30 octobre 2026 avec le paquet ESP32 3.3.12 et Seeed_GFX 2.0.3. Vérifier à nouveau la compilation avant tout téléversement. Le diagnostic a été téléversé sur COM11 le 30 octobre 2026 ; l'écran et les trois boutons ont été vérifiés sur l'appareil. Appuyer sur les trois boutons : leurs compteurs doivent augmenter et leur nom doit apparaître en bas de l'écran.

Seeed documente le brochage des trois boutons dans son [guide des périphériques](https://wiki.seeedstudio.com/reterminal_e10xx_with_arduino_peripherals/) : gauche GPIO5, milieu GPIO4, droite GPIO3, actifs à l'état bas.

## Vues AIS de démonstration

Le programme `ais_demo/ais_demo.ino` contient les quatre vues Carte, Tableau, Graphique et Détail, avec six concurrents fictifs. Bouton gauche : page précédente ; bouton central : cible suivante ; bouton droit : page suivante. Les données et la courbe sont fixes pour vérifier la lisibilité et la navigation sur l'écran réel. Le bandeau indique explicitement que l'heure et la météo attendent le Wi-Fi. L'écran ne se rafraîchit qu'au démarrage et après un appui sur un bouton.

Ce programme a compilé avec XIAO ESP32-S3, OPI PSRAM, ESP32 3.3.12 et Seeed_GFX 2.0.3. Il a été téléversé sur COM11 le 30 octobre 2026 ; la mémoire écrite a été vérifiée. Les quatre vues et leur lisibilité ont été confirmées sur l'écran réel.

## Firmware AIS Wi-Fi

Le programme [ais_live/ais_live.ino](ais_live/ais_live.ino) lit le snapshot du PC,
dessine Liste, Graphique et Détail, affiche l'heure et les prochains
fichiers météo, et conserve les trois boutons de navigation. Il a compilé pour
XIAO ESP32-S3 avec OPI PSRAM, ESP32 3.3.12, Seeed_GFX 2.0.3 et ArduinoJson
7.4.3. Il a été téléversé sur COM11 le 31 octobre 2026 ; l'écriture a été vérifiée. L'appareil a rejoint le Wi-Fi à 192.168.1.14 et a contacté le serveur. L'utilisateur a confirmé que le bandeau indique DONNEES A JOUR, que les bateaux sont affichés, que les quatre vues et les trois boutons fonctionnent, et que l'heure et les compteurs météo apparaissent.

Le PC lance un second serveur, en lecture seule, sur le port 8767 :

```powershell
.\run.cmd --port 8772 --device-port 8767 --no-browser
```

Ce serveur accepte uniquement GET /snapshot avec le jeton local dans l'en-tête
Authorization. Le serveur navigateur reste limité à 127.0.0.1. Le flux E1001
est sur le réseau local ; l'utiliser seulement sur un Wi-Fi de confiance.
Le fichier config/device_token.txt est créé localement et exclu de Git.

La configuration de l'appareil est dans ais_live/wifi_config.h, également exclu
de Git. L'utilisateur y saisit le mot de passe Wi-Fi directement sur son PC.
L'adresse du PC et le SSID doivent être revérifiés si le réseau change. Le
firmware demande un nouveau snapshot toutes les 30 secondes. Après le premier
affichage, les changements de données et de page utilisent le rafraîchissement
partiel uniquement dans les zones dont les pixels ont changé : en-tête,
contenu AIS et bandeau de quart sont comparés séparément. Après cinq cycles
partiels, la mise à jour suivante est complète pour effacer les traces ;
cela représente environ deux à trois minutes sans action sur les boutons. Un appui de deux secondes sur le
bouton central lance aussi un nettoyage complet et remet le compteur à zéro.
Le bandeau supérieur donne une grande heure locale et le compte à rebours de
la prochaine vacation Iridium. À l'heure prévue, la zone AIS centrale affiche
« IRIDIUM » en grand jusqu'à un appui court sur le bouton central. L'appui
acquitte le rappel sur l'appareil et le conserve dans sa mémoire même après
redémarrage ; il ne confirme pas que le message Iridium a été envoyé. Le bandeau inférieur affiche une frise de cinq lignes de quart (Noa, Cha,
Dav, Mat, Cri). Les créneaux datés, les noms et les heures Iridium se règlent
depuis la page du PC. Un planning ancien ne laisse plus une grille vide sans explication.
La version à zones ciblées a été téléversée sur COM11 le 1er novembre 2026
et le hash de la mémoire a été vérifié. L'utilisateur avait observé de
nombreuses traces avec les mises à jour partielles de la page entière ; il
reste à vérifier visuellement si cette nouvelle version réduit les traces
après plusieurs cycles.


## Essai de rafraîchissement

Le programme [partial_benchmark/partial_benchmark.ino](partial_benchmark/partial_benchmark.ino) a été installé sur l'E1001 le 31 octobre 2026. Il change des chiffres avec cinq mises à jour complètes puis vingt mises à jour partielles. Moyennes mesurées : 3 412 ms contre 1 127 ms. Les détails et la vérification visuelle sont dans [le compte rendu](partial_benchmark/README.md).

La version Wi-Fi montre désormais trois vues : Liste, Graphique et Détail. La Liste donne pour chaque bateau sa direction relative au COG actuel de notre bateau, sa distance en NM, son nom et ses moyennes SOG/COG sur 30 minutes. Nos propres moyennes sont en haut à droite. Les moyennes utilisent les observations disponibles jusqu'à remplir 30 minutes.

## Présentation Terminus du 10 novembre 2026

Bandeau noir de 64 px avec heures locale/UTC sur deux lignes et Iridium sur
deux lignes ; météo de 24 px ; trois bateaux de 72 px ; frise de 176 px.
Les noms des bateaux ont doublé de hauteur, les flèches sont épaissies,
les écarts SOG/COG utilisent la même taille et les prénoms/durées de quart
sont renforcés. Le faux planning doit être actualisé depuis le simulateur
pour couvrir la période courante. Le nettoyage après cinq cycles partiels
et l'acquittement Iridium au bouton central sont conservés.

Cette version a été compilée puis téléversée sur COM12 le 10 novembre 2026.
Le hash des données écrites a été vérifié, puis l'appareil redémarré.
Le flux PC et le faux planning ont été vérifiés. L'utilisateur a confirmé sur
l'E1001 que tout est lisible et que les cinq lignes de quart sont remplies.

## Version USB pour le bateau

[`ais_usb/ais_usb.ino`](ais_usb/ais_usb.ino) remplace le flux Wi-Fi par
le pont USB-série de l'E1001, relié à l'UART1 (RX GPIO44, TX GPIO43).
Compiler pour XIAO ESP32-S3 avec OPI PSRAM. Le PC envoie un snapshot JSON
sur une ligne toutes les 30 secondes ; l'écran répond `OK` après affichage.
Une absence de données pendant 90 secondes affiche `USB DECONNECTE`.
L'archive Windows contient le programme PC et le binaire USB compilé.
Voir [`BOAT_SETUP.md`](../BOAT_SETUP.md) pour le branchement, les ports COM
et la vérification AIS de l'Actisense.

Le 10 novembre 2026, ce firmware USB a été installé sur COM12 avec vérification
du hash. Deux snapshots fictifs consécutifs ont reçu `OK` par le pont USB-série ;
l’utilisateur a confirmé les bateaux, `DEMO AIS` et les cinq quarts sur l’écran.
La réception AIS du NGW-1-USB réel reste à vérifier à bord.
