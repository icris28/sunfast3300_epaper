# Essai de rafraîchissement E1001

Programme compilé et téléversé sur COM11 le 31 octobre 2026 avec Seeed_GFX 2.0.3, carte XIAO ESP32-S3 et OPI PSRAM.

1. Afficher une page de départ avec des tirets.
2. Attendre trois secondes ; l'essai démarre automatiquement.
3. Changer cinq fois les chiffres avec epaper.update() (écran complet).
4. Redessiner une page propre, puis changer vingt fois la même zone de chiffres
   avec epaper.updataPartial(224, 185, 352, 110).
5. Garder le dernier état à l'écran pour inspecter les traces. Les moyennes
   sont affichées en bas par une mise à jour partielle séparée.

Chaque appel est chronométré avec millis() et envoyé sur le port série
à 115 200 bauds. Les valeurs moyennes, minimales et maximales sont imprimées
séparément pour les deux méthodes. Ces temps mesurent l'appel logiciel,
y compris l'attente du contrôleur ; ils ne prouvent pas à eux seuls que l'image
est devenue visuellement stable. Il faut aussi observer le clignotement,
les traces résiduelles et la lisibilité après vingt mises à jour partielles.

Le code de Seeed_GFX 2.0.3 active un mode partiel distinct sur UC8179 et aligne
la fenêtre à huit pixels. La zone du test a donc une abscisse et une largeur
divisibles par huit. Une mise à jour complète sert d'image propre avant la
série partielle.

## Résultats mesurés sur l'E1001

| Mode | Nombre | Moyenne | Minimum | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Écran complet | 5 | 3 412 ms | 3 412 ms | 3 413 ms |
| Zone partielle 352 × 110 px | 20 | 1 127 ms | 1 127 ms | 1 127 ms |

La zone partielle est environ 3,0 fois plus rapide pour cette séquence
(environ 67 % de temps en moins). Les mesures viennent de l'appel bloquant
de la bibliothèque, reçu sur le port série du matériel. L'état visuel après
vingt mises à jour reste à confirmer par observation de l'écran.

Après vingt mises à jour, l'utilisateur observe quelques traces résiduelles, mais les chiffres restent bien lisibles. Un rafraîchissement complet périodique sera nécessaire pour éviter leur accumulation. La démonstration AIS a été restaurée sur l'appareil après le test.
