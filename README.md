# Graffiti Bibliothèque

Outil Windows d'analyse de la bibliothèque WinMedia de Graffiti Radio.

Version 1 : **lecture seule**. Rien n'est modifié dans WinMedia.

- Choix d'une ou plusieurs catégories, sélections enregistrées (une par animateur·rice par exemple).
- Statistiques : titres par catégorie, ajoutés depuis moins de 6 mois, il y a plus de 3 ans, jamais diffusés, fiches à vérifier.
- Corrections proposées selon la charte d'écriture (majuscules, " - ", "/", feat., tirets bas, encodage, apostrophes, doublons), graphie officielle via MusicBrainz, export en tableur.

## Utilisation

Télécharger `GraffitiBibliotheque.exe` (page Releases) et le lancer sur le PC qui héberge SQL Server (`.\SQLEXPRESS`).
La connexion utilise la session Windows. Pour tester sans risque, choisir une copie de la nuit (`WinMedia2612...`).

Réglages enregistrés dans `%APPDATA%\GraffitiBibliotheque` (sélections, graphies volontaires).
