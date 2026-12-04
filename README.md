# Graffiti Bibliothèque

Outil Windows d'analyse de la bibliothèque WinMedia de Graffiti Radio.

Version 1 : **lecture seule**. Rien n'est modifié dans WinMedia.

- Choix d'une ou plusieurs catégories, sélections enregistrées (une par animateur·rice par exemple).
- Statistiques : titres par catégorie, ajoutés depuis moins de 6 mois, il y a plus de 3 ans, jamais diffusés, fiches à vérifier.
- Recherche dans les catégories et dans les corrections ; bouton "Toute la bibliothèque" (toutes les catégories musicales).
- Onglet Bibliothèque : toutes les fiches analysées (interprète, titre, catégories, date d'ajout, dernière diffusion, nombre de diffusions), recherche, tri, export.
- Corrections proposées selon la charte d'écriture (majuscules, " - ", "/", feat., tirets bas, encodage, apostrophes, doublons), graphie officielle via MusicBrainz, export en tableur.

## Utilisation

Télécharger `GraffitiBibliotheque.exe` (page Releases) et le lancer sur un PC du réseau de la radio. La connexion utilise la session Windows.

Serveurs proposés :
- **PC onair** (`tcp:192.168.1.11,1433`) : la base de travail partagée par tous les postes WinMedia, à jour.
- **PC coor** (`.\SQLEXPRESS`) : réplique recréée chaque nuit à 2h30, avec des copies datées (`WinMedia2612...`).

Seules les appartenances en cours sont prises en compte : WinMedia garde les anciennes dans `Belong` avec une date de fin (`Ending`).

Réglages enregistrés dans `%APPDATA%\GraffitiBibliotheque` (sélections, graphies volontaires).
